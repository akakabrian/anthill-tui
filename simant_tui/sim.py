"""SimAnt TUI — pure-Python clean-room simulation engine.

Clean-room: mechanics reverse-engineered from 1991 Maxis SimAnt manual
descriptions, Wikipedia, and gameplay footage. No SimAnt source consulted.

Grid: world[y][x] → Cell.  y=0 top, increases downward.
Two views share the same world:
  • Close-up (40×20 window centred on player ant)
  • Colony (full 80×40, 1 cell = 1 unit)

Castes: WORKER, SOLDIER, BREEDER, QUEEN.
Sides:  BLACK (player) / RED (AI opponent).
"""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

WORLD_W = 80
WORLD_H = 40

# Sides
BLACK = 0   # player colony
RED   = 1   # opponent colony
NEUTRAL = 2

SIDE_NAME = {BLACK: "black", RED: "red", NEUTRAL: "neutral"}

# Castes
WORKER  = "worker"
SOLDIER = "soldier"
BREEDER = "breeder"
QUEEN   = "queen"
LARVA   = "larva"
EGG     = "egg"

# Caste combat stats: (attack, hp)
CASTE_STATS: dict[str, tuple[int, int]] = {
    WORKER:  (2, 3),
    SOLDIER: (6, 8),
    BREEDER: (2, 4),
    QUEEN:   (1, 15),
    LARVA:   (0, 2),
    EGG:     (0, 1),
}

# Tile terrain types
TERRAIN_DIRT    = "dirt"
TERRAIN_TUNNEL  = "tunnel"
TERRAIN_SURFACE = "surface"
TERRAIN_GRASS   = "grass"
TERRAIN_WALL    = "wall"    # house mode
TERRAIN_PANTRY  = "pantry"  # house mode — rich crumbs

# Food types
FOOD_NONE  = 0
FOOD_SEED  = 1
FOOD_CRUMB = 2   # house mode
FOOD_DEBRIS= 3   # dead ant

# Egg/larva hatch timers
EGG_HATCH_TICKS   = 60
LARVA_HATCH_TICKS = 40

# Pheromone decay per tick; max value
PHEROMONE_MAX   = 10
PHEROMONE_DECAY = 1

# AI ticks every N sim ticks
AI_TICK_INTERVAL = 3

# Colony: eggs laid by queen every N ticks when food available
QUEEN_LAY_INTERVAL = 30
BREEDER_LAY_INTERVAL = 60

# Food required to lay an egg
EGG_FOOD_COST = 5

# Pantry crumbs required to trigger win
PANTRY_WIN_COUNT = 5

# House mode triggers
HOUSE_MODE_POPULATION = 30
HOUSE_MODE_TICKS      = 50


# ---------------------------------------------------------------------------
# Data structures — all entity classes use eq=False for identity safety
# ---------------------------------------------------------------------------

@dataclass(eq=False)
class Cell:
    """One tile in the world grid."""
    x: int
    y: int
    terrain: str = TERRAIN_DIRT
    food: int = FOOD_NONE
    # Is this cell an active tunnel?
    is_tunnel: bool = False


@dataclass(eq=False)
class Pheromone:
    """Pheromone deposit at a grid position."""
    x: int
    y: int
    value: int = PHEROMONE_MAX


@dataclass(eq=False)
class Ant:
    """A single ant entity."""
    x: int
    y: int
    side: int           # BLACK or RED
    caste: str          # WORKER / SOLDIER / BREEDER / QUEEN / LARVA / EGG
    hp: int = field(init=False)
    carrying_food: int  = 0
    # For eggs/larvae — countdown to hatch
    hatch_timer: int    = 0
    # Queen-specific
    lay_cooldown: int   = 0
    # AI pathfinding target
    _target: Optional[tuple[int, int]] = field(default=None, repr=False)
    # Ticks since last moved (for idle detection)
    idle_ticks: int = 0

    def __post_init__(self) -> None:
        _, base_hp = CASTE_STATS[self.caste]
        self.hp = base_hp

    @property
    def is_alive(self) -> bool:
        return self.hp > 0 and self.caste not in (EGG, LARVA)

    @property
    def can_fight(self) -> bool:
        return self.caste in (WORKER, SOLDIER, BREEDER, QUEEN)

    @property
    def can_forage(self) -> bool:
        return self.caste == WORKER

    @property
    def can_dig(self) -> bool:
        return self.caste == WORKER

    @property
    def can_lay(self) -> bool:
        return self.caste in (QUEEN, BREEDER)


@dataclass
class TickResult:
    """Outcome of one world tick."""
    events: list[str] = field(default_factory=list)
    won: bool = False
    lost: bool = False
    house_mode_triggered: bool = False
    ants_killed: int = 0
    food_collected: int = 0


# ---------------------------------------------------------------------------
# World
# ---------------------------------------------------------------------------

class World:
    """The full SimAnt simulation world.

    Coordinate convention: world.cells[y][x].
    Player controls a single black ant (self.player_ant).
    The red colony is AI-driven.
    """

    def __init__(self, seed: int | None = None) -> None:
        self.rng = random.Random(seed)
        self.tick_count = 0
        self.house_mode = False
        self.pantry_crumbs_collected = 0

        # Build terrain
        self.cells: list[list[Cell]] = [
            [Cell(x=x, y=y, terrain=TERRAIN_DIRT) for x in range(WORLD_W)]
            for y in range(WORLD_H)
        ]
        self._init_terrain()

        # Ants: all ants in one flat list (both sides)
        self.ants: list[Ant] = []

        # Pheromone map: (x,y) → value
        self.pheromones: dict[tuple[int, int], int] = {}

        # Colony food stores
        self.food: dict[int, int] = {BLACK: 0, RED: 0}

        # Caste order queue for black colony (set via UI)
        # Values: WORKER / SOLDIER / BREEDER
        self.caste_order: str = WORKER

        # Pantry crumbs retrieved (house mode win counter)
        self.pantry_retrieved = 0

        # Spawn queens and initial ants
        self._spawn_colonies()

        # Serial for change detection
        self.serial = 0

    # ------------------------------------------------------------------
    # Terrain init
    # ------------------------------------------------------------------

    def _init_terrain(self) -> None:
        """Build starting terrain: surface strip at top, dirt below with
        scattered seeds, a few pre-existing tunnels."""
        for x in range(WORLD_W):
            # Top 3 rows = surface/grass
            for y in range(3):
                self.cells[y][x].terrain = TERRAIN_SURFACE if y == 0 else TERRAIN_GRASS
            # Rows 3+ = packed dirt
            for y in range(3, WORLD_H):
                self.cells[y][x].terrain = TERRAIN_DIRT

        # Scatter seeds on surface rows 0-2
        for _ in range(80):
            x = self.rng.randint(0, WORLD_W - 1)
            y = self.rng.randint(0, 2)
            self.cells[y][x].food = FOOD_SEED

        # A handful of pre-dug tunnels near colony start areas
        for cx, cy in [(20, 5), (20, 6), (21, 6), (22, 6), (60, 5), (60, 6), (61, 6)]:
            if 0 <= cy < WORLD_H and 0 <= cx < WORLD_W:
                self.cells[cy][cx].terrain = TERRAIN_TUNNEL
                self.cells[cy][cx].is_tunnel = True

    def _spawn_colonies(self) -> None:
        """Place queens and starting workers for both colonies."""
        # Black colony: left side, mid-depth
        bq = Ant(x=20, y=15, side=BLACK, caste=QUEEN)
        self.ants.append(bq)
        self.player_ant: Ant = bq   # player starts controlling the queen

        for i in range(3):
            w = Ant(x=20 + i, y=14, side=BLACK, caste=WORKER)
            self.ants.append(w)

        # Red colony: right side, mid-depth
        rq = Ant(x=60, y=15, side=RED, caste=QUEEN)
        self.ants.append(rq)
        for i in range(3):
            w = Ant(x=60 + i, y=14, side=RED, caste=WORKER)
            self.ants.append(w)

        # Give both colonies starter food
        self.food[BLACK] = 20
        self.food[RED] = 20

        # Dig out starting chambers
        for cx, cy in [(20, 14), (20, 15), (21, 15), (22, 15),
                       (60, 14), (60, 15), (61, 15), (62, 15)]:
            if 0 <= cy < WORLD_H and 0 <= cx < WORLD_W:
                self.cells[cy][cx].terrain = TERRAIN_TUNNEL
                self.cells[cy][cx].is_tunnel = True

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------

    def cell(self, x: int, y: int) -> Cell | None:
        if 0 <= x < WORLD_W and 0 <= y < WORLD_H:
            return self.cells[y][x]
        return None

    def ants_at(self, x: int, y: int) -> list[Ant]:
        return [a for a in self.ants if a.x == x and a.y == y]

    def black_queen(self) -> Ant | None:
        for a in self.ants:
            if a.side == BLACK and a.caste == QUEEN:
                return a
        return None

    def red_queen(self) -> Ant | None:
        for a in self.ants:
            if a.side == RED and a.caste == QUEEN:
                return a
        return None

    def colony_count(self, side: int, caste: str | None = None) -> int:
        # When called with a specific caste, count that caste exactly.
        # When called without a caste filter, exclude eggs (they haven't hatched yet).
        if caste is not None:
            return sum(1 for a in self.ants if a.side == side and a.caste == caste)
        return sum(1 for a in self.ants if a.side == side and a.caste not in (EGG,))

    # ------------------------------------------------------------------
    # Player actions
    # ------------------------------------------------------------------

    def move_player(self, dx: int, dy: int) -> str | None:
        """Move player_ant by (dx, dy). Returns event string or None."""
        nx, ny = self.player_ant.x + dx, self.player_ant.y + dy
        c = self.cell(nx, ny)
        if c is None:
            return None  # out of bounds

        # Can't move through solid dirt (must dig first)
        if c.terrain == TERRAIN_DIRT and not c.is_tunnel:
            return "blocked"

        # Move
        self.player_ant.x = nx
        self.player_ant.y = ny
        self.serial += 1

        # Collect food
        msg = None
        if c.food != FOOD_NONE and self.player_ant.carrying_food == 0:
            self.player_ant.carrying_food = c.food
            c.food = FOOD_NONE
            msg = "picked up food"

        # Deposit pheromone if carrying food
        if self.player_ant.carrying_food:
            self.pheromones[(nx, ny)] = PHEROMONE_MAX

        # Fight any enemy ants at new location
        enemies = [a for a in self.ants_at(nx, ny)
                   if a.side == RED and a.can_fight]
        if enemies:
            target = enemies[0]
            kill_msg = self._resolve_fight(self.player_ant, target)
            if kill_msg:
                msg = kill_msg

        return msg

    def dig(self, dx: int, dy: int) -> str | None:
        """Player digs adjacent cell (dx,dy offset). Returns event or None."""
        nx, ny = self.player_ant.x + dx, self.player_ant.y + dy
        c = self.cell(nx, ny)
        if c is None:
            return None
        if not self.player_ant.can_dig:
            return "only workers can dig"
        if c.terrain == TERRAIN_DIRT and not c.is_tunnel:
            c.terrain = TERRAIN_TUNNEL
            c.is_tunnel = True
            self.serial += 1
            return f"dug tunnel at ({nx},{ny})"
        return None

    def deposit_food(self) -> str | None:
        """If player is near queen, deposit carried food."""
        bq = self.black_queen()
        if bq is None:
            return None
        if (abs(self.player_ant.x - bq.x) <= 2 and
                abs(self.player_ant.y - bq.y) <= 2):
            if self.player_ant.carrying_food:
                amt = 3 if self.player_ant.carrying_food == FOOD_CRUMB else 1
                self.food[BLACK] += amt
                self.player_ant.carrying_food = 0
                self.serial += 1
                return f"deposited food (+{amt})"
        return None

    def switch_player_ant(self, ant: Ant) -> None:
        """Switch player control to another black ant."""
        if ant.side == BLACK:
            self.player_ant = ant
            self.serial += 1

    def issue_caste_order(self, caste: str) -> None:
        """Set the caste that the queen will produce next."""
        self.caste_order = caste
        self.serial += 1

    # ------------------------------------------------------------------
    # Sim tick
    # ------------------------------------------------------------------

    def tick(self) -> TickResult:
        result = TickResult()
        self.tick_count += 1
        self.serial += 1

        # 1. Decay pheromones
        to_delete = []
        for pos, val in self.pheromones.items():
            new_val = val - PHEROMONE_DECAY
            if new_val <= 0:
                to_delete.append(pos)
            else:
                self.pheromones[pos] = new_val
        for pos in to_delete:
            del self.pheromones[pos]

        # 2. Tick eggs/larvae
        hatched = []
        for ant in list(self.ants):
            if ant.caste == EGG:
                ant.hatch_timer -= 1
                if ant.hatch_timer <= 0:
                    ant.caste = LARVA
                    ant.hatch_timer = LARVA_HATCH_TICKS
                    result.events.append(f"egg hatched ({SIDE_NAME[ant.side]})")
            elif ant.caste == LARVA:
                ant.hatch_timer -= 1
                if ant.hatch_timer <= 0:
                    # Become a real ant — caste determined by colony order
                    new_caste = self.caste_order if ant.side == BLACK else WORKER
                    ant.caste = new_caste
                    _, hp = CASTE_STATS[new_caste]
                    ant.hp = hp
                    ant.hatch_timer = 0
                    hatched.append(ant)
                    result.events.append(f"larva became {new_caste} ({SIDE_NAME[ant.side]})")

        # 3. Queens lay eggs
        for ant in self.ants:
            if not ant.can_lay:
                continue
            ant.lay_cooldown = max(0, ant.lay_cooldown - 1)
            if ant.lay_cooldown == 0 and self.food[ant.side] >= EGG_FOOD_COST:
                interval = QUEEN_LAY_INTERVAL if ant.caste == QUEEN else BREEDER_LAY_INTERVAL
                ant.lay_cooldown = interval
                self.food[ant.side] -= EGG_FOOD_COST
                egg = Ant(x=ant.x, y=ant.y, side=ant.side, caste=EGG,
                          hatch_timer=EGG_HATCH_TICKS)
                self.ants.append(egg)
                result.events.append(f"egg laid ({SIDE_NAME[ant.side]})")

        # 4. Black worker AI (auto-forage when not player-controlled)
        for ant in list(self.ants):
            if ant.side != BLACK or ant is self.player_ant:
                continue
            if ant.caste not in (WORKER, SOLDIER):
                continue
            self._tick_black_worker(ant, result)

        # 5. Red colony AI (every AI_TICK_INTERVAL)
        if self.tick_count % AI_TICK_INTERVAL == 0:
            for ant in list(self.ants):
                if ant.side == RED and ant.caste in (WORKER, SOLDIER):
                    self._tick_red_ant(ant, result)

        # 6. Auto-deposit food near queen
        bq = self.black_queen()
        if bq:
            for ant in self.ants:
                if (ant.side == BLACK and ant.carrying_food
                        and abs(ant.x - bq.x) <= 2
                        and abs(ant.y - bq.y) <= 2):
                    amt = 3 if ant.carrying_food == FOOD_CRUMB else 1
                    self.food[BLACK] += amt
                    ant.carrying_food = 0
                    result.food_collected += amt

        rq = self.red_queen()
        if rq:
            for ant in self.ants:
                if (ant.side == RED and ant.carrying_food
                        and abs(ant.x - rq.x) <= 2
                        and abs(ant.y - rq.y) <= 2):
                    amt = 3 if ant.carrying_food == FOOD_CRUMB else 1
                    self.food[RED] += amt
                    ant.carrying_food = 0

        # 7. House mode check
        if not self.house_mode:
            black_pop = self.colony_count(BLACK)
            if (black_pop >= HOUSE_MODE_POPULATION
                    and self.tick_count >= HOUSE_MODE_TICKS):
                self._trigger_house_mode()
                result.house_mode_triggered = True
                result.events.append("house invasion mode triggered!")

        # 8. Win/lose check
        bq = self.black_queen()
        rq = self.red_queen()
        red_total = self.colony_count(RED)

        if bq is None:
            result.lost = True
            result.events.append("BLACK QUEEN DIED — you lose!")
        elif rq is None and red_total == 0:
            result.won = True
            result.events.append("Red colony wiped out — YOU WIN!")
        elif self.house_mode and self.pantry_retrieved >= PANTRY_WIN_COUNT:
            result.won = True
            result.events.append("House invaded! Pantry conquered — YOU WIN!")

        return result

    # ------------------------------------------------------------------
    # Worker AI (black ants, non-player)
    # ------------------------------------------------------------------

    def _tick_black_worker(self, ant: Ant, result: TickResult) -> None:
        if ant.caste == WORKER:
            if ant.carrying_food:
                # Return to queen
                bq = self.black_queen()
                target = (bq.x, bq.y) if bq else None
            else:
                # Seek nearest food (follow pheromones or BFS)
                target = self._find_nearest_food(ant.x, ant.y)
            if target:
                self._step_toward(ant, target[0], target[1])
        elif ant.caste == SOLDIER:
            # Seek nearest red ant if close, else patrol
            enemy = self._find_nearest_enemy(ant.x, ant.y, RED, radius=8)
            if enemy:
                self._step_toward(ant, enemy.x, enemy.y)
                if ant.x == enemy.x and ant.y == enemy.y:
                    msg = self._resolve_fight(ant, enemy)
                    if msg:
                        result.events.append(msg)
            else:
                # Random patrol in tunnel network
                self._random_move(ant)

    def _tick_red_ant(self, ant: Ant, result: TickResult) -> None:
        if ant.caste == WORKER:
            if ant.carrying_food:
                rq = self.red_queen()
                target = (rq.x, rq.y) if rq else None
            else:
                target = self._find_nearest_food(ant.x, ant.y)
            if target:
                self._step_toward(ant, target[0], target[1])
        elif ant.caste == SOLDIER:
            enemy = self._find_nearest_enemy(ant.x, ant.y, BLACK, radius=10)
            if enemy:
                self._step_toward(ant, enemy.x, enemy.y)
                if ant.x == enemy.x and ant.y == enemy.y:
                    msg = self._resolve_fight(ant, enemy)
                    if msg:
                        result.events.append(msg)
            else:
                self._random_move(ant)

    # ------------------------------------------------------------------
    # Combat
    # ------------------------------------------------------------------

    def _resolve_fight(self, attacker: Ant, defender: Ant) -> str | None:
        attack_stat, _ = CASTE_STATS[attacker.caste]
        damage = self.rng.randint(1, max(1, attack_stat))
        defender.hp -= damage
        if defender.hp <= 0:
            # Defender dies — becomes debris food at its location
            c = self.cell(defender.x, defender.y)
            if c:
                c.food = FOOD_DEBRIS
            if defender in self.ants:
                self.ants.remove(defender)
            # If player ant died, switch to queen
            if defender is self.player_ant:
                bq = self.black_queen()
                if bq:
                    self.player_ant = bq
            return f"{SIDE_NAME[attacker.side]} {attacker.caste} killed {SIDE_NAME[defender.side]} {defender.caste}"
        return None

    # ------------------------------------------------------------------
    # Pathfinding helpers
    # ------------------------------------------------------------------

    def _find_nearest_food(self, sx: int, sy: int) -> tuple[int, int] | None:
        """BFS to find nearest food cell visible from (sx, sy)."""
        # Check pheromone trail bias first
        best_phero: tuple[int, int] | None = None
        best_val = 0
        for (px, py), val in self.pheromones.items():
            if val > best_val and abs(px - sx) + abs(py - sy) < 15:
                best_val = val
                best_phero = (px, py)
        if best_phero and best_val >= 5:
            return best_phero

        # BFS (bounded to 20 steps)
        visited: set[tuple[int, int]] = set()
        q: deque[tuple[int, int]] = deque()
        q.append((sx, sy))
        visited.add((sx, sy))
        steps = 0
        while q and steps < 200:
            cx, cy = q.popleft()
            steps += 1
            cell = self.cell(cx, cy)
            if cell and cell.food != FOOD_NONE:
                return (cx, cy)
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nx, ny = cx + dx, cy + dy
                nc = self.cell(nx, ny)
                if nc and (nx, ny) not in visited:
                    if nc.terrain != TERRAIN_DIRT or nc.is_tunnel:
                        visited.add((nx, ny))
                        q.append((nx, ny))
        return None

    def _find_nearest_enemy(self, sx: int, sy: int,
                             enemy_side: int, radius: int) -> Ant | None:
        best: Ant | None = None
        best_dist = radius + 1
        for ant in self.ants:
            if ant.side == enemy_side and ant.caste in (WORKER, SOLDIER, QUEEN):
                d = abs(ant.x - sx) + abs(ant.y - sy)
                if d < best_dist:
                    best_dist = d
                    best = ant
        return best

    def _step_toward(self, ant: Ant, tx: int, ty: int) -> None:
        """Move ant one step toward (tx, ty) through traversable cells."""
        dx = 0 if tx == ant.x else (1 if tx > ant.x else -1)
        dy = 0 if ty == ant.y else (1 if ty > ant.y else -1)

        # Try preferred axis first, then other axis
        for ndx, ndy in [(dx, 0), (0, dy), (dx, dy), (-dx, 0), (0, -dy)]:
            if ndx == 0 and ndy == 0:
                continue
            nx, ny = ant.x + ndx, ant.y + ndy
            c = self.cell(nx, ny)
            if c and (c.terrain != TERRAIN_DIRT or c.is_tunnel):
                ant.x = nx
                ant.y = ny
                # Deposit pheromone if carrying food
                if ant.carrying_food:
                    self.pheromones[(nx, ny)] = min(
                        PHEROMONE_MAX,
                        self.pheromones.get((nx, ny), 0) + 2
                    )
                # Collect food
                if c.food != FOOD_NONE and ant.carrying_food == 0:
                    ant.carrying_food = c.food
                    c.food = FOOD_NONE
                # House mode: pantry crumbs
                if self.house_mode and c.terrain == TERRAIN_PANTRY and ant.side == BLACK:
                    if c.food == FOOD_CRUMB:
                        ant.carrying_food = FOOD_CRUMB
                        c.food = FOOD_NONE
                return

    def _random_move(self, ant: Ant) -> None:
        dirs = [(-1, 0), (1, 0), (0, -1), (0, 1)]
        self.rng.shuffle(dirs)
        for dx, dy in dirs:
            nx, ny = ant.x + dx, ant.y + dy
            c = self.cell(nx, ny)
            if c and (c.terrain != TERRAIN_DIRT or c.is_tunnel):
                ant.x = nx
                ant.y = ny
                return

    # ------------------------------------------------------------------
    # House mode
    # ------------------------------------------------------------------

    def _trigger_house_mode(self) -> None:
        """Transform grid into house interior. Add walls, pantry, spider."""
        self.house_mode = True
        # Convert a strip at right side to house rooms
        for y in range(5, WORLD_H - 5):
            for x in range(WORLD_W - 20, WORLD_W):
                self.cells[y][x].terrain = TERRAIN_SURFACE
                self.cells[y][x].food = FOOD_NONE
                self.cells[y][x].is_tunnel = True

        # Walls around house perimeter
        for y in range(5, WORLD_H - 5):
            self.cells[y][WORLD_W - 20].terrain = TERRAIN_WALL
            self.cells[y][WORLD_W - 1].terrain = TERRAIN_WALL
        for x in range(WORLD_W - 20, WORLD_W):
            self.cells[5][x].terrain = TERRAIN_WALL
            self.cells[WORLD_H - 6][x].terrain = TERRAIN_WALL

        # Pantry room
        for y in range(10, 20):
            for x in range(WORLD_W - 15, WORLD_W - 5):
                self.cells[y][x].terrain = TERRAIN_PANTRY
                self.cells[y][x].food = FOOD_CRUMB

        # Spider — a red-ant-like entity
        spider = Ant(x=WORLD_W - 12, y=12, side=RED, caste=SOLDIER)
        spider.hp = 30
        self.ants.append(spider)
        self._spider = spider

    # ------------------------------------------------------------------
    # State snapshot (for UI)
    # ------------------------------------------------------------------

    def state_snapshot(self) -> dict:
        bq = self.black_queen()
        rq = self.red_queen()
        return {
            "tick": self.tick_count,
            "serial": self.serial,
            "house_mode": self.house_mode,
            "food_black": self.food[BLACK],
            "food_red": self.food[RED],
            "black_workers": self.colony_count(BLACK, WORKER),
            "black_soldiers": self.colony_count(BLACK, SOLDIER),
            "black_breeders": self.colony_count(BLACK, BREEDER),
            "black_eggs": self.colony_count(BLACK, EGG),
            "red_workers": self.colony_count(RED, WORKER),
            "red_soldiers": self.colony_count(RED, SOLDIER),
            "red_queen_alive": rq is not None,
            "black_queen_alive": bq is not None,
            "player_caste": self.player_ant.caste,
            "player_pos": (self.player_ant.x, self.player_ant.y),
            "player_carrying": self.player_ant.carrying_food,
            "caste_order": self.caste_order,
            "pantry_retrieved": self.pantry_retrieved,
        }
