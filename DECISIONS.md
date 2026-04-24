# SimAnt TUI — Design Decisions

## Pattern

Clean-room (Pattern 4). No SimAnt source consulted. Mechanics inferred from
1991 Maxis game manual descriptions, Wikipedia, and public Let's Play footage.
Reference repos (Loderunner-tui BFS AI, Populous-tui 2-tribe competition,
SimCity-tui 2-view layout) were read for architecture patterns only.

---

## Architecture

### Two-View Layout

- **Close-up View** (`CloseupView`): 40×20 grid, 1 cell = 1 ant body-length.
  Player controls a single black ant (the "you" ant). Move/dig/fight/pick-up.
- **Colony View** (`ColonyView`): 80×40 grid zoomed out 2×. Both colonies
  visible. Issue caste orders here.
- Toggle with `Tab`.

### Engine

Pure-Python clean-room in `anthill_tui/sim.py`.
Grid is `world[y][x]` → `Cell` object. Two coordinate spaces share the same
underlying world; the close-up view is windowed onto it.

### Entities

All entity classes use `@dataclass(eq=False)` — lists use identity ops
(`remove`, `in`, `index`). This prevents field-equality collisions when two
ants share the same stats.

---

## Castes

| Caste    | Glyph | Forages | Digs | Fights | Lays Eggs |
|----------|-------|---------|------|--------|-----------|
| Worker   | `a`   | yes     | yes  | weak   | no        |
| Soldier  | `A`   | no      | no   | strong | no        |
| Breeder  | `b`   | no      | no   | weak   | yes       |
| Queen    | `Q`   | no      | no   | weak   | yes (fast)|
| Larva    | `l`   | no      | no   | no     | N/A       |
| Egg      | `e`   | no      | no   | no     | N/A       |

Workers hatch from eggs after `EGG_HATCH_TICKS`. Breeder → worker if queen alive.
Queen is created once at game start (the "you" colony and opponent colony each start
with one queen).

---

## Food System

- **Seeds** (`s`): scattered randomly across terrain. Workers forage by
  moving onto food tiles. Food is stored in the colony's food counter.
- **Crumbs** (`c`): appear in House mode (Phase E). Slightly more food value.
- Food carried by individual ants contributes to colony total when they
  return to queen's tile ±2 radius.

---

## Pheromone Trails

- Each worker deposits a pheromone at its position each tick while carrying food.
- Other workers that smell a pheromone (adjacent cell with value > 0) prefer
  to move toward it (probability-weighted BFS bias).
- Pheromone decays by 1/tick (max value 10). No pheromone tile renders as terrain.

`@dataclass(eq=False)` applied to `Pheromone`.

---

## Combat

- Bite: attacker rolls `random.randint(1, caste_attack)` vs defender HP.
  Soldiers: attack=6, HP=8. Workers: attack=2, HP=3. Queen: attack=1, HP=15.
- Fights triggered when ant steps onto enemy-occupied tile.
- Dead ants become `*` debris (food source, small value).

---

## AI Colony (Red Ants)

Red ant AI uses BFS pathfinding (cribbed from loderunner-tui's guard AI):
- Workers: seek nearest food source, return to red queen.
- Soldiers: seek nearest black ant if within radius 8, else patrol.
- Queen: stays put, generates eggs when food > threshold.

AI ticks every 3 sim ticks (slower than player for fairness on Level 1).

---

## House Invasion Mode

Triggered when colony population ≥ 30 and 50+ ticks have elapsed.
Grid switches to "indoor" terrain: walls, pantry room, spider roaming.
- **Spider** (`S`): pursues player ant with BFS. Kills instantly.
- **Pantry** tiles: rich crumbs. Reaching pantry = score bonus.
- Win condition: survive pantry + wipe opposing colony OR carry 5 food items
  from pantry back to colony entrance.

---

## Win Conditions

1. **Wipe out red colony**: queen dies + all red ants dead.
2. **House invasion**: successfully carry 5 pantry crumbs out.
3. **Lose**: black queen dies.

---

## Views

### Close-up Panel Layout (80% width)
```
┌─────────────────────────────────────────┬───────────────┐
│  CloseupView (40×20)                    │  StatusPanel  │
│  or ColonyView (full width)             │  ActionsPanel │
│                                         │  LogPanel     │
└─────────────────────────────────────────┴───────────────┘
```

### Key Bindings
- `↑↓←→` / `wasd`: move player ant (close-up mode)
- `d`: dig current tile (close-up mode; `d` conflicts avoided with `wasd` — use `x` for dig)
- `x`: dig
- `f`: fight nearest enemy ant
- `Tab`: toggle close-up ↔ colony view
- `c`: issue caste order in colony view (cycle worker/soldier/breeder)
- `p`: pause
- `?`: help screen
- `q`: quit

---

## Performance

- World is 80×40 = 3200 cells. All in Python dicts — no numpy for simplicity.
- `render_line` builds one Strip per row; only visible rows rendered.
- Pheromone map is a sparse `dict[(x,y) → int]`; zero-entries are deleted.
- Sim tick is O(ants × log ants) — BFS per AI ant is bounded by world size.
- Baseline target: <10 ms per full render, <5 ms per tick.

---

## Coordinate System

- `world[y][x]`: y=0 is top, y increases downward. x=0 is left.
- Close-up view renders a 40×20 window into the world, centered on player ant.
- Colony view renders the whole world at 1:1.

---

## Performance Baseline (Stage 5)

Measured on HP ProDesk G4, Linux Mint, Python 3.12.

| Benchmark                      | Result     | Limit   |
|-------------------------------|------------|---------|
| sim_tick (100 ants)            | 0.220 ms   | <50 ms  |
| closeup render (22 rows)       | 3.25 ms    | <100 ms |
| colony render (42 rows)        | 11 ms      | <200 ms |
| tick with 1000 pheromones      | 0.077 ms   | <50 ms  |
| BFS find_food (30 steps)       | 0.046 ms   | <20 ms  |

All well under budget. Sparse pheromone dict is the key optimization —
zero-value entries deleted each tick, dict lookup is O(1).

---

## Stage History

- Stage 1: Research — clean-room, no open SimAnt Python ports found.
- Stage 2: Engine — pure Python sim.py. BFS AI from loderunner patterns.
- Stage 3: TUI scaffold — Textual App, CloseupView + ColonyView, key bindings.
- Stage 4: QA harness — 20+ scenarios, all green before polish.
- Stage 5: Perf — render_line viewport crop, pheromone sparse dict.
- Stage 6: Polish phases A-E.

---

## Gotchas Applied Up-Front

- `@dataclass(eq=False)` on `Ant`, `Pheromone`, `Tile` (entity identity).
- No `priority=True` on keys used in modals (`?` / `c` modal keys isolated).
- `event.stop() + event.prevent_default()` on all modal dismiss handlers.
- `Static("", id=...)` never bare `Static(id=...)`.
- No `_render*` method names on Widget subclasses.
