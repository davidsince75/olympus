#!/usr/bin/env python3
"""
Olympus — the Earth globe's imagery, rebuilt from source.

    python ingest/build_globe_textures.py OUT_DIR [--day YYYY-MM-DD] [--width 8192]

Writes into OUT_DIR (the globe page's folder, e.g. site/earth):
  textures/earth_day[_4k].jpg    Blue Marble Next Generation, cloud-free surface
  textures/earth_night[_4k].jpg  VIIRS Black Marble city lights
  textures/clouds[_4k].jpg       cloud opacity from DAY's true-colour passes
  textures/water[_4k].png        1 = water, for sun glint
  textures/manifest.json         every source URL template, layer, date, and the files' sha256
  data/iss.json                  the ISS's current orbital elements (CelesTrak)

All imagery is NASA GIBS, EPSG:4326, level 4 (20 x 10 tiles of 512 px, 18 deg
each), mosaicked at 10240 x 5120 and resampled to --width.

How the clouds are made, and why
--------------------------------
The surface and the clouds are separate so that the globe can light them
separately (cloud shadows, warm cloud tops at dusk, city lights dimmed under
cloud). GIBS serves no cloud-only true-colour layer, so the cloud layer is
extracted: per satellite (NOAA-21, NOAA-20, Aqua), opacity is how far the
photo's darkest channel rises above the clear-sky base's darkest channel,
weighted by greyness. Comparing darkest channels keeps snow, ice and desert,
which are already bright in the base, from reading as cloud.

- Sun glint reads as cloud in any one pass. It sits at a different longitude in
  each satellite's pass, and cloud barely moves between passes, so the layer
  takes the MINIMUM over the satellites that imaged a pixel.
- Each satellite's vote fades out over 80 px at its swath edge, so the change
  from two satellites to one leaves no seam.
- One UTC day's mosaic meets itself across the antimeridian ~24 h apart: a hard
  seam of moved cloud. West of 180 deg the NEXT day's pass is the one close in
  time to what lies east, so the last 18 deg (162E -> 180) cross-fade into it.
- Polar night was never imaged; its edge is feathered over 60 px.
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import hashlib
import io
import json
import os
import urllib.request

import cv2
import numpy as np

B = "https://gibs.earthdata.nasa.gov/wmts/epsg4326/best"
Z, NC, NR, T = 4, 20, 10, 512
STATIC = {
    "day": ("BlueMarble_NextGeneration", "2004-08-01", "500m", "jpeg"),
    "night": ("VIIRS_Black_Marble", "2016-01-01", "500m", "png"),
    "water": ("OSM_Land_Water_Map", "default", "250m", "png"),
}
PASSES = {
    "n21": ("VIIRS_NOAA21_CorrectedReflectance_TrueColor", "250m", "jpeg"),
    "n20": ("VIIRS_NOAA20_CorrectedReflectance_TrueColor", "250m", "jpeg"),
    "aqua": ("MODIS_Aqua_CorrectedReflectance_TrueColor", "250m", "jpeg"),
}
ISS_URL = "https://celestrak.org/NORAD/elements/gp.php?CATNR=25544&FORMAT=TLE"


def get(url):
    err = None
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "olympus-globe/1"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001 - retried, then raised
            err = e
    raise err


def mosaic(layer, time, tms, ext, cols=range(NC), gray=False):
    """BGR (or grey) mosaic; tiles that fail stay black, which reads as 'not imaged'."""
    img = np.zeros((NR * T, NC * T) if gray else (NR * T, NC * T, 3), np.uint8)
    flag = cv2.IMREAD_GRAYSCALE if gray else cv2.IMREAD_COLOR

    def one(rc):
        r, c = rc
        try:
            data = get(f"{B}/{layer}/default/{time}/{tms}/{Z}/{r}/{c}.{ext}")
        except Exception:  # noqa: BLE001
            return r, c, None
        return r, c, cv2.imdecode(np.frombuffer(data, np.uint8), flag)

    with cf.ThreadPoolExecutor(8) as ex:
        for r, c, t in ex.map(one, [(r, c) for r in range(NR) for c in cols]):
            if t is not None:
                img[r * T:(r + 1) * T, c * T:(c + 1) * T] = t
    return img


def cloud_alpha(passes, bmin, den):
    alpha = valid = wsum = None
    for a in passes:
        v = a.max(axis=2) > 8
        pmin = a.min(axis=2).astype(np.float32)
        pmax = a.max(axis=2).astype(np.float32)
        grey = 1.0 - np.clip((pmax - pmin) / 90.0, 0, 1)
        lift = np.clip((pmin - bmin - 18) / den, 0, 1)
        al = lift ** 0.8 * (0.35 + 0.65 * grey) * 255
        w = np.clip(cv2.distanceTransform(v.astype(np.uint8), cv2.DIST_L2, 3) / 80.0, 0, 1)
        al = al * w + 255.0 * (1 - w)
        if alpha is None:
            alpha, valid, wsum = al, v, w
        else:
            np.minimum(alpha, al, out=alpha)
            valid |= v
            wsum = np.maximum(wsum, w)
    alpha = ((alpha - 255.0 * (1 - wsum)) / np.maximum(wsum, 0.05)).clip(0, 255)
    alpha[~valid] = 0
    return alpha, valid


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--day", help="cloud day, default yesterday (UTC)")
    ap.add_argument("--width", type=int, default=8192)
    a = ap.parse_args()
    day = a.day or (dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)).isoformat()
    nxt = (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()
    W, H = a.width, a.width // 2
    tdir, ddir = os.path.join(a.out, "textures"), os.path.join(a.out, "data")
    os.makedirs(tdir, exist_ok=True)
    os.makedirs(ddir, exist_ok=True)
    fit = lambda im, w=W: cv2.resize(im, (w, w // 2), interpolation=cv2.INTER_AREA)

    def save(name, im, q):
        for w, sfx in ((W, ""), (4096, "_4k")):
            p = os.path.join(tdir, name.replace(".", sfx + "."))
            cv2.imwrite(p, fit(im, w), [cv2.IMWRITE_JPEG_QUALITY, q] if q else [])

    base = mosaic(*STATIC["day"])
    save("earth_day.jpg", base, 88)
    save("earth_night.jpg", mosaic(*STATIC["night"]), 85)
    water = mosaic(*STATIC["water"], gray=True)
    save("water.png", np.where(water > 100, 255, 0).astype(np.uint8), 0)
    del water

    bmin = base.min(axis=2).astype(np.float32)
    den = np.clip(235.0 - bmin - 18, 20, None)
    del base
    today = [mosaic(l, day, tms, ext) for l, tms, ext in PASSES.values()]
    alpha, valid = cloud_alpha(today, bmin, den)
    del today
    imaged_day = float(valid.mean())
    nextp = [mosaic(l, nxt, tms, ext, cols=[NC - 1]) for l, tms, ext in PASSES.values()]
    a2, v2 = cloud_alpha(nextp, bmin, den)
    del nextp
    Wd = alpha.shape[1]
    x0 = int(Wd * (162 + 180) / 360)
    ramp = np.zeros(Wd, np.float32)
    ramp[x0:] = np.linspace(0, 1, Wd - x0)
    r = ramp[None, :] * v2
    alpha = alpha * (1 - r) + a2 * r
    valid |= v2
    del a2
    feather = np.clip(cv2.distanceTransform(valid.astype(np.uint8), cv2.DIST_L2, 3) / 60.0, 0, 1)
    alpha = (alpha * feather).astype(np.uint8)
    if imaged_day < 0.5:
        raise SystemExit(f"only {imaged_day:.0%} of the globe imaged on {day}: GIBS not complete yet, keeping the fallback")
    save("clouds.jpg", alpha, 82)

    tle = get(ISS_URL).decode().strip().splitlines()
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    json.dump({"name": tle[0].strip(), "l1": tle[1].strip(), "l2": tle[2].strip(), "source": ISS_URL,
               "retrieved_utc": now}, open(os.path.join(ddir, "iss.json"), "w"), indent=1)

    sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
    files = sorted(f for f in os.listdir(tdir) if f != "manifest.json")
    json.dump({
        "generated_utc": now, "cloud_day": day, "cloud_next_day_band": nxt,
        "projection": "EPSG:4326 plate carree, -180..180 / -90..90, north up",
        "tile_template": B + "/{layer}/default/{time}/{tms}/4/{row}/{col}.{ext}",
        "static": {k: {"layer": v[0], "time": v[1], "tms": v[2]} for k, v in STATIC.items()},
        "passes": {k: {"layer": v[0], "tms": v[1]} for k, v in PASSES.items()},
        "imaged_fraction": round(imaged_day, 3),
        "cloud_mean_opacity": round(float(alpha.mean() / 255), 3),
        "method": "see the docstring of ingest/build_globe_textures.py",
        "files": {f: {"bytes": os.path.getsize(os.path.join(tdir, f)), "sha256": sha(os.path.join(tdir, f))} for f in files},
    }, open(os.path.join(tdir, "manifest.json"), "w"), indent=1)
    print(f"globe imagery for {day}: {imaged_day:.1%} imaged, {W}x{H}", flush=True)


if __name__ == "__main__":
    main()
