#!/usr/bin/env python3
"""deck_osi_refresh — replace the deck's `const OSI=` payload with data/osi/ as it stands.

Run after ingest/extend_osisaf.py. Same assembly as patch_deck_projection.build_osi;
the one anchor must match exactly once or nothing is written.

    python3 build/deck_osi_refresh.py dist/deck.html
"""
import io, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from patch_deck_projection import build_osi, replace_const  # noqa: E402
import json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
deck = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "dist", "deck.html")
src = io.open(deck, encoding="utf-8").read()
osi = build_osi(os.path.join(ROOT, "data", "osi"))
oj = json.dumps(osi, separators=(",", ":"))
src, n = replace_const(src, "OSI", oj, "OSI")

# The timeline's stated span and frame count are text, not code: rewrite them
# from the record so they cannot fall behind it. Each pattern must match exactly
# as many times as stated, or nothing is written.
import re
MON = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
H = osi["hemi"]["nh"]
assert H["n"] == osi["hemi"]["sh"]["n"] and H["ymo"] == osi["hemi"]["sh"]["ymo"], "hemispheres differ"
t = int(H["m0"][:4]) * 12 + int(H["m0"][4:]) - 1 + H["ymo"][-1]
end = f"{MON[t % 12]} {t // 12}"
for pat, rep, want in (
    (r"(MONTHLY SEA-ICE EXTENT · NOV 1978 → )[A-Z]{3} \d{4}(</div>)", r"\g<1>" + end + r"\g<2>", 1),
    (r'(<span data-ex="monthly">)\d+( monthly composites</span>)', r"\g<1>" + str(H["n"]) + r"\g<2>", 1),
    (r'(timeline:\{k:"num",t:"The timeline",\n b:")\d+( monthly composites\.)', r"\g<1>" + str(H["n"]) + r"\g<2>", 1),
):
    src, k = re.subn(pat, rep, src)
    if k != want:
        raise SystemExit(f"timeline label: {pat!r} matched {k}, expected {want}; nothing written")
print(f"  timeline labels: NOV 1978 -> {end}, {H['n']} monthly composites")
for h in ("nh", "sh"):
    H = osi["hemi"][h]
    print(f"  {h}: {H['n']} frames, newest {H['fileN']}")
with io.open(deck, "w", encoding="utf-8", newline="") as f:
    f.write(src)
print(f"  OSI {n/1e6:.2f} MB -> {len(oj)/1e6:.2f} MB; deck {os.path.getsize(deck)/1048576:.2f} MiB")
