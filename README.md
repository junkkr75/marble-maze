# Marble Maze — Tilt Cube

A Fez-inspired puzzle game: a 2D game with 3D mechanics. A marble sits inside a cube; rotate the cube in 90° increments and gravity changes with it — the marble rolls toward whichever face is now at the bottom, and the maze changes with the perspective.

**Play it:** https://junkkr75.github.io/marble-maze/

## How it works

- The cube interior is a true 3D voxel grid (4×4×4). The marble, walls, and goal all have x/y/z positions — depth is real, not just visual.
- Physics is 2D in the plane parallel to the front-facing face. The marble only collides with blocks in its own depth lane; a platform in another lane looks solid but won't catch it.
- Tipping the cube brings a new face to the front; spinning rotates gravity within the front face. A corridor pointing at you can become a shaft you fall through.

## Controls

All tip inputs use the same pull-the-cube mapping: input right = the front face follows right.

- **Touch:** swipe to tip, two-finger twist to spin
- **Mouse:** drag to tip
- **Keyboard:** arrow keys / WASD to tip, Q/E to spin, 1–9/0 to pick levels 1–10, [ ] for previous/next level
- On-screen tip pad and spin buttons work too

## Levels

Fifteen solver-verified levels in three difficulty tiers of five, ordered as a gradual staircase: difficulty scores (see below) climb from 36.5 to 72.2 in steps of about +2 to +3.5, including across tier boundaries. Each level's challenge — shown in the game as “Challenge: beat in N turns” — is the provable minimum number of moves, found by breadth-first search over every marble position × cube orientation. The three original hand-made levels anchor the campaign (Levels 1, 8 and 12); the other twelve were generated and selected against target scores by `tools/generate_levels.py`.

| # | Tier | Level | Challenge (beat in turns) | Difficulty |
|---|------|-------|-----|------------|
| 1 | Easy | First Tilt | 3 | 36.5 |
| 2 | Easy | Sideways Rain | 4 | 38.6 |
| 3 | Easy | Lane Change | 2 | 40.7 |
| 4 | Easy | Glass Staircase | 5 | 42.7 |
| 5 | Easy | The Long Way Down | 4 | 44.7 |
| 6 | Medium | Pocket Change | 4 | 47.2 |
| 7 | Medium | Wrong Lane | 6 | 49.5 |
| 8 | Medium | False Floor | 5 | 52.0 |
| 9 | Medium | Ceiling Fan | 7 | 54.7 |
| 10 | Medium | Back Door | 6 | 57.3 |
| 11 | Hard | Blind Spot | 6 | 60.2 |
| 12 | Hard | Around the Corner | 7 | 63.6 |
| 13 | Hard | The Shaft | 9 | 66.5 |
| 14 | Hard | No Floor | 10 | 69.3 |
| 15 | Hard | Event Horizon | 10 | 72.2 |

## Daily challenge

The menu drawer has a **Daily challenge**: one fresh cube per calendar date, generated deterministically in the browser from the date (same cube for everyone that day, no server) and verified solvable by an in-JS BFS solver before it is shown. Each Daily has 6–9 walls and a Challenge of 4–8 turns (the solver-proven minimum); the staged Hint reveals the solver's line. Solving it records your best moves and stars for the day (★★★ at or under the Challenge) and builds a day streak, all persisted in `localStorage`. The win card's **Share score** button shares the date, moves, Challenge, stars, streak, and game link via the native share sheet, falling back to copying the text to the clipboard.

## Solver and difficulty detector

`tools/difficulty.py` (Python 3, standard library only) parses the levels straight out of `index.html`, replays the exact game physics, and analyses each level:

```sh
python3 tools/difficulty.py            # per-level report
python3 tools/difficulty.py --json     # machine-readable output
python3 tools/difficulty.py --level-json my-level.json   # one ad-hoc level
python3 tools/test_difficulty.py       # run the tests
```

The solver is a breadth-first search over every marble position × cube orientation, so the challenge number is solver-proven: the first solution found is provably the shortest, and the tool flags any level whose declared challenge disagrees (or that is unsolvable) with a nonzero exit status.

On top of the solver, the difficulty detector scores each level 0–100 from five components, because the challenge number alone doesn't capture how hard a level *feels*:

- **Length** (30%) — the challenge number (minimum moves), on a saturating curve.
- **Deception** (25%) — tempting wrong moves that look like progress but aren't, plus correct moves that visibly move the marble *away* from the goal.
- **Narrowness** (20%) — how often only one move makes progress, and how few shortest solutions exist.
- **Concept load** (15%) — tips, distinct front faces, and false-floor passes the solution demands.
- **Recovery cost** (10%) — extra moves needed to get back on track after one wrong move.

Scores for all fifteen levels are in the table above; the anchors score First Tilt 36.5, False Floor 52.0, Around the Corner 63.6.

## Level generator

`tools/generate_levels.py` (Python 3, standard library only) builds the campaign: it rolls a seeded random pool of candidate layouts, scores each with the difficulty detector, hill-climbs mutations for any slot the pool can't hit closely, and selects one level per slot against a target-score staircase, with quality filters (solvable, challenge range per tier, at least one tip in the solution, deception required in Medium/Hard, no near-duplicates or rotated copies).

```sh
python3 tools/generate_levels.py            # candidate report + staircase table
python3 tools/generate_levels.py --json     # full LEVELS data as JSON
python3 tools/generate_levels.py --seed 7 --pool 20000
```

It is deterministic: the default seed and pool reproduce the shipped fifteen levels exactly. A run takes a couple of minutes, since every candidate gets a full BFS solve and difficulty analysis.

## Game feel and settings

The cube is juicy: synthesized WebAudio sounds (rotation whoosh, rolling ticks, a landing thock that deepens with fall distance, a win arpeggio — no audio files), haptic pulses on landing, marble squash-and-stretch with a height-aware drop shadow, a motion trail, landing dust, a glowing pulsing goal that catches the marble — a winning slide decelerates into the goal cup, the marble sinks and settles there with a glow flare, then the win card and its “Challenge met!” / “Beat the challenge!” badge appears. Effects never block play: landing dust fades in the background while you make the next move, and a move entered mid-animation is buffered and fires as soon as the cube settles.

The **⚙ Settings** menu (top right) toggles each of these individually — Sound, Haptics, Particles, Screen shake, Motion effects (trail & squash), and Visual effects (goal glow). Choices persist in `localStorage` and take effect immediately. If your system prefers reduced motion, shake/particles/motion effects start off; you can still turn them on.

## Tech

One self-contained `index.html`: HTML, CSS, vanilla JavaScript, Canvas 2D. No build step, no dependencies. Open the file in a browser or serve it from GitHub Pages.
