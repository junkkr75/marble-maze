#!/usr/bin/env python3
"""Plain-assert tests for tools/difficulty.py.

Run from the repo root:  python3 tools/test_difficulty.py
Exits nonzero (AssertionError) on the first failure.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import difficulty

REPO = Path(__file__).resolve().parent.parent


def shipped_levels():
    html = (REPO / "index.html").read_text(encoding="utf-8")
    return difficulty.parse_levels(html)


def test_shipped_levels_solve_with_declared_pars():
    n, levels = shipped_levels()
    assert n == 4, n
    assert [lv["name"] for lv in levels] == [
        "First Tilt",
        "False Floor",
        "Around the Corner",
    ]
    results = [difficulty.analyze_level(lv, n=n) for lv in levels]
    assert [r["solvable"] for r in results] == [True, True, True]
    assert [r["par"] for r in results] == [3, 5, 7], [r["par"] for r in results]
    assert all(r["par_matches"] for r in results)
    return levels, results


def test_scores_strictly_increasing(results):
    scores = [r["score"] for r in results]
    assert scores[0] < scores[1] < scores[2], scores
    for r in results:
        assert 0.0 <= r["score"] <= 100.0
        assert set(r["components"]) == {
            "length",
            "deception",
            "narrowness",
            "concept_load",
            "recovery_cost",
        }
        assert all(0.0 <= v <= 1.0 for v in r["components"].values())


def test_hint_lines_are_shortest_solutions(levels, results):
    # Level 1 hint: Spin ⟳, Tip ▼, Tip ▲
    won, used = difficulty.replay(
        levels[0], ["spin_cw", "tip_up", "tip_down"], n=4
    )
    assert won and used == 3, (won, used)
    assert results[0]["solution_labels"] == ["Spin ⟳", "Tip ▼", "Tip ▲"]

    # Level 3 hint: Spin ⟳, Tip ▼, Spin ⟳, Spin ⟳, Tip ▼, Spin ⟳, Tip ▼
    hint = [
        "spin_cw", "tip_up", "spin_cw", "spin_cw",
        "tip_up", "spin_cw", "tip_up",
    ]
    won, used = difficulty.replay(levels[2], hint, n=4)
    assert won and used == 7, (won, used)
    assert results[2]["solution"] == hint


def test_unsolvable_level_detected():
    # Goal walled in on all six sides: no slide can ever enter it.
    goal = [1, 1, 1]
    walls = [
        [0, 1, 1], [2, 1, 1],
        [1, 0, 1], [1, 2, 1],
        [1, 1, 0], [1, 1, 2],
    ]
    level = {"name": "Sealed", "start": [0, 3, 0], "goal": goal, "walls": walls}
    result = difficulty.analyze_level(level, n=4)
    assert result["solvable"] is False
    assert result["par"] is None
    assert result["score"] is None


def test_trivial_level_scores_below_first_tilt(results):
    # Goal directly under the start: the free initial drop wins, par 0.
    trivial = {"name": "Trivial", "start": [0, 3, 0], "goal": [0, 0, 0], "walls": []}
    result = difficulty.analyze_level(trivial, n=4)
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
    levels, results = test_shipped_levels_solve_with_declared_pars()
    test_scores_strictly_increasing(results)
    test_hint_lines_are_shortest_solutions(levels, results)
    test_unsolvable_level_detected()
    test_trivial_level_scores_below_first_tilt(results)
    test_player_labels_cover_all_moves()
    print("all tests passed")
    print("scores:", ", ".join("%.1f" % r["score"] for r in results))
