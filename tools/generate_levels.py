#!/usr/bin/env python3
"""Generate the Marble Maze campaign: 3 difficulty tiers x 5 levels.

The campaign is a gradual staircase, not just three bands.  Each of the 15
slots has a target difficulty score (see SLOTS below): Level 1 is the
anchor "First Tilt" at 36.5 and the targets climb in small, fairly even
steps (+2 to +3.5) to the low 70s at Level 15, with the other two anchor
levels, "False Floor" (52.0, slot 8) and "Around the Corner" (63.6,
slot 12), sitting naturally on the staircase.  Tier bands still hold:
Easy slots score 25-45, Medium 45-60, Hard 60-75.

How it works
------------
1. Roll a seeded random pool of candidate layouts (distinct start/goal,
   5-9 walls, none on start/goal) and score every candidate with the
   difficulty detector in difficulty.py (random-player simulation off).
2. For any slot whose best pool candidate is still far from its target
   score, hill-climb: mutate the best candidates (move/add/remove a wall,
   move the start or goal) and keep mutations that get closer to the
   target while passing the slot's quality filters.
3. Select one level per slot, greedily in campaign order, minimizing
   distance to the target score plus diversity penalties (wall-set
   overlap with already-selected levels, repeated par within a tier,
   identical start/goal, rotated copies of an existing level).

Quality filters per slot: solvable; par in the tier's range (Easy 2-5,
Medium 4-7, Hard 6-10); score inside the tier band; at least one tip in a
shortest solution (the depth mechanic must matter; Hard requires two);
Medium/Hard require deception (a tempting wrong move or a
counterintuitive correct move); shortest-solution count capped so Hard
levels are not trivially many-ways; reachable state space not degenerate.

Deterministic: the same --seed and --pool reproduce the shipped set
exactly.  Names, tags and hint idea-lines are assigned per slot below;
the hint move line is the solver's shortest solution in player language.

Usage
-----
    python3 tools/generate_levels.py            # candidate report + table
    python3 tools/generate_levels.py --json     # full LEVELS data as JSON
    python3 tools/generate_levels.py --seed 7 --pool 20000

Runtime is roughly a minute or two at the default pool size: every
candidate gets a full BFS solve + difficulty analysis.
"""

import argparse
import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import difficulty

N = 4
CELLS = [(x, y, z) for x in range(N) for y in range(N) for z in range(N)]

DEFAULT_SEED = 20261217
DEFAULT_POOL = 14000
HILL_CLIMB_BUDGET = 3000      # mutations per needy slot
HILL_CLIMB_TRIGGER = 1.0      # climb if best pool candidate is this far off

# --------------------------------------------------------------------------
# Campaign slots: the gradual staircase.
#
# target = desired difficulty score.  Steps between consecutive targets
# are +2.1 .. +3.5, including across tier boundaries; the early steps are
# a little smaller because Easy must stay under 45 with First Tilt (36.5)
# as Level 1.  Anchors are the three hand-made levels, kept verbatim.
# --------------------------------------------------------------------------

ANCHORS = {
    "First Tilt": {
        "name": "First Tilt",
        "tag": "a marble in a glass cube",
        "tier": "Easy",
        "par": 3,
        "start": [0, 3, 0],
        "goal": [3, 0, 3],
        "walls": [
            [1, 2, 1], [2, 1, 2], [0, 2, 3], [1, 3, 2],
            [2, 3, 1], [3, 2, 3], [3, 0, 0], [0, 0, 3],
        ],
        "hint": "A clean line through this level: let the marble drop, <b>Spin ⟳</b> so it "
                "rolls along the floor, <b>Tip ▼</b> so the depth corridor becomes a "
                "downhill run, then <b>Tip ▲</b> to drop it onto the goal.",
    },
    "False Floor": {
        "name": "False Floor",
        "tag": "that platform is not in your lane",
        "tier": "Medium",
        "par": 5,
        "start": [1, 3, 1],
        "goal": [0, 3, 3],
        "walls": [
            [1, 2, 2], [3, 0, 3], [0, 2, 3],
            [1, 3, 3], [0, 2, 1], [0, 3, 1],
        ],
        "hint": "Watch the opening drop: the block that looks like a platform under the "
                "marble sits in the <b>front lane</b>, so the marble falls straight past it. "
                "The line: <b>Spin ⟳</b> to roll along the floor, <b>Tip ▼</b> to run down the "
                "depth corridor, <b>Tip ▼</b> again to run along the new lane, <b>Spin ⟳</b> to "
                "climb the side column, then <b>Tip ▲</b> to drop through the shaft onto the goal.",
    },
    "Around the Corner": {
        "name": "Around the Corner",
        "tag": "the goal hides in a walled pocket",
        "tier": "Hard",
        "par": 7,
        "start": [0, 3, 0],
        "goal": [1, 1, 3],
        "walls": [
            [2, 1, 3], [1, 0, 3], [1, 2, 3],
            [3, 3, 0], [0, 3, 1], [1, 0, 1],
        ],
        "hint": "The goal sits in a pocket walled on every side but one — the only way in "
                "is along the <b>depth corridor</b> behind it, so take the long way around: "
                "<b>Spin ⟳</b> along the bottom, <b>Tip ▼</b> down the depth corridor, "
                "<b>Spin ⟳</b> to climb the far column, <b>Spin ⟳</b> again across the top, "
                "<b>Tip ▼</b> along the top edge, <b>Spin ⟳</b> to drop down the near column, "
                "then <b>Tip ▼</b> through the corridor into the pocket.",
    },
}

# name/tag/hint_idea are assigned per slot; anchor slots reuse ANCHORS.
SLOTS = [
    # --- Easy (25-45) -----------------------------------------------------
    dict(tier="Easy", target=36.5, par_range=(2, 5), anchor="First Tilt"),
    dict(tier="Easy", target=38.6, par_range=(2, 5), name="Sideways Rain",
         tag="gravity, but make it sideways",
         hint_idea="Rain falls sideways here — spin the cube and let the wall become the floor."),
    dict(tier="Easy", target=40.7, par_range=(2, 5), name="Lane Change",
         tag="depth is a place, not a picture",
         hint_idea="Trust the highlighted lane, not the picture: only blocks in your slice can catch you."),
    dict(tier="Easy", target=42.8, par_range=(3, 5), name="Glass Staircase",
         tag="every floor is a wall in waiting",
         hint_idea="Each landing is a wall waiting for its turn — tip the cube and climb the staircase."),
    dict(tier="Easy", target=44.7, par_range=(3, 5), name="The Long Way Down",
         tag="down is a direction you choose",
         hint_idea="Down is whichever face you put at the bottom. Choose it twice and the goal comes to you."),
    # --- Medium (45-60) ---------------------------------------------------
    dict(tier="Medium", target=47.2, par_range=(4, 7), name="Pocket Change",
         tag="small cube, loose change",
         hint_idea="The goal rattles around the pocket — roll past it once to learn where it hides."),
    dict(tier="Medium", target=49.6, par_range=(4, 7), name="Wrong Lane",
         tag="that ledge belongs to someone else",
         hint_idea="That inviting ledge is in another lane. Fall past it on purpose."),
    dict(tier="Medium", target=52.0, par_range=(4, 7), anchor="False Floor"),
    dict(tier="Medium", target=54.7, par_range=(4, 7), name="Ceiling Fan",
         tag="spin first, fall later",
         hint_idea="Spin before you fall: the ceiling makes a better floor than the floor does."),
    dict(tier="Medium", target=57.3, par_range=(5, 7), name="Back Door",
         tag="the entrance is behind you",
         hint_idea="There is no front entrance. Tip the cube until the back door is underneath you."),
    # --- Hard (60-75) -----------------------------------------------------
    dict(tier="Hard", target=60.2, par_range=(6, 10), name="Blind Spot",
         tag="fall where the goal can't see you",
         hint_idea="The direct fall is a trap. Drop into the goal's blind spot and approach along depth."),
    dict(tier="Hard", target=63.6, par_range=(6, 10), anchor="Around the Corner"),
    dict(tier="Hard", target=66.5, par_range=(6, 10), name="The Shaft",
         tag="one corridor, six directions",
         hint_idea="One corridor, six directions: the shaft only points at the goal after the right tips."),
    dict(tier="Hard", target=69.3, par_range=(7, 10), name="No Floor",
         tag="every landing is temporary",
         hint_idea="No landing here is permanent. Plan two falls ahead, not one."),
    dict(tier="Hard", target=72.1, par_range=(7, 10), name="Event Horizon",
         tag="the goal pulls, the cube lies",
         hint_idea="Everything that looks like progress is the cube lying. Move away to get closer."),
]

TIER_BANDS = {"Easy": (25.0, 45.0), "Medium": (45.0, 60.0), "Hard": (60.0, 75.0)}
MAX_SHORTEST = {"Easy": 30, "Medium": 20, "Hard": 12}
MIN_TIPS = {"Easy": 1, "Medium": 1, "Hard": 2}
MIN_FRONT_FACES = {"Easy": 2, "Medium": 3, "Hard": 3}
MIN_REACHABLE = 120


# --------------------------------------------------------------------------
# Candidate handling
# --------------------------------------------------------------------------

def random_candidate(rng):
    start, goal = rng.sample(CELLS, 2)
    walls = rng.sample(
        [c for c in CELLS if c != start and c != goal], rng.randint(5, 9)
    )
    return {
        "name": "(candidate)",
        "start": list(start),
        "goal": list(goal),
        "walls": [list(w) for w in walls],
    }


def passes_filters(slot, result):
    """Quality filters for one slot (score band handled by the caller)."""
    if not result["solvable"]:
        return False
    lo, hi = slot["par_range"]
    if not lo <= result["par"] <= hi:
        return False
    raw = result["raw"]
    if raw["tips"] < MIN_TIPS[slot["tier"]]:
        return False
    if raw["distinct_front_faces"] < MIN_FRONT_FACES[slot["tier"]]:
        return False
    if slot["tier"] in ("Medium", "Hard"):
        if raw["tempting_wrong"] < 1 and raw["counterintuitive_correct"] < 1:
            return False
    if raw["shortest_solutions"] > MAX_SHORTEST[slot["tier"]]:
        return False
    if raw["reachable_states"] < MIN_REACHABLE:
        return False
    return True


def in_band(slot, score):
    lo, hi = TIER_BANDS[slot["tier"]]
    # Easy's top edge and Medium/Hard's bottom edges are shared boundaries;
    # keep generated levels strictly inside their own tier.
    if slot["tier"] == "Easy":
        return lo <= score <= hi
    return lo < score <= hi


def _rotations():
    """The 24 rotation matrices of the cube, as axis permutations with signs."""
    mats = []
    import itertools

    for perm in itertools.permutations(range(3)):
        for signs in itertools.product((1, -1), repeat=3):
            # determinant +1 <=> proper rotation
            inv = sum(
                1 for i in range(3) for j in range(i + 1, 3) if perm[i] > perm[j]
            )
            det = ((-1) ** inv) * signs[0] * signs[1] * signs[2]
            if det == 1:
                mats.append((perm, signs))
    return mats


ROTATIONS = _rotations()


def canonical_signature(level):
    """Rotation-invariant signature: two levels that are the same layout
    turned in space share a signature and count as duplicates."""
    def rotate(cell, perm, signs):
        out = [0, 0, 0]
        for i in range(3):
            v = signs[i] * (cell[perm[i]] - (N - 1) / 2)
            out[i] = round(v + (N - 1) / 2)
        return tuple(out)

    signatures = []
    for perm, signs in ROTATIONS:
        signatures.append((
            rotate(level["start"], perm, signs),
            rotate(level["goal"], perm, signs),
            tuple(sorted(rotate(w, perm, signs) for w in level["walls"])),
        ))
    return min(signatures)


def wall_jaccard(a, b):
    wa = {tuple(w) for w in a["walls"]}
    wb = {tuple(w) for w in b["walls"]}
    return len(wa & wb) / len(wa | wb) if wa | wb else 0.0


def selection_cost(slot, cand, selected):
    """Lower is better: target distance + diversity penalties."""
    level, result = cand["level"], cand["result"]
    cost = 2.0 * abs(result["score"] - slot["target"])
    sig = cand["signature"]
    for other in selected:
        if sig == other["signature"]:
            return float("inf")  # rotated copy of an existing level
        j = wall_jaccard(level, other["level"])
        if j > 0.45:
            cost += (j - 0.45) * 6.0
        if level["start"] == other["level"]["start"] and \
                level["goal"] == other["level"]["goal"]:
            cost += 2.0
        if other["slot"]["tier"] == slot["tier"] and \
                other["result"]["par"] == result["par"]:
            cost += 0.35  # vary par within a tier
    if slot["tier"] == "Hard":
        cost += 0.15 * math.log2(max(1, result["raw"]["shortest_solutions"]))
    return cost


# --------------------------------------------------------------------------
# Hill climbing for slots the random pool cannot hit closely
# --------------------------------------------------------------------------

def mutate(rng, level):
    level = {
        "name": "(candidate)",
        "start": list(level["start"]),
        "goal": list(level["goal"]),
        "walls": [list(w) for w in level["walls"]],
    }
    walls = {tuple(w) for w in level["walls"]}
    occupied = walls | {tuple(level["start"]), tuple(level["goal"])}
    empty = [c for c in CELLS if c not in occupied]
    action = rng.choice(
        ["move_wall", "move_wall", "move_wall", "add_wall", "remove_wall",
         "move_goal", "move_start"]
    )
    if action == "move_wall" and walls and empty:
        walls.remove(rng.choice(sorted(walls)))
        walls.add(rng.choice(empty))
    elif action == "add_wall" and empty and len(walls) < 10:
        walls.add(rng.choice(empty))
    elif action == "remove_wall" and len(walls) > 5:
        walls.remove(rng.choice(sorted(walls)))
    elif action == "move_goal" and empty:
        level["goal"] = list(rng.choice(empty))
    elif action == "move_start" and empty:
        level["start"] = list(rng.choice(empty))
    level["walls"] = [list(w) for w in sorted(walls)]
    return level


def hill_climb(rng, slot, seeds, budget, counter):
    """Mutate seed candidates toward the slot target.  Returns new
    candidates (level+result) that pass the slot filters and band."""
    found = []
    # Objective for climbing: distance to target, with a penalty for
    # failing filters so the walk can cross invalid regions.
    def objective(result):
        if not result["solvable"]:
            return 100.0
        dist = abs(result["score"] - slot["target"])
        if not passes_filters(slot, result):
            dist += 5.0
        if not in_band(slot, result["score"]):
            dist += 5.0
        return dist

    for seed in seeds:
        current_level = seed["level"]
        current_obj = objective(seed["result"])
        for _ in range(budget // max(1, len(seeds))):
            level = mutate(rng, current_level)
            result = difficulty.analyze_level(level, n=N, random_trials=0)
            counter[0] += 1
            obj = objective(result)
            if obj <= current_obj:
                current_level, current_obj = level, obj
                if passes_filters(slot, result) and in_band(slot, result["score"]):
                    found.append({"level": level, "result": result})
    return found


# --------------------------------------------------------------------------
# Generation driver
# --------------------------------------------------------------------------

def generate(seed=DEFAULT_SEED, pool_size=DEFAULT_POOL, log=print):
    rng = random.Random(seed)
    counter = [0]  # candidates evaluated

    # Anchors are pre-selected; analyze them for diversity comparisons.
    selected = []
    for slot in SLOTS:
        if "anchor" in slot:
            level = ANCHORS[slot["anchor"]]
            result = difficulty.analyze_level(level, n=N, random_trials=0)
            counter[0] += 1
            selected.append({
                "slot": slot, "level": level, "result": result,
                "signature": canonical_signature(level), "anchor": True,
            })

    # Phase 1: random pool.
    pool = []
    for _ in range(pool_size):
        level = random_candidate(rng)
        result = difficulty.analyze_level(level, n=N, random_trials=0)
        counter[0] += 1
        if result["solvable"]:
            pool.append({"level": level, "result": result})
    log("pool: %d candidates evaluated, %d solvable" % (pool_size, len(pool)))

    # Phase 2: hill-climb slots the pool cannot hit closely.
    for slot in SLOTS:
        if "anchor" in slot:
            continue
        passing = [
            c for c in pool
            if in_band(slot, c["result"]["score"])
            and passes_filters(slot, c["result"])
        ]
        passing.sort(key=lambda c: abs(c["result"]["score"] - slot["target"]))
        best = abs(passing[0]["result"]["score"] - slot["target"]) if passing else 99
        if best > HILL_CLIMB_TRIGGER:
            seeds = passing[:5] or sorted(
                pool, key=lambda c: abs(c["result"]["score"] - slot["target"])
            )[:5]
            before = counter[0]
            found = hill_climb(rng, slot, seeds, HILL_CLIMB_BUDGET, counter)
            pool.extend(found)
            log("hill-climb %s (target %.1f): best pool distance %.2f, "
                "%d mutations, %d passing found"
                % (slot["name"], slot["target"], best,
                   counter[0] - before, len(found)))

    # Phase 3: greedy selection in campaign order.
    chosen = {}  # slot index -> candidate
    for entry in selected:
        chosen[SLOTS.index(entry["slot"])] = entry
    for idx, slot in enumerate(SLOTS):
        if "anchor" in slot:
            continue
        passing = [
            c for c in pool
            if in_band(slot, c["result"]["score"])
            and passes_filters(slot, c["result"])
        ]
        for cand in passing:
            if "signature" not in cand:
                cand["signature"] = canonical_signature(cand["level"])
        passing = [c for c in passing
                   if selection_cost(slot, c, selected) != float("inf")]
        if not passing:
            raise RuntimeError("no candidate passes filters for slot %r" % slot["name"])
        passing.sort(key=lambda c: selection_cost(slot, c, selected))
        best = passing[0]
        entry = {
            "slot": slot, "level": best["level"], "result": best["result"],
            "signature": best["signature"], "anchor": False,
        }
        chosen[idx] = entry
        selected.append(entry)

    # Assemble final LEVELS entries in campaign order.
    levels = []
    report = []
    for idx, slot in enumerate(SLOTS):
        entry = chosen[idx]
        result = entry["result"]
        if entry["anchor"]:
            level = dict(ANCHORS[slot["anchor"]])
        else:
            moves = ", ".join(
                "<b>%s</b>" % label for label in result["solution_labels"]
            )
            level = {
                "name": slot["name"],
                "tag": slot["tag"],
                "tier": slot["tier"],
                "par": result["par"],
                "start": entry["level"]["start"],
                "goal": entry["level"]["goal"],
                "walls": sorted(entry["level"]["walls"]),
                "hint": slot["hint_idea"] + " The line: " + moves + ".",
            }
        levels.append(level)
        report.append({
            "index": idx + 1,
            "tier": slot["tier"],
            "name": level["name"],
            "target": slot["target"],
            "score": result["score"],
            "par": result["par"],
            "raw": result["raw"],
            "components": result["components"],
            "solution_labels": result["solution_labels"],
        })
    return levels, report, counter[0]


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate the 15-level Marble Maze campaign (3 tiers x 5)."
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--pool", type=int, default=DEFAULT_POOL,
                        help="random candidates to evaluate (default %(default)s)")
    parser.add_argument("--json", action="store_true",
                        help="print the full LEVELS data as JSON")
    args = parser.parse_args(argv)

    log = (lambda *a: print(*a, file=sys.stderr)) if args.json else print
    levels, report, evaluated = generate(
        seed=args.seed, pool_size=args.pool, log=log
    )

    if args.json:
        print(json.dumps(levels, indent=2, ensure_ascii=False))
        return 0

    print("\ncandidates evaluated: %d (seed %d, pool %d)"
          % (evaluated, args.seed, args.pool))
    print("\n%-4s %-7s %-20s %5s %6s %6s %6s  %s"
          % ("#", "tier", "name", "par", "target", "score", "delta",
             "tips/tempt/counter/sols"))
    prev = None
    max_jump = 0.0
    for row in report:
        delta = row["score"] - prev if prev is not None else 0.0
        if prev is not None:
            max_jump = max(max_jump, delta)
        prev = row["score"]
        raw = row["raw"]
        print("%-4d %-7s %-20s %5d %6.1f %6.1f %+6.1f  %d/%d/%d/%d"
              % (row["index"], row["tier"], row["name"], row["par"],
                 row["target"], row["score"], delta, raw["tips"],
                 raw["tempting_wrong"], raw["counterintuitive_correct"],
                 raw["shortest_solutions"]))
    print("\nmax consecutive jump: +%.1f" % max_jump)
    return 0


if __name__ == "__main__":
    sys.exit(main())
