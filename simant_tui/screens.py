"""Modal screens for SimAnt TUI.

All modals use event.stop() + event.prevent_default() on dismiss to
prevent key events from bubbling back to the app layer.
"""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.events import Key
from textual.screen import ModalScreen
from textual.widgets import Static

from . import sim as S


# ---------------------------------------------------------------------------
# Help screen
# ---------------------------------------------------------------------------

HELP_TEXT = """[bold yellow]SimAnt TUI — Help[/]

[bold]MOVEMENT[/]
  wasd / arrow keys — move your ant
  v                 — toggle close-up ↔ colony view

[bold]ACTIONS[/]
  x   — dig adjacent cell (workers only)
  f   — fight nearest enemy ant
  c   — set caste production order
  p   — pause / unpause

[bold]GOAL[/]
  Found a colony: queen → breed workers → forage food.
  Workers forage seeds and carry them back to the queen.
  Build up soldiers to fight the red colony.
  Wipe out the red colony OR invade the house to win!

[bold]CASTES[/]
  [white]a[/] worker   — forages food, digs tunnels
  [white]A[/] soldier  — fights enemies (strong)
  [white]b[/] breeder  — lays extra eggs
  [white]Q[/] queen    — colony founder, lays eggs
  [white]e[/] egg      — hatches into larva
  [white]l[/] larva    — hatches into adult

[bold]TERRAIN[/]
  [white]░▒[/]  packed dirt (dig to traverse)
  [white]· [/]  tunnel (passable)
  [white].,♣[/] surface/grass (free movement)
  [white]█▓[/]  wall (house mode)
  [white]▤▥[/]  pantry (crumbs!)

[bold]FOOD[/]
  [yellow]s[/]  seed (surface)   [yellow]c[/]  crumb (house)
  [white]*[/]  debris (dead ant, small food value)

[dim]Press Escape or ? to close[/]
"""


class HelpScreen(ModalScreen[None]):
    BINDINGS = [
        Binding("escape", "close", show=False),
        Binding("question_mark", "close", show=False),
        Binding("q", "close", show=False),
    ]

    def compose(self) -> ComposeResult:
        with Static(classes="modal-box"):
            yield Static(HELP_TEXT, id="help-text")

    def action_close(self) -> None:
        self.dismiss(None)

    def on_key(self, event: Key) -> None:
        if event.key in ("escape", "question_mark", "q"):
            event.stop()
            event.prevent_default()
            self.dismiss(None)


# ---------------------------------------------------------------------------
# Caste order screen
# ---------------------------------------------------------------------------

class CasteScreen(ModalScreen[str | None]):
    BINDINGS = [
        Binding("escape", "close", show=False),
        Binding("1",      "select_1", show=False),
        Binding("2",      "select_2", show=False),
        Binding("3",      "select_3", show=False),
    ]

    def compose(self) -> ComposeResult:
        with Static(classes="modal-box"):
            yield Static("[bold]Set Caste Production Order[/]\n", id="caste-title")
            yield Static("1  →  Worker  (forage + dig)", id="opt1")
            yield Static("2  →  Soldier (fight)", id="opt2")
            yield Static("3  →  Breeder (lay eggs)", id="opt3")
            yield Static("\n[dim]Press 1/2/3 or Escape[/]", id="caste-hint")

    def action_close(self) -> None:
        self.dismiss(None)

    def action_select_1(self) -> None:
        self.dismiss(S.WORKER)

    def action_select_2(self) -> None:
        self.dismiss(S.SOLDIER)

    def action_select_3(self) -> None:
        self.dismiss(S.BREEDER)

    def on_key(self, event: Key) -> None:
        if event.key == "escape":
            event.stop()
            event.prevent_default()
            self.dismiss(None)


# ---------------------------------------------------------------------------
# Confirm quit screen
# ---------------------------------------------------------------------------

class ConfirmQuitScreen(ModalScreen[bool | None]):
    BINDINGS = [
        Binding("y",      "confirm_yes", show=False),
        Binding("n",      "confirm_no",  show=False),
        Binding("escape", "confirm_no",  show=False),
    ]

    def compose(self) -> ComposeResult:
        with Static(classes="modal-box"):
            yield Static("[bold red]Quit SimAnt?[/]\n", id="quit-title")
            yield Static("[white]y[/] = yes    [white]n / Esc[/] = no", id="quit-hint")

    def action_confirm_yes(self) -> None:
        self.dismiss(True)

    def action_confirm_no(self) -> None:
        self.dismiss(False)

    def on_key(self, event: Key) -> None:
        if event.key in ("n", "escape"):
            event.stop()
            event.prevent_default()
            self.dismiss(False)
        elif event.key == "y":
            event.stop()
            event.prevent_default()
            self.dismiss(True)
