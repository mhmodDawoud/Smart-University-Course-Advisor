"""Write an MD5 snapshot of raw CSVs and the saved model for the audit."""

import csv
import hashlib
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
stage = sys.argv[1] if len(sys.argv) > 1 else "before"
if stage not in {"before", "after"}:
    raise SystemExit("Usage: python audit/hash_snapshot.py before|after")

files = sorted((ROOT / "data" / "raw").glob("*.csv"))
files.append(ROOT / "models" / "course_advisor_model.joblib")
output = ROOT / "audit" / "results" / f"md5_{stage}.csv"
output.parent.mkdir(parents=True, exist_ok=True)
with output.open("w", newline="", encoding="utf-8") as stream:
    writer = csv.writer(stream)
    writer.writerow(["file", "md5"])
    for path in files:
        writer.writerow([path.relative_to(ROOT).as_posix(), hashlib.md5(path.read_bytes()).hexdigest()])
print(output)
