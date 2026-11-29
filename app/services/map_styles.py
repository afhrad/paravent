"""How a world's maps are drawn (documentation/MAPS.md §7b): its name styles, the four
built in and the gamemaster's own, the hex grid's line, the pins' names, and each kind of
pin's icon and colour. One style per world, kept in ``library/map_styles.json`` under the
world's id; a world without one reads the defaults, which look as maps always did."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from app.models.gamestate import MapKindStyle, MapNameStyle, MapStyle
from app.services.i18n import Translatable
from app.store.gamestate import GameStateStore

# The four name styles every world has; their words and look may change, never their key,
# as names written in them keep it.
BUILT_IN = ("settlement", "region", "water", "feature")
DEFAULT_NAMES: tuple[MapNameStyle, ...] = (
    MapNameStyle(key="settlement", name="Settlement", bold=True),
    MapNameStyle(key="region", name="Region", bold=True, caps=True, spacing=0.3, scale=1.5),
    MapNameStyle(key="water", name="Water", italic=True, scale=1.1),
    MapNameStyle(key="feature", name="Feature", italic=True, scale=0.8),
)
# The icons a kind of pin may take, from Paravent's own set (static/icons.svg).
PIN_ICONS: tuple[str, ...] = (
    "map", "map-pin", "map-pinned", "castle", "landmark", "door-open", "ship", "flag",
    "compass", "crown", "shield", "swords", "skull", "flame", "snowflake", "zap", "sun",
    "moon", "gem", "coins", "vault", "scroll", "book-open", "notebook-pen", "send",
    "circle-user", "users", "handshake", "heart", "eye", "target", "footprints",
    "hourglass", "sparkles", "wand-sparkles", "brain", "orbit", "award", "tag", "hexagon",
    "triangle-alert", "circle-help", "info",
)  # fmt: skip
MAX_NAME_STYLES = 24
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class MapStyleError(Translatable):
    """A map style that cannot be kept as given."""


def colour(value: str) -> str:
    """A colour as stored: ``#rrggbb`` in lower case, or empty for the theme's."""
    value = value.strip()
    return value.lower() if _HEX.match(value) else ""


def slug(name: str, taken: set[str]) -> str:
    """A key for a new name style from its name, not among ``taken``."""
    base = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")[:20] or "style"
    key, n = base, 2
    while key in taken:
        key, n = f"{base}-{n}", n + 1
    return key


class MapStyles:
    """Each world's map style."""

    def __init__(self, store: GameStateStore) -> None:
        self._store = store

    def of(self, world_id: str) -> MapStyle:
        """The world's map style, the defaults for what it never set; the built-in name
        styles are always there, first, in their order."""
        found = self._store.map_styles.find(world_id) or MapStyle(id=world_id)
        own = {n.key: n for n in found.names}
        names = [own.get(d.key, d) for d in DEFAULT_NAMES]
        names += [n for n in found.names if n.key not in BUILT_IN]
        return found.model_copy(update={"names": names})

    def keys(self, world_id: str) -> set[str]:
        """The name styles a name on the world's maps may be written in."""
        return {n.key for n in self.of(world_id).names}

    def heights(self, world_id: str) -> dict[str, float]:
        """Each name style's text height, in percent of a map's longer side."""
        return {n.key: n.scale for n in self.of(world_id).names}

    def save(
        self,
        world_id: str,
        *,
        names: Sequence[Mapping[str, object]],
        grid: Mapping[str, object],
        pin_text: Mapping[str, object],
        kinds: Mapping[str, Mapping[str, str]],
    ) -> MapStyle:
        """Keep the world's map style from the editor's fields: each name style (a
        built-in one by its key, a new one keyed from its name, one marked ``drop``
        left out unless built in), the grid's line, the pins' names, each kind's icon and
        colour (an icon not in the set is the kind's own)."""
        styles: list[MapNameStyle] = []
        taken: set[str] = set()
        for fields in names:
            name = " ".join(str(fields.get("name", "")).split())[:40]
            key = str(fields.get("key", ""))
            built_in = key in BUILT_IN
            if fields.get("drop") and not built_in:
                continue
            if not name:
                if built_in:
                    name = next(d.name for d in DEFAULT_NAMES if d.key == key)
                else:
                    continue
            if not built_in and (not key or key in taken):
                key = slug(name, taken | set(BUILT_IN))
            if key in taken:
                continue
            taken.add(key)
            styles.append(
                MapNameStyle(
                    key=key,
                    name=name,
                    color=colour(str(fields.get("color", ""))),
                    font=_choice(fields.get("font"), ("body", "ui", "serif", "mono"), "body"),
                    bold=bool(fields.get("bold")),
                    italic=bool(fields.get("italic")),
                    caps=bool(fields.get("caps")),
                    spacing=_number(fields.get("spacing"), 0, 0, 1),
                    scale=_number(fields.get("scale"), 1, 0.2, 5),
                    opacity=_number(fields.get("opacity"), 1, 0.1, 1),
                )
            )
        if len(styles) > MAX_NAME_STYLES:
            raise MapStyleError("atlas.error.style_too_many")
        kept = {
            kind: MapKindStyle(
                icon=icon if (icon := str(value.get("icon", ""))) in PIN_ICONS else "",
                color=colour(str(value.get("color", ""))),
            )
            for kind, value in kinds.items()
        }
        style = MapStyle(
            id=world_id,
            names=styles,
            grid_color=colour(str(grid.get("color", ""))),
            grid_opacity=_number(grid.get("opacity"), 0.45, 0.05, 1),
            grid_width=_number(grid.get("width"), 1, 0.5, 6),
            pin_text_color=colour(str(pin_text.get("color", ""))),
            pin_text_size=_number(pin_text.get("size"), 12, 8, 32),
            pin_text_bold=bool(pin_text.get("bold")),
            pin_text_italic=bool(pin_text.get("italic")),
            kinds={k: v for k, v in kept.items() if v.icon or v.color},
        )
        self._store.map_styles.upsert(style)
        return self.of(world_id)

    def reset(self, world_id: str) -> MapStyle:
        """Back to the defaults: the world's maps drawn as Paravent draws them."""
        if self._store.map_styles.find(world_id) is not None:
            self._store.map_styles.delete(world_id)
        return self.of(world_id)


def _number(value: object, default: float, low: float, high: float) -> float:
    try:
        number = float(str(value).replace(",", "."))
    except ValueError:
        return default
    if number != number:  # NaN
        return default
    return round(min(max(number, low), high), 2)


def _choice(value: object, allowed: tuple[str, ...], default: str) -> str:  # noqa: ANN401
    text = str(value or "")
    return text if text in allowed else default


__all__ = [
    "BUILT_IN",
    "DEFAULT_NAMES",
    "PIN_ICONS",
    "MapStyleError",
    "MapStyles",
    "colour",
    "slug",
]
