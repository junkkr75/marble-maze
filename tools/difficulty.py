#!/usr/bin/env python3
"""Solver and difficulty detector for Marble Maze.

The shipped ``index.html`` is the source of truth: this tool parses the
``LEVELS`` array (and cube size ``N``) straight out of the page, replays the
exact game physics, and analyses each level.

Physics (mirrors index.html exactly)
------------------------------------
- The cube interior is an N x N x N voxel grid (N = 4 in the shipped game).
- Orientation is a basis (R, U, V): the local axes pointing screen-right,
  screen-up, and out of the screen toward the viewer (the front face).
- Six moves rotate the basis by 90 degrees: two spins about V and four tips
  about R or U.  The basis transforms below are copied from ``MOVES`` in
  index.html.
- After a rotation the marble slides in a straight line along gravity (-U),
  keeping its depth lane (its V coordinate), until the next cell would leave
  the cube or enter a wall.  If the slide passes through the goal cell, the
  level is won.
- The marble gets a free initial drop in the identity orientation before the
  first move; that drop does not count as a move.

Solver
------
Breadth-first search over (marble cell x orientation) -- at most
N**3 x 24 states -- so the first time the goal is reached is provably the
shortest solution.  That length is the level's true par.  The search also
counts how many distinct shortest solutions exist and reconstructs one of
them, translated into the player's pull-the-cube input language.

Difficulty detector
-------------------
Par alone is a bad difficulty measure: a long level where every move is
obvious is easier than a short level where the right move looks wrong.  The
detector therefore scores five normalized 0-1 components and combines them
with fixed weights into a 0-100 score:

===========  ======  =====================================================
component    weight  what it measures
===========  ======  =====================================================
length       0.30    par, through a saturating curve (each extra move
                     matters less than the previous one)
deception    0.25    tempting wrong moves on the solution path (moves that
                     bring the marble closer to the goal in Manhattan
                     distance without reducing the true solver distance),
                     plus counterintuitive correct moves (solution moves
                     that increase Manhattan distance -- the "aha" tax),
                     counted double
narrowness   0.20    fraction of solution states where exactly one move
                     makes progress, blended with how few shortest
                     solutions exist
concept_load 0.15    how much of the game's vocabulary the solution uses:
                     tips (each reframes which axis is depth), distinct
                     front faces visited, and false-floor passes (slides
                     past a cell visually covered by a wall that sits in
                     another depth lane)
recovery     0.10    average extra moves needed to get back on track after
                     one wrong move from a solution state
===========  ======  =====================================================

All caps and weights live in the constants below so they are easy to tune.
The raw metrics behind every component are reported alongside the score,
because the breakdown matters more than the number: two levels can score
the same for completely different reasons.

Usage
-----
    python3 tools/difficulty.py                 # analyse index.html levels
    python3 tools/difficulty.py --json          # machine-readable output
    python3 tools/difficulty.py --level-json L.json
        # analyse one ad-hoc level {"name","start","goal","walls"}
        # (for future level generation)

Exit status is nonzero if any analysed level is unsolvable or its declared
par disagrees with the solver's par.
"""

import argparse
import json
import random
import re
import sys
from collections import deque
from pathlib import Path

# --------------------------------------------------------------------------
# Tunable difficulty constants
# --------------------------------------------------------------------------

WEIGHTS = {
    "length": 0.30,
    "deception": 0.25,
    "narrowness": 0.20,
    "concept_load": 0.15,
    "recovery_cost": 0.10,
}

# length = par / (par + LENGTH_SATURATION): par 3 -> 0.375, 5 -> 0.5,
# 7 -> 0.583, 15 -> 0.75.  Saturating: long levels keep getting harder,
# but with diminishing returns.
LENGTH_SATURATION = 5.0

# deception raw = tempting_wrong + COUNTERINTUITIVE_WEIGHT *
# counterintuitive_correct, normalized as raw / (raw + DECEPTION_SATURATION).
COUNTERINTUITIVE_WEIGHT = 2.0
DECEPTION_SATURATION = 6.0

# narrowness = FORCED_WEIGHT * forced_fraction
#              + (1 - FORCED_WEIGHT) / sqrt(shortest_solutions)
FORCED_WEIGHT = 0.7

# concept_load = TIPS_WEIGHT * min(tips / TIPS_CAP, 1)
#              + FACES_WEIGHT * (distinct_front_faces / 6)
#              + FALSE_FLOOR_WEIGHT * min(false_floor_passes / FALSE_FLOOR_CAP, 1)
TIPS_WEIGHT, TIPS_CAP = 0.4, 4.0
FACES_WEIGHT = 0.3
FALSE_FLOOR_WEIGHT, FALSE_FLOOR_CAP = 0.3, 3.0

# recovery_cost: a wrong move's extra cost is capped at RECOVERY_CAP extra
# moves (a move into a region from which the goal is unreachable counts as
# the cap), then the average is normalized as avg / (avg + RECOVERY_SATURATION).
RECOVERY_CAP = 10.0
RECOVERY_SATURATION = 4.0

# Simulated random player (raw stat only, not part of the score).
RANDOM_TRIALS = 2000
RANDOM_STEP_CAP = 1000
RANDOM_SEED = 12345

# --------------------------------------------------------------------------
# Physics -- basis transforms copied from MOVES in index.html
# --------------------------------------------------------------------------

IDENTITY = ((1, 0, 0), (0, 1, 0), (0, 0, 1))


def _neg(v):
    return (-v[0], -v[1], -v[2])


MOVES = {
    "spin_cw": lambda b: (b[1], _neg(b[0]), b[2]),
    "spin_ccw": lambda b: (_neg(b[1]), b[0], b[2]),
    "tip_right": lambda b: (_neg(b[2]), b[1], b[0]),
    "tip_left": lambda b: (b[2], b[1], _neg(b[0])),
    "tip_up": lambda b: (b[0], _neg(b[2]), b[1]),
    "tip_down": lambda b: (b[0], b[2], _neg(b[1])),
}

# Player-facing input language (pull-the-cube mapping): the label is the
# swipe / drag / arrow-key direction that produces the internal move.
PLAYER_LABELS = {
    "spin_cw": "Spin ⟳",
    "spin_ccw": "Spin ⟲",
    "tip_up": "Tip ▼",
    "tip_down": "Tip ▲",
    "tip_left": "Tip ▶",
    "tip_right": "Tip ◀",
}


def slide(pos, basis, walls, goal, n):
    """Slide the marble along gravity (-U).  Returns (end_cell, won, path).

    ``path`` lists every cell occupied, starting cell first.  The slide stops
    at the goal cell if it passes through it (a win), matching slidePath()
    in index.html.
    """
    g = _neg(basis[1])
    p = tuple(pos)
    path = [p]
    if p == goal:
        return p, True, path
    while True:
        q = (p[0] + g[0], p[1] + g[1], p[2] + g[2])
        if not all(0 <= q[i] < n for i in range(3)) or q in walls:
            break
        p = q
        path.append(p)
        if p == goal:
            return p, True, path
    return p, False, path


def replay(level, move_names, n=4):
    """Replay internal move names from the initial drop.

    Returns (won, moves_used).  ``won`` is True only if the win happens on
    the final move (or on the initial drop when move_names is empty), so a
    hint line can be checked for being an exact shortest solution.
    """
    walls = {tuple(w) for w in level["walls"]}
    goal = tuple(level["goal"])
    pos, won, _ = slide(level["start"], IDENTITY, walls, goal, n)
    if won:
        return (len(move_names) == 0), 0
    basis = IDENTITY
    for i, name in enumerate(move_names):
        basis = MOVES[name](basis)
        pos, won, _ = slide(pos, basis, walls, goal, n)
        if won:
            return (i == len(move_names) - 1), i + 1
    return False, len(move_names)


# --------------------------------------------------------------------------
# Parsing index.html
# --------------------------------------------------------------------------


def _balanced(text, start):
    """Return the substring starting at text[start] (a '[' or '{') up to and
    including its matching close bracket, respecting string literals."""
    pairs = {"[": "]", "{": "}"}
    opening = text[start]
    closing = pairs[opening]
    depth = 0
    in_string = False
    i = start
    while i < len(text):
        ch = text[i]
        if in_string:
            if ch == "\\":
                i += 1
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch == opening:
            depth += 1
        elif ch == closing:
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
        i += 1
    raise ValueError("unbalanced %r in page source" % opening)


def _split_objects(array_text):
    """Split a JS array literal of objects into its top-level {...} chunks."""
    objects = []
    i = 0
    while i < len(array_text):
        if array_text[i] == "{":
            chunk = _balanced(array_text, i)
            objects.append(chunk)
            i += len(chunk)
        else:
            i += 1
    return objects


def _parse_cell(text):
    return [int(x) for x in re.findall(r"-?\d+", text)][:3]


def parse_levels(html):
    """Extract (cube_size_n, levels) from the index.html source.

    Each level is a dict with name, tier (may be None), par (declared, may
    be None), start, goal and walls.  Tags and hints in the page are
    ignored.
    """
    m = re.search(r"\bvar\s+N\s*=\s*(\d+)", html)
    n = int(m.group(1)) if m else 4

    m = re.search(r"\bvar\s+LEVELS\s*=\s*\[", html)
    if not m:
        raise ValueError("could not find 'var LEVELS = [' in index.html")
    array_text = _balanced(html, m.end() - 1)

    levels = []
    for chunk in _split_objects(array_text):
        name = re.search(r'name\s*:\s*"([^"]*)"', chunk)
        tier = re.search(r'tier\s*:\s*"([^"]*)"', chunk)
        par = re.search(r"\bpar\s*:\s*(\d+)", chunk)
        start = re.search(r"start\s*:\s*(\[[^\]]*\])", chunk)
        goal = re.search(r"goal\s*:\s*(\[[^\]]*\])", chunk)
        walls_m = re.search(r"walls\s*:\s*\[", chunk)
        if not (name and start and goal and walls_m):
            raise ValueError("level object missing name/start/goal/walls: %r" % chunk[:80])
        walls_text = _balanced(chunk, walls_m.end() - 1)
        walls = [_parse_cell(c) for c in re.findall(r"\[[^\]]*\]", walls_text)]
        levels.append(
            {
                "name": name.group(1),
                "tier": tier.group(1) if tier else None,
                "par": int(par.group(1)) if par else None,
                "start": _parse_cell(start.group(1)),
                "goal": _parse_cell(goal.group(1)),
                "walls": walls,
            }
        )
    if not levels:
        raise ValueError("LEVELS array in index.html is empty")
    return n, levels


# --------------------------------------------------------------------------
# Solver + difficulty analysis
# --------------------------------------------------------------------------


def _manhattan(a, b):
    return sum(abs(a[i] - b[i]) for i in range(3))


def _false_floor_passes(slides):
    """Count false-floor passes across a list of (basis, path) slides.

    A pass is a cell on a slide path that is visually covered by a wall in
    another depth lane: the wall projects onto the same screen cell (same
    R and U coordinates) but sits at a different depth (different V
    coordinate), so it looks like it should stop the marble but cannot.
    Each covered path cell counts once per slide.
    """
    count = 0
    for basis, path, walls in slides:
        r, u, v = basis

        def proj(cell):
            return (
                sum(cell[i] * r[i] for i in range(3)),
                sum(cell[i] * u[i] for i in range(3)),
                sum(cell[i] * v[i] for i in range(3)),
            )

        wall_proj = [proj(w) for w in walls]
        for cell in path:
            cr, cu, cv = proj(cell)
            if any(wr == cr and wu == cu and wv != cv for wr, wu, wv in wall_proj):
                count += 1
    return count


def analyze_level(level, n=4, random_trials=RANDOM_TRIALS):
    """Solve one level and score its difficulty.

    ``level`` is {"name", "start", "goal", "walls"} with an optional
    declared "par".  Returns a JSON-serializable dict with solvability, true
    par, one shortest solution (internal names and player labels), the
    0-100 difficulty score with its five normalized components, and the raw
    metrics behind them.  Unsolvable levels get score/components of None.

    ``random_trials`` controls the simulated random player (a raw stat
    only, never part of the score); pass 0 to skip it, e.g. when scoring
    thousands of generated candidates.
    """
    walls = {tuple(w) for w in level["walls"]}
    goal = tuple(level["goal"])

    # A slide depends only on the marble cell and the gravity direction
    # (-U), of which there are just six, so cache slide results: scoring
    # thousands of generated candidates reuses most of them.
    _slide_cache = {}

    def cached_slide(pos, basis):
        key = (tuple(pos), basis[1])
        if key not in _slide_cache:
            _slide_cache[key] = slide(pos, basis, walls, goal, n)
        return _slide_cache[key]

    # Free initial drop in the identity orientation.
    start_pos, start_won, start_path = cached_slide(level["start"], IDENTITY)
    s0 = (start_pos, IDENTITY)

    # Forward BFS over every reachable state, recording all transitions.
    # dist[s] = moves from the start; ways[s] = number of shortest paths to s.
    dist = {s0: 0}
    ways = {s0: 1}
    parent = {}
    transitions = {}  # state -> {move_name: (next_state, won, path)}
    queue = deque([s0])
    while queue:
        state = queue.popleft()
        pos, basis = state
        trans = {}
        for move_name, transform in MOVES.items():
            new_basis = transform(basis)
            end_pos, won, path = cached_slide(pos, new_basis)
            nxt = (end_pos, new_basis)
            trans[move_name] = (nxt, won, path)
            if nxt not in dist:
                dist[nxt] = dist[state] + 1
                ways[nxt] = ways[state]
                parent[nxt] = (state, move_name)
                queue.append(nxt)
            elif dist[nxt] == dist[state] + 1:
                ways[nxt] += ways[state]
        transitions[state] = trans

    result = {
        "name": level.get("name", "(unnamed)"),
        "tier": level.get("tier"),
        "declared_par": level.get("par"),
        "reachable_states": len(dist),
    }

    if start_won:
        par = 0
        shortest_solutions = 1
        solution_moves = []
        solution_states = []
    else:
        winning = [
            dist[s] + 1
            for s, trans in transitions.items()
            if any(won for _, won, _ in trans.values())
        ]
        if not winning:
            result.update(
                solvable=False,
                par=None,
                par_matches=None,
                shortest_solutions=0,
                solution=[],
                solution_labels=[],
                score=None,
                components=None,
                raw={"reachable_states": len(dist)},
            )
            return result
        par = min(winning)
        shortest_solutions = sum(
            ways[s]
            * sum(1 for _, won, _ in transitions[s].values() if won)
            for s in dist
            if dist[s] == par - 1
        )
        # Reconstruct one shortest solution via BFS parents.
        end_state = next(
            s
            for s in dist
            if dist[s] == par - 1
            and any(won for _, won, _ in transitions[s].values())
        )
        chain = [end_state]
        moves = []
        while chain[-1] != s0:
            prev, move_name = parent[chain[-1]]
            moves.append(move_name)
            chain.append(prev)
        solution_states = chain[::-1]
        solution_moves = moves[::-1]
        final_move = next(
            name for name, (_, won, _) in transitions[end_state].items() if won
        )
        solution_moves.append(final_move)

    # Reverse BFS: dto[s] = true solver distance (in moves) from s to a win.
    reverse = {}
    for state, trans in transitions.items():
        for nxt, _, _ in trans.values():
            reverse.setdefault(nxt, []).append(state)
    dto = {}
    queue = deque()
    for state, trans in transitions.items():
        if any(won for _, won, _ in trans.values()):
            dto[state] = 1
            queue.append(state)
    while queue:
        state = queue.popleft()
        for prev in reverse.get(state, []):
            if prev not in dto:
                dto[prev] = dto[state] + 1
                queue.append(prev)

    # --- Raw metrics along the solution path -------------------------------
    forced_states = 0
    tempting_wrong = 0
    counterintuitive_correct = 0
    recovery_extras = []
    solution_slides = [(IDENTITY, start_path, walls)]
    front_faces = {IDENTITY[2]}

    for state, move_name in zip(solution_states, solution_moves):
        pos, _basis = state
        here = dto[state]

        def is_good(nxt, won):
            return won or dto.get(nxt, float("inf")) == here - 1

        good = [name for name, (nxt, won, _) in transitions[state].items()
                if is_good(nxt, won)]
        if len(good) == 1:
            forced_states += 1

        for name, (nxt, won, _) in transitions[state].items():
            if is_good(nxt, won):
                continue
            # Tempting: looks closer to the goal, is not actually closer.
            if _manhattan(nxt[0], goal) < _manhattan(pos, goal) and not (
                won or dto.get(nxt, float("inf")) < here
            ):
                tempting_wrong += 1
            # Recovery: extra moves this wrong turn costs versus staying
            # on a shortest line (capped; unreachable-to-goal counts as cap).
            extra = 1 + dto.get(nxt, float("inf")) - here
            recovery_extras.append(min(extra, RECOVERY_CAP))

        nxt, _won, path = transitions[state][move_name]
        if _manhattan(nxt[0], goal) > _manhattan(pos, goal):
            counterintuitive_correct += 1
        solution_slides.append((nxt[1], path, walls))
        front_faces.add(nxt[1][2])

    tips = sum(1 for m in solution_moves if m.startswith("tip"))
    spins = sum(1 for m in solution_moves if m.startswith("spin"))
    false_floor = _false_floor_passes(solution_slides)
    avg_recovery = (
        sum(recovery_extras) / len(recovery_extras) if recovery_extras else 0.0
    )

    # Simulated random player: uniform random moves, seeded, step-capped.
    rng = random.Random(RANDOM_SEED)
    move_names = list(MOVES)
    total_steps = 0
    capped = 0
    for _ in range(random_trials):
        state = s0
        steps = 0
        while steps < RANDOM_STEP_CAP:
            nxt, won, _ = transitions[state][rng.choice(move_names)]
            steps += 1
            if won:
                break
            state = nxt
        else:
            capped += 1
        total_steps += steps
    random_avg = total_steps / random_trials if (par > 0 and random_trials) else 0.0

    # --- Normalized components ---------------------------------------------
    length = par / (par + LENGTH_SATURATION) if par > 0 else 0.0

    deception_raw = tempting_wrong + COUNTERINTUITIVE_WEIGHT * counterintuitive_correct
    deception = deception_raw / (deception_raw + DECEPTION_SATURATION)

    forced_fraction = forced_states / par if par > 0 else 0.0
    narrowness = (
        FORCED_WEIGHT * forced_fraction
        + (1 - FORCED_WEIGHT) / (shortest_solutions ** 0.5)
        if par > 0
        else 0.0
    )

    concept_load = (
        TIPS_WEIGHT * min(tips / TIPS_CAP, 1.0)
        + FACES_WEIGHT * (len(front_faces) / 6.0)
        + FALSE_FLOOR_WEIGHT * min(false_floor / FALSE_FLOOR_CAP, 1.0)
        if par > 0
        else 0.0
    )

    recovery = avg_recovery / (avg_recovery + RECOVERY_SATURATION)

    components = {
        "length": length,
        "deception": deception,
        "narrowness": narrowness,
        "concept_load": concept_load,
        "recovery_cost": recovery,
    }
    score = 100.0 * sum(WEIGHTS[k] * components[k] for k in WEIGHTS)

    result.update(
        solvable=True,
        par=par,
        par_matches=(level.get("par") == par) if level.get("par") is not None else None,
        shortest_solutions=shortest_solutions,
        solution=solution_moves,
        solution_labels=[PLAYER_LABELS[m] for m in solution_moves],
        score=score,
        components=components,
        raw={
            "par": par,
            "shortest_solutions": shortest_solutions,
            "reachable_states": len(dist),
            "forced_states": forced_states,
            "tempting_wrong": tempting_wrong,
            "counterintuitive_correct": counterintuitive_correct,
            "tips": tips,
            "spins": spins,
            "distinct_front_faces": len(front_faces),
            "false_floor_passes": false_floor,
            "avg_recovery_cost": avg_recovery,
            "random_player_avg_moves": random_avg,
            "random_player_capped_trials": capped,
        },
    )
    return result


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def _print_report(results):
    for r in results:
        print("=" * 64)
        print(r["name"])
        if not r["solvable"]:
            print("  UNSOLVABLE (reachable states: %d)" % r["reachable_states"])
            continue
        declared = r["declared_par"]
        match = ""
        if declared is not None:
            match = "  declared par %d %s" % (
                declared,
                "OK" if r["par_matches"] else "MISMATCH!",
            )
        print("  par %d%s" % (r["par"], match))
        print("  solution: %s" % (", ".join(r["solution_labels"]) or "(initial drop)"))
        print("  difficulty score: %.1f / 100" % r["score"])
        for key in ("length", "deception", "narrowness", "concept_load", "recovery_cost"):
            print(
                "    %-14s %.3f  (weight %.2f)"
                % (key, r["components"][key], WEIGHTS[key])
            )
        raw = r["raw"]
        print(
            "  raw: shortest_solutions=%d reachable_states=%d forced=%d/%d "
            "tempting_wrong=%d counterintuitive=%d tips=%d spins=%d "
            "front_faces=%d false_floor_passes=%d avg_recovery=%.2f "
            "random_player_avg=%.1f (capped %d/%d)"
            % (
                raw["shortest_solutions"],
                raw["reachable_states"],
                raw["forced_states"],
                raw["par"],
                raw["tempting_wrong"],
                raw["counterintuitive_correct"],
                raw["tips"],
                raw["spins"],
                raw["distinct_front_faces"],
                raw["false_floor_passes"],
                raw["avg_recovery_cost"],
                raw["random_player_avg_moves"],
                raw["random_player_capped_trials"],
                RANDOM_TRIALS,
            )
        )


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Solve Marble Maze levels and score their difficulty."
    )
    parser.add_argument(
        "--index",
        default=None,
        help="path to index.html (default: ../index.html relative to this tool)",
    )
    parser.add_argument(
        "--level-json",
        default=None,
        help="analyse one ad-hoc level from a JSON file {name,start,goal,walls}",
    )
    parser.add_argument("--n", type=int, default=None, help="cube size override")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a report")
    args = parser.parse_args(argv)

    if args.level_json:
        with open(args.level_json, "r", encoding="utf-8") as fh:
            level = json.load(fh)
        n = args.n or level.get("n", 4)
        results = [analyze_level(level, n=n)]
    else:
        index_path = (
            Path(args.index)
            if args.index
            else Path(__file__).resolve().parent.parent / "index.html"
        )
        html = index_path.read_text(encoding="utf-8")
        n, levels = parse_levels(html)
        if args.n:
            n = args.n
        results = [analyze_level(level, n=n) for level in levels]

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        _print_report(results)

    bad = any(
        (not r["solvable"]) or (r["par_matches"] is False) for r in results
    )
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
