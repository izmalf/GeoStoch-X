"""Unpack the solved runs in results/runs into 2_model/geostoch-x/results/sites, where the scripts look for them.

    python scripts/run_bundle.py
"""
import gzip
import json
from pathlib import Path

GX = Path(__file__).resolve().parent.parent
n = 0
for f in sorted((GX.parent.parent / "results/runs").glob("*.jsonl.gz")):
    for line in gzip.open(f, "rt", encoding="utf-8"):
        d = json.loads(line)
        out = GX / "results/sites" / d.pop("folder")
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.json").write_text(json.dumps(d, indent=2), encoding="utf-8")
        n += 1
(GX / "results/summary").mkdir(parents=True, exist_ok=True)
print(n, "reports unpacked")
