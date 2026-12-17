#include "Options.h"
#include <mpi.h>
#include <omp.h>
#include <ctime>
#include <iomanip>
#include <memory>
#include <numeric>

struct World
{
    int rank = 0, size = 1;
    bool distributed = false;

    double now() const
    {
        if (distributed)
            return MPI_Wtime();
        timespec time{};
        clock_gettime(CLOCK_MONOTONIC, &time);
        return time.tv_sec + time.tv_nsec * 1e-9;
    }

    Music music(const Options& opt) const
    {
        if (opt.score.empty())
            return Music::held(opt.voices, opt.ms);
        std::string text;
        if (rank == 0)
        {
            std::ifstream file(opt.score);
            if (!file)
                throw std::runtime_error("Cannot open score");
            text.assign(std::istreambuf_iterator<char>(file), {});
            if (text.size() > 1024 * 1024)
                throw std::runtime_error("Score exceeds 1 MiB");
        }
        if (distributed)
        {
            int bytes = static_cast<int>(text.size());
            MPI_Bcast(&bytes, 1, MPI_INT, 0, MPI_COMM_WORLD);
            text.resize(bytes);
            MPI_Bcast(text.data(), bytes, MPI_CHAR, 0, MPI_COMM_WORLD);
        }
        return Music::read(text);
    }
};

using Parts = std::vector<std::unique_ptr<Part>>;

void render(Parts& parts, bool threaded)
{
    if (!threaded)
    {
        parts[0]->render();
        return;
    }
    const int n = static_cast<int>(parts.size());
    int actual = 0;
    #pragma omp parallel num_threads(n)
    {
        int id = omp_get_thread_num();
        if (id == 0)
            actual = omp_get_num_threads();
        parts[id]->render();
    }
    if (actual != n)
        throw std::runtime_error("OpenMP started fewer threads than requested");
}

void mix(Parts& parts, int frames)
{
    const int n = static_cast<int>(parts.size());
    if (n == 1)
        return;
    float* out = parts[0]->audio.getWritePointer(0);
    constexpr int tile = 4096;
    #pragma omp parallel for num_threads(n) schedule(static)
    for (int begin = 0; begin < frames; begin += tile)
    {
        const int end = std::min(begin + tile, frames);
        for (int k = 1; k < n; ++k)
        {
            const float* src = parts[k]->audio.getReadPointer(0);
            for (int i = begin; i < end; ++i)
                out[i] += src[i];
        }
    }
}

float check(const std::vector<float>& stereo, const juce::AudioBuffer<float>& reference)
{
    float error = 0.0f, peak = 0.0f;
    for (int ch = 0; ch < 2; ++ch)
    {
        const float* src = reference.getReadPointer(ch);
        for (int i = 0; i < reference.getNumSamples(); ++i)
        {
            float x = stereo[2 * i + ch];
            if (!std::isfinite(x) || !std::isfinite(src[i]))
                throw std::runtime_error("Non-finite sample");
            peak = std::max(peak, std::abs(x));
            error = std::max(error, std::abs(x - src[i]));
        }
    }
    if (error > 1e-6f || peak == 0.0f || peak > 1.0f)
        throw std::runtime_error("Output differs from stereo reference, is silent or clips");
    return error;
}

void run(const Options& opt, World world)
{
    const Music song = world.music(opt);
    const int workers = world.size * opt.threads;
    const auto cut = song.partition(workers);
    Parts parts;
    for (int t = 0; t < opt.threads; ++t)
    {
        int id = world.rank * opt.threads + t;
        parts.emplace_back(std::make_unique<Part>(song, cut[id], cut[id + 1]));
    }
    std::unique_ptr<Part> reference;
    std::vector<float> stereo;
    std::ofstream csv;
    const bool root = world.rank == 0;
    if (root)
    {
        reference = std::make_unique<Part>(song, 0, song.voices, 2);
        reference->render();
        stereo.resize(song.frames * 2);
        std::cout << opt.mode << "   " << song.voices << " voices   " << song.frames
                  << " frames   " << rate << " Hz   " << block << " per block   "
                  << world.size << " ranks x " << opt.threads << " threads\nVoice counts";
        for (int i = 0; i < workers; ++i)
            std::cout << ' ' << cut[i + 1] - cut[i];
        std::cout << '\n';
        if (!opt.csv.empty())
        {
            csv.exceptions(std::ios::badbit | std::ios::failbit);
            csv.open(opt.csv);
            csv << "mode,voices,frames,ranks,threads,trial,rank,start_s,stop_s,render_ms,"
                   "mix_ms,reduce_ms,stereo_ms,wall_ms,max_error,jobs\n" << std::setprecision(16);
        }
    }

    constexpr int fields = 7;
    std::vector<double> times(world.size * fields);
    double total = 0;
    float worst = 0;
    for (int trial = 0; trial <= opt.trials; ++trial)
    {
        if (world.distributed)
            MPI_Barrier(MPI_COMM_WORLD);
        const double start = world.now();
        render(parts, opt.omp());
        const double rendered = world.now();
        mix(parts, song.frames);
        const double mixed = world.now();
        auto* mono = parts[0]->audio.getWritePointer(0);
        if (world.distributed)
            MPI_Reduce(root ? MPI_IN_PLACE : mono, root ? mono : nullptr,
                       song.frames, MPI_FLOAT, MPI_SUM, 0, MPI_COMM_WORLD);
        const double reduced = world.now();
        if (root)
            for (int i = 0; i < song.frames; ++i)
                stereo[2 * i] = stereo[2 * i + 1] = mono[i];
        const double stop = world.now();

        const double local[fields] = {
            start, stop, 1000 * (rendered - start), 1000 * (mixed - rendered),
            1000 * (reduced - mixed), 1000 * (stop - reduced), 1000 * (stop - start)
        };
        if (world.distributed)
            MPI_Gather(local, fields, MPI_DOUBLE, times.data(), fields, MPI_DOUBLE, 0, MPI_COMM_WORLD);
        else
            std::copy_n(local, fields, times.begin());
        if (!root)
            continue;
        const float error = check(stereo, reference->audio);
        if (!trial)
            continue;
        worst = std::max(worst, error);
        double wall = 0;
        for (int r = 0; r < world.size; ++r)
        {
            auto data = times.data() + r * fields;
            wall = std::max(wall, data[fields - 1]);
            if (!csv.is_open())
                continue;
            csv << opt.mode << ',' << song.voices << ',' << song.frames << ',' << world.size
                << ',' << opt.threads << ',' << trial << ',' << r;
            for (int i = 0; i < fields; ++i)
                csv << ',' << data[i];
            csv << ',' << error << ',';
            for (int i = r * opt.threads; i < (r + 1) * opt.threads; ++i)
                csv << (i == r * opt.threads ? "" : " ") << cut[i + 1] - cut[i];
            csv << '\n';
        }
        total += wall;
        std::cout << "Trial " << trial << "   " << std::fixed << std::setprecision(4) << wall << " ms\n";
    }
    if (root)
    {
        if (csv.is_open())
            csv.close();
        if (!opt.wav.empty())
            writeWav(opt.wav, stereo);
        std::cout << "Mean " << total / opt.trials << " ms   max absolute error "
                  << std::scientific << worst << "   PASS\n";
    }
}

int main(int argc, char** argv)
{
    World world;
    try
    {
        if (argc < 2 || std::string(argv[1]) == "--help")
        {
            std::cout << "./hertz serial|openmp|mpi|hybrid [--voices 1..32 --ms 1..120000 | --score FILE]\n"
                         "        [--threads N] [--trials N] [--csv FILE] [--wav FILE]\n"
                         "mpirun -np R ./hertz mpi                 (R processes)\n"
                         "mpirun -np R ./hertz hybrid --threads T (T threads per process)\n"
                         "Score rows contain milliseconds followed by distinct MIDI notes.\n";
            return argc < 2 ? 1 : 0;
        }
        const Options opt(argc, argv);
        if (opt.mpi())
        {
            int provided = 0;
            MPI_Init_thread(&argc, &argv, MPI_THREAD_FUNNELED, &provided);
            world.distributed = true;
            MPI_Comm_rank(MPI_COMM_WORLD, &world.rank);
            MPI_Comm_size(MPI_COMM_WORLD, &world.size);
            if (provided < MPI_THREAD_FUNNELED)
                throw std::runtime_error("MPI_THREAD_FUNNELED is required");
        }
        omp_set_dynamic(0);
        run(opt, world);
        if (world.distributed)
            MPI_Finalize();
        return 0;
    }
    catch (const std::exception& e)
    {
        std::cerr << "Rank " << world.rank << "   " << e.what() << '\n';
        if (world.distributed)
            MPI_Abort(MPI_COMM_WORLD, 1);
        return 1;
    }
}
