#!/usr/bin/env python3
"""
Olympus — the North Atlantic cold blob, from NOAA's own fields.

Called by build_events.py so it refreshes with the rest of the living layer.
No agency issues an alert for the cold blob, so unlike El Niño there is no one
else's status to quote: every number here is computed by Olympus from two
published NOAA products, and the card says so.

Two different things are called "the cold blob", and they are kept apart:

  week    THIS WEEK'S ANOMALY. NOAA OISST v2.1 daily SST, 7-day mean on the
          same week as CPC's latest El Niño index, minus NOAA PSL's 1991-2020
          daily climatology of the same product (ingest/oisst.py). Contoured at
          -0.5, -1, -2 °C over 25-72°N, 80°W-10°E. Plus, inside the box, the
          mean anomaly and the area colder than -1 °C, with its centre.

  hole    THE WARMING HOLE. NOAA ERSSTv5 monthly SST, 2° grid, since 1854.
          The linear trend 1900 -> last complete year in each cell, in °C per
          century, contoured at 0 (where the sea has not warmed at all) and
          -0.2. Plus the box and the global ocean (60°S-60°N) as annual
          anomalies against 1991-2020, and their difference: the long-term
          signal is the box falling behind the rest of the ocean.

The box is 40-65°N, 60-20°W: the open subpolar North Atlantic south of
Greenland and Iceland. It is Olympus's stated box, not an index anyone
publishes, and the card says that too.

  python ingest/natl.py 2026-11-18     # standalone: prints what it would bake
"""
import datetime as dt
import os
import sys
import tempfile
import urllib.request
import warnings

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oisst  # noqa: E402

ERSST = "https://downloads.psl.noaa.gov/Datasets/noaa.ersst.v5/sst.mnmean.nc"
ERSST_PAGE = "https://www.ncei.noaa.gov/products/extended-reconstructed-sst"
UA = {"User-Agent": "Olympus/1.0 (polar data deck; build-time ingest)"}

WIN = (280, 370, 25, 72)          # 80°W .. 10°E, continuous degrees east; 25 .. 72°N
BOX = {"name": "Subpolar North Atlantic", "lat": [40, 65], "lon": [-60, -20]}
LEVELS = [-2.0, -1.0, -0.5]
TREND_LEVELS = [0.0, -0.2]
TREND_Y0 = 1900

LINKS = [
    ["Rahmstorf et al. 2026 — warming-hole heat content and ocean heat transport (GRL)", "https://doi.org/10.1029/2025GL118383"],
    ["Fan & Li 2026 — a shifting AMOC–cold blob relationship (Nature Communications)", "https://doi.org/10.1038/s41467-026-76149-4"],
    ["Caesar et al. 2018 — AMOC weakening and its SST fingerprint (Nature)", "https://doi.org/10.1038/s41586-018-0006-5"],
    ["RAPID — the AMOC measured at 26.5°N", "https://rapid.ac.uk/"],
    ["NOAA ERSSTv5 — the long record", ERSST_PAGE],
    ["NOAA OISST v2.1 — this week's field", "https://www.ncei.noaa.gov/products/optimum-interpolation-sst"],
]


def get(url, timeout=300):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def links_ok():
    """Every outbound link must resolve on build day, or it is not baked."""
    out = []
    for name, url in LINKS:
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=40) as r:
                if r.status < 400:
                    out.append([name, url])
                    continue
        except Exception as e:  # noqa: BLE001
            code = getattr(e, "code", None)
            # publishers that refuse robots with 403 still resolve for readers;
            # anything else (404, DNS, timeout) is dropped
            if code == 403:
                out.append([name, url])
                continue
            print(f"natl    link dropped ({code or type(e).__name__}): {url}")
    return out


def week(center):
    import numpy as np
    o, used = oisst.week(center, {"natl": WIN})
    wk, lat, lon = o["natl"]
    la0, la1 = BOX["lat"]
    lo0, lo1 = BOX["lon"][0] + 360, BOX["lon"][1] + 360
    mean = oisst.box_mean(wk, lat, lon, la0, la1, lo0, lo1)
    # area colder than -1 °C inside the box, 0.25° cells, and its centre
    li = (lat >= la0) & (lat <= la1)
    lj = (lon >= lo0) & (lon <= lo1)
    sub = wk[np.ix_(li, lj)]
    R = 6371.0
    cell = (R * np.deg2rad(0.25)) ** 2 * np.cos(np.deg2rad(lat[li]))[:, None] * np.ones((1, lj.sum()))
    cold = np.isfinite(sub) & (sub < -1.0)
    area = float((cell * cold).sum())
    ocean = float((cell * np.isfinite(sub)).sum())
    if cold.any():
        w = cell * cold
        clat = float((w * lat[li][:, None]).sum() / w.sum())
        clon = float((w * lon[lj][None, :]).sum() / w.sum()) - 360
    else:
        clat = clon = None
    g, glat, glon = oisst.blocks(wk, lat, lon, 4)
    cs = oisst.contours(g, glat, glon, LEVELS)
    for c in cs:   # continuous degrees east -> -180..180, which the surfaces read
        c["lines"] = [[round(v - 360, 1) if i % 2 == 0 and v > 180 else v for i, v in enumerate(L)] for L in c["lines"]]
    return {
        "week": center.isoformat(), "days": used,
        "box_mean": round(mean, 2),
        "cold_km2": round(area, -3), "box_km2": round(ocean, -3),
        "cold_centre": [round(clon, 1), round(clat, 1)] if clat is not None else None,
        "window": [WIN[0] - 360, WIN[1] - 360, WIN[2], WIN[3]], "res_deg": 1, "levels": LEVELS,
        "contours": cs, "base": oisst.BASE,
        "source": "NOAA OISST v2.1 daily SST, 7-day mean, minus NOAA PSL 1991-2020 daily climatology",
        "url": "https://www.ncei.noaa.gov/products/optimum-interpolation-sst",
        "clim_url": oisst.LTM_PAGE,
    }


def hole():
    import numpy as np
    import netCDF4 as nc
    raw = get(ERSST)
    with tempfile.NamedTemporaryFile(suffix=".nc", delete=False) as fh:
        fh.write(raw)
        path = fh.name
    try:
        d = nc.Dataset(path)
        sst = np.ma.filled(d["sst"][:].astype("f8"), np.nan)
        lat = d["lat"][:].astype("f8")
        lon = d["lon"][:].astype("f8")
        t = [dt.date(1800, 1, 1) + dt.timedelta(days=float(x)) for x in d["time"][:]]
        d.close()
    finally:
        os.unlink(path)
    yrs = np.array([x.year for x in t])
    mon = np.array([x.month for x in t])
    if t[0] != dt.date(1854, 1, 1) or any((b.year * 12 + b.month) - (a.year * 12 + a.month) != 1 for a, b in zip(t, t[1:])):
        raise SystemExit("ABORT natl: ERSSTv5 months are not one contiguous run from Jan 1854")
    W = np.cos(np.deg2rad(lat))[:, None] * np.ones((1, len(lon)))

    def area_mean(la0, la1, lo0, lo1):
        la = (lat >= la0) & (lat <= la1)
        lo = (lon >= lo0 % 360) & (lon <= lo1 % 360) if lo0 % 360 <= lo1 % 360 else ((lon >= lo0 % 360) | (lon <= lo1 % 360))
        s = sst[:, la][:, :, lo]
        w = W[la][:, lo]
        m = np.isfinite(s)
        return np.nansum(np.nan_to_num(s) * w, (1, 2)) / np.sum(m * w, (1, 2))

    def anom(x):
        c = np.array([x[(yrs >= 1991) & (yrs <= 2020) & (mon == m)].mean() for m in range(1, 13)])
        return x - c[mon - 1]

    bx = anom(area_mean(BOX["lat"][0], BOX["lat"][1], BOX["lon"][0], BOX["lon"][1]))
    gl = anom(area_mean(-60, 60, 0, 359.9))
    last_full = yrs[-1] if mon[-1] == 12 else yrs[-1] - 1
    years = list(range(TREND_Y0, last_full + 1))
    ab = [round(float(bx[yrs == y].mean()), 2) for y in years]
    ag = [round(float(gl[yrs == y].mean()), 2) for y in years]
    ar = [round(a - g, 2) for a, g in zip(ab, ag)]
    x = np.array(years, dtype="f8")
    tr = lambda v: round(float(np.polyfit(x, np.array(v), 1)[0] * 100), 2)  # noqa: E731

    # per-cell trend over the window, °C per century
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        ann = np.array([np.nanmean(sst[yrs == y], 0) for y in years])
    okc = np.isfinite(ann).all(0)
    A = np.where(okc, ann, 0.0)
    slope = np.polyfit(x, A.reshape(len(x), -1), 1)[0].reshape(ann.shape[1:]) * 100
    slope[~okc] = np.nan
    # window on continuous longitudes 280..370
    cols = [int(round(v % 360 / 2)) for v in np.arange(WIN[0], WIN[1] + 0.1, 2)]
    clon = np.arange(WIN[0], WIN[1] + 0.1, 2)
    rows = np.where((lat >= WIN[2]) & (lat <= WIN[3]))[0]
    sub = slope[rows][:, cols]
    slat = lat[rows]
    order = np.argsort(slat)
    sub, slat = sub[order], slat[order]
    cs = oisst.contours(sub, slat, clon, TREND_LEVELS, min_pts=4)
    for c in cs:
        c["lines"] = [[round(v - 360, 1) if i % 2 == 0 and v > 180 else v for i, v in enumerate(L)] for L in c["lines"]]
    # the coldest trend in the open ocean of the box. 45-60°N: north of that the
    # box reaches the East Greenland shelf, where ERSST is sparse and ice-edge
    # cells produce trends nobody should quote.
    li = (slat >= 45) & (slat <= 60)
    lj = (clon >= BOX["lon"][0] + 360) & (clon <= BOX["lon"][1] + 360)
    bsub = sub[np.ix_(li, lj)]
    k = np.unravel_index(np.nanargmin(bsub), bsub.shape)
    core = {"band": [45, 60], "trend": round(float(bsub[k]), 2), "lat": float(slat[li][k[0]]), "lon": float(clon[lj][k[1]] - 360)}
    lm = t[-1]
    return {
        "y0": years[0], "y1": years[-1],
        "box": ab, "global": ag, "rel": ar,
        "trend_box": tr(ab), "trend_global": tr(ag), "trend_rel": tr(ar),
        "core": core,
        "latest": {"month": f"{lm:%Y-%m}", "box": round(float(bx[-1]), 2), "global": round(float(gl[-1]), 2),
                   "rel": round(float(bx[-1] - gl[-1]), 2)},
        "contours": cs, "levels": TREND_LEVELS, "res_deg": 2, "base": "1991-2020",
        "global_band": [-60, 60],
        "source": "NOAA ERSSTv5 monthly SST, 2°; linear trend per cell, %d-%d" % (years[0], years[-1]),
        "url": ERSST_PAGE, "file": ERSST,
    }


def natl(center):
    W = week(center)
    H = hole()
    return {
        "event": "North Atlantic cold blob",
        "box": BOX,
        "week": W,
        "hole": H,
        "time": W["week"] + "T12:00:00Z",
        "source": "Olympus, from NOAA OISST v2.1 and NOAA ERSSTv5",
        "mode": "DERIVED",
        "cadence_h": 168,
        "links": links_ok(),
    }


if __name__ == "__main__":
    c = dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else dt.date.today() - dt.timedelta(days=9)
    N = natl(c)
    w, h = N["week"], N["hole"]
    print(f"week     {w['days'][0]}..{w['days'][-1]} ({len(w['days'])})  box mean {w['box_mean']:+.2f} °C")
    print(f"         colder than -1 °C: {w['cold_km2']/1e3:.0f} thousand km² of {w['box_km2']/1e6:.2f} M km², "
          f"centre {w['cold_centre']},")
    for c_ in w["contours"]:
        print(f"         {c_['level']:+.1f} °C: {len(c_['lines'])} lines")
    print(f"hole     {h['y0']}-{h['y1']}  trend box {h['trend_box']:+.2f}  global {h['trend_global']:+.2f}  "
          f"box-global {h['trend_rel']:+.2f} °C/century; core {h['core']}")
    print(f"         latest {h['latest']}")
    for c_ in h["contours"]:
        print(f"         trend {c_['level']:+.1f}: {len(c_['lines'])} lines")
    print(f"links    {len(N['links'])}/{len(LINKS)}")
