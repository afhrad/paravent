"""A character's followers (app/services/followers.py): hirelings with their wage, and
the companions, mounts and sidekicks with their hit points, a way to bring one into the
character's fight, and the forms that hire or add one."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from urllib.parse import quote

from htpy import (
    Element,
    Node,
    a,
    b,
    button,
    details,
    div,
    form,
    h2,
    li,
    option,
    p,
    section,
    select,
    small,
    span,
    summary,
    ul,
)
from htpy import input as input_el

from app.models.gamestate import Follower
from app.services.followers import (
    CREATURES,
    HIRELINGS,
    SWAYS,
    proficiency,
    sidekick_level,
    standing,
)
from app.ui.context import Page
from app.ui.forms import alert, hidden, notice
from app.ui.home_pages import empty_state, page_head
from app.ui.icons import icon
from app.ui.layout import app_shell
from app.ui.shop_pages import coin_text


def followers_url(character_id: str) -> str:
    return f"/characters/{character_id}/followers"


def followers_page(
    page: Page,
    *,
    character_id: str,
    character_name: str,
    world_id: str | None = None,
    followers: Sequence[Follower] = (),
    wages: dict[str, int],
    in_fight: bool,
    sidekick_classes: Sequence[tuple[str, str]] = (),
    progress: Mapping[str, tuple[Sequence[tuple[int, str]], Mapping[str, int]]] | None = None,
    loyalty: Mapping[str, int] | None = None,
    loyalty_max: int = 0,
    loyalty_link: str | None = None,
    mutinies: Mapping[str, bool] | None = None,
    error: str | None = None,
    message: str | None = None,
) -> Element:
    """Every follower of the character, and the forms to hire or add one; for the
    gamemaster, each follower's Loyalty Score, which the players do not see."""
    t = page.t
    url = followers_url(character_id)
    gm = page.identity is not None and page.identity.is_gamemaster
    scores = loyalty or {}

    def loyal(f: Follower) -> Node:
        return _loyalty(page, url, f, scores.get(f.id), loyalty_max, loyalty_link) if gm else None

    return app_shell(
        page,
        t("followers.title", name=character_name),
        div(class_="tr-page followers-page")[
            a(href=f"/characters/{character_id}", class_="backlink")[
                icon("arrow-left"), span[character_name]
            ],
            page_head(
                page.t("area.character"),
                t("followers.title", name=character_name),
                t("followers.lede"),
            ),
            alert(error),
            notice(message),
            _crews(page, url, followers, mutinies or {}) if gm and mutinies else None,
            section(class_="panel")[
                ul(class_="follower-list")[
                    [
                        _row(
                            page,
                            url,
                            f,
                            in_fight,
                            world_id,
                            (progress or {}).get(f.id),
                            loyal(f),
                        )
                        for f in followers
                    ]
                ]
                if followers
                else empty_state("users", t("followers.none"), t("followers.none_text")),
            ],
            section(class_="panel follower-new")[
                div(class_="panel-head")[h2[t("followers.add")]],
                _post(
                    url,
                    "hire",
                    select(name="kind", aria_label=t("followers.kind_label"))[
                        [
                            option(value=k)[
                                t(f"followers.kind.{k}") + f" ({coin_text(page, wages[k])} / "
                                f"{t('followers.day')})"
                            ]
                            for k in HIRELINGS
                            if wages.get(k)
                        ]
                    ],
                    _text("name", t("followers.name"), required=False),
                    _text("ship", t("followers.ship"), required=False),
                    button(type="submit", class_="btn btn-sm")[
                        icon("user-plus", "sm"), span[t("followers.hire")]
                    ],
                )
                if any(wages.get(k) for k in HIRELINGS)
                else p(class_="muted")[t("followers.no_wages")],
                _post(
                    url,
                    "creature",
                    select(name="kind", aria_label=t("followers.kind_label"))[
                        [option(value=k)[t(f"followers.kind.{k}")] for k in CREATURES]
                    ],
                    _text("creature", t("followers.creature"), required=True),
                    _text("name", t("followers.name"), required=False),
                    select(name="sidekick_class", aria_label=t("followers.sidekick_class"))[
                        option(value="")[t("followers.no_sidekick_class")],
                        [option(value=ref)[name] for ref, name in sidekick_classes],
                    ]
                    if sidekick_classes
                    else None,
                    button(type="submit", class_="btn btn-sm")[
                        icon("plus", "sm"), span[t("followers.add_creature")]
                    ],
                ),
                small(class_="muted")[t("followers.hint")],
            ],
        ],
    )


def _post(url: str, op: str, *content: Node, cls: str = "follower-form") -> Element:
    return form(method="post", action=url, class_=cls)[hidden("op", op), content]


def _text(name: str, label: str, *, required: bool) -> Node:
    return input_el(
        type="text",
        name=name,
        maxlength="120",
        placeholder=label,
        aria_label=label,
        required=required,
    )


def _row(
    page: Page,
    url: str,
    follower: Follower,
    in_fight: bool,
    world_id: str | None = None,
    progress: tuple[Sequence[tuple[int, str]], Mapping[str, int]] | None = None,
    loyalty: Node = None,
) -> Element:
    t = page.t
    creature = follower.kind in CREATURES
    name, _, source = follower.monster.partition("|")
    return li(class_=f"follower-row is-{follower.kind}")[
        div(class_="follower-head")[
            b[follower.name],
            span(class_="pill")[t(f"followers.kind.{follower.kind}")],
            a(href=f"/ref/monster/{source}/{name}" + (f"?world={world_id}" if world_id else ""))[
                page.t.term("monster", name) or name
            ]
            if creature
            else small(class_="muted")[t("followers.wage", coins=coin_text(page, follower.wage))],
            small(class_="muted")[t("followers.levels", n=follower.levels)]
            if follower.levels
            else None,
            span(class_="pill neutral")[t("followers.crews", ship=follower.ship)]
            if follower.ship
            else None,
        ],
        div(class_="follower-acts")[
            span(class_="mono follower-hp")[f"{follower.hp} / {follower.hp_max}"],
            [
                _post(
                    url,
                    "hp",
                    hidden("follower", follower.id),
                    hidden("delta", str(delta)),
                    button(type="submit", class_="btn btn-sm")[f"{delta:+d}"],
                    cls="inline-form",
                )
                for delta in (-5, -1, 1, 5)
            ],
            _post(
                url,
                "level",
                hidden("follower", follower.id),
                button(type="submit", class_="btn btn-sm", title=t("followers.level_hint"))[
                    icon("sparkles", "sm"), span[t("followers.level_up")]
                ],
                cls="inline-form",
            )
            if follower.kind == "sidekick"
            else None,
            _post(
                url,
                "fight",
                hidden("follower", follower.id),
                button(type="submit", class_="btn btn-sm")[
                    icon("swords", "sm"), span[t("followers.to_fight")]
                ],
                cls="inline-form",
            )
            if in_fight and follower.hp
            else None,
        ]
        if creature
        else None,
        _sidekick(page, follower, progress, world_id) if follower.sidekick_class else None,
        p(class_="muted")[follower.note] if follower.note else None,
        loyalty,
        details(class_="follower-more")[
            summary[t("followers.dismiss")],
            _post(
                url,
                "dismiss",
                hidden("follower", follower.id),
                button(type="submit", class_="btn btn-sm btn-ghost")[
                    icon("x", "sm"), span[t("followers.dismiss_now")]
                ],
                cls="inline-form",
            ),
        ],
    ]


_STANDING_TONE = {"loyal": "heal", "tenuous": "neutral", "disloyal": "dmg"}


def _crews(
    page: Page, url: str, followers: Sequence[Follower], mutinies: Mapping[str, bool]
) -> Element:
    """The gamemaster's ships: each crew's size, how many stand at a Loyalty of 0, a
    mutiny when half do, and **Berth**, which lets the disloyal leave."""
    t = page.t
    rows = []
    for ship, mutiny in mutinies.items():
        crew = [f for f in followers if f.ship == ship]
        disloyal = sum(1 for f in crew if f.loyalty == 0)
        rows.append(
            li(class_="follower-crew")[
                icon("ship", "sm"),
                b[ship],
                small(class_="muted")[t("followers.crew_count", n=len(crew), zero=disloyal)],
                span(class_="pill dmg")[t("followers.mutiny")]
                if mutiny
                else span(class_="pill heal")[t("followers.crew_holds")],
                _post(
                    url,
                    "berth",
                    hidden("ship", ship),
                    button(
                        type="submit",
                        class_="btn btn-sm btn-ghost",
                        title=t("followers.berth_hint"),
                    )[t("followers.berth")],
                    cls="inline-form",
                )
                if disloyal
                else None,
            ]
        )
    return section(class_="panel follower-ships")[
        div(class_="panel-head")[h2[t("followers.ships")]],
        p(class_="muted")[t("followers.ships_hint")],
        ul(class_="follower-list")[rows],
    ]


def _loyalty(
    page: Page,
    url: str,
    follower: Follower,
    score: int | None,
    most: int,
    link: str | None,
) -> Element:
    """The gamemaster's Loyalty Score of a follower: the score against its maximum, what
    it means, and the guides' reasons that move it; or a button to start keeping it."""
    t = page.t
    title = (
        a(href=link, target="_blank", rel="noopener")[t("loyalty.title")]
        if link
        else b[t("loyalty.title")]
    )
    if score is None:
        return div(class_="follower-loyalty")[
            _post(
                url,
                "loyalty_track",
                hidden("follower", follower.id),
                button(type="submit", class_="btn btn-sm btn-ghost")[
                    icon("eye-off", "sm"), span[t("loyalty.track")]
                ],
                cls="inline-form",
            ),
            small(class_="muted")[t("loyalty.track_hint", most=most, start=most // 2)],
        ]
    meaning = standing(score)
    return div(class_="follower-loyalty")[
        div(class_="follower-head")[
            icon("eye-off", "sm"),
            title,
            span(class_="mono")[f"{score} / {most}"],
            span(class_=f"pill {_STANDING_TONE[meaning]}")[t(f"loyalty.standing.{meaning}")],
        ],
        div(class_="follower-acts")[
            [
                _post(
                    url,
                    "loyalty",
                    hidden("follower", follower.id),
                    hidden("reason", reason),
                    button(type="submit", class_="btn btn-sm")[
                        span(class_="mono")[
                            ("+" if sign > 0 else "−") + dice.replace("d", t("rules.dice_letter"))
                        ],
                        span[t(f"loyalty.reason.{reason}")],
                    ],
                    cls="inline-form",
                )
                for reason, (dice, sign) in SWAYS.items()
            ],
            _post(
                url,
                "loyalty",
                hidden("follower", follower.id),
                hidden("reason", "set"),
                input_el(
                    type="number",
                    name="to",
                    min="0",
                    max=str(most),
                    value=str(score),
                    aria_label=t("loyalty.set_label"),
                    class_="follower-loyalty-to",
                ),
                button(type="submit", class_="btn btn-sm btn-ghost")[t("loyalty.set")],
                cls="inline-form",
            ),
            _post(
                url,
                "loyalty_untrack",
                hidden("follower", follower.id),
                button(type="submit", class_="btn btn-sm btn-ghost")[t("loyalty.untrack")],
                cls="inline-form",
            ),
        ],
        small(class_="muted")[t(f"loyalty.meaning.{meaning}")],
    ]


def _sidekick(
    page: Page,
    follower: Follower,
    progress: tuple[Sequence[tuple[int, str]], Mapping[str, int]] | None,
    world_id: str | None,
) -> Element:
    """A sidekick's class: its level, proficiency bonus, features and spell counts."""
    t = page.t
    level = sidekick_level(follower)
    name, _, source = follower.sidekick_class.partition("|")
    features, table = progress or ((), {})
    query = f"?world={world_id}" if world_id else ""
    return div(class_="follower-sidekick")[
        p[
            a(href=f"/ref/class/{source}/{quote(name)}{query}")[name],
            " · ",
            t("followers.sidekick_line", level=level, bonus=f"+{proficiency(level)}"),
        ],
        ul(class_="follower-features")[
            [
                li[small(class_="mono muted")[str(at)], " ", span[feature]]
                for at, feature in features
            ]
        ]
        if features
        else None,
        small(class_="muted")[
            " · ".join(f"{label} {value}" for label, value in table.items() if value)
        ]
        if table
        else None,
    ]


def sheet_followers_link(
    page: Page, character_id: str, count: int, *, followers: bool = True
) -> Node:
    """The sheet's ways to its followers (with how many there are; where the world plays
    with followers) and its story."""
    return [
        a(href=followers_url(character_id), class_="btn btn-sm")[
            icon("users", "sm"),
            span[page.t("followers.short")],
            span(class_="pill")[str(count)] if count else None,
        ]
        if followers
        else None,
        a(href=f"/characters/{character_id}/story", class_="btn btn-sm")[
            icon("scroll", "sm"), span[page.t("story.short")]
        ],
    ]


__all__ = ["followers_page", "followers_url", "sheet_followers_link"]
