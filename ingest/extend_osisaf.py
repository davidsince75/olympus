#!/usr/bin/env python3
"""
extend_osisaf — bring the deck's sea-ice record up to the newest published month
without re-reading 570 files.

ingest_osisaf.py rebuilds the whole record from the published header and checks
1,140 extents against it. That is the right tool for a projection change and the
wrong one for a monthly refresh. This script appends:

  1. Any frame currently served from a fast-track file (icdrft) is re-read from
     its consolidated file (icdr) when one exists, and its field and extent are
     replaced. Fast-track values are never kept once the consolidated value exists.
  2. Every calendar month after the last frame for which a consolidated file is
     published is appended. If the newest month exists only as fast-track, it is
     appended as fast-track and marked so (runs[] gets a fast-track run).
  3. A month with no file stays absent — the record has real outages and a frame
     index is not a month offset. Nothing is interpolated.

The check: before writing, one already-consolidated frame (the last one that was
not fast-track) is re-read from source with the same grid, binning and extent
code, and must reproduce the manifest's extent exactly and its field cell for
cell. If it does not, the reader or the grid is wrong and nothing is written.

Usage
    python3 ingest/extend_osisaf.py --hemisphere nh --osi data/osi
"""
import argparse
import io
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ingest_osisaf import (NG, PER, THREDDS, TREE, HEMI, project_grid,  # noqa: E402
                           bin_frame, extent_of, url_for, read_frame)

CAT = "https://thredds.met.no/thredds/catalog/osisaf/met.no/reprocessed/ice"
AMSR = "icdr-v3p0-amsr"
AMSR_FT = "icdrft-v3p0-amsr"
LABEL = "OSI-438/438-a ICDR v3.0"


def catalogue(record, year):
    url = f"{CAT}/{TREE[record]}/monthly/{year}/catalog.xml"
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return r.read().decode("utf-8")
    except Exception:  # noqa: BLE001
        return ""


def published(hemi, record, ym):
    return f"ice_conc_{hemi}_ease2-250_{record}_{ym}.nc" in catalogue(record, ym[:4])


def ym_of(m0, off):
    t = int(m0[:4]) * 12 + int(m0[4:]) - 1 + off
    return f"{t // 12:04d}{t % 12 + 1:02d}", t


def read_sheets(osi_dir, man):
    frames = []
    for k, name in enumerate(man["sheets"]):
        a = np.array(Image.open(os.path.join(osi_dir, name)))
        count = min(PER, man["n"] - k * PER)
        for f in range(count):
            gr, gc = f // 10, f % 10
            frames.append(a[gr * NG:(gr + 1) * NG, gc * NG:(gc + 1) * NG].reshape(-1).copy())
    assert len(frames) == man["n"]
    return frames


def record_of(runs, k):
    rec = runs[0]
    for r in runs:
        if r[0] <= k:
            rec = r
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hemisphere", choices=("nh", "sh"), required=True)
    ap.add_argument("--osi", default="data/osi")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    hemi = a.hemisphere
    mp = os.path.join(a.osi, f"manifest_{hemi}.json")
    man = json.load(io.open(mp, encoding="utf-8"))
    frames = read_sheets(a.osi, man)
    ymo, ext, runs = list(man["ymo"]), list(man["ext"]), [list(r) for r in man["runs"]]
    print(f"OSI SAF {hemi}: {man['n']} frames, newest {ym_of(man['m0'], ymo[-1])[0]} "
          f"({man['fileN']})")

    # ---- the check: re-derive the last consolidated frame from source ----
    kchk = max(k for k in range(man["n"]) if not record_of(runs, k)[3])
    ymc, _ = ym_of(man["m0"], ymo[kchk])
    reck = record_of(runs, kchk)[2]
    conc, (lat2d, lon2d) = read_frame({"url": url_for(hemi, reck, ymc)}, want_grid=True)
    idx, ok = project_grid(lat2d, lon2d, HEMI[hemi]["epsg"])
    f_chk, e_chk = bin_frame(conc, idx, ok), round(extent_of(conc), 3)
    same_cells = int((f_chk == frames[kchk]).sum())
    print(f"  check {ymc} ({reck}): extent {e_chk} vs manifest {ext[kchk]}, "
          f"field {same_cells}/{NG*NG} cells identical")
    if abs(e_chk - ext[kchk]) > 0.0005 or same_cells != NG * NG:
        raise SystemExit("check failed — reader or grid does not reproduce the record; nothing written")

    def take(ym, record):
        c, _ = read_frame({"url": url_for(hemi, record, ym)})
        return bin_frame(c, idx, ok), round(extent_of(c), 3)

    changes = []
    kfirst = man["n"]
    # 1. fast-track frames that now have a consolidated file
    for k in range(man["n"]):
        if not record_of(runs, k)[3]:
            continue
        ym, _ = ym_of(man["m0"], ymo[k])
        if published(hemi, AMSR, ym):
            f, e = take(ym, AMSR)
            changes.append(f"  {ym}: fast-track {ext[k]} -> consolidated {e} ({e-ext[k]:+.3f})")
            frames[k], ext[k] = f, e
            kfirst = min(kfirst, k)
    # A fast-track run is dropped only once every frame in it has been replaced.
    # (Until 27 Nov 2026 this line dropped it unconditionally, so a second run in
    # the same month relabelled a fast-track frame as consolidated without
    # re-reading it: October 2026 sat in the record as "consolidated" with its
    # fast-track values, and the next month's check caught it.)
    still_ft = [k for k in range(man["n"]) if record_of(runs, k)[3]
                and not published(hemi, AMSR, ym_of(man["m0"], ymo[k])[0])]
    if not still_ft:
        runs = [r for r in runs if not r[3]]

    # 2. append newer months
    _, tlast = ym_of(man["m0"], ymo[-1])
    t0 = int(man["m0"][:4]) * 12 + int(man["m0"][4:]) - 1
    now = datetime.now(timezone.utc)
    tnow = now.year * 12 + now.month - 1
    for t in range(tlast + 1, tnow):
        ym = f"{t // 12:04d}{t % 12 + 1:02d}"
        rec = AMSR if published(hemi, AMSR, ym) else (AMSR_FT if published(hemi, AMSR_FT, ym) else None)
        if rec is None:
            print(f"  {ym}: no file published — left absent")
            continue
        f, e = take(ym, rec)
        if rec == AMSR_FT and not any(r[3] for r in runs):
            runs.append([len(frames), LABEL, AMSR_FT, 1])
        frames.append(f)
        ymo.append(t - t0)
        ext.append(e)
        changes.append(f"  {ym}: appended from {rec}, extent {e}")
    print("\n".join(changes) if changes else "  nothing to do — record is current")
    if not changes or a.dry_run:
        return

    n = len(frames)
    sheets = []
    for sh in range((n + PER - 1) // PER):
        count = min(PER, n - sh * PER)
        atlas = np.zeros((NG * 10, NG * 10), dtype=np.uint8)
        for f in range(count):
            gr, gc = f // 10, f % 10
            atlas[gr * NG:(gr + 1) * NG, gc * NG:(gc + 1) * NG] = frames[sh * PER + f].reshape(NG, NG)
        name = f"osi_{hemi}_{sh}.png"
        path = os.path.join(a.osi, name)
        if sh >= kfirst // PER:          # only sheets holding a changed frame
            Image.fromarray(atlas, mode="L").save(path, optimize=True, compress_level=9)
        sheets.append(name)

    newest = ym_of(man["m0"], ymo[-1])[0]
    lastrec = record_of(runs, n - 1)[2]
    man.update({
        "generated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "n": n, "ymo": ymo, "ext": ext, "runs": runs, "sheets": sheets,
        "fileN": os.path.basename(url_for(hemi, lastrec, newest)),
    })
    man["extent"]["extended"] = {
        "by": "ingest/extend_osisaf.py",
        "check": f"{ymc} re-derived from source: extent and all {NG*NG} cells identical",
        "utc": man["generated_utc"],
    }
    with io.open(mp, "w", encoding="utf-8") as fh:
        json.dump(man, fh, ensure_ascii=False, indent=1)
    print(f"  wrote {mp}: {n} frames, newest {newest} ({man['fileN']})")


if __name__ == "__main__":
    main()
