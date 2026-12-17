#pragma once

#include "Music.h"
#include <charconv>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>

struct Options
{
    std::string mode, wav, csv, score;
    int voices = 8, ms = 30000, trials = 1, threads = 1;

    bool mpi() const { return mode == "mpi" || mode == "hybrid"; }
    bool omp() const { return mode == "openmp" || mode == "hybrid"; }

    static bool sameFile(const std::string& a, const std::string& b)
    {
        namespace fs = std::filesystem;
        if (a.empty() || b.empty())
            return false;
        if (fs::exists(a) && fs::exists(b))
            return fs::equivalent(a, b);
        return fs::weakly_canonical(fs::absolute(a)) == fs::weakly_canonical(fs::absolute(b));
    }

    static int number(const std::string& s, int high)
    {
        int n;
        const auto result = std::from_chars(s.data(), s.data() + s.size(), n);
        if (result.ec != std::errc{} || result.ptr != s.data() + s.size() || n < 1 || n > high)
            throw std::runtime_error("Expected an integer from 1 to " + std::to_string(high));
        return n;
    }

    Options(int argc, char** argv) : mode(argv[1])
    {
        if (!mpi() && !omp() && mode != "serial")
            throw std::runtime_error("Unknown mode, see ./hertz --help");
        bool fixed = false;
        for (int i = 2; i < argc; i += 2)
        {
            const std::string key = argv[i];
            if (i + 1 >= argc || !*argv[i + 1])
                throw std::runtime_error("Missing value for " + key);
            std::string value = argv[i + 1];
            if (key == "--threads" && omp()) threads = number(value, 256);
            else if (key == "--trials") trials = number(value, 10000);
            else if (key == "--wav") wav = value;
            else if (key == "--csv") csv = value;
            else if (key == "--score") score = value;
            else if (key == "--voices") { voices = number(value, limit); fixed = true; }
            else if (key == "--ms") { ms = number(value, maxMs); fixed = true; }
            else throw std::runtime_error("Unsupported option " + key + " for " + mode);
        }
        if (fixed && !score.empty())
            throw std::runtime_error("Use either --score or a held chord");
        if (sameFile(wav, csv) || sameFile(wav, score) || sameFile(csv, score))
            throw std::runtime_error("Choose different input and output files");
    }
};

inline void writeWav(const std::string& path, const std::vector<float>& stereo)
{
    std::ofstream file;
    file.exceptions(std::ios::failbit | std::ios::badbit);
    file.open(path, std::ios::binary);
    auto put = [&](unsigned n, int bytes) {
        for (int i = 0; i < bytes; ++i)
            file.put(static_cast<char>((n >> (8 * i)) & 255));
    };
    const unsigned bytes = 2 * stereo.size();
    file.write("RIFF", 4);
    put(36 + bytes, 4);
    file.write("WAVEfmt ", 8);
    put(16, 4);
    put(1, 2);
    put(2, 2);
    put(rate, 4);
    put(rate * 4, 4);
    put(4, 2);
    put(16, 2);
    file.write("data", 4);
    put(bytes, 4);
    for (float x : stereo)
        put(static_cast<unsigned>(std::lround(x * 32767)), 2);
    file.close();
}
