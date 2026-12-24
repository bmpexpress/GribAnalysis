r"""Benchmark serial versus threaded GRIB decoding without changing app settings.

Run from the repository root:
  $env:PYTHONPATH = Join-Path $PWD 'src'
  python scripts/benchmark_decode.py "C:\path\to\gribs"

Every field is decoded, as the background worker does. With NumPy the app uses up
to four workers; without it, one.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import json
import statistics
import time
import gc

from nightjar_weather.grib2 import inspect_file
from nightjar_weather.server import process_memory


def candidates(folder: Path) -> list[Path]:
    output = []
    for path in folder.iterdir():
        if not path.is_file() or path.stat().st_size < 16:
            continue
        with path.open("rb") as handle:
            if handle.read(4) == b"GRIB":
                output.append(path)
    return sorted(output)


def decode(path: Path) -> None:
    for field in inspect_file(path).fields:
        if field.values is not None:
            field.values.load()
            field.values.release()


def run(paths: list[Path], workers: int) -> dict:
    gc.collect()
    before = process_memory()
    started = time.perf_counter()
    if workers == 1:
        for path in paths:
            decode(path)
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(decode, paths))
    return {"seconds": time.perf_counter() - started,
            "memory_before": before, "memory_after": process_memory()}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    paths = candidates(args.folder)
    if not paths:
        raise SystemExit("No GRIB2 files found")
    results = {str(workers): [run(paths, workers) for _ in range(args.repeats)]
               for workers in (1, 2)}
    serial = statistics.median(item["seconds"] for item in results["1"])
    threaded = statistics.median(item["seconds"] for item in results["2"])
    payload = {"files": len(paths), "repeats": args.repeats,
               "runs": results, "median_serial": serial,
               "median_two_workers": threaded,
               "speedup": serial / threaded if threaded else None,
               "recommendation": "retain serial" if threaded >= serial * .9 else
                                 "two workers may help; repeat with cold filesystem cache"}
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
