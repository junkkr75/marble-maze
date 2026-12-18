#!/usr/bin/env python3
"""Release gate for Marble³.

The public link is being shared, so this checks the contracts players and
shared posts already depend on -- not merely that the file parses:

* the canonical/share/OG URLs and preview image;
* every DOM id the script looks up, with no duplicate ids;
* the existing localStorage keys (progress, streaks, settings, tutorial);
* JavaScript syntax;
* all 15 campaign levels (via tools/test_difficulty.py);
* frozen Daily golden vectors, so a refactor cannot silently change a
  date's cube, difficulty, Challenge, or hint solution;
* a month of Daily boards replayed through the Python physics solver;
* Daily streak behavior against a record written by the current version
  (archive solves and replays must never move the streak).

Run before every push:  python3 tools/release_check.py
Intentional changes to a frozen contract must update this file in the same
commit, with the reason called out in the commit message.
"""

import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import difficulty  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
INDEX = REPO / "index.html"
CANONICAL = "https://marblecubed.vercel.app/"
OG_IMAGE = CANONICAL + "og-image.png"

# Renaming any of these wipes returning players' progress/streaks/settings.
STORAGE_KEYS = {
    "marble-maze-daily",
    "marble-maze-daily-cache",
    "marble-maze-intro-dismissed",
    "marble-maze-progress",
    "marble-maze-settings",
    "marble-maze-solved-once",
    "marble-maze-sound",       # legacy key, still read for migration
    "marble-maze-tipped",
    "marble-maze-tutorial-done",
}

REQUIRED_IDS = {
    "game", "menuBtn", "menuDrawer", "levelTag", "progressCue", "moves",
    "parVal", "spinCcw", "spinCw", "tipLeft", "tipUp", "tipDown",
    "tipRight", "undoBtn", "resetBtn", "hintBtn", "hintBar", "winBanner",
    "nextLevel", "shareScore", "playDaily", "toggleArchive",
    "dailyArchive", "dailyArchiveList", "tutorialCard", "settingsPanel",
}

# Frozen on 2026-12-17, the day the public link started being shared.
# date -> (start, goal, walls, par, difficulty, label, solution)
DAILY_GOLDEN = {
    "2026-12-17": (
        [3, 3, 0], [0, 1, 3],
        [[1, 2, 0], [3, 2, 1], [1, 0, 0], [2, 0, 0], [2, 3, 2], [1, 1, 2]],
        3, 42.0, "Easy", ["tip_up", "spin_ccw", "tip_up"],
    ),
    "2026-12-18": (
        [0, 0, 0], [2, 2, 3],
        [[0, 0, 1], [3, 0, 2], [1, 2, 3], [3, 0, 1], [3, 3, 2],
         [0, 2, 2], [0, 2, 3], [0, 1, 1]],
        8, 61.8685, "Hard",
        ["spin_cw", "spin_cw", "tip_up", "spin_cw", "tip_up", "tip_up",
         "spin_ccw", "spin_ccw"],
    ),
    "2027-01-01": (
        [2, 0, 2], [1, 0, 0],
        [[2, 0, 1], [3, 1, 0], [2, 2, 2], [3, 1, 2], [3, 2, 1],
         [2, 3, 1], [2, 1, 3], [0, 1, 0]],
        3, 43.0482, "Easy", ["spin_cw", "tip_down", "tip_down"],
    ),
    "2028-02-29": (
        [2, 2, 1], [2, 1, 3],
        [[0, 1, 0], [2, 1, 2], [2, 2, 3], [1, 1, 1], [2, 1, 1],
         [3, 2, 3], [0, 2, 3], [2, 0, 3]],
        5, 52.5736, "Medium",
        ["spin_cw", "spin_ccw", "tip_up", "tip_up", "spin_ccw"],
    ),
    "2030-06-15": (
        [3, 2, 1], [1, 2, 0],
        [[2, 0, 2], [1, 3, 2], [2, 2, 3], [3, 1, 3], [0, 2, 1],
         [2, 2, 1], [0, 1, 1], [2, 3, 3], [2, 1, 0], [3, 2, 0]],
        7, 62.3355, "Hard",
        ["spin_ccw", "tip_up", "spin_ccw", "tip_up", "tip_up",
         "spin_ccw", "spin_ccw"],
    ),
}

FAILURES = []


def check(condition, message):
    print(("ok   " if condition else "FAIL ") + message)
    if not condition:
        FAILURES.append(message)


def meta_content(html, attr, value):
    m = re.search(
        r'<meta[^>]+%s="%s"[^>]+content="([^"]*)"' % (attr, re.escape(value)),
        html,
    ) or re.search(
        r'<meta[^>]+content="([^"]*)"[^>]+%s="%s"' % (attr, re.escape(value)),
        html,
    )
    return m.group(1) if m else None


def check_static_contracts(html):
    check('<link rel="canonical" href="%s" />' % CANONICAL in html,
          "canonical URL is " + CANONICAL)
    check(meta_content(html, "property", "og:url") == CANONICAL,
          "og:url is the canonical URL")
    check(meta_content(html, "property", "og:image") == OG_IMAGE,
          "og:image points at the shared preview image")
    check(meta_content(html, "name", "twitter:image") == OG_IMAGE,
          "twitter:image points at the shared preview image")
    check("junkkr75.github.io" not in html,
          "no stale GitHub Pages URL in the page")
    check('name="viewport"' in html, "mobile viewport meta present")

    og = REPO / "og-image.png"
    dims = None
    if og.exists():
        head = og.read_bytes()[:24]
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            dims = struct.unpack(">II", head[16:24])
    check(dims == (1200, 630), "og-image.png exists and is 1200x630")

    ids = re.findall(r'\bid="([^"]+)"', html)
    dupes = [i for i, n in Counter(ids).items() if n > 1]
    check(not dupes, "no duplicate DOM ids" + (": %s" % dupes if dupes else ""))
    refs = set(re.findall(r'getElementById\("([^"]+)"\)', html))
    check(refs <= set(ids),
          "every getElementById target exists"
          + (": missing %s" % sorted(refs - set(ids)) if refs - set(ids) else ""))
    check(REQUIRED_IDS <= set(ids), "core controls/panels all present")

    keys = set(re.findall(r'marble-maze-[a-z-]+', html))
    check(STORAGE_KEYS <= keys,
          "existing localStorage keys preserved"
          + (": missing %s" % sorted(STORAGE_KEYS - keys)
             if STORAGE_KEYS - keys else ""))

    # WhatsApp appends navigator.share's url field to the text; the link
    # must live only in the text or shared posts show it twice.
    share = re.search(r'navigator\.share\(\{(.*?)\}\)', html, re.S)
    check(bool(share) and "url" not in share.group(1),
          "navigator.share has no url field (link appears once)")
    share_fn = re.search(
        r"function dailyShareText\(\) \{(.*?)\n      \}", html, re.S)
    check(bool(share_fn)
          and share_fn.group(1).count('"%s?daily=1"' % CANONICAL) == 1,
          "share text contains the daily deep-link URL exactly once")
    check("wantsDaily" in html and "startDaily()" in html,
          "?daily=1 deep link opens today's Daily")

    check(not re.search(r'<script[^>]+\bsrc=', html),
          "no external scripts (page stays self-contained)")
    check(not re.search(r'<link[^>]+rel="stylesheet"', html),
          "no external stylesheets")


def extract_script(html):
    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
    assert scripts, "no inline script found"
    return "\n".join(scripts)


def daily_harness(html, dates):
    """Run the shipped Daily core in Node for the given dates."""
    m = re.search(r"\bvar\s+LEVELS\s*=\s*\[", html)
    levels = "var LEVELS = " + difficulty._balanced(html, m.end() - 1) + ";"
    core = html.split("/* DAILY-CORE-START */")[1].split(
        "/* DAILY-CORE-END */")[0]
    # MOVES/neg/N are defined later in the page than the Daily core (the
    # core only calls them after page init); supply the same definitions.
    prelude = (
        "var N = 4;"
        "function neg(v){return[-v[0],-v[1],-v[2]];}"
        "var MOVES={"
        "spin_cw:function(b){return[b[1],neg(b[0]),b[2]];},"
        "spin_ccw:function(b){return[neg(b[1]),b[0],b[2]];},"
        "tip_right:function(b){return[neg(b[2]),b[1],b[0]];},"
        "tip_left:function(b){return[b[2],b[1],neg(b[0])];},"
        "tip_up:function(b){return[b[0],neg(b[2]),b[1]];},"
        "tip_down:function(b){return[b[0],b[2],neg(b[1])];}};"
    )
    js = (
        prelude + levels + core
        + "var dates = " + json.dumps(dates) + ";"
        + "console.log(JSON.stringify(dates.map(function(d){"
          "var l = dailyLevelForDate(d);"
          "return {date:d,start:l.start,goal:l.goal,walls:l.walls,"
          "par:l.par,difficulty:l.difficulty,label:l.difficultyLabel,"
          "solution:l.solution};})));"
    )
    with tempfile.NamedTemporaryFile(
            "w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(js)
        path = f.name
    try:
        out = subprocess.run(["node", path], capture_output=True, text=True,
                             timeout=120)
    finally:
        Path(path).unlink(missing_ok=True)
    if out.returncode != 0:
        raise RuntimeError("Daily harness failed:\n" + out.stderr)
    return json.loads(out.stdout)


def check_daily(html):
    if not shutil.which("node"):
        check(False, "node is required for the Daily golden-vector check")
        return
    golden_dates = sorted(DAILY_GOLDEN)
    month = [(date(2026, 12, 17) + timedelta(days=i)).isoformat()
             for i in range(31)]
    boards = {b["date"]: b
              for b in daily_harness(html, golden_dates + month)}

    for d in golden_dates:
        start, goal, walls, par, diff, label, solution = DAILY_GOLDEN[d]
        b = boards[d]
        same = (
            b["start"] == start and b["goal"] == goal
            and b["walls"] == walls and b["par"] == par
            and abs(b["difficulty"] - diff) < 0.001
            and b["label"] == label and b["solution"] == solution
        )
        check(same, "Daily %s unchanged (%s %.1f, Challenge %d)"
              % (d, label, diff, par))

    bad = []
    for d in month:
        b = boards[d]
        level = {"name": "Daily " + d, "start": b["start"],
                 "goal": b["goal"], "walls": b["walls"]}
        won, used = difficulty.replay(level, b["solution"], n=4)
        if not (won and used == b["par"] == len(b["solution"])):
            bad.append(d)
    check(not bad, "31 Daily boards from 2026-12-17 replay to a win in "
          "exactly the Challenge turns"
          + (": bad %s" % bad if bad else ""))


def extract_function(html, name):
    """Pull one top-level function declaration out of the page script."""
    m = re.search(r"function\s+%s\s*\(" % re.escape(name), html)
    assert m, "function %s not found" % name
    start = html.index("{", m.end())
    depth = 0
    for i in range(start, len(html)):
        if html[i] == "{":
            depth += 1
        elif html[i] == "}":
            depth -= 1
            if depth == 0:
                return html[m.start():i + 1]
    raise AssertionError("unbalanced function %s" % name)


def check_streak(html):
    """A new version must never remove or alter a player's Daily streak.

    The streak lives in localStorage under "marble-maze-daily" as
    {streak, bestStreak, lastSolved, best:{date:{moves,stars}}}. This
    runs the shipped streak functions against a record written by the
    current version and freezes the behavior players rely on.
    """
    check("localStorage.clear" not in html
          and 'removeItem("marble-maze-daily")' not in html
          and "removeItem('marble-maze-daily')" not in html,
          "nothing clears the Daily streak record")
    for field in ("streak", "bestStreak", "lastSolved", "best"):
        check(re.search(r"\b%s\b" % field, html) is not None,
              "Daily record field preserved: " + field)
    if not shutil.which("node"):
        check(False, "node is required for the streak behavior check")
        return

    functions = "\n".join(extract_function(html, name) for name in (
        "dailyStars", "dailyDayNumber", "currentDailyStreak",
        "recordDailyWin", "saveDailyRecord"))
    # dailyDateKey() with no argument means "today" in the page; the
    # harness pins it so currentDailyStreak is deterministic.
    js = (
        'var saved = {};'
        'function storageSet(k, v) { saved[k] = v; }'
        'var pinnedToday = "2026-12-18";'
        'function dailyDateKey() { return pinnedToday; }'
        'var lastDailyResult = null;'
        # A record exactly as the shipped version writes it, plus an
        # unknown field a future version might add: both must survive.
        'var dailyRecord = {streak: 4, bestStreak: 9,'
        '  lastSolved: "2026-12-17",'
        '  best: {"2026-12-17": {moves: 5, stars: 2}},'
        '  futureField: "keep-me"};'
        + functions
        + 'var level = {par: 3, difficulty: 42.0, difficultyLabel: "Easy"};'
          'var out = {};'
          # Streak ending yesterday is still alive today.
          'out.aliveYesterday = currentDailyStreak();'
          # Archive solve: best updates, streak fields untouched.
          'recordDailyWin("2026-12-10", 3, level, true);'
          'out.afterArchive = JSON.parse(JSON.stringify(dailyRecord));'
          # Consecutive day: streak increments once.
          'recordDailyWin("2026-12-18", 6, level, false);'
          'out.afterConsecutive = JSON.parse(JSON.stringify(dailyRecord));'
          # Same-day replay: no double increment, worse best kept.
          'recordDailyWin("2026-12-18", 9, level, false);'
          'out.afterReplay = JSON.parse(JSON.stringify(dailyRecord));'
          # Missed days: current streak reads 0, next solve restarts
          # at 1, best streak and history survive.
          'pinnedToday = "2026-12-25";'
          'out.deadAfterGap = currentDailyStreak();'
          'recordDailyWin("2026-12-25", 3, level, false);'
          'out.afterGap = JSON.parse(JSON.stringify(dailyRecord));'
          'out.savedKeys = Object.keys(saved);'
          'out.savedRecord = JSON.parse(saved["marble-maze-daily"]);'
          'console.log(JSON.stringify(out));'
    )
    with tempfile.NamedTemporaryFile(
            "w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(js)
        path = f.name
    try:
        out = subprocess.run(["node", path], capture_output=True, text=True,
                             timeout=60)
    finally:
        Path(path).unlink(missing_ok=True)
    if out.returncode != 0:
        check(False, "streak harness runs: " + out.stderr.strip()[:300])
        return
    r = json.loads(out.stdout)
    check(r["aliveYesterday"] == 4,
          "streak ending yesterday is still alive today")
    a = r["afterArchive"]
    check(a["streak"] == 4 and a["bestStreak"] == 9
          and a["lastSolved"] == "2026-12-17"
          and a["best"]["2026-12-10"] == {"moves": 3, "stars": 3},
          "archive solve never touches streak/lastSolved/bestStreak")
    c = r["afterConsecutive"]
    check(c["streak"] == 5 and c["lastSolved"] == "2026-12-18"
          and c["bestStreak"] == 9,
          "consecutive-day solve increments the streak by one")
    p = r["afterReplay"]
    check(p["streak"] == 5
          and p["best"]["2026-12-18"] == {"moves": 6, "stars": 1},
          "same-day replay does not double-count or worsen the best")
    check(r["deadAfterGap"] == 0, "streak reads 0 after missed days")
    g = r["afterGap"]
    check(g["streak"] == 1 and g["bestStreak"] == 9
          and g["best"]["2026-12-17"] == {"moves": 5, "stars": 2}
          and g.get("futureField") == "keep-me",
          "restart after a gap keeps best streak, history, extra fields")
    check(r["savedKeys"] == ["marble-maze-daily"]
          and r["savedRecord"] == g,
          "streak record saved back under the same storage key")


def main():
    html = INDEX.read_text(encoding="utf-8")
    check_static_contracts(html)

    if shutil.which("node"):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".js", delete=False, encoding="utf-8") as f:
            f.write(extract_script(html))
            path = f.name
        try:
            out = subprocess.run(["node", "--check", path],
                                 capture_output=True, text=True)
        finally:
            Path(path).unlink(missing_ok=True)
        check(out.returncode == 0, "inline JavaScript parses (node --check)")
    else:
        check(False, "node is required for the JavaScript syntax check")

    out = subprocess.run(
        [sys.executable, str(REPO / "tools" / "test_difficulty.py")],
        capture_output=True, text=True, timeout=300)
    check(out.returncode == 0,
          "campaign levels solver-verified (tools/test_difficulty.py)")
    if out.returncode != 0:
        print(out.stdout)
        print(out.stderr)

    check_daily(html)
    check_streak(html)

    if FAILURES:
        print("\nRELEASE CHECK FAILED (%d):" % len(FAILURES))
        for f in FAILURES:
            print(" - " + f)
        return 1
    print("\nrelease check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
