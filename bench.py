import argparse
import csv
from datetime import datetime
import os
from pathlib import Path
import shlex
from statistics import mean, median, stdev
import subprocess
import tempfile


def configurations(workers):
    yield "serial", 1, 1
    for w in range(1, workers + 1):
        pair = [("openmp", 1, w), ("mpi", w, 1)]
        yield from pair if w % 2 else reversed(pair)
        if w % 4 == 0:
            yield "hybrid", 2, w // 2


def measure(mode, ranks, threads, voices, args, output, log, raw):
    cmd = []
    if mode in ("mpi", "hybrid"):
        cmd = shlex.split(os.getenv("MPIEXEC", "mpirun"))
        cmd += shlex.split(os.getenv("MPI_FLAGS", "")) + ["-n", str(ranks)]
    cmd += ["./hertz", mode, "--voices", str(voices), "--ms", str(args.ms),
            "--trials", str(args.trials), "--csv", str(output)]
    if mode in ("openmp", "hybrid"):
        cmd += ["--threads", str(threads)]
    print("$", " ".join(cmd), file=log, flush=True)
    subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True)
    with output.open() as f:
        rows = list(csv.DictReader(f))
    if len(rows) != ranks * args.trials:
        raise RuntimeError("Incomplete run")
    if raw.tell() == 0:
        csv.writer(raw).writerow(rows[0].keys())
    csv.DictWriter(raw, rows[0].keys()).writerows(rows)
    raw.flush()
    wall, render = [], []
    for trial in range(1, args.trials + 1):
        group = [r for r in rows if int(r["trial"]) == trial]
        jobs = [int(j) for r in group for j in r["jobs"].split()]
        if ([int(r["rank"]) for r in group] != list(range(ranks))
                or len(jobs) != ranks * threads or sum(jobs) != voices
                or max(jobs) - min(jobs) > 1):
            raise RuntimeError("Inconsistent partition")
        wall.append(max(float(r["wall_ms"]) for r in group))
        render.append(max(float(r["render_ms"]) for r in group))
    error = max(float(r["max_error"]) for r in rows)
    return wall, mean(render), error


def benchmark(args):
    folder = Path(args.out)
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp, \
            (folder / "runs.log").open("x") as log, \
            (folder / "trials.csv").open("x", newline="") as raw, \
            (folder / "summary.csv").open("x", newline="") as summary:
        table = csv.writer(summary)
        table.writerow("mode voices workers ranks threads trials mean_ms median_ms min_ms max_ms "
                       "sd_ms speedup efficiency_pct parallel_pct serial_pct amdahl max_error".split())
        for voices in args.voices:
            for mode, ranks, threads in configurations(args.workers):
                samples, render, error = measure(mode, ranks, threads, voices, args,
                                                Path(tmp) / "run.csv", log, raw)
                avg = mean(samples)
                if mode == "serial":
                    base = avg
                    p = render / base
                w = ranks * threads
                speed = base / avg
                ideal = 1 / ((1 - p) + p / w)
                row = [avg, median(samples), min(samples), max(samples), stdev(samples),
                       speed, 100 * speed / w, 100 * p, 100 * (1 - p), ideal]
                table.writerow([mode, voices, w, ranks, threads, len(samples)]
                               + [f"{x:.8f}" for x in row] + [error])
                summary.flush()
                print(f"{voices:2} voices  {mode:6}  {ranks:2} x {threads:2}   {avg:9.3f} ms"
                      f"   {speed:.3f}x   {100 * speed / w:5.1f}%", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=min(12, len(os.sched_getaffinity(0))))
    parser.add_argument("--voices", nargs="+", type=int, default=[8, 2, 4, 32])
    parser.add_argument("--trials", type=int, default=10)
    parser.add_argument("--ms", type=int, default=30000)
    parser.add_argument("--out", default=datetime.now().strftime("run-%Y%m%d-%H%M%S"))
    args = parser.parse_args()
    if args.trials < 3 or args.workers < 1 or len(set(args.voices)) != len(args.voices):
        parser.error("Use 3 or more trials, a positive worker count and distinct voice counts")
    print("Saving", args.out, flush=True)
    benchmark(args)
