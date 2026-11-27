#!/usr/bin/env python3
"""
Olympus — one week of NOAA OISST v2.1, as an anomaly against 1991-2020.

Shared by the featured events (ingest/enso.py, ingest/natl.py).

Why this file exists — a correction, 27 Nov 2026. The `anom` variable inside the
NCEI OISST v2.1 daily files is NOT against 1991-2020. Its own documentation says
"Anomaly is based on 1971-2000 OI.v2 SST". The deck said 1991-2020 on every
label from 24 Sep to 12 Nov. In a warming ocean the older base reads warm: over
the Niño-3.4 box it ran +0.14 to +0.26 °C above CPC's 1991-2020 weekly value,
which is what finally tripped the 0.25 °C guard on the week of 18 Nov and froze
the whole living layer on the public site.

So the anomaly is now computed here, from the files' own `sst` minus NOAA PSL's
published 1991-2020 daily long-term mean of the same product on the same grid
(sst.day.mean.ltm.1991-2020.nc, read over OPeNDAP for the window only):

  week of 18 Nov 2026, Niño-3.4 box   1971-2000 `anom` +3.56   this +3.30   CPC +3.3
  week of 11 Nov                                       +3.40        +3.14       +3.2
  week of  4 Nov                                       +3.44        +3.22       +3.3
  week of 28 Oct                                       +3.55        +3.38       +3.4

Days are the seven centred on the week's date (CPC's weekly convention, Sunday
to Saturday around a Wednesday). A final file is used where it exists, the
preliminary one otherwise, and which was used is recorded per day. Cells with
more than 15 % sea ice are left empty: under ice OISST is a freezing-point
proxy, not a measurement of anything.
"""
import datetime as dt
import os
import tempfile
import urllib.request
import warnings

OISST = "https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/v2.1/access/avhrr"
LTM = "https://psl.noaa.gov/thredds/dodsC/Datasets/noaa.oisst.v2.highres/sst.day.mean.ltm.1991-2020.nc"
LTM_PAGE = "https://psl.noaa.gov/data/gridded/data.noaa.oisst.v2.highres.html"
BASE = "1991-2020"
UA = {"User-Agent": "Olympus/1.0 (polar data deck; build-time ingest)"}


def _get(url, timeout=180):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def _doy(d):
    """Index into a 365-day climatology. 29 Feb shares 28 Feb's day."""
    j = (d - dt.date(d.year, 1, 1)).days
    leap = d.year % 4 == 0 and (d.year % 100 != 0 or d.year % 400 == 0)
    if leap and j >= 59:
        j -= 1
    return min(j, 364)


def _cols(lon, lon0, lon1):
    """Column indices on the 0..360 grid for a window given in continuous
    degrees east (may run past 360 or start below 0), in drawing order, and the
    continuous longitudes that go with them."""
    import numpy as np
    want = np.arange(lon0 + 0.125, lon1, 0.25)
    idx = np.round((np.mod(want, 360) - 0.125) / 0.25).astype(int)
    assert np.allclose(lon[idx], np.mod(want, 360)), "OISST longitude grid is not the expected 0.25°"
    return idx, want


def week(center, windows):
    """Mean anomaly (°C, vs 1991-2020) over the seven days centred on `center`.

    windows: {name: (lon0, lon1, lat0, lat1)} in continuous degrees east.
    Returns {name: (anom[lat, lon] at 0.25°, lat, lon_continuous)}, days_used.
    """
    import numpy as np
    import netCDF4 as nc
    days = [center + dt.timedelta(days=k) for k in range(-3, 4)]
    L = nc.Dataset(LTM)
    glat = L["lat"][:].astype("f8")
    glon = L["lon"][:].astype("f8")
    sel = {}
    for name, (lo0, lo1, la0, la1) in windows.items():
        rows = np.where((glat > la0) & (glat < la1))[0]
        cols, clon = _cols(glon, lo0, lo1)
        sel[name] = (rows, cols, clon)
    acc = {k: None for k in windows}
    cnt = {k: None for k in windows}
    used = []
    for d in days:
        got = None
        for suffix in ("", "_preliminary"):
            try:
                raw = _get(f"{OISST}/{d:%Y%m}/oisst-avhrr-v02r01.{d:%Y%m%d}{suffix}.nc")
            except Exception:
                continue
            with tempfile.NamedTemporaryFile(suffix=".nc", delete=False) as fh:
                fh.write(raw)
                path = fh.name
            try:
                ds = nc.Dataset(path)
                sst = np.ma.filled(ds["sst"][0, 0].astype("f8"), np.nan)
                ice = np.ma.filled(ds["ice"][0, 0].astype("f8"), 0.0)
                if not (np.allclose(ds["lat"][:], glat) and np.allclose(ds["lon"][:], glon)):
                    raise SystemExit("ABORT oisst: daily file and 1991-2020 climatology are on different grids")
                ds.close()
            finally:
                os.unlink(path)
            sst[ice > 0.15] = np.nan
            got = sst
            used.append(f"{d:%Y%m%d}{suffix}")
            break
        if got is None:
            continue
        j = _doy(d)
        for name, (rows, cols, _) in sel.items():
            r0, r1 = rows[0], rows[-1] + 1
            # one OPeNDAP read per contiguous run of columns (a window across 0° is two)
            runs, start = [], 0
            for k in range(1, len(cols) + 1):
                if k == len(cols) or cols[k] != cols[k - 1] + 1:
                    runs.append((start, k)); start = k
            clim = np.concatenate([np.ma.filled(L["sst"][j, r0:r1, cols[a]:cols[b - 1] + 1].astype("f8"), np.nan)
                                   for a, b in runs], axis=1)
            a = got[r0:r1][:, cols] - clim
            if acc[name] is None:
                acc[name] = np.zeros_like(a); cnt[name] = np.zeros_like(a)
            ok = np.isfinite(a)
            acc[name][ok] += a[ok]; cnt[name][ok] += 1
    L.close()
    if len(used) < 5:
        raise SystemExit(f"ABORT oisst: only {len(used)} OISST days available around {center}")
    out = {}
    for name, (rows, cols, clon) in sel.items():
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            wk = np.where(cnt[name] > 0, acc[name] / np.maximum(cnt[name], 1), np.nan)
        out[name] = (wk, glat[rows], clon)
    return out, used


def box_mean(wk, lat, lon, la0, la1, lo0, lo1):
    """Cosine-weighted mean over a box, ocean cells only. Longitudes continuous."""
    import numpy as np
    la = (lat >= la0) & (lat <= la1)
    lo = (lon >= lo0) & (lon <= lo1)
    b = wk[np.ix_(la, lo)]
    w = np.cos(np.deg2rad(lat[la]))[:, None] * np.isfinite(b)
    return float(np.nansum(np.nan_to_num(b) * w) / w.sum())


def blocks(wk, lat, lon, n=4):
    """n×n block means (0.25° -> 1° by default); all-land blocks stay NaN."""
    import numpy as np
    ny, nx = wk.shape[0] // n, wk.shape[1] // n
    blk = wk[:ny * n, :nx * n].reshape(ny, n, nx, n)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        g = np.nanmean(np.nanmean(blk, axis=3), axis=1)
    return g, lat[:ny * n].reshape(ny, n).mean(1), lon[:nx * n].reshape(nx, n).mean(1)


def contours(g, glat, glon, levels, min_pts=6):
    """Contour lines at the given levels after a light 3×3 smoothing; land breaks lines."""
    import numpy as np
    import contourpy
    k = np.ones((3, 3))
    pad = np.pad(g, 1, mode="edge")
    fin = np.isfinite(pad)
    num = sum(np.nan_to_num(pad)[i:i + g.shape[0], j:j + g.shape[1]] * k[i, j] for i in range(3) for j in range(3))
    den = sum(fin[i:i + g.shape[0], j:j + g.shape[1]] * k[i, j] for i in range(3) for j in range(3))
    sm = np.where(np.isfinite(g), num / np.maximum(den, 1), np.nan)
    gen = contourpy.contour_generator(glon, glat, np.ma.masked_invalid(sm), name="serial")
    out = []
    for lev in levels:
        lines = []
        for seg in gen.lines(lev):
            if len(seg) < min_pts:
                continue
            flat = []
            for x, y in seg:
                flat += [round(float(x), 1), round(float(y), 1)]
            lines.append(flat)
        out.append({"level": lev, "lines": lines})
    return out
