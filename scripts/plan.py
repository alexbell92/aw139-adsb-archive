#!/usr/bin/env python3
"""Pick the next job. First, retry missing days of an already-published block (one retry per block); otherwise
the first line of queue.txt with no release yet. A line is a month (YYYY-MM, release 'month-YYYY-MM') or a week
starting on a date (YYYY-MM-DD: that day and the 6 after it, release 'week-YYYY-MM-DD').
Writes month=... (the block's label: YYYY-MM or YYYY-MM-DD), tag=..., days=[...] (JSON) and patch=true|false to
$GITHUB_OUTPUT.
Days are those with an adsb.lol release, before today (UTC)."""
import json, os, re, subprocess, sys, time, urllib.request

def releases_done():
    # page by page: more than 100 releases once the 2023-24 backfill is in
    tags, page = set(), 1
    while True:
        out = subprocess.run(["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/releases?per_page=100&page={page}", "--jq", ".[].tag_name"],
                             capture_output=True, text=True, check=True).stdout.split()
        tags |= set(out)
        if len(out) < 100: return tags
        page += 1

def tag_of(block):
    return ("week-" if len(block) == 10 else "month-") + block

def days_in(block):
    if len(block) == 10:   # a week from this date
        t0 = time.mktime(time.strptime(block, "%Y-%m-%d"))
        want = {time.strftime("%Y-%m-%d", time.localtime(t0 + i * 86400 + 3600)) for i in range(7)}
        return sorted(d for d in _available({int(d[:4]) for d in want}) if d in want)
    return sorted(d for d in _available({int(block[:4])}) if d.startswith(block))

def _available(years):
    today = time.strftime("%Y-%m-%d", time.gmtime())
    found = set()
    for yr in sorted(years | {y + 1 for y in years}):
        try:
            text = urllib.request.urlopen(f"https://raw.githubusercontent.com/adsblol/globe_history_{yr}/main/PREFERRED_RELEASES.txt", timeout=60).read().decode()
        except Exception:
            continue
        for m in re.finditer(r"/v(\d{4})\.(\d\d)\.(\d\d)-planes-readsb-", text):
            d = f"{m[1]}-{m[2]}-{m[3]}"
            if d < today: found.add(d)
    return found

def current_version():
    m = re.search(r"^EXTRACT_VERSION = (\d+)", open("scripts/extract.py").read(), re.M)
    return int(m[1])

def published(month):
    """Missing days, retry count and extractor version from a published month's stats asset."""
    repo = os.environ["GITHUB_REPOSITORY"]
    r = subprocess.run(["gh", "release", "download", tag_of(month), "--repo", repo, "--pattern", f"{month}-stats.json", "--output", "-"],
                       capture_output=True, text=True)
    if r.returncode: return [], 99, 999
    st = json.loads(r.stdout)
    version = min([s.get("version", 1) for s in st.get("stats", [])] or [1])
    return st.get("missing", []), st.get("retries", 0), version

done = releases_done()
month, days, patch = "", [], False
queued = [l.split("#")[0].strip() for l in open("queue.txt")]
queued = [l for l in queued if re.fullmatch(r"\d{4}-\d\d(-\d\d)?", l)]
for m in queued:
    if tag_of(m) not in done:
        month, days = m, days_in(m); break
    miss, retries, version = published(m)
    if version < current_version():
        # outputs changed since this month was published: delete it and extract it again
        subprocess.run(["gh", "release", "delete", tag_of(m), "--repo", os.environ["GITHUB_REPOSITORY"], "--yes", "--cleanup-tag"], check=True)
        month, days = m, days_in(m); break
    if miss and retries < 1:   # Alex: a day that fails twice is skipped; move on to the next month
        month, days, patch = m, miss, True; break
print("month:", month or "(queue empty)", "days:", len(days), "patch:", patch)
with open(os.environ["GITHUB_OUTPUT"], "a") as f:
    f.write(f"month={month}\ntag={tag_of(month) if month else ''}\ndays={json.dumps(days)}\npatch={'true' if patch else 'false'}\n")
