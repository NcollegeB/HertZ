from array import array
import os
from pathlib import Path
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory
import wave


def require(ok, label):
    if not ok:
        raise RuntimeError(label)


def render(folder, mode, options, ms):
    command = []
    if mode in ("mpi", "hybrid"):
        command = shlex.split(os.getenv("MPIEXEC", "mpirun"))
        command += shlex.split(os.getenv("MPI_FLAGS", "")) + ["-n", "2"]
    command += ["./hertz", mode]
    if mode in ("openmp", "hybrid"):
        command += ["--threads", "4" if mode == "openmp" else "2"]
    output = Path(folder) / f"{mode}-{ms}.wav"
    subprocess.run(command + options + ["--wav", str(output)], check=True, timeout=120)
    with wave.open(str(output), "rb") as wav:
        require(wav.getparams()[:4] == (2, 2, 48000, ms * 48), f"{mode} WAV format or length")
        data = array("h", wav.readframes(wav.getnframes()))
    if sys.byteorder == "big":
        data.byteswap()
    require(len(data) == ms * 96 and data[::2] == data[1::2], f"{mode} stereo samples")
    return data[::2]


def check_pitch(audio):
    crossings = [i for i in range(1, len(audio)) if audio[i - 1] <= 0 < audio[i]]
    require(len(crossings) > 1, "Missing A4 tone")
    hz = 48000 * (len(crossings) - 1) / (crossings[-1] - crossings[0])
    require(abs(hz - 440) < 0.5, "A4 tuning")
    peak = max(audio)
    require(abs(peak - 32767 * 14 / 127) < 2, "A4 peak amplitude")
    require(audio[0] == 0 and max(map(abs, audio[:60])) < peak / 3, "A4 attack")
    require(min(max(audio[i:i + 4800]) for i in range(4800, len(audio), 4800)) >= peak - 1,
            "A4 sustain")
    print(f"A4 {hz:.4f} Hz, PCM peak {peak}", flush=True)


def check_mix(folder, options, ms):
    reference = render(folder, "serial", options, ms)
    for mode in ("openmp", "mpi", "hybrid"):
        samples = render(folder, mode, options, ms)
        error = max(abs(a - b) for a, b in zip(samples, reference))
        require(error <= 1, f"{mode} differs from serial by {error} PCM units")
        print(f"{mode} {ms} ms, max PCM difference {error}", flush=True)
    return reference


if __name__ == "__main__":
    for args in ("serial --voices 0", "serial --ms -1", "openmp --threads 0", "serial --bad"):
        result = subprocess.run(["./hertz"] + args.split(), capture_output=True, timeout=15)
        require(result.returncode > 0, f"Expected clean rejection of {args}")
    with TemporaryDirectory(dir=".") as folder:
        score = Path(folder) / "input.score"
        score.write_text("500 69\n")
        alias = str(score.absolute())
        result = subprocess.run(["./hertz", "serial", "--score", str(score), "--wav", alias],
                                capture_output=True, timeout=15)
        require(result.returncode > 0 and score.read_text() == "500 69\n", "Input protection")
        check_pitch(render(folder, "serial", ["--voices", "1", "--ms", "2000"], 2000))
        held = check_mix(folder, ["--voices", "8", "--ms", "1001"], 1001)
        require(any(held[-176:]), "Missing partial block")
        durations = [int(line.split()[0]) for line in Path("demo.score").read_text().splitlines()]
        demo = check_mix(folder, ["--score", "demo.score"], sum(durations))
        end = 0
        for ms in durations:
            end += ms * 48
            require(any(demo[end - 2400:end - 1200]), "Missing release tail")
            require(not any(demo[end - 192:end]), "Release did not reach silence")
    print("All HertZ checks passed")
