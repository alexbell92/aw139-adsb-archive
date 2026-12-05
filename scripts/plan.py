#!/usr/bin/env python3
"""Pick the next month to extract: the first line of queue.txt (YYYY-MM) with no 'month-YYYY-MM' release yet.
Writes month=... and days=[...] (JSON) to $GITHUB_OUTPUT. Days are those with an adsb.lol release, before today (UTC)."""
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

done = releases_done()
month, days = "", []
for line in open("queue.txt"):
    line = line.split("#")[0].strip()
    if re.fullmatch(r"\d{4}-\d\d", line) and f"month-{line}" not in done:
        month, days = line, days_in(line)
        break
print("month:", month or "(queue empty)", "days:", len(days))
with open(os.environ["GITHUB_OUTPUT"], "a") as f:
    f.write(f"month={month}\ndays={json.dumps(days)}\n")
