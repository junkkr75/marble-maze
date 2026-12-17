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
- **Keyboard:** arrow keys / WASD to tip, 1/2/3 to pick a level
- On-screen tip pad and spin buttons work too

## Levels

Three solver-verified levels — par is the provable minimum, found by breadth-first search over every marble position × cube orientation:

1. **First Tilt** — par 3
2. **False Floor** — par 5 (the depth-lane trick)
3. **Around the Corner** — par 7

## Solver and difficulty detector

`tools/difficulty.py` (Python 3, standard library only) parses the levels straight out of `index.html`, replays the exact game physics, and analyses each level:

```sh
python3 tools/difficulty.py            # per-level report
python3 tools/difficulty.py --json     # machine-readable output
python3 tools/difficulty.py --level-json my-level.json   # one ad-hoc level
python3 tools/test_difficulty.py       # run the tests
```

The solver is a breadth-first search over every marble position × cube orientation, so par is solver-proven: the first solution found is provably the shortest, and the tool flags any level whose declared par disagrees (or that is unsolvable) with a nonzero exit status.

On top of the solver, the difficulty detector scores each level 0–100 from five components, because par alone doesn't capture how hard a level *feels*:

- **Length** (30%) — par, on a saturating curve.
- **Deception** (25%) — tempting wrong moves that look like progress but aren't, plus correct moves that visibly move the marble *away* from the goal.
- **Narrowness** (20%) — how often only one move makes progress, and how few shortest solutions exist.
- **Concept load** (15%) — tips, distinct front faces, and false-floor passes the solution demands.
- **Recovery cost** (10%) — extra moves needed to get back on track after one wrong move.

Current scores: First Tilt 36.5, False Floor 52.0, Around the Corner 63.6.

## Tech

One self-contained `index.html`: HTML, CSS, vanilla JavaScript, Canvas 2D. No build step, no dependencies. Open the file in a browser or serve it from GitHub Pages.
