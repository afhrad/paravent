"""A help page: one of the app's own Markdown files, rendered like a chapter."""

from __future__ import annotations

from htpy import Element, div

from app.ui.context import Page
from app.ui.heading import page_head
from app.ui.layout import app_shell
from app.ui.markdown import MarkdownContext, render_markdown


def help_page(page: Page, title: str, text: str, back: str) -> Element:
    """The help text, with a way back to where it was opened from."""
    # The text's own "# Title" is the page's title, in the header like every page's.
    first, _, rest = text.lstrip().partition("\n")
    if first.startswith("# "):
        title, text = first[2:].strip(), rest
    rendered = render_markdown(text, MarkdownContext(t=page.t, breaks=False))
    return app_shell(
        page,
        title,
        div(class_="prose-page help-page")[
            page_head(page.t("area.help"), title, back=(back, page.t("ref.back"))),
            div(class_="md-body")[rendered.html],
        ],
        width="read",
    )


__all__ = ["help_page"]
