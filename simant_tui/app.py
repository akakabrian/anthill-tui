"""SimAnt TUI — Textual application.

Layout:
  Left  (80%)  — CloseupView or ColonyView (toggled with Tab)
  Right (20%)  — StatusPanel / ActionsPanel / LogPanel

Key bindings (App-level):
  wasd / arrow keys  — move player ant (priority=True, close-up mode only)
  x                  — dig adjacent cell (prompts direction)
  f                  — fight nearest enemy
  Tab                — toggle close-up ↔ colony view
  c                  — caste order (colony view)
  p                  — pause/unpause
  r                  — restart
  ?                  — help screen
  q / ctrl+c         — quit

priority=True is ONLY applied to movement keys. Modal-relevant keys
(?, c, p) are NOT priority to avoid conflicting with ModalScreens.
"""

from __future__ import annotations

import time
from collections import deque
from typing import Any, Optional

from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.geometry import Size
from textual.strip import Strip
from textual.widget import Widget
from textual.widgets import Footer, Header, RichLog, Static

from . import sim as S
from . import tiles as T
from .screens import HelpScreen, CasteScreen, ConfirmQuitScreen


# ---------------------------------------------------------------------------
# Close-up map view (40×20 window around player)
# ---------------------------------------------------------------------------

CLOSEUP_W = 40
CLOSEUP_H = 20


class CloseupView(Widget):
    """Renders a 40×20 window of the world centred on the player ant."""

    DEFAULT_CSS = "CloseupView { height: 100%; }"

    def __init__(self, app_ref: "SimAntApp", **kw: Any) -> None:
        super().__init__(**kw)
        self._app_ref = app_ref
        self._frame = 0   # 2-frame animation toggle

    def get_content_width(self, container: Size, viewport: Size) -> int:
        return CLOSEUP_W * 2 + 4  # 2 chars per cell + padding

    def get_content_height(self, container: Size, viewport: Size, width: int) -> int:
        return CLOSEUP_H + 2

    def render_line(self, y: int) -> Strip:
        world = self._app_ref.world
        pa = world.player_ant
        blank = Strip([Segment(" " * (CLOSEUP_W * 2 + 2), Style())])
        # Border rows
        if y == 0:
            return Strip([Segment("─" * (CLOSEUP_W * 2 + 2),
                                  Style(color="rgb(60,60,60)"))])
        if y == CLOSEUP_H + 1:
            return Strip([Segment("─" * (CLOSEUP_W * 2 + 2),
                                  Style(color="rgb(60,60,60)"))])
        if y > CLOSEUP_H + 1:
            return blank

        row = y - 1  # 0-based grid row

        # Centre window on player
        origin_x = pa.x - CLOSEUP_W // 2
        origin_y = pa.y - CLOSEUP_H // 2

        world_y = origin_y + row
        segs: list[Segment] = [Segment("│", Style(color="rgb(60,60,60)"))]

        for col in range(CLOSEUP_W):
            world_x = origin_x + col
            segs.extend(self._cell_segments(world, world_x, world_y, pa))

        segs.append(Segment("│", Style(color="rgb(60,60,60)")))
        return Strip(segs)

    def _cell_segments(
        self, world: S.World, wx: int, wy: int, pa: S.Ant
    ) -> list[Segment]:
        """Return 2-char Segments for cell at world coords (wx, wy)."""
        cell = world.cell(wx, wy)
        if cell is None:
            bg = Style(bgcolor="rgb(0,0,0)")
            return [Segment("  ", bg)]

        # Base terrain
        base_style = T.terrain_style(cell.terrain)
        glyph = T.terrain_glyph(cell.terrain, wx, wy)

        # Pheromone overlay
        phero_val = world.pheromones.get((wx, wy), 0)

        # Ants at this cell
        ants_here = world.ants_at(wx, wy)

        if ants_here:
            # Pick the most important ant to display
            # Priority: player > queen > soldier > worker > larva > egg
            priority_order = [S.QUEEN, S.SOLDIER, S.WORKER, S.BREEDER, S.LARVA, S.EGG]
            selected: S.Ant | None = None
            for caste in priority_order:
                for ant in ants_here:
                    if ant.caste == caste:
                        selected = ant
                        break
                if selected:
                    break
            if selected is None:
                selected = ants_here[0]

            is_player = selected is pa
            style = T.ant_style(selected.caste, selected.side, is_player)
            # Merge bgcolor from terrain
            merged = Style(
                color=style.color,
                bgcolor=base_style.bgcolor,
                bold=style.bold,
                underline=style.underline,
            )
            ag = T.ant_glyph(selected.caste, selected.side)
            return [Segment(ag + " ", merged)]

        elif cell.food != S.FOOD_NONE:
            food_glyph = T.FOOD_GLYPH[cell.food]
            food_style = Style(
                color=T.FOOD_STYLE[cell.food].color,
                bgcolor=base_style.bgcolor,
                bold=T.FOOD_STYLE[cell.food].bold,
            )
            return [Segment(food_glyph + " ", food_style)]

        elif phero_val > 0:
            intensity = min(phero_val, S.PHEROMONE_MAX)
            green_val = 40 + int(intensity * 11)
            phero_style = Style(
                color=f"rgb(20,{green_val},30)",
                bgcolor=base_style.bgcolor,
            )
            return [Segment("·" + " ", phero_style)]

        else:
            return [Segment(glyph + " ", base_style)]

    def on_mount(self) -> None:
        # 2 Hz animation timer
        self.set_interval(0.5, self._tick_anim)

    def _tick_anim(self) -> None:
        self._frame ^= 1
        self.refresh()


# ---------------------------------------------------------------------------
# Colony view (full world 80×40, 1 char per cell)
# ---------------------------------------------------------------------------


class ColonyView(Widget):
    """Shows the full 80×40 world at 1:1. Useful for strategic overview."""

    DEFAULT_CSS = "ColonyView { height: 100%; }"

    def __init__(self, app_ref: "SimAntApp", **kw: Any) -> None:
        super().__init__(**kw)
        self._app_ref = app_ref

    def get_content_width(self, container: Size, viewport: Size) -> int:
        return S.WORLD_W + 2

    def get_content_height(self, container: Size, viewport: Size, width: int) -> int:
        return S.WORLD_H + 2

    def render_line(self, y: int) -> Strip:
        world = self._app_ref.world
        blank = Strip([Segment(" " * (S.WORLD_W + 2), Style())])
        if y == 0:
            return Strip([Segment("─" * (S.WORLD_W + 2),
                                  Style(color="rgb(60,60,60)"))])
        if y == S.WORLD_H + 1:
            return Strip([Segment("─" * (S.WORLD_W + 2),
                                  Style(color="rgb(60,60,60)"))])

        wy = y - 1
        if wy >= S.WORLD_H:
            return blank

        segs: list[Segment] = [Segment("│", Style(color="rgb(60,60,60)"))]

        for wx in range(S.WORLD_W):
            cell = world.cells[wy][wx]
            base_style = T.terrain_style(cell.terrain)
            glyph = T.terrain_glyph(cell.terrain, wx, wy)

            ants = world.ants_at(wx, wy)
            if ants:
                ant = ants[0]
                is_player = ant is world.player_ant
                style = T.ant_style(ant.caste, ant.side, is_player)
                merged = Style(color=style.color, bgcolor=base_style.bgcolor,
                                bold=style.bold)
                segs.append(Segment(T.ant_glyph(ant.caste, ant.side), merged))
            elif cell.food != S.FOOD_NONE:
                food_style = Style(
                    color=T.FOOD_STYLE[cell.food].color,
                    bgcolor=base_style.bgcolor,
                )
                segs.append(Segment(T.FOOD_GLYPH[cell.food], food_style))
            else:
                segs.append(Segment(glyph, base_style))

        segs.append(Segment("│", Style(color="rgb(60,60,60)")))
        return Strip(segs)


# ---------------------------------------------------------------------------
# Status panel
# ---------------------------------------------------------------------------


class StatusPanel(Static):
    """Displays colony stats and player info."""

    def __init__(self, **kw: Any) -> None:
        super().__init__("", **kw)
        self._snap: dict = {}

    def refresh_panel(self, snap: dict, paused: bool) -> None:
        self._snap = snap
        lines: list[str] = [
            "[bold white]── BLACK COLONY ──[/]",
            f"[dim]Queen:[/] {'[green]ALIVE[/]' if snap.get('black_queen_alive') else '[red]DEAD[/]'}",
            f"[dim]Workers:[/]  [white]{snap.get('black_workers', 0)}[/]",
            f"[dim]Soldiers:[/] [white]{snap.get('black_soldiers', 0)}[/]",
            f"[dim]Breeders:[/] [white]{snap.get('black_breeders', 0)}[/]",
            f"[dim]Eggs:[/]     [white]{snap.get('black_eggs', 0)}[/]",
            f"[dim]Food:[/]     [yellow]{snap.get('food_black', 0)}[/]",
            "",
            "[bold red]── RED COLONY ──[/]",
            f"[dim]Queen:[/] {'[green]ALIVE[/]' if snap.get('red_queen_alive') else '[red]DEAD[/]'}",
            f"[dim]Workers:[/]  [white]{snap.get('red_workers', 0)}[/]",
            f"[dim]Soldiers:[/] [white]{snap.get('red_soldiers', 0)}[/]",
            f"[dim]Food:[/]     [yellow]{snap.get('food_red', 0)}[/]",
            "",
            "[bold cyan]── PLAYER ANT ──[/]",
            f"[dim]Caste:[/] [white]{snap.get('player_caste', '?')}[/]",
            f"[dim]Pos:[/]   [white]{snap.get('player_pos', '?')}[/]",
            f"[dim]Carry:[/] [white]{'food' if snap.get('player_carrying') else 'empty'}[/]",
            f"[dim]Order:[/] [white]{snap.get('caste_order', '?')}[/]",
            "",
            f"[dim]Tick:[/] [white]{snap.get('tick', 0)}[/]",
        ]
        if paused:
            lines.insert(0, "[bold yellow]⏸ PAUSED[/]")
        if snap.get('house_mode'):
            lines.insert(0, "[bold magenta]🏠 HOUSE MODE[/]")
        self.update("\n".join(lines))


# ---------------------------------------------------------------------------
# Actions panel
# ---------------------------------------------------------------------------


class ActionsPanel(Static):
    """Shows key binding legend."""

    LEGEND = (
        "[bold]── KEYS ──[/]\n"
        "[dim]wasd/↑↓←→[/] move\n"
        "[dim]x[/]         dig\n"
        "[dim]f[/]         fight\n"
        "[dim]v[/]         view\n"
        "[dim]c[/]         caste\n"
        "[dim]p[/]         pause\n"
        "[dim]r[/]         restart\n"
        "[dim]?[/]         help\n"
        "[dim]q[/]         quit\n"
        "\n"
        "[bold]── CASTES ──[/]\n"
        "[dim]a[/] worker\n"
        "[dim]A[/] soldier\n"
        "[dim]b[/] breeder\n"
        "[dim]Q[/] queen\n"
        "[dim]e[/] egg  [dim]l[/] larva\n"
        "[dim]s[/] seed  [dim]c[/] crumb\n"
        "[dim]*[/] debris\n"
    )

    def __init__(self, **kw: Any) -> None:
        super().__init__(self.LEGEND, **kw)


# ---------------------------------------------------------------------------
# Log panel
# ---------------------------------------------------------------------------


class EventLog(RichLog):
    """Rolling event log, capped at 200 lines."""

    def __init__(self, **kw: Any) -> None:
        super().__init__(max_lines=200, **kw)
        self.border_title = "Events"

    def push(self, msg: str, style: str = "") -> None:
        if style:
            self.write(Text.from_markup(f"[{style}]{msg}[/]"))
        else:
            self.write(msg)


# ---------------------------------------------------------------------------
# Main App
# ---------------------------------------------------------------------------


class SimAntApp(App[None]):
    """SimAnt TUI application."""

    CSS_PATH = "tui.tcss"

    BINDINGS = [
        # Movement — priority=True so scrollable containers don't eat them
        Binding("up",    "move_up",    priority=True, show=False),
        Binding("down",  "move_down",  priority=True, show=False),
        Binding("left",  "move_left",  priority=True, show=False),
        Binding("right", "move_right", priority=True, show=False),
        Binding("w",     "move_up",    priority=True, show=False),
        Binding("s",     "move_down",  priority=True, show=False),
        Binding("a",     "move_left",  priority=True, show=False),
        Binding("d",     "move_right", priority=True, show=False),
        # Non-priority actions (modals can still receive these keys)
        Binding("x",     "dig",         show=False),
        Binding("f",     "fight",        show=False),
        Binding("v",     "toggle_view",  show=False),
        Binding("c",     "caste_order",  show=False),
        Binding("p",     "pause",        show=False),
        Binding("r",     "restart",      show=False),
        Binding("question_mark", "help", show=False),
        Binding("q",     "quit_game",    show=False),
    ]

    def __init__(self, seed: int | None = None) -> None:
        super().__init__()
        self._seed = seed
        self.world = S.World(seed=seed)
        self.paused = False
        self.closeup_mode = True   # True = closeup, False = colony
        self._last_serial = -1
        self._dig_dir: tuple[int, int] | None = None  # pending dig direction

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="main-layout"):
            with Vertical(id="map-area"):
                yield CloseupView(self, id="closeup-view")
                yield ColonyView(self, id="colony-view")
            with Vertical(id="side-panel"):
                yield StatusPanel(id="status-panel")
                yield ActionsPanel(id="actions-panel")
                yield EventLog(id="event-log")
        yield Footer()

    def on_mount(self) -> None:
        # Start with colony view hidden
        self.query_one("#colony-view").display = False
        # Sim tick every 0.2s
        self.set_interval(0.2, self._sim_tick)
        # UI refresh every 0.5s
        self.set_interval(0.5, self._refresh_ui)
        # Initial UI update
        self._refresh_ui()

    # ------------------------------------------------------------------
    # Sim tick
    # ------------------------------------------------------------------

    def _sim_tick(self) -> None:
        if self.paused:
            return
        result = self.world.tick()
        log = self.query_one(EventLog)
        for ev in result.events:
            if "killed" in ev:
                log.push(ev, "red")
            elif "egg" in ev or "larva" in ev:
                log.push(ev, "green")
            elif "WIN" in ev.upper() or "win" in ev:
                log.push(ev, "bold green")
            elif "lose" in ev or "DIED" in ev:
                log.push(ev, "bold red")
            elif "house" in ev.lower():
                log.push(ev, "bold magenta")
            else:
                log.push(ev, "dim")

        if result.won or result.lost:
            self.paused = True

    # ------------------------------------------------------------------
    # UI refresh
    # ------------------------------------------------------------------

    def _refresh_ui(self) -> None:
        snap = self.world.state_snapshot()
        if snap["serial"] == self._last_serial:
            return
        self._last_serial = snap["serial"]

        self.query_one(StatusPanel).refresh_panel(snap, self.paused)

        if self.closeup_mode:
            self.query_one(CloseupView).refresh()
        else:
            self.query_one(ColonyView).refresh()

    # ------------------------------------------------------------------
    # Movement actions — guard with modal check
    # ------------------------------------------------------------------

    def _modal_open(self) -> bool:
        return len(self.screen_stack) > 1

    def action_move_up(self) -> None:
        if self._modal_open() or not self.closeup_mode:
            return
        msg = self.world.move_player(0, -1)
        self._handle_move_result(msg)

    def action_move_down(self) -> None:
        if self._modal_open() or not self.closeup_mode:
            return
        msg = self.world.move_player(0, 1)
        self._handle_move_result(msg)

    def action_move_left(self) -> None:
        if self._modal_open() or not self.closeup_mode:
            return
        msg = self.world.move_player(-1, 0)
        self._handle_move_result(msg)

    def action_move_right(self) -> None:
        if self._modal_open() or not self.closeup_mode:
            return
        msg = self.world.move_player(1, 0)
        self._handle_move_result(msg)

    def _handle_move_result(self, msg: str | None) -> None:
        if not msg:
            return
        log = self.query_one(EventLog)
        if "food" in msg:
            log.push(msg, "yellow")
        elif "killed" in msg:
            log.push(msg, "red bold")
        elif msg == "blocked":
            pass  # silent — too noisy
        else:
            log.push(msg, "dim")
        # Auto-deposit food if near queen
        deposit_msg = self.world.deposit_food()
        if deposit_msg:
            log.push(deposit_msg, "green bold")

    # ------------------------------------------------------------------
    # Other actions
    # ------------------------------------------------------------------

    def action_dig(self) -> None:
        if self._modal_open():
            return
        # Dig in the direction the player last moved, or prompt for it
        # For simplicity: try to dig downward first, then forward
        for dx, dy in [(0, 1), (1, 0), (0, -1), (-1, 0)]:
            msg = self.world.dig(dx, dy)
            if msg:
                self.query_one(EventLog).push(msg, "dim yellow")
                self.query_one(CloseupView).refresh()
                return

    def action_fight(self) -> None:
        if self._modal_open():
            return
        pa = self.world.player_ant
        enemy = self.world._find_nearest_enemy(pa.x, pa.y, S.RED, radius=3)
        if enemy:
            kill_msg = self.world._resolve_fight(pa, enemy)
            log = self.query_one(EventLog)
            if kill_msg:
                log.push(kill_msg, "red bold")
            else:
                log.push(f"bit {enemy.caste} (hp={enemy.hp})", "red")
            self.query_one(CloseupView).refresh()
        else:
            self.query_one(EventLog).push("no enemy in range", "dim")

    def action_toggle_view(self) -> None:
        if self._modal_open():
            return
        self.closeup_mode = not self.closeup_mode
        closeup = self.query_one("#closeup-view")
        colony = self.query_one("#colony-view")
        closeup.display = self.closeup_mode
        colony.display = not self.closeup_mode
        mode_name = "close-up" if self.closeup_mode else "colony"
        self.query_one(EventLog).push(f"switched to {mode_name} view", "cyan")

    def action_caste_order(self) -> None:
        if self._modal_open():
            return

        def _on_caste(caste: str | None) -> None:
            if caste:
                self.world.issue_caste_order(caste)
                self.query_one(EventLog).push(f"caste order: {caste}", "cyan")

        self.push_screen(CasteScreen(), _on_caste)

    def action_pause(self) -> None:
        if self._modal_open():
            return
        self.paused = not self.paused
        state = "PAUSED" if self.paused else "RESUMED"
        self.query_one(EventLog).push(state, "yellow")
        self.query_one(StatusPanel).refresh_panel(
            self.world.state_snapshot(), self.paused
        )

    def action_restart(self) -> None:
        if self._modal_open():
            return
        self.world = S.World(seed=self._seed)
        self.paused = False
        self._last_serial = -1
        self.query_one(EventLog).clear()
        self.query_one(EventLog).push("game restarted", "yellow")
        self._refresh_ui()

    def action_help(self) -> None:
        if self._modal_open():
            return
        self.push_screen(HelpScreen())

    def action_quit_game(self) -> None:
        if self._modal_open():
            return

        def _on_confirm(confirmed: bool | None) -> None:
            if confirmed:
                self.exit()

        self.push_screen(ConfirmQuitScreen(), _on_confirm)
