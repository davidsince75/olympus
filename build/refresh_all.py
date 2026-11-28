#!/usr/bin/env python3
"""
Olympus — the monthly refresh, in one command.

Everything that was done by hand on 27 Nov 2026, in the order it has to run.
Each step must exit 0 or the run stops there and nothing after it runs; the
working tree is then whatever the steps before it wrote, and `git checkout .`
puts it back. Run by .github/workflows/refresh.yml on the 18th of each month
(OSI SAF's consolidated monthly files appear around the 16th), and runnable by
hand on any machine with Python:

    python build/refresh_all.py              # everything
    python build/refresh_all.py --no-imagery # skip the satellite imagery

It does not run `npm run verify` and does not commit: the workflow does both,
and commits only if verify passes.
"""
import argparse
import datetime as dt
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def steps(imagery):
    day = (dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)).isoformat()
    s = [
        ("sea ice, Arctic: append new months, consolidate fast-track ones",
         [PY, "ingest/extend_osisaf.py", "--hemisphere", "nh", "--osi", "data/osi"]),
        ("sea ice, Antarctic",
         [PY, "ingest/extend_osisaf.py", "--hemisphere", "sh", "--osi", "data/osi"]),
        ("sea ice into the deck",
         [PY, "build/deck_osi_refresh.py", "dist/deck.html"]),
        ("OSI SAF's published Sea Ice Index",
         [PY, "ingest/fetch_sie_index.py", "data/osi/sie_index_v3p0.json"]),
        ("living layer and featured events (aurora, Kp, drift, SAR, El Niño, cold blob)",
         [PY, "ingest/build_events.py", "data/events/live.json", "--prev", "dist/deck.html"]),
        ("living layer into the Deck and the Station Network",
         [PY, "ingest/inject_live.py", "data/events/live.json", "dist/deck.html", "dist/atlas.html"]),
    ]
    if imagery:
        s += [
            (f"satellite imagery, polar squares, {day}",
             [PY, "ingest/build_imagery.py", "--day", day]),
            (f"satellite imagery, global sheet, {day}",
             [PY, "ingest/fetch_global.py", "--day", day, "--out", "data/imagery"]),
            ("satellite imagery into the deck",
             [PY, "build/deck_imagery_refresh.py", "dist/deck.html"]),
        ]
    s += [
        ("source checks the Deck log quotes",
         [PY, "ingest/check_sources.py", "dist/deck.html", "data/checks/sources.json"]),
        ("Deck log payload",
         [PY, "build/patch_decklog.py", "--refresh"]),
    ]
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-imagery", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    plan = steps(not a.no_imagery)
    for i, (name, cmd) in enumerate(plan, 1):
        print(f"\n=== [{i}/{len(plan)}] {name}\n    {' '.join(cmd[1:])}", flush=True)
        t = time.time()
        r = subprocess.run(cmd, cwd=ROOT)
        if r.returncode != 0:
            print(f"\nSTOPPED at step {i} ({name}): exit {r.returncode}. Later steps not run.", flush=True)
            sys.exit(r.returncode)
        print(f"    ok, {time.time() - t:.0f} s", flush=True)
    print(f"\nrefresh complete in {(time.time() - t0) / 60:.1f} min — now run: npm run verify", flush=True)


if __name__ == "__main__":
    main()
