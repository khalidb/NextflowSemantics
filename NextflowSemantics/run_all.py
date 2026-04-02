#!/usr/bin/env python3
from pathlib import Path
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
WORKFLOWS = ROOT / "workflows"
RESULTS = ROOT / "results"
SCRIPT = ROOT / "nextflow_semantics.py"


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    summary = []
    for spec in sorted(WORKFLOWS.glob("*.json")):
        outdir = RESULTS / spec.stem
        outdir.mkdir(exist_ok=True)
        subprocess.run(
            [sys.executable, str(SCRIPT), "--spec", str(spec), "--outdir", str(outdir)],
            check=True,
        )
        with (outdir / "metrics.json").open("r", encoding="utf-8") as f:
            metrics = json.load(f)
        summary.append(metrics)
    with (RESULTS / "summary_metrics.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
