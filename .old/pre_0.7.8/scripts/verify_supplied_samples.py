"""Optional integration check for files supplied outside the repository."""
from pathlib import Path
import os
from nightjar_weather.grib2 import GribError, inspect_file
from nightjar_weather.expedition_log import inspect_expedition_copy

root = Path(os.environ.get("NIGHTJAR_SAMPLE_DIR", "samples"))
if not root.exists():
    raise SystemExit(f"Sample directory not found: {root}. Set NIGHTJAR_SAMPLE_DIR.")
failed = False
for path in sorted(root.iterdir()):
    if path.name.lower() == "logfile.csv":
        print(path.name, inspect_expedition_copy(path))
    elif path.is_file():
        try:
            item = inspect_file(path)
            decoded = sum(field.values is not None for field in item.fields)
            print(f"{path.name}: {item.model}; {decoded}/{len(item.fields)} fields; extent={item.extent}")
        except GribError as exc:
            print(f"{path.name}: intentionally rejected: {exc}")
