"""A map drawn as one picture, with what lies on it (documentation/MAPS.md §9b): the
part of the original asked for, scaled to a size a phone shows, its roads, names, pins
and hex grid drawn on in the picture's own proportions, for a handout or to download.

Drawn by Pillow from the original, never from the tiles, so it is as sharp as the
original allows; nothing here depends on the viewer.
"""

from __future__ import annotations

import io
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.models.gamestate import MapLabel, MapRoute, MapStyle, NameLook
from app.services.map_tiles import _allow

# The longest side of the picture made.
MAX_SIDE = 2400
# A pin's disc and its name, a road's width, in pixels of a picture 1200 across; a
# larger picture draws them larger, so they read the same on a screen.
PIN_RADIUS = 9
PIN_TEXT = 18
UNIT_SIDE = 1200
# A pin's colour by kind, and a road's by its kind (the viewer's own, MAPS.md §6, §8).
PIN_COLOURS = {
    "place": (69, 96, 220),
    "npc": (150, 70, 170),
    "encounter": (190, 50, 50),
    "treasure": (200, 150, 30),
    "adventure": (40, 130, 110),
    "chapter": (40, 130, 110),
    "map": (60, 60, 60),
    "character": (30, 120, 60),
    "quest": (200, 110, 30),
    "faction": (110, 60, 40),
    "handout": (90, 90, 150),
    "session": (120, 110, 90),
    "reference": (80, 80, 80),
    "note": (120, 110, 90),
}
ROUTE_COLOURS = {
    "road": (120, 72, 30),
    "trail": (160, 120, 70),
    "river": (40, 100, 190),
    "sea": (30, 130, 150),
    "": (90, 90, 90),
}
LABEL_COLOURS = {"water": (30, 80, 150)}
INK = (30, 26, 22)
# How far a curve of 100 bends a name, and the letter spacing a bent name gains at full
# curve, in letter heights: as the viewer draws it (static/js/map.js curvedText).
CURVE_MAX = math.pi * 0.6
CURVE_SPACING = 0.12
PAPER = (255, 253, 248)


# From the original's pixels to the picture's.
Placer = Callable[[float, float], tuple[float, float]]


@dataclass(frozen=True)
class Mark:
    """A pin as the picture draws it: where, its name, its kind."""

    x: float
    y: float
    text: str
    kind: str


@dataclass(frozen=True)
class Hexes:
    """The hex grid as the picture draws it: across in the original's pixels."""

    across: float
    orientation: str
    x: float
    y: float


@lru_cache(maxsize=32)
def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    return ImageFont.load_default(size=max(6, size))


def area_of(width: int, height: int, box: Sequence[float] | None) -> tuple[int, int, int, int]:
    """The part of the original to draw, ``(left, top, right, bottom)``: ``box`` (``x, y,
    width, height``) kept inside the picture, or the whole of it."""
    if box is None or len(box) != 4 or not all(math.isfinite(v) for v in box):
        return 0, 0, width, height
    x, y, w, h = box
    left, top = max(0, int(x)), max(0, int(y))
    right, bottom = min(width, int(math.ceil(x + w))), min(height, int(math.ceil(y + h)))
    if right - left < 16 or bottom - top < 16:
        return 0, 0, width, height
    return left, top, right, bottom


def render(
    source: Path,
    max_pixels: int,
    *,
    area: tuple[int, int, int, int],
    marks: Sequence[Mark] = (),
    labels: Sequence[MapLabel] = (),
    routes: Sequence[MapRoute] = (),
    hexes: Hexes | None = None,
    max_side: int = MAX_SIDE,
    style: MapStyle | None = None,
    trail: Sequence[Sequence[Sequence[float]]] = (),
    party: tuple[float, float] | None = None,
) -> bytes:
    """The part ``area`` of the original, at most ``max_side`` on its long side, with the
    roads, the hex grid, the names and the pins drawn on, as a PNG's bytes; in the
    world's map ``style`` where it sets a colour, capitals, spacing or the pins' size.
    ``trail`` is the party's way, each leg its points, dotted over the roads; ``party``
    where it is now, a marker above everything (documentation/MAPS.md §8c)."""
    _allow(max_pixels)
    left, top, right, bottom = area
    with Image.open(source) as opened:
        picture = opened.crop(area).convert("RGB")
    w, h = right - left, bottom - top
    k = min(1.0, max_side / max(w, h))
    if k < 1:
        picture = picture.resize(
            (max(1, round(w * k)), max(1, round(h * k))), Image.Resampling.LANCZOS
        )

    def at(x: float, y: float) -> tuple[float, float]:
        return (x - left) * k, (y - top) * k

    unit = max(1.0, max(picture.size) / UNIT_SIDE)
    if hexes is not None and hexes.across * k >= 10:
        # On a layer of its own, so the style's opacity shows the map through it.
        lines = Image.new("RGBA", picture.size, (0, 0, 0, 0))
        colour = _rgb(style.grid_color) if style and style.grid_color else (20, 20, 20)
        alpha = round(255 * (style.grid_opacity if style else 0.45))
        width = round(unit * (style.grid_width if style else 1))
        _grid(ImageDraw.Draw(lines), hexes, area, k, max(1, width), (*colour, alpha))
        picture = Image.alpha_composite(picture.convert("RGBA"), lines).convert("RGB")
    draw = ImageDraw.Draw(picture)
    for route in routes:
        _route(draw, route, at, unit)
    looks = {n.key: n for n in style.names} if style else {}
    for label in labels:
        _label(picture, label, at, k, label.look or looks.get(label.style))
    for leg in trail:
        _trail(draw, [at(x, y) for x, y in leg], unit)
    for mark in marks:
        _mark(draw, mark, at, picture.size, unit, style)
    if party is not None:
        _party(draw, at(*party), unit)
    out = io.BytesIO()
    picture.save(out, "PNG", optimize=True)
    return out.getvalue()


def _route(draw: ImageDraw.ImageDraw, route: MapRoute, at: Placer, unit: float) -> None:
    points = [at(x, y) for x, y in route.points]
    if len(points) < 2:
        return
    colour = ROUTE_COLOURS.get(route.kind, ROUTE_COLOURS[""])
    for index, stretch in enumerate(route.stretches):
        end = (
            route.stretches[index + 1].start
            if index + 1 < len(route.stretches)
            else len(points) - 1
        )
        part = points[stretch.start : end + 1]
        if len(part) < 2:
            continue
        width = round((6 if stretch.difficult else 4) * unit)
        draw.line(part, fill=PAPER, width=width + round(3 * unit), joint="curve")
        draw.line(part, fill=colour, width=width, joint="curve")


# The trail as the viewer dots it, and the party's marker as it draws it.
TRAIL_COLOUR = (69, 96, 220)
PARTY_COLOUR = (47, 143, 91)


def _trail(draw: ImageDraw.ImageDraw, points: Sequence[tuple[float, float]], unit: float) -> None:
    """One leg of the party's way: round dots along it, as on the map."""
    radius, gap = 2 * unit, 9 * unit
    for (x1, y1), (x2, y2) in zip(points, points[1:], strict=False):
        length = max(1.0, ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5)
        for i in range(int(length // gap) + 1):
            x, y = x1 + (x2 - x1) * i * gap / length, y1 + (y2 - y1) * i * gap / length
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=TRAIL_COLOUR)


def _party(draw: ImageDraw.ImageDraw, at: tuple[float, float], unit: float) -> None:
    """Where the party is: a filled disc in a paper ring, ringed again."""
    x, y = at
    outer, ring, inner = 14 * unit, 11 * unit, 8 * unit
    draw.ellipse((x - outer, y - outer, x + outer, y + outer), fill=PARTY_COLOUR)
    draw.ellipse((x - ring, y - ring, x + ring, y + ring), fill=PAPER)
    draw.ellipse((x - inner, y - inner, x + inner, y + inner), fill=PARTY_COLOUR)


def _rgb(value: str) -> tuple[int, int, int]:
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def _label(
    picture: Image.Image, label: MapLabel, at: Placer, k: float, look: NameLook | None = None
) -> None:
    size = round(label.size * k)
    if size < 6:
        return
    text = label.text
    caps = look.caps if look is not None else label.style == "region"
    spaced = look.spacing >= 0.15 if look is not None else label.style == "region"
    if caps:
        text = text.upper()
    if spaced:
        text = " ".join(text)
    colour = (
        _rgb(look.color) if look is not None and look.color else LABEL_COLOURS.get(label.style, INK)
    )
    font = _font(size)
    stroke = max(1, size // 8)
    if abs(label.curve) >= 1:
        _curved(
            picture,
            label,
            text,
            font,
            stroke,
            at(label.x, label.y),
            colour,
            look.opacity if look is not None else 1,
        )
        return
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    box = probe.textbbox((0, 0), text, font=font, stroke_width=stroke)
    tw, th = int(box[2] - box[0]) + 2, int(box[3] - box[1]) + 2
    stamp = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    ImageDraw.Draw(stamp).text(
        (-box[0] + 1, -box[1] + 1),
        text,
        font=font,
        fill=(*colour, 255),
        stroke_width=stroke,
        stroke_fill=(*PAPER, 220),
    )
    stamp = _faded(stamp, look.opacity if look is not None else 1)
    if label.angle:
        # The viewer turns clockwise, Pillow the other way round.
        stamp = stamp.rotate(-label.angle, expand=True, resample=Image.Resampling.BICUBIC)
    x, y = at(label.x, label.y)
    picture.paste(stamp, (round(x - stamp.width / 2), round(y - stamp.height / 2)), stamp)


def _stamp(
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    stroke: int,
    fill: tuple[int, int, int, int],
) -> Image.Image:
    """``text`` drawn alone on a transparent picture just large enough, centred."""
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    box = probe.textbbox((0, 0), text, font=font, stroke_width=stroke)
    tw, th = int(box[2] - box[0]) + 2, int(box[3] - box[1]) + 2
    stamp = Image.new("RGBA", (max(tw, 1), max(th, 1)), (0, 0, 0, 0))
    ImageDraw.Draw(stamp).text(
        (-box[0] + 1, -box[1] + 1),
        text,
        font=font,
        fill=fill,
        stroke_width=stroke,
        stroke_fill=(*PAPER, 220),
    )
    return stamp


def _faded(stamp: Image.Image, opacity: float) -> Image.Image:
    """``stamp`` as see-through as ``opacity`` says (1: as it is)."""
    if opacity >= 1:
        return stamp
    stamp.putalpha(stamp.getchannel("A").point(lambda a: round(a * opacity)))
    return stamp


def _curved(
    picture: Image.Image,
    label: MapLabel,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    stroke: int,
    centre: tuple[float, float],
    colour: tuple[int, int, int] = INK,
    opacity: float = 1,
) -> None:
    """A curved name, letter by letter along a circle's arc, as the viewer bends it
    (static/js/map.js curvedText): its middle at the label's spot, the whole spanning
    ``curve`` percent of ``CURVE_MAX``, its letters spaced a little wider the more it
    bends, then turned by its angle."""
    amount = abs(label.curve) / 100
    gap = font.size * (0.03 + CURVE_SPACING * amount) if hasattr(font, "size") else 0.0
    widths = [float(font.getlength(ch)) + gap for ch in text]
    total = sum(widths) or 1.0
    bend = amount * CURVE_MAX
    radius = total / bend
    up = label.curve > 0
    turn = math.radians(label.angle)
    fill = (*colour, 255)
    walked = -total / 2
    for ch, width in zip(text, widths, strict=True):
        alpha = (walked + width / 2) / radius
        walked += width
        if not ch.strip():
            continue
        # On the arc, relative to the name's middle: up arches over, down sags under.
        dx = radius * math.sin(alpha)
        dy = radius * (1 - math.cos(alpha)) * (1 if up else -1)
        tilt = alpha if up else -alpha
        x = centre[0] + dx * math.cos(turn) - dy * math.sin(turn)
        y = centre[1] + dx * math.sin(turn) + dy * math.cos(turn)
        stamp = _faded(_stamp(ch, font, stroke, fill), opacity).rotate(
            -math.degrees(tilt + turn), expand=True, resample=Image.Resampling.BICUBIC
        )
        picture.paste(stamp, (round(x - stamp.width / 2), round(y - stamp.height / 2)), stamp)


def _mark(
    draw: ImageDraw.ImageDraw,
    mark: Mark,
    at: Placer,
    size: tuple[int, int],
    unit: float,
    style: MapStyle | None = None,
) -> None:
    x, y = at(mark.x, mark.y)
    r = PIN_RADIUS * unit
    if not (-r <= x <= size[0] + r and -r <= y <= size[1] + r):
        return
    edge = round(3 * unit)
    draw.ellipse(
        (x - r, y - r, x + r, y + r),
        fill=_rgb(look.color)
        if style and (look := style.kinds.get(mark.kind)) and look.color
        else PIN_COLOURS.get(mark.kind, INK),
        outline=PAPER,
        width=edge,
    )
    if mark.text:
        text_size = PIN_TEXT * (style.pin_text_size / 12 if style else 1)
        draw.text(
            (x + r + 4 * unit, y),
            mark.text,
            font=_font(round(text_size * unit)),
            fill=_rgb(style.pin_text_color) if style and style.pin_text_color else INK,
            anchor="lm",
            stroke_width=edge,
            stroke_fill=PAPER,
        )


def _grid(
    draw: ImageDraw.ImageDraw,
    hexes: Hexes,
    area: tuple[int, int, int, int],
    k: float,
    width: int = 1,
    colour: tuple[int, ...] = (20, 20, 20),
) -> None:
    """The hexes over ``area``, as the viewer draws them (static/js/map.js drawGrid)."""
    left, top, right, bottom = area
    d = hexes.across
    r = d / math.sqrt(3)
    flat = hexes.orientation != "pointy"
    step_a, step_b = (1.5 * r, d) if flat else (d, 1.5 * r)
    a_lo, a_hi = (left, right) if flat else (top, bottom)
    b_lo, b_hi = (top, bottom) if flat else (left, right)
    oa, ob = (hexes.x, hexes.y) if flat else (hexes.y, hexes.x)
    turn = 0.0 if flat else math.pi / 6
    for a in range(math.floor((a_lo - oa) / step_a) - 1, math.ceil((a_hi - oa) / step_a) + 2):
        shift = step_b / 2 if a % 2 else 0.0
        first = math.floor((b_lo - ob - shift) / step_b) - 1
        last = math.ceil((b_hi - ob - shift) / step_b) + 1
        for b in range(first, last + 1):
            ca, cb = oa + a * step_a, ob + b * step_b + shift
            cx, cy = (ca, cb) if flat else (cb, ca)
            corners = [
                (
                    (cx + r * math.cos(math.pi / 3 * i + turn) - left) * k,
                    (cy + r * math.sin(math.pi / 3 * i + turn) - top) * k,
                )
                for i in range(7)
            ]
            draw.line(corners, fill=colour, width=width)
