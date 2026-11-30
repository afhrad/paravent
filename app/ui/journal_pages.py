"""The players' journal and the gamemaster's share form (documentation/JOURNAL.md)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import urlencode

from htpy import (
    Element,
    Node,
    a,
    b,
    button,
    details,
    div,
    form,
    img,
    label,
    li,
    p,
    pre,
    section,
    span,
    summary,
    textarea,
    ul,
)
from htpy import input as input_el
from markupsafe import Markup

from app.models.gamestate import Handout
from app.services import image_effects
from app.ui.context import Page
from app.ui.forms import alert, hidden, notice
from app.ui.home_pages import empty_state, page_head
from app.ui.icons import icon
from app.ui.layout import app_shell
from app.ui.map_links import OnMaps, on_maps_section
from app.ui.tokens import token

JOURNAL_URL = "/journal"
SHARE_URL = "/gm/share"


def handout_url(handout_id: str) -> str:
    """One handout's page."""
    return f"{JOURNAL_URL}/{handout_id}"


def picture_url(handout_id: str, spec: str) -> str:
    """Where a handout's copied picture is read (``map.png|torn`` asks for its effects)."""
    name, effects = image_effects.split(spec)
    return image_effects.with_effects(f"{JOURNAL_URL}/{handout_id}/img/{name}", effects)


def _when(handout: Handout) -> str:
    return handout.created_at.strftime("%d.%m.%Y %H:%M")


def share_page(
    page: Page,
    *,
    chapter_title: str,
    chapter_href: str,
    preview: Node,
    fields: dict[str, str],
    title: str,
    recipients: Sequence[tuple[str, str]],
    world_id: str | None = None,
    error: str | None = None,
) -> Element:
    """What will be handed over, to whom, under which title."""
    t = page.t
    body: Node
    if not recipients:
        body = empty_state("users", t("journal.no_characters"), t("journal.no_characters_hint"))
    else:
        body = form(method="post", action=SHARE_URL, class_="panel stack-form journal-share")[
            [hidden(name, value) for name, value in fields.items()],
            div(class_="field")[
                label(for_="f-title")[t("journal.title_label")],
                input_el(id="f-title", name="title", value=title, maxlength="120"),
            ],
            div(class_="field")[
                span(class_="field-label")[t("journal.to")],
                div(class_="journal-recipients")[
                    [
                        label(class_="check-inline")[
                            input_el(type="checkbox", name="characters", value=pc_id, checked=True),
                            token(page.token_of("character", world_id, pc_id), "sm"),
                            name,
                        ]
                        for pc_id, name in recipients
                    ]
                ],
                p(class_="field-hint")[t("journal.to_hint")],
            ],
            div(class_="form-actions")[
                button(type="submit", class_="btn btn-primary")[
                    icon("send"), span[t("journal.share_button")]
                ],
                a(href=chapter_href, class_="btn btn-ghost")[t("common.cancel")],
            ],
        ]
    return app_shell(
        page,
        t("journal.share_title"),
        div(class_="tr-page journal-page")[
            page_head(
                page.t("area.adventure"),
                t("journal.share_title"),
                t("journal.share_lede"),
                back=(chapter_href, chapter_title),
            ),
            alert(error),
            section(class_="journal-preview")[preview],
            body,
        ],
        width="read",
    )


def _row(page: Page, handout: Handout, names: Sequence[str] | None) -> Element:
    t = page.t
    unread = (
        names is None
        and page.identity is not None
        and (page.identity.user.username not in handout.read_by)
    )
    return li(class_="list-row journal-row" + (" is-unread" if unread else ""))[
        span(class_="avatar journal-kind", aria_hidden="true")[
            icon("eye" if handout.kind == "image" else "scroll")
        ],
        div(class_="list-main")[
            a(href=handout_url(handout.id), class_="list-title list-link")[handout.title],
            span(class_="list-meta")[
                _when(handout),
                [" · ", t("journal.to_names", names=", ".join(names))] if names else None,
            ],
        ],
        # Who it went to, by their tokens (the gamemaster's list).
        span(class_="tok-stack")[
            [
                token(page.token_of("character", handout.world_id, c), "sm")
                for c in handout.characters
            ]
        ]
        if names
        else None,
        span(class_="journal-new")[t("journal.new")] if unread else None,
    ]


@dataclass(frozen=True)
class PartyNotesView:
    """One world's party notes as the journal shows them: the text in the box (the
    reader's own when a save was refused), the version it was written over, and the
    text saved meanwhile, if any."""

    world_id: str
    world: str
    text: str
    base: str
    conflict: str | None = None


def _party_notes(page: Page, notes: PartyNotesView) -> Element:
    t = page.t
    url = f"{JOURNAL_URL}/notes/{notes.world_id}"
    return details(class_="panel journal-notes", open=True)[
        summary(class_="panel-head")[icon("pencil"), b[t("journal.notes", world=notes.world)]],
        div(class_="alert", role="alert")[
            span[t("journal.notes_conflict")],
            pre(class_="journal-notes-now")[notes.conflict],
        ]
        if notes.conflict is not None
        else None,
        form(method="post", action=url, class_="stack")[
            input_el(type="hidden", name="base", value=notes.base),
            textarea(
                name="text",
                rows="8",
                aria_label=t("journal.notes", world=notes.world),
                placeholder=t("journal.notes_hint"),
            )[notes.text],
            div(class_="form-actions")[
                button(type="submit", class_="btn btn-sm")[t("journal.notes_save")]
            ],
        ],
    ]


def journal_page(
    page: Page,
    handouts: Sequence[Handout],
    *,
    names: dict[str, list[str]] | None = None,
    message: str | None = None,
    notes: Sequence[PartyNotesView] = (),
    quests: Sequence[Node] = (),
) -> Element:
    """Every handout the reader holds, newest first. The gamemaster's list names who each
    went to (``names``); a player's marks what they have not opened. ``notes`` are the
    party notes of the reader's worlds, which they may write."""
    t = page.t
    gm = names is not None
    rows = [_row(page, h, names.get(h.id) if names is not None else None) for h in handouts]
    return app_shell(
        page,
        t("journal.title"),
        div(class_="tr-page journal-page")[
            page_head(
                page.t("area.world" if gm else "area.table"),
                t("journal.title"),
                t("journal.lede_gm") if gm else t("journal.lede"),
            ),
            notice(message),
            quests,
            [_party_notes(page, n) for n in notes],
            ul(class_="list journal-list")[rows]
            if rows
            else empty_state(
                "scroll",
                t("journal.empty"),
                t("journal.empty_hint_gm") if gm else t("journal.empty_hint"),
            ),
        ],
        width="read",
    )


def handout_page(
    page: Page,
    handout: Handout,
    content: Markup,
    *,
    names: Sequence[str],
    readers: Sequence[str],
    chapter_href: str | None,
    message: str | None = None,
    on_maps: OnMaps | None = None,
) -> Element:
    """One handout as its players read it; the gamemaster also sees who has it and who
    opened it, can withdraw it, and where it is pinned on the maps (``on_maps``)."""
    t = page.t
    gm = page.identity is not None and page.identity.is_gamemaster
    body: Node = (
        img(
            class_="journal-picture" + (" fx" if image_effects.split(handout.image)[1] else ""),
            src=picture_url(handout.id, handout.image),
            alt=handout.title,
            data_zoom="",
        )
        if handout.kind == "image"
        else div(class_="md-body journal-body")[content]
    )
    return app_shell(
        page,
        handout.title,
        div(class_="tr-page journal-page")[
            page_head(
                page.t("area.world" if gm else "area.table"),
                handout.title,
                _when(handout),
                back=(JOURNAL_URL, t("journal.title")),
            ),
            notice(message),
            body,
            section(class_="panel journal-meta")[
                p[b[t("journal.to")], " ", ", ".join(names)],
                p(class_="muted")[
                    b[t("journal.opened_by")],
                    " ",
                    ", ".join(readers) if readers else t("journal.opened_nobody"),
                ],
                div(class_="form-actions")[
                    a(href=chapter_href, class_="btn")[
                        icon("book-open"), span[t("journal.chapter")]
                    ]
                    if chapter_href
                    else None,
                    a(href=f"{handout_url(handout.id)}/delete", class_="btn btn-ghost btn-danger")[
                        icon("eye-off"), span[t("journal.withdraw")]
                    ],
                ],
            ]
            if gm
            else None,
            on_maps_section(page, on_maps) if gm else None,
        ],
        width="read",
    )


def share_href(chapter_id: str, kind: str, key: str, back: str) -> str:
    """The share form for one box or picture of a chapter."""
    return f"{SHARE_URL}?{urlencode({'chapter': chapter_id, kind: key, 'back': back})}"


__all__ = [
    "JOURNAL_URL",
    "SHARE_URL",
    "handout_page",
    "handout_url",
    "journal_page",
    "picture_url",
    "share_href",
    "share_page",
]
