#!/usr/bin/env python3
"""Extract one day of adsb.lol globe_history into small, analysis-ready files.

Source: adsb.lol globe_history (https://github.com/adsblol/globe_history_2026), ODbL 1.0.
The day's archive (~3.3 GB, all traffic worldwide) is streamed and never stored. Outputs, in OUT/:
  a139/DAY.jsonl.gz        every AW139 (type A139) trace worldwide, one readsb trace_full JSON per line
  heli-nswact/DAY.jsonl.gz every rotorcraft (category A7) or AW139 trace with a point inside NSW/ACT
  coverage/DAY.json.gz     all-traffic coverage grid over NSW/ACT (see grid_note below)
  stats/DAY.json           counts and timings
Python 3.8+, standard library only.
Usage: extract.py DAY(YYYY-MM-DD) OUT_DIR
"""
import gzip, io, json, math, os, re, sys, tarfile, time, urllib.request

EXTRACT_VERSION = 3  # bump when outputs change; the workflow re-extracts months published by an older version
UA = {"User-Agent": "aw139-adsb-archive/1.0 (+https://github.com/alexbell92/aw139-adsb-archive)"}
# NSW + ACT bounding box (a little generous at the edges)
LAT0, LAT1, LON0, LON1 = -37.6, -28.0, 140.9, 154.0
CELL = 0.05  # degrees, about 5 km
BANDS = [(-10**6, 1000), (1000, 3000), (3000, 10000), (10000, 10**6)]  # ft above the ground (GPS height where sent)
GAP = 60.0   # seconds without a position counts as a gap
grid_note = ("cells key 'iy,ix,band': iy=floor((lat-LAT0)/CELL), ix=floor((lon-LON0)/CELL), band index into BANDS. "
             "Values [points, aircraft, adsb_points, mlat_points, gap_starts, gap_ends, missed]. A gap is 60 s to 1 h with no "
             "position while airborne at both ends (so landings are excluded); gap_starts counts the last point before it, "
             "gap_ends the first point after it, and missed counts aircraft that crossed the cell unseen during a gap "
             "(straight line between the two points, height interpolated). Coverage = aircraft / (aircraft + missed).")

def load_ground():
    """NSW/ACT ground height grid (ft, 0.01 deg) built from AWS Terrain Tiles; see nswact-ground.bin.gz header."""
    import array
    with gzip.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "nswact-ground.bin.gz"), "rb") as f:
        n = int.from_bytes(f.read(4), "little"); hdr = json.loads(f.read(n)); a = array.array("h"); a.frombytes(f.read())
    if sys.byteorder != "little": a.byteswap()
    return hdr, a
GROUND_HDR, GROUND = load_ground()
def ground_ft(lat, lon):
    h = GROUND_HDR
    iy, ix = int((lat - h["lat0"]) / h["step"]), int((lon - h["lon0"]) / h["step"])
    if 0 <= iy < h["ny"] and 0 <= ix < h["nx"]: return GROUND[iy * h["nx"] + ix]
    return 0
def agl(p):
    """Height above ground (ft) of a trace point: GPS height where sent, else pressure altitude."""
    if p[3] == "ground": return 0
    alt = p[10] if len(p) > 10 and isinstance(p[10], (int, float)) else p[3]
    return alt - ground_ft(p[1], p[2])

def get(url, timeout=300):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout)

def release_urls(day):
    y = day[:4]
    text = get(f"https://raw.githubusercontent.com/adsblol/globe_history_{y}/main/PREFERRED_RELEASES.txt", 60).read().decode()
    tag = "v" + day.replace("-", ".") + "-planes-readsb-"
    for line in text.split():
        if tag in line:
            return line.split(",")
    # the first days of a year can sit in the previous year's repo
    text = get(f"https://raw.githubusercontent.com/adsblol/globe_history_{int(y)+1}/main/PREFERRED_RELEASES.txt", 60).read().decode()
    for line in text.split():
        if tag in line:
            return line.split(",")
    raise SystemExit(f"no release for {day}")

class Parts(io.RawIOBase):
    def __init__(self, urls):
        self.urls, self.cur, self.bytes = list(urls), None, 0
    def readable(self): return True
    def readinto(self, b):
        while True:
            if self.cur is None:
                if not self.urls: return 0
                self.cur = get(self.urls.pop(0))
            n = self.cur.readinto(b)
            if n:
                self.bytes += n; return n
            self.cur.close(); self.cur = None

def inbox(lat, lon):
    return LAT0 <= lat < LAT1 and LON0 <= lon < LON1

def band(alt):
    for i, (a, b) in enumerate(BANDS):
        if a <= alt < b: return i
    return len(BANDS) - 1

def category(trace):
    for p in trace:
        if len(p) > 8 and isinstance(p[8], dict) and p[8].get("category"):
            return p[8]["category"]
    return None

def cell_key(lat, lon, alt):
    return f"{math.floor((lat-LAT0)/CELL)},{math.floor((lon-LON0)/CELL)},{band(alt)}"

def bump(grid, key, i):
    c = grid.get(key)
    if c is None: c = grid[key] = [0, 0, 0, 0, 0, 0, 0]
    c[i] += 1

def add_coverage(grid, trace):
    """trace points: [secs, lat, lon, alt|'ground'|None, gs, track, flags, vrate, detail|None, source, ...]"""
    seen, missed = set(), set()
    pts = [p for p in trace if p[1] is not None and p[2] is not None and p[3] is not None]
    for i, p in enumerate(pts):
        lat, lon, alt = p[1], p[2], p[3]
        ground = alt == "ground"
        a = agl(p)
        if inbox(lat, lon):
            key = cell_key(lat, lon, a)
            bump(grid, key, 0)
            if key not in seen: seen.add(key); bump(grid, key, 1)
            src = p[9] if len(p) > 9 else ""
            if isinstance(src, str):
                if src.startswith("adsb"): bump(grid, key, 2)
                elif src == "mlat": bump(grid, key, 3)
        if i + 1 >= len(pts): continue
        q = pts[i + 1]
        dt = q[0] - p[0]
        # A coverage gap: no position for over a minute while airborne at both ends (so not a landing), under an hour.
        if not (GAP < dt < 3600) or ground or q[3] == "ground": continue
        if inbox(lat, lon): bump(grid, cell_key(lat, lon, a), 4)
        qa = agl(q)
        if inbox(q[1], q[2]): bump(grid, cell_key(q[1], q[2], qa), 5)
        # Cells the aircraft crossed unseen: walk the straight line every ~2 km, height interpolated.
        km = math.hypot((q[1] - lat) * 111, (q[2] - lon) * 111 * math.cos(math.radians(lat)))
        n = max(1, int(km / 2))
        if km / max(dt, 1) * 3600 > 1000: continue  # implausible jump (bad position), skip
        for k in range(1, n):
            f = k / n
            la, lo = lat + (q[1] - lat) * f, lon + (q[2] - lon) * f
            if not inbox(la, lo): continue
            # interpolate the height above sea level, then take off the ground under this point
            msl = (a + ground_ft(lat, lon)) + ((qa + ground_ft(q[1], q[2])) - (a + ground_ft(lat, lon))) * f
            al = msl - ground_ft(la, lo)
            key = cell_key(la, lo, al)
            if key not in missed and key not in seen: missed.add(key); bump(grid, key, 6)

def main():
    day, out = sys.argv[1], sys.argv[2]
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", day): raise SystemExit("DAY must be YYYY-MM-DD")
    for d in ("a139", "heli-nswact", "coverage", "stats"): os.makedirs(os.path.join(out, d), exist_ok=True)
    urls = release_urls(day)
    t0 = time.time()
    parts = Parts(urls)
    stats = {"version": EXTRACT_VERSION, "day": day, "release": urls[0].rsplit("/", 1)[-1].rsplit(".tar", 1)[0], "traces": 0, "a139": 0,
             "a139_au": 0, "heli_nswact": 0, "in_nswact": 0, "bad_files": 0}
    grid = {}
    wa = gzip.open(os.path.join(out, "a139", day + ".jsonl.gz.part"), "wt", encoding="utf-8")
    wh = gzip.open(os.path.join(out, "heli-nswact", day + ".jsonl.gz.part"), "wt", encoding="utf-8")
    with tarfile.open(fileobj=io.BufferedReader(parts, 1 << 20), mode="r|*") as tar:
        for m in tar:
            if not m.isfile() or "trace_full_" not in m.name: continue
            raw = tar.extractfile(m).read()
            try:
                try: d = json.loads(gzip.decompress(raw))
                except OSError: d = json.loads(raw)
            except (EOFError, ValueError, OSError):
                stats["bad_files"] += 1   # the odd truncated trace file in the archive
                continue
            stats["traces"] += 1
            tr = d.get("trace") or []
            is139 = d.get("t") == "A139"
            line = None
            if is139:
                line = json.dumps(d, separators=(",", ":"))
                wa.write(line + "\n"); stats["a139"] += 1
                if str(d.get("icao", "")).startswith("7c"): stats["a139_au"] += 1
            if any(p[1] is not None and p[2] is not None and inbox(p[1], p[2]) for p in tr):
                stats["in_nswact"] += 1
                add_coverage(grid, tr)
                if is139 or category(tr) == "A7":
                    wh.write((line or json.dumps(d, separators=(",", ":"))) + "\n"); stats["heli_nswact"] += 1
    wa.close(); wh.close()
    for sub in ("a139", "heli-nswact"):
        p = os.path.join(out, sub, day + ".jsonl.gz")
        os.replace(p + ".part", p)
    with gzip.open(os.path.join(out, "coverage", day + ".json.gz"), "wt") as f:
        json.dump({"day": day, "lat0": LAT0, "lon0": LON0, "cell": CELL, "bands_ft": BANDS, "bands_ref": "agl", "gap_s": GAP,
                   "note": grid_note, "cells": grid}, f, separators=(",", ":"))
    stats["download_mb"] = round(parts.bytes / 2**20)
    stats["seconds"] = round(time.time() - t0)
    with open(os.path.join(out, "stats", day + ".json"), "w") as f: json.dump(stats, f)
    print(json.dumps(stats))

if __name__ == "__main__":
    main()
