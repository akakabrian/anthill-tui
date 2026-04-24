"""SimAnt TUI — performance benchmarks.

Measures hot paths:
  1. sim tick (100 ants)
  2. closeup render_line (40-wide view, all 20 rows)
  3. colony render_line (full 80-wide world, all 40 rows)
  4. pheromone decay (1000 pheromones)
  5. BFS pathfinding (find_nearest_food)

Run: make perf  OR  python tests/perf.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


def _timer(fn, runs: int = 100) -> float:
    """Return mean elapsed ms over `runs` iterations."""
    t0 = time.perf_counter()
    for _ in range(runs):
        fn()
    t1 = time.perf_counter()
    return (t1 - t0) / runs * 1000


def bench_sim_tick() -> None:
    from anthill_tui.sim import World, BLACK, RED, WORKER, SOLDIER, Ant

    w = World(seed=42)
    # Populate with more ants
    for _ in range(40):
        a = Ant(x=25, y=12, side=BLACK, caste=WORKER)
        w.cells[12][25].is_tunnel = True
        w.cells[12][25].terrain = "tunnel"
        w.ants.append(a)
    for _ in range(40):
        a = Ant(x=55, y=12, side=RED, caste=WORKER)
        w.cells[12][55].is_tunnel = True
        w.cells[12][55].terrain = "tunnel"
        w.ants.append(a)
    # Add some pheromones
    for i in range(50):
        w.pheromones[(20 + i, 10)] = 8
    w.food[BLACK] = 100
    w.food[RED] = 100

    ms = _timer(w.tick, runs=200)
    print(f"  sim_tick (100 ants):          {ms:.3f} ms/tick")
    assert ms < 50, f"sim_tick too slow: {ms:.1f} ms"


def bench_closeup_render() -> None:
    from anthill_tui.app import CloseupView, SimAntApp, CLOSEUP_H
    import asyncio

    async def run() -> float:
        app = SimAntApp(seed=42)
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            view = app.query_one(CloseupView)
            t0 = time.perf_counter()
            for _ in range(50):
                for y in range(CLOSEUP_H + 2):
                    list(view.render_line(y))
            t1 = time.perf_counter()
            return (t1 - t0) / 50 * 1000

    ms = asyncio.run(run())
    print(f"  closeup full render (22 rows):{ms:7.3f} ms")
    assert ms < 100, f"closeup render too slow: {ms:.1f} ms"


def bench_colony_render() -> None:
    from anthill_tui.app import ColonyView, SimAntApp
    from anthill_tui.sim import WORLD_H
    import asyncio

    async def run() -> float:
        app = SimAntApp(seed=42)
        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.pause()
            view = app.query_one(ColonyView)
            t0 = time.perf_counter()
            for _ in range(20):
                for y in range(WORLD_H + 2):
                    list(view.render_line(y))
            t1 = time.perf_counter()
            return (t1 - t0) / 20 * 1000

    ms = asyncio.run(run())
    print(f"  colony full render (42 rows): {ms:.3f} ms")
    assert ms < 200, f"colony render too slow: {ms:.1f} ms"


def bench_pheromone_decay() -> None:
    from anthill_tui.sim import World, PHEROMONE_MAX

    w = World(seed=42)
    # Fill 1000 pheromones
    for x in range(50):
        for y in range(20):
            w.pheromones[(x, y)] = PHEROMONE_MAX

    ms = _timer(lambda: w.tick(), runs=100)
    print(f"  tick with 1000 pheromones:    {ms:.3f} ms/tick")
    assert ms < 50


def bench_bfs_pathfind() -> None:
    from anthill_tui.sim import World, FOOD_SEED

    w = World(seed=42)
    # Place food far from start
    w.cells[10][50].food = FOOD_SEED
    w.cells[10][50].terrain = "tunnel"
    w.cells[10][50].is_tunnel = True
    # Open a tunnel path
    for x in range(20, 51):
        w.cells[10][x].terrain = "tunnel"
        w.cells[10][x].is_tunnel = True

    ms = _timer(lambda: w._find_nearest_food(20, 10), runs=200)
    print(f"  BFS find_food (30 steps):     {ms:.3f} ms")
    assert ms < 20


if __name__ == "__main__":
    print("\nSimAnt TUI — Performance Benchmarks\n")
    bench_sim_tick()
    bench_closeup_render()
    bench_colony_render()
    bench_pheromone_decay()
    bench_bfs_pathfind()
    print("\nAll benchmarks passed.")
