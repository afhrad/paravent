"""A world's map style on its map pages (documentation/MAPS.md §7b): the style sheet that
draws its names, pins and kinds as the gamemaster set them, what the viewer needs to
measure and size names, and the dialog that edits it all."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from htpy import (
    Element,
    b,
    button,
    details,
    div,
    fieldset,
    form,
    label,
    legend,
    option,
    p,
    select,
    span,
    summary,
    table,
    tbody,
    td,
    th,
    thead,
    tr,
)
from htpy import input as input_el
from htpy import style as style_el
from markupsafe import Markup

from app.models.gamestate import MapNameStyle, MapStyle, NameLook
from app.services.map_styles import BUILT_IN, DEFAULT_NAMES, PIN_ICONS
from app.ui.context import Page
from app.ui.forms import hidden
from app.ui.icons import icon
from app.ui.tokens import KIND_ICONS
from app.ui.tool_dialog import tool_dialog

# The fonts a name style may take: the theme's three and a book face.
FONTS = {
    "body": "var(--font-body)",
    "ui": "var(--font-ui)",
    "serif": "Georgia, 'Times New Roman', serif",
    "mono": "var(--font-mono)",
}
# The kinds of pin, in the pin dialog's order, notes last.
PIN_KINDS = (
    "place", "npc", "encounter", "treasure", "adventure", "chapter", "map", "character",
    "quest", "faction", "handout", "session", "reference", "note",
)  # fmt: skip


def _ink_on(colour: str) -> str:
    """Dark or light ink, whichever reads on ``colour`` (``#rrggbb``)."""
    r, g, b_ = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
    return "#1e1a16" if 0.299 * r + 0.587 * g + 0.114 * b_ > 150 else "#ffffff"


def _name_rule(name: MapNameStyle) -> str:
    parts = [
        f"font-family:{FONTS[name.font]}",
        f"font-weight:{700 if name.bold else 400}",
        f"font-style:{'italic' if name.italic else 'normal'}",
        f"text-transform:{'uppercase' if name.caps else 'none'}",
        f"letter-spacing:{name.spacing}em",
    ]
    if name.color:
        parts.append(f"color:{name.color}")
    if name.opacity < 1:
        parts.append(f"opacity:{name.opacity}")
    return f".map-stage .map-label-{name.key}{{{';'.join(parts)}}}"


def style_css(style: MapStyle) -> str:
    """The style sheet of a world's map style, every rule inside the map stage; keys and
    colours are held to their patterns by the model, so nothing else can enter it."""
    rules = [_name_rule(n) for n in style.names]
    pin = [
        f"font-size:{style.pin_text_size}px",
        f"font-weight:{700 if style.pin_text_bold else 400}",
        f"font-style:{'italic' if style.pin_text_italic else 'normal'}",
    ]
    if style.pin_text_color:
        pin.append(f"color:{style.pin_text_color}")
    rules.append(f".map-stage .map-pin-name{{{';'.join(pin)}}}")
    for kind, look in style.kinds.items():
        if look.color and kind in PIN_KINDS:
            rules.append(
                f".map-stage .tok-{kind}.tok-disc, .map-pin-hover .tok-{kind}.tok-disc"
                f"{{--tok-fill:{look.color};color:{_ink_on(look.color)}}}"
            )
    return "\n".join(rules)


def style_sheet(style: MapStyle) -> Element:
    """The ``<style>`` element of a world's map style, for the map's page."""
    return style_el[Markup(style_css(style))]


def names_json(style: MapStyle) -> list[dict[str, Any]]:
    """What the viewer needs of each name style: to measure a name for its curve, and
    the size a new name of it starts at."""
    return [
        {
            "key": n.key,
            "name": n.name,
            "bold": n.bold,
            "italic": n.italic,
            "caps": n.caps,
            "spacing": n.spacing,
            "scale": n.scale,
            "opacity": n.opacity,
            "font": FONTS[n.font],
        }
        for n in style.names
    ]


def look_json(look: NameLook | None) -> dict[str, Any] | None:
    """A name's own look as the viewer draws and measures it; None for its style's."""
    if look is None:
        return None
    return {**look.model_dump(), "css_font": FONTS[look.font]}


def kind_icon(style: MapStyle, kind: str) -> str | None:
    """The icon the world gives a kind of pin, None for the kind's own."""
    look = style.kinds.get(kind)
    return look.icon if look is not None and look.icon else None


def _colour_field(name: str, value: str, caption: str) -> Element:
    """A colour, or the theme's: the picker and a box saying whether it counts."""
    return span(class_="style-colour")[
        input_el(
            type="checkbox",
            name=f"{name}_on",
            value="1",
            checked=bool(value),
            aria_label=caption,
            title=caption,
        ),
        input_el(type="color", name=name, value=value or "#4560dc", aria_label=caption),
    ]


def _check(name: str, on: bool, caption: str) -> Element:
    return label(class_="check-inline")[
        input_el(type="checkbox", name=name, value="1", checked=on), span[caption]
    ]


def _toggle(name: str, on: bool, caption: str, glyph: str) -> Element:
    """A tick drawn as a small letter button (B, I, AA), so a row stays narrow."""
    return label(class_="style-toggle", title=caption)[
        input_el(
            type="checkbox", name=name, value="1", checked=on, class_="sr-only", aria_label=caption
        ),
        span(aria_hidden="true")[glyph],
    ]


def _name_row(page: Page, index: int, name: MapNameStyle | None) -> Element:
    """One name style's row; ``None`` the empty row that adds one."""
    t = page.t
    prefix = f"names-{index}-"
    built_in = name is not None and name.key in BUILT_IN
    shown = (
        t(f"atlas.label.style.{name.key}")
        if built_in and name is not None and name.name == _default_name(name.key)
        else (name.name if name else "")
    )
    return tr(class_="style-row" + (" style-new" if name is None else ""))[
        td[
            hidden(prefix + "key", name.key if name else ""),
            input_el(
                type="text",
                name=prefix + "name",
                value=shown,
                maxlength="40",
                placeholder=t("atlas.style.new_name") if name is None else None,
                aria_label=t("atlas.style.name"),
            ),
        ],
        td[_colour_field(prefix + "color", name.color if name else "", t("atlas.style.colour"))],
        td[
            select(name=prefix + "font", aria_label=t("atlas.style.font"))[
                [
                    option(value=k, selected=(name.font if name else "body") == k)[
                        t(f"atlas.style.font.{k}")
                    ]
                    for k in FONTS
                ]
            ]
        ],
        td(class_="style-flags")[
            _toggle(prefix + "bold", bool(name and name.bold), t("atlas.style.bold"), "B"),
            _toggle(prefix + "italic", bool(name and name.italic), t("atlas.style.italic"), "I"),
            _toggle(prefix + "caps", bool(name and name.caps), t("atlas.style.caps"), "AA"),
        ],
        td(class_="style-num", data_label=t("atlas.style.spacing"))[
            input_el(
                type="number",
                name=prefix + "spacing",
                min="0",
                max="1",
                step="0.05",
                value=str(name.spacing if name else 0),
                aria_label=t("atlas.style.spacing"),
            )
        ],
        td(class_="style-num", data_label=t("atlas.style.scale"))[
            input_el(
                type="number",
                name=prefix + "scale",
                min="0.2",
                max="5",
                step="0.1",
                value=str(name.scale if name else 1),
                aria_label=t("atlas.style.scale"),
            )
        ],
        td(class_="style-num", data_label=t("atlas.style.opacity"))[
            input_el(
                type="number",
                name=prefix + "opacity",
                min="0.1",
                max="1",
                step="0.05",
                value=str(name.opacity if name else 1),
                aria_label=t("atlas.style.opacity"),
            )
        ],
        td[
            None
            if built_in or name is None
            else _check(prefix + "drop", False, t("atlas.style.drop"))
        ],
    ]


def _default_name(key: str) -> str:
    return next((d.name for d in DEFAULT_NAMES if d.key == key), "")


def style_dialog(page: Page, action: str, style: MapStyle) -> Element:
    """The world's map style, to edit: its name styles (the four built in, the
    gamemaster's own, an empty row for one more), the hex grid's line, the pins' names,
    and each kind of pin's icon and colour."""
    t = page.t
    rows = [_name_row(page, i, n) for i, n in enumerate(style.names)]
    rows.append(_name_row(page, len(style.names), None))
    kinds = [
        tr(class_="style-row")[
            th(scope="row")[
                icon(kind_icon(style, k) or KIND_ICONS.get(k, "map-pin"), "sm"),
                " ",
                t(f"atlas.pin.kind.{k}"),
            ],  # fmt: skip
            td[
                select(name=f"kind-{k}-icon", aria_label=t("atlas.style.icon"))[
                    option(value="")[t("atlas.style.icon_own")],
                    [option(value=i, selected=kind_icon(style, k) == i)[i] for i in PIN_ICONS],
                ]
            ],
            td[
                _colour_field(
                    f"kind-{k}-color",
                    style.kinds[k].color if k in style.kinds else "",
                    t("atlas.style.colour"),
                )
            ],
        ]
        for k in PIN_KINDS
    ]
    return tool_dialog(
        page,
        "style",
        t("atlas.style.title"),
        form(method="post", action=action, class_="stack-form map-style-form")[
            p(class_="field-hint")[t("atlas.style.lede")],
            fieldset(class_="style-set")[
                legend[t("atlas.style.names")],
                div(class_="style-table-wrap")[
                    table(class_="style-table")[
                        thead[
                            tr[
                                th[t("atlas.style.name")],
                                th[t("atlas.style.colour")],
                                th[t("atlas.style.font")],
                                th[t("atlas.style.look")],
                                th[t("atlas.style.spacing")],
                                th[t("atlas.style.scale")],
                                th[t("atlas.style.opacity")],
                                th,
                            ]
                        ],
                        tbody[rows],
                    ]
                ],
                p(class_="field-hint")[t("atlas.style.names_hint")],
            ],
            fieldset(class_="style-set")[
                legend[t("atlas.style.grid")],
                div(class_="field-row")[
                    label(class_="style-field")[
                        span[t("atlas.style.colour")],
                        _colour_field("grid_color", style.grid_color, t("atlas.style.colour")),
                    ],
                    label(class_="style-field")[
                        span[t("atlas.style.opacity")],
                        input_el(
                            type="range",
                            name="grid_opacity",
                            min="0.05",
                            max="1",
                            step="0.05",
                            value=str(style.grid_opacity),
                        ),  # fmt: skip
                    ],
                    label(class_="style-field")[
                        span[t("atlas.style.width")],
                        input_el(
                            type="number",
                            name="grid_width",
                            min="0.5",
                            max="6",
                            step="0.5",
                            value=str(style.grid_width),
                        ),  # fmt: skip
                    ],
                ],
            ],
            fieldset(class_="style-set")[
                legend[t("atlas.style.pin_text")],
                div(class_="field-row")[
                    label(class_="style-field")[
                        span[t("atlas.style.colour")],
                        _colour_field("pin_color", style.pin_text_color, t("atlas.style.colour")),
                    ],
                    label(class_="style-field")[
                        span[t("atlas.style.size")],
                        input_el(
                            type="number",
                            name="pin_size",
                            min="8",
                            max="32",
                            step="1",
                            value=str(style.pin_text_size),
                        ),  # fmt: skip
                    ],
                    _check("pin_bold", style.pin_text_bold, t("atlas.style.bold")),
                    _check("pin_italic", style.pin_text_italic, t("atlas.style.italic")),
                ],
            ],
            details(class_="style-set style-kinds")[
                summary[b[t("atlas.style.kinds")]],
                table(class_="style-table")[tbody[kinds]],
            ],
            div(class_="form-actions")[
                button(type="submit", name="action", value="save", class_="btn btn-primary")[
                    icon("palette", "sm"), span[t("atlas.style.save")]
                ],
                button(type="submit", name="action", value="reset", class_="btn btn-ghost")[
                    icon("rotate-ccw", "sm"), span[t("atlas.style.reset")]
                ],
            ],
        ],
    )


def name_options(page: Page, style: MapStyle) -> Sequence[tuple[str, str]]:
    """Each name style as a choice, ``(key, shown name)``: a built-in one in the
    reader's language while it keeps its default name."""
    return [
        (
            n.key,
            page.t(f"atlas.label.style.{n.key}")
            if n.key in BUILT_IN and n.name == _default_name(n.key)
            else n.name,
        )
        for n in style.names
    ]


__all__ = [
    "FONTS",
    "PIN_KINDS",
    "kind_icon",
    "look_json",
    "name_options",
    "names_json",
    "style_css",
    "style_dialog",
    "style_sheet",
]
