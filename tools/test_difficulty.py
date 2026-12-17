#!/usr/bin/env python3
"""Plain-assert tests for tools/difficulty.py and the shipped campaign.

Run from the repo root:  python3 tools/test_difficulty.py
Exits nonzero (AssertionError) on the first failure.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import difficulty

REPO = Path(__file__).resolve().parent.parent

EXPECTED_NAMES = [
    # Easy
    "First Tilt", "Sideways Rain", "Lane Change", "Glass Staircase",
    "The Long Way Down",
    # Medium
    "Pocket Change", "Wrong Lane", "False Floor", "Ceiling Fan",
    "Back Door",
    # Hard
    "Blind Spot", "Around the Corner", "The Shaft", "No Floor",
    "Event Horizon",
]
EXPECTED_TIERS = ["Easy"] * 5 + ["Medium"] * 5 + ["Hard"] * 5
EXPECTED_PARS = [3, 4, 2, 5, 4, 4, 6, 5, 7, 6, 6, 7, 9, 10, 10]
TIER_BANDS = {"Easy": (25.0, 45.0), "Medium": (45.0, 60.0), "Hard": (60.0, 75.0)}


def shipped_levels():
    html = (REPO / "index.html").read_text(encoding="utf-8")
    return difficulty.parse_levels(html)


def test_campaign_shape_and_pars():
    n, levels = shipped_levels()
    assert n == 4, n
    assert len(levels) == 15, len(levels)
    assert [lv["name"] for lv in levels] == EXPECTED_NAMES
    assert [lv["tier"] for lv in levels] == EXPECTED_TIERS
    for tier in ("Easy", "Medium", "Hard"):
        assert sum(1 for lv in levels if lv["tier"] == tier) == 5
    results = [difficulty.analyze_level(lv, n=n, random_trials=0)
               for lv in levels]
    assert all(r["solvable"] for r in results)
    assert [r["par"] for r in results] == EXPECTED_PARS, \
        [r["par"] for r in results]
    assert all(r["par_matches"] for r in results)
    return levels, results


def test_scores_in_tier_bands_and_gradual(levels, results):
    scores = [r["score"] for r in results]
    for lv, score in zip(levels, scores):
        lo, hi = TIER_BANDS[lv["tier"]]
        assert lo <= score <= hi, (lv["name"], lv["tier"], score)
        assert 0.0 <= score <= 100.0
    # Anchors keep their known scores.
    assert abs(scores[0] - 36.5) < 0.1, scores[0]    # First Tilt
    assert abs(scores[7] - 52.0) < 0.1, scores[7]    # False Floor
    assert abs(scores[11] - 63.6) < 0.1, scores[11]  # Around the Corner
    # Gradual staircase: strictly increasing, small even steps, including
    # across tier boundaries.  The largest step is into Around the Corner.
    deltas = [b - a for a, b in zip(scores, scores[1:])]
    assert all(0 < d <= 3.6 for d in deltas), deltas
    # Tier averages increase.
    avgs = [sum(scores[i:i + 5]) / 5 for i in (0, 5, 10)]
    assert avgs[0] < avgs[1] < avgs[2], avgs
    for r in results:
        assert set(r["components"]) == {
            "length", "deception", "narrowness", "concept_load",
            "recovery_cost",
        }
        assert all(0.0 <= v <= 1.0 for v in r["components"].values())


def test_every_hint_wins_in_par(levels, results):
    """Extract each hint's move line from index.html and replay it."""
    html = (REPO / "index.html").read_text(encoding="utf-8")
    n, _ = difficulty.parse_levels(html)
    # Pull the hint strings out of the LEVELS array in order.
    m = re.search(r"\bvar\s+LEVELS\s*=\s*\[", html)
    array_text = difficulty._balanced(html, m.end() - 1)
    chunks = difficulty._split_objects(array_text)
    assert len(chunks) == 15
    label_to_move = {v: k for k, v in difficulty.PLAYER_LABELS.items()}
    for lv, result, chunk in zip(levels, results, chunks):
        hint_m = re.search(r'hint\s*:\s*("(?:[^"\\]|\\.)*"(?:\s*\+\s*"(?:[^"\\]|\\.)*")*)',
                           chunk)
        assert hint_m, lv["name"]
        hint = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', hint_m.group(1)))
        labels = re.findall(r"<b>(Spin [⟳⟲]|Tip [▲▼◀▶])</b>", hint)
        assert len(labels) == result["par"], (lv["name"], labels)
        moves = [label_to_move[label] for label in labels]
        won, used = difficulty.replay(lv, moves, n=n)
        assert won and used == result["par"], (lv["name"], won, used)


def test_anchor_hint_lines(levels, results):
    # Level 1 hint: Spin ⟳, Tip ▼, Tip ▲
    won, used = difficulty.replay(
        levels[0], ["spin_cw", "tip_up", "tip_down"], n=4
    )
    assert won and used == 3, (won, used)
    assert results[0]["solution_labels"] == ["Spin ⟳", "Tip ▼", "Tip ▲"]

    # Around the Corner (Level 12) hint is a shortest solution.
    hint = [
        "spin_cw", "tip_up", "spin_cw", "spin_cw",
        "tip_up", "spin_cw", "tip_up",
    ]
    won, used = difficulty.replay(levels[11], hint, n=4)
    assert won and used == 7, (won, used)
    assert results[11]["solution"] == hint


def test_unsolvable_level_detected():
    # Goal walled in on all six sides: no slide can ever enter it.
    goal = [1, 1, 1]
    walls = [
        [0, 1, 1], [2, 1, 1],
        [1, 0, 1], [1, 2, 1],
        [1, 1, 0], [1, 1, 2],
    ]
    level = {"name": "Sealed", "start": [0, 3, 0], "goal": goal, "walls": walls}
    result = difficulty.analyze_level(level, n=4, random_trials=0)
    assert result["solvable"] is False
    assert result["par"] is None
    assert result["score"] is None


def test_trivial_level_scores_below_first_tilt(results):
    # Goal directly under the start: the free initial drop wins, par 0.
    trivial = {"name": "Trivial", "start": [0, 3, 0], "goal": [0, 0, 0], "walls": []}
    result = difficulty.analyze_level(trivial, n=4, random_trials=0)
    assert result["solvable"] is True
    assert result["par"] == 0
    assert result["score"] < results[0]["score"], (result["score"], results[0]["score"])


def test_player_labels_cover_all_moves():
    assert set(difficulty.PLAYER_LABELS) == set(difficulty.MOVES)
    assert difficulty.PLAYER_LABELS["tip_up"] == "Tip ▼"
    assert difficulty.PLAYER_LABELS["tip_down"] == "Tip ▲"
    assert difficulty.PLAYER_LABELS["tip_left"] == "Tip ▶"
    assert difficulty.PLAYER_LABELS["tip_right"] == "Tip ◀"


if __name__ == "__main__":
    levels, results = test_campaign_shape_and_pars()
    test_scores_in_tier_bands_and_gradual(levels, results)
    test_every_hint_wins_in_par(levels, results)
    test_anchor_hint_lines(levels, results)
    test_unsolvable_level_detected()
    test_trivial_level_scores_below_first_tilt(results)
    test_player_labels_cover_all_moves()
    print("all tests passed")
    print("scores:", ", ".join("%.1f" % r["score"] for r in results))
