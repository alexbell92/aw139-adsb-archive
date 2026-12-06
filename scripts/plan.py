#!/usr/bin/env python3
"""Pick the next job. First, retry missing days of an already-published month (one retry per month); otherwise
the first line of queue.txt (YYYY-MM) with no 'month-YYYY-MM' release yet.
Writes month=..., days=[...] (JSON) and patch=true|false to $GITHUB_OUTPUT.
Days are those with an adsb.lol release, before today (UTC)."""
import json, os, re, subprocess, sys, time, urllib.request

def releases_done():
    out = subprocess.run(["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/releases?per_page=100", "--jq", ".[].tag_name"],
                         capture_output=True, text=True, check=True).stdout
    return set(out.split())

def days_in(month):
    y = int(month[:4]); today = time.strftime("%Y-%m-%d", time.gmtime())
    tag = "v" + month.replace("-", ".") + "."
    found = set()
    for yr in (y, y + 1):
        try:
            text = urllib.request.urlopen(f"https://raw.githubusercontent.com/adsblol/globe_history_{yr}/main/PREFERRED_RELEASES.txt", timeout=60).read().decode()
        except Exception:
            continue
        for m in re.finditer(r"/v(\d{4})\.(\d\d)\.(\d\d)-planes-readsb-", text):
            d = f"{m[1]}-{m[2]}-{m[3]}"
            if d.startswith(month) and d < today: found.add(d)
    return sorted(found)

def current_version():
    m = re.search(r"^EXTRACT_VERSION = (\d+)", open("scripts/extract.py").read(), re.M)
    return int(m[1])

def published(month):
    """Missing days, retry count and extractor version from a published month's stats asset."""
    repo = os.environ["GITHUB_REPOSITORY"]
    r = subprocess.run(["gh", "release", "download", f"month-{month}", "--repo", repo, "--pattern", f"{month}-stats.json", "--output", "-"],
                       capture_output=True, text=True)
    if r.returncode: return [], 99, 999
    st = json.loads(r.stdout)
    version = min([s.get("version", 1) for s in st.get("stats", [])] or [1])
    return st.get("missing", []), st.get("retries", 0), version

done = releases_done()
month, days, patch = "", [], False
queued = [l.split("#")[0].strip() for l in open("queue.txt")]
queued = [l for l in queued if re.fullmatch(r"\d{4}-\d\d", l)]
for m in queued:
    if f"month-{m}" not in done:
        month, days = m, days_in(m); break
    miss, retries, version = published(m)
    if version < current_version():
        # outputs changed since this month was published: delete it and extract it again
        subprocess.run(["gh", "release", "delete", f"month-{m}", "--repo", os.environ["GITHUB_REPOSITORY"], "--yes", "--cleanup-tag"], check=True)
        month, days = m, days_in(m); break
    if miss and retries < 1:   # Alex: a day that fails twice is skipped; move on to the next month
        month, days, patch = m, miss, True; break
print("month:", month or "(queue empty)", "days:", len(days), "patch:", patch)
with open(os.environ["GITHUB_OUTPUT"], "a") as f:
    f.write(f"month={month}\ndays={json.dumps(days)}\npatch={'true' if patch else 'false'}\n")
