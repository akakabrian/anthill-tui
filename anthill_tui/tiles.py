"""Tile rendering tables for SimAnt TUI.

Maps (terrain, food, ant-caste, side) → (glyph, Rich style).
Pattern cycling: (x + y) & 1 keys a 2-glyph tuple for terrain variety.
"""

from __future__ import annotations

from rich.style import Style

# ---------------------------------------------------------------------------
# Terrain glyph patterns — 2-glyph tuples keyed by (x+y)&1
# ---------------------------------------------------------------------------

TERRAIN_PATTERN: dict[str, tuple[str, str]] = {
    "dirt":    ("▒", "░"),
    "tunnel":  ("·", " "),
    "surface": (".", ","),
    "grass":   ("♣", "^"),
    "wall":    ("█", "▓"),
    "pantry":  ("▤", "▥"),
}

# ---------------------------------------------------------------------------
# Terrain background colors (subtle tints)
# ---------------------------------------------------------------------------

TERRAIN_BG: dict[str, str] = {
    "dirt":    "rgb(40,25,10)",
    "tunnel":  "rgb(20,15,8)",
    "surface": "rgb(20,40,10)",
    "grass":   "rgb(15,35,8)",
    "wall":    "rgb(30,30,30)",
    "pantry":  "rgb(50,40,20)",
}

TERRAIN_FG: dict[str, str] = {
    "dirt":    "rgb(100,70,40)",
    "tunnel":  "rgb(60,45,25)",
    "surface": "rgb(60,100,30)",
    "grass":   "rgb(40,90,20)",
    "wall":    "rgb(120,120,120)",
    "pantry":  "rgb(180,150,80)",
}

# ---------------------------------------------------------------------------
# Food glyphs
# ---------------------------------------------------------------------------

FOOD_GLYPH: dict[int, str] = {
    0: "",      # FOOD_NONE
    1: "s",     # FOOD_SEED
    2: "c",     # FOOD_CRUMB
    3: "*",     # FOOD_DEBRIS
}

FOOD_STYLE: dict[int, Style] = {
    0: Style.null(),
    1: Style(color="rgb(220,200,80)", bold=True),
    2: Style(color="rgb(200,160,60)", bold=True),
    3: Style(color="rgb(150,100,50)"),
}

# ---------------------------------------------------------------------------
# Ant glyphs and styles by (caste, side)
# BLACK=0, RED=1
# ---------------------------------------------------------------------------

ANT_GLYPH: dict[tuple[str, int], str] = {
    ("worker",  0): "a",
    ("soldier", 0): "A",
    ("breeder", 0): "b",
    ("queen",   0): "Q",
    ("larva",   0): "l",
    ("egg",     0): "e",
    ("worker",  1): "a",
    ("soldier", 1): "A",
    ("breeder", 1): "b",
    ("queen",   1): "Q",
    ("larva",   1): "l",
    ("egg",     1): "e",
}

# Black colony: dark/charcoal
_BLACK_ANT_BASE = "rgb(30,30,30)"
# Red colony: red
_RED_ANT_BASE   = "rgb(200,40,20)"

ANT_STYLE: dict[tuple[str, int], Style] = {
    ("worker",  0): Style(color="rgb(80,80,80)",    bold=False),
    ("soldier", 0): Style(color="rgb(40,40,40)",    bold=True),
    ("breeder", 0): Style(color="rgb(120,100,160)", bold=True),
    ("queen",   0): Style(color="rgb(220,200,60)",  bold=True),
    ("larva",   0): Style(color="rgb(140,130,100)"),
    ("egg",     0): Style(color="rgb(200,195,170)"),
    ("worker",  1): Style(color="rgb(200,60,30)",   bold=False),
    ("soldier", 1): Style(color="rgb(220,30,10)",   bold=True),
    ("breeder", 1): Style(color="rgb(200,80,130)",  bold=True),
    ("queen",   1): Style(color="rgb(240,180,20)",  bold=True),
    ("larva",   1): Style(color="rgb(180,140,110)"),
    ("egg",     1): Style(color="rgb(220,200,180)"),
}

# Player ant: bright yellow cursor highlight
PLAYER_STYLE = Style(color="rgb(255,240,60)", bold=True, underline=True)

# Pheromone overlay style
PHEROMONE_STYLE = Style(color="rgb(60,150,80)", dim=True)

# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def terrain_glyph(terrain: str, x: int, y: int) -> str:
    pat = TERRAIN_PATTERN.get(terrain, ("?", "?"))
    return pat[(x + y) & 1]


def terrain_style(terrain: str) -> Style:
    fg = TERRAIN_FG.get(terrain, "rgb(150,150,150)")
    bg = TERRAIN_BG.get(terrain, "rgb(0,0,0)")
    return Style(color=fg, bgcolor=bg)


_UNKNOWN_STYLE = Style(color="magenta", bold=True)


def ant_style(caste: str, side: int, is_player: bool = False) -> Style:
    if is_player:
        return PLAYER_STYLE
    return ANT_STYLE.get((caste, side), _UNKNOWN_STYLE)


def ant_glyph(caste: str, side: int) -> str:
    return ANT_GLYPH.get((caste, side), "?")
