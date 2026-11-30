"""The way to the chapter before and after (documentation/DESIGN.md §3): one component
for a book's chapters and an adventure's, at a long chapter's head as well as its foot."""

from __future__ import annotations

from htpy import Element, Node, a, div, nav, span

from app.ui.context import Page
from app.ui.icons import icon


def pager(
    page: Page,
    previous: tuple[str, str] | None,
    following: tuple[str, str] | None,
    *,
    label: str,
    beside_next: Node = None,
    head: bool = False,
) -> Element:
    """``previous`` and ``following`` are ``(address, title)``; ``beside_next`` stands by
    the next one (a planned chapter's Start); ``head`` is the compact copy above the text."""
    t = page.t
    # The copy above the text is the same way again, not a second landmark of its own.
    frame = (
        div(class_="chapter-nav chapter-nav-head")
        if head
        else nav(class_="chapter-nav", aria_label=label)
    )
    return frame[
        a(href=previous[0], class_="chapter-nav-link", rel="prev")[
            span(class_="eyebrow")[icon("arrow-left", "sm"), t("chapters.previous")],
            span(class_="chapter-nav-title")[previous[1]],
        ]
        if previous
        else span,
        div(class_="chapter-nav-next")[
            a(href=following[0], class_="chapter-nav-link", rel="next")[
                span(class_="eyebrow")[t("chapters.next"), icon("arrow-right", "sm")],
                span(class_="chapter-nav-title")[following[1]],
            ],
            beside_next,
        ]
        if following
        else span,
    ]


__all__ = ["pager"]
