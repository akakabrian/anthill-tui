# anthill-tui
> Inspired by SimAnt (1991, Maxis). Trademarks belong to their respective owners. Unaffiliated fan project.


Terminal port of SimAnt (Maxis, 1991) — ant colony simulator in your shell.

Clean-room reimplementation. No original source consulted.

## Features

- **Two views**: close-up ant control (40×20 window) and colony strategic overview (80×40)
- **Four castes**: worker (forage/dig), soldier (fight), breeder (lay eggs), queen
- **Pheromone trails**: workers deposit trails, others follow strong trails
- **Two competing colonies**: black (player) vs red (AI)
- **House invasion mode**: triggers when colony grows large — avoid spider, reach pantry
- **Win**: wipe the red colony OR retrieve 5 pantry crumbs from the house

## Install

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

## Run

```bash
make run
# or with a seed:
python3 simant.py --seed 42
```

## Keys

| Key              | Action                          |
|------------------|---------------------------------|
| wasd / arrows    | move player ant                 |
| x                | dig adjacent cell (workers)     |
| f                | fight nearest enemy ant         |
| v                | toggle close-up / colony view   |
| c                | set caste production order      |
| p                | pause / unpause                 |
| r                | restart                         |
| ?                | help                            |
| q                | quit                            |

## Test

```bash
make test
make perf
```

## Glyphs

| Glyph | Meaning               |
|-------|-----------------------|
| `Q`   | Queen                 |
| `a`   | Worker                |
| `A`   | Soldier               |
| `b`   | Breeder               |
| `e`   | Egg                   |
| `l`   | Larva                 |
| `s`   | Seed (food)           |
| `c`   | Crumb (house food)    |
| `*`   | Debris (dead ant)     |
| `·`   | Pheromone trail       |
| `░▒`  | Packed dirt           |
| `.,`  | Surface               |
| `♣^`  | Grass                 |
| `▤▥`  | Pantry                |
| `█▓`  | Wall (house mode)     |

Black colony = dark gray glyphs. Red colony = red glyphs. Player ant highlighted in yellow.

## Architecture

See `DECISIONS.md` for full design rationale.

- `anthill_tui/sim.py` — pure-Python engine (world, ants, pheromones, BFS AI)
- `anthill_tui/app.py` — Textual TUI (CloseupView, ColonyView, StatusPanel)
- `anthill_tui/tiles.py` — glyph/style tables with 2-glyph terrain patterns
- `anthill_tui/screens.py` — modal screens (Help, Caste, ConfirmQuit)
- `tests/qa.py` — 29-scenario Pilot harness
- `tests/perf.py` — hot-path benchmarks
