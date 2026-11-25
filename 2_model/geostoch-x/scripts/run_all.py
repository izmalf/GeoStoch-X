"""Solve every site for the seeds and years of the report (days of computing). Solved sites are skipped.

    python scripts/run_all.py --years 2023 2022 2021 --seeds 1 101 201
"""
import argparse
import subprocess
import sys

p = argparse.ArgumentParser()
p.add_argument("--years", type=int, nargs="+", default=[2023, 2022, 2021])
p.add_argument("--seeds", type=int, nargs="+", default=[1, 101, 201])
p.add_argument("--sites", default="all")
p.add_argument("--part", default=None, help="i/n: this process takes every n-th site")
a = p.parse_args()
for y in a.years:
    for s in a.seeds:
        cmd = [sys.executable, "-m", "geostochx", "--seed", str(s), "--tag", "rnd2w"]
        cmd += [] if y == 2023 else ["--weather-year", str(y)]
        cmd += ["run", "--sites", a.sites] + (["--part", a.part] if a.part else [])
        print(" ".join(cmd[1:]), flush=True)
        subprocess.run(cmd, check=True)
