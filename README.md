# Marble³ — Tilt Cube Marble Maze

**Marble³ (Marble Cubed)** — formerly Marble Maze.

A Fez-inspired puzzle game: a 2D game with 3D mechanics. A marble sits inside a cube; rotate the cube in 90° increments and gravity changes with it — the marble rolls toward whichever face is now at the bottom, and the maze changes with the perspective.

**Play it:** https://marblecubed.vercel.app/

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

The menu drawer has a **Daily challenge**: one fresh cube per calendar date, generated deterministically in the browser from the date (same cube for everyone that day, no server) and verified solvable by an in-JS BFS solver before it is shown. Solving it records your best moves and stars for the day (★★★ at or under the Challenge) and builds a day streak, all persisted in `localStorage`. The win card's **Share score** button shares the date, difficulty, moves, Challenge, stars, streak, and game link via the native share sheet, falling back to copying the text to the clipboard. (The URL lives only in the shared text — `navigator.share` is called without a `url` parameter, because WhatsApp appends it and the link showed up twice.)

**Difficulty is random and evenly distributed.** Each day first draws a *target difficulty* uniformly across the full campaign range (35–75 on the detector scale below), then hundreds of seeded candidate cubes are scored with the difficulty detector and the one closest to the target is shown. So some days are Easy and some are Expert, with every band equally likely over time — Daily difficulty does not cluster around Medium. The difficulty label and score (Easy < 45, Medium < 55, Hard < 65, Expert ≥ 65) are shown in the drawer, the HUD, the win card, and the share text.

**Archive.** “Past dailies” in the drawer lists the previous 30 days with each day's difficulty, Challenge, and your solved/best/stars; tap one to play it. Archive solves update that day's best only — they never affect your streak. Generated days are cached in `localStorage` (`marble-maze-daily-cache`) so the archive opens fast; the cache is versioned with the generator and stale entries regenerate deterministically.

### Daily challenge (canonical algorithm)

The web version is the canonical spec: any other implementation (e.g. the in-app version) must reproduce this exactly to produce the same board for the same date. The reference implementation is the `DAILY-CORE` block in `index.html`.

1. **Date key**: local calendar date as `YYYY-MM-DD`.
2. **Seed**: FNV-1a 32-bit hash of the string `"marble-cubed-daily:v2:" + dateKey` (offset basis `2166136261`, prime `16777619`, `Math.imul` arithmetic), finished with a murmur3-style avalanche finalizer (fmix32): `h ^= h>>>16; h = imul(h, 2246822507); h ^= h>>>13; h = imul(h, 3266489909); h ^= h>>>16`. The finalizer decorrelates sequential dates.
3. **RNG**: mulberry32 seeded with that hash — state `a` starts at the seed; each draw: `a = (a + 0x6D2B79F5) >>> 0; t = a; t = imul(t ^ (t>>>15), t | 1); t ^= t + imul(t ^ (t>>>7), t | 61); return ((t ^ (t>>>14)) >>> 0) / 4294967296`.
4. **Draw 1 — target difficulty**: `target = 35 + 40 * rand()`, uniform on [35, 75).
5. **Candidates** are drawn from the same RNG stream, in this exact order per attempt (cells are indexed `idx = x + 4*y + 16*z`):
   - `wallCount = 4 + floor(rand() * 8)` (4–11 walls)
   - `startIdx = floor(rand() * 64)`
   - `goalIdx = floor(rand() * 64)`, redrawn (one draw each) while `goalIdx == startIdx` or Manhattan distance(start, goal) < 3
   - walls: partial Fisher–Yates over the 62 remaining cell indices in ascending order — for `i = 0..wallCount-1`: `j = i + floor(rand() * (62 - i))`, swap positions `i` and `j`; the walls are the first `wallCount` entries, in that order.
6. **Scoring**: each candidate is analysed with the difficulty detector ported from `tools/difficulty.py` (`analyzeDaily` in `index.html`): exact game physics (free initial drop, slide along gravity in the marble's depth lane, win by passing through the goal), BFS over marble cell × 24 orientations, and the same five components and weights (length 0.30, deception 0.25, narrowness 0.20, concept load 0.15, recovery cost 0.10; same saturating curves and caps — see `tools/difficulty.py`). The port reproduces all 15 campaign scores and solutions exactly. Tie-breaks that affect the score, because metrics are measured along the reported solution: moves are tried in the order `spin_cw, spin_ccw, tip_right, tip_left, tip_up, tip_down`; BFS parents are set on first discovery; the reported solution ends at the first state in BFS discovery order at distance `par - 1` that has a winning move, using its first winning move in move order.
7. **Quality filters**: a candidate is *accepted* only if it is solvable with Challenge (`par`, the BFS-proven minimum) between 3 and 10 turns, at least 80 reachable states, at least one tip and at least one spin in the reported solution, and no three identical consecutive solution moves.
8. **Selection**: keep the accepted candidate minimizing `|score - target|`; a strictly smaller difference replaces the current best (first candidate wins ties). Stop early once the best difference is ≤ 0.75; otherwise stop after 1200 accepted candidates or 20000 attempts, whichever comes first. (Hard targets simply search more candidates.) If no candidate were ever accepted — practically unreachable — the Daily falls back to campaign Level 8 (False Floor, difficulty 52.0).
9. **Derived fields**: `par` is the Challenge; the staged Hint reveals the reported solution in player language (Spin ⟳/⟲, Tip ▲▼◀▶); the difficulty score is displayed to one decimal with its label (Easy < 45, Medium < 55, Hard < 65, Expert ≥ 65).

Verified over all 365 dates of 2026: every Daily is deterministic (regeneration identical), solvable, its hint replays to a win in exactly the Challenge number of moves, and scores are roughly uniform across the range (5-point bins from 35 to 75: see the commit message / test output; mean absolute distance from the day's target under 1 point).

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

One self-contained `index.html`: HTML, CSS, vanilla JavaScript, Canvas 2D. No build step, no dependencies. Open the file in a browser or serve it from GitHub Pages. Social previews use `og-image.png` (1200×630, generated by `tools/make_og_image.py`) via Open Graph / Twitter Card meta tags.

## Release safety

The public link (https://marblecubed.vercel.app/) is being shared, so new versions must not break what players and shared posts already depend on. Before every push:

```sh
python3 tools/release_check.py
```

The gate freezes the contracts that matter: canonical/share/OG URLs and the preview image, the single-link share text, core controls and DOM ids, every existing `localStorage` key (progress, streaks, settings, tutorial — renaming one wipes returning players), JavaScript syntax, all 15 campaign levels solver-verified, Daily golden vectors (five frozen dates, including 2026-12-17, plus a month of boards replayed through the physics solver) so a refactor cannot silently change a date's cube, difficulty, Challenge, or hint, and Daily streak behavior tested against a record written by the current version — a new version must never remove or alter a player's streak: archive solves and same-day replays don't move it, a streak ending yesterday stays alive today, and restarting after a gap keeps the best streak and history. GitHub Actions runs the same gate on every push and pull request (`.github/workflows/release-check.yml`), but Vercel deploys `main` immediately — so the local run before pushing is the real gate, and CI is the safety net.

Release order: build and test the in-app version first, run the gate, push only after approval, then verify the live URL and `og-image.png` after deploy. If a deploy ever does break, roll back to the previous Vercel deployment (or revert the commit) before debugging forward. Intentional changes to a frozen contract — Daily algorithm/seed, storage keys, canonical URL, campaign pars — need an explicit decision and a matching `tools/release_check.py` update in the same commit.
