"""The heading block every page opens with (documentation/DESIGN.md §3), in a module of
its own so the shell's own pages (the log) can use it without importing the shell."""

from __future__ import annotations

from htpy import Element, Node, a, div, h1, p, span

from app.ui.icons import icon


def page_head(
    eyebrow: str,
    heading: str,
    lede: Node = "",
    action: Node = None,
    *,
    back: tuple[str, str] | None = None,
) -> Element:
    """The heading block at the top of a screen (documentation/DESIGN.md §3): the area
    the page lies in (``eyebrow``, one of the ``area.*`` words), its title as the page's
    one h1, a line on what it is for, and its actions on the right. ``back`` (address,
    label) puts the way back above it, on a page without a breadcrumb."""
    return div(class_="page-head")[
        div(class_="page-head-text")[
            a(href=back[0], class_="backlink")[icon("arrow-left"), span[back[1]]] if back else None,
            span(class_="eyebrow")[eyebrow] if eyebrow else None,
            h1[heading],
            p(class_="page-lede")[lede] if lede else None,
        ],
        div(class_="page-head-action")[action] if action is not None else None,
    ]


__all__ = ["page_head"]
