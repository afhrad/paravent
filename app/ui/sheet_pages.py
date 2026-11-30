"""The character sheet screen (design-reference/16-character-sheet.html).

One fragment, ``#sheet``, rendered whole — by the page, by every action, and on every
live update — so there is exactly one way the sheet can look.

Layout by width, as the reference specifies:

* **Desktop (≥1024px)** — three columns: who you are on the left, what you do in the
  middle (tabs), what you spend on the right.
* **iPad (768–1023px)** — two columns; the right-hand column folds under the left.
* **Phone (<768px)** — one column and a bottom bar of four views: *Play* (HP, attacks,
  spells), *Stats*, *Track* (slots, resources, conditions, rests), *Gear*. The fifth,
  *Log*, is a button in the top bar, in reach from every view.

Every control is a real ``<form>``: without JavaScript it posts and the page reloads;
with HTMX it posts and swaps ``#sheet`` in place. Tabs are links (``?tab=spells``), so
they work without JavaScript too; ``sheet.js`` only makes them instant.
"""

from __future__ import annotations

import json
import re
import threading
import weakref
from collections import OrderedDict
from collections.abc import Mapping
from fractions import Fraction
from urllib.parse import urlencode

from htpy import (
    Element,
    Node,
    a,
    button,
    datalist,
    details,
    div,
    fieldset,
    form,
    fragment,
    h1,
    h2,
    h3,
    header,
    label,
    legend,
    li,
    nav,
    noscript,
    option,
    p,
    section,
    select,
    small,
    span,
    summary,
    textarea,
    ul,
)
from htpy import input as input_el
from markupsafe import Markup

from app.models.gamestate import SourceSet
from app.models.pc import DraftStatus
from app.services.character_rules import (
    AWAKENING_DC,
    HEALERS_KIT,
    KIT_USES,
    proficiency_die,
    rest_minutes,
    with_proficiency_dice,
)
from app.services.condition_rolls import affected
from app.services.experience import Progress, progress
from app.services.lifestyle import LIFESTYLES
from app.services.protocol_view import Filter
from app.services.references import ReferenceEntry
from app.services.sheet import (
    DAMAGE_TYPES,
    UNARMED_STRIKE,
    AbilityView,
    AttackView,
    ConditionView,
    FeatureView,
    ItemView,
    ResourceView,
    Sheet,
    SkillView,
    SlotLevel,
    SpellView,
    Value,
)
from app.services.translations import COMPOSITE
from app.services.wild_shape import RESOURCE as WILD_SHAPE
from app.services.wild_shape import Form
from app.ui import rules_text
from app.ui.affliction_pages import sheet_afflictions
from app.ui.chase_pages import chase_banner
from app.ui.check_pages import check_banner
from app.ui.clock_pages import remaining, sheet_time, sheet_timers
from app.ui.context import Page
from app.ui.context_menu import data_menu
from app.ui.cues import cue
from app.ui.downtime_pages import sheet_downtime_link
from app.ui.follower_pages import sheet_followers_link
from app.ui.forms import hidden
from app.ui.gift_pages import sheet_gifts
from app.ui.icons import icon
from app.ui.intervention_pages import deity_field, intervention_block
from app.ui.layout import app_shell
from app.ui.map_links import OnMaps, on_maps_section
from app.ui.names import ITEM, name_span, name_text, named, origin_text, training_text
from app.ui.names import summary as summary_line
from app.ui.protocol_pages import log_embed_slot
from app.ui.ref_pages import statblock
from app.ui.safety_pages import xcard_button
from app.ui.sentient_pages import mind_url, sheet_mind
from app.ui.shop_pages import coin_text, sheet_shop_link
from app.ui.tags import RenderContext, localized_context, plain, ref_url, render_entries
from app.ui.tokens import token, token_panel
from app.ui.translate_pages import translate_url
from app.ui.translated import localized_data
from app.ui.upkeep_pages import sheet_upkeep

DESKTOP_TABS = ("actions", "spells", "skills", "gear", "features")
MOBILE_TABS = (
    ("play", "heart"),
    ("stats", "target"),
    ("track", "sparkles"),
    ("gear", "backpack"),
)
# Every phone view: the bottom bar's, and the log, opened from the top bar.
MOBILE_VIEWS = frozenset({v for v, _ in MOBILE_TABS} | {"log"})
# Which phone view each desktop pane belongs to.
PANE_VIEW = {
    "actions": "play",
    "spells": "play",
    "skills": "stats",
    "gear": "gear",
    "features": "gear",
}


# A feature's kind → the category its name is filed under in the glossary.
FEATURE_CATEGORY = {
    "feat": "feat",
    "option": "optionalfeature",
    "class": "classFeature",
    "subclass": "subclassFeature",
}


def _url(sheet: Sheet, suffix: str = "") -> str:
    return f"/characters/{sheet.character.id}{suffix}"


def act(
    sheet: Sheet,
    action: str,
    params: Mapping[str, str | int],
    content: Node,
    *,
    cls: str = "btn btn-sm",
    title: str | None = None,
    label: str | None = None,
    pressed: bool | None = None,
    disabled: bool = False,
) -> Element:
    """One sheet action as a button of the sheet's one shared form (:func:`act_form`):
    its values ride in its own address, posted normally or swapping ``#sheet`` via HTMX
    (85 small forms became one, 2026-11-25)."""
    url = _url(sheet, f"/act/{action}")
    if params:
        url = f"{url}?{urlencode({k: str(v) for k, v in params.items()})}"
    return span(class_="cs-act")[
        button(
            type="submit",
            form=act_form_id(sheet),
            formaction=url,
            formmethod="post",
            hx_post=url,
            class_=cls,
            title=title,
            aria_label=label,
            aria_pressed=None if pressed is None else ("true" if pressed else "false"),
            disabled=disabled,
        )[content],
    ]


def act_form_id(sheet: Sheet) -> str:
    return f"cs-act-{sheet.character.id}"


def act_form(sheet: Sheet) -> Element:
    """The one empty form every :func:`act` button of the sheet submits."""
    return form(
        id=act_form_id(sheet),
        method="post",
        action=_url(sheet, "/act/roll"),
        class_="cs-act-form",
        hidden=True,
    )


def _value_title(page: Page, value: Value) -> str | None:
    if value.overridden:
        note = f": {value.note}" if value.note else ""
        return page.t("sheet.overridden") + note
    return page.u.text(value.explanation) or None


def speed_text(page: Page, value: Value) -> str:
    """A speed in the reader's units: ``30 ft.`` or ``9 m``."""
    return "—" if value.value is None else page.u.distance(value.value)


def _stat(
    page: Page,
    key: str,
    value: Value,
    *,
    accent: str = "",
    signed: bool = False,
    text: str | None = None,
) -> Element:
    return div(
        class_=f"cs-stat {accent} {'is-override' if value.overridden else ''}".strip(),
        title=_value_title(page, value),
    )[
        span(class_="k")[page.t(key)],
        span(class_="v mono")[text if text is not None else value.signed if signed else value.text],
    ]


# -- left column: who you are ----------------------------------------------------------


def _hp_box(page: Page, sheet: Sheet) -> Element:
    t = page.t
    top = sheet.hp_max.value
    ratio = sheet.hp_ratio
    # The sheet colours "down" like "crit"; the HP box has no separate dying style.
    state = {"down": "crit"}.get(sheet.hp_state, sheet.hp_state)
    amount_form = form(
        method="post",
        action=_url(sheet, "/act/hp"),
        hx_post=_url(sheet, "/act/hp"),
        class_="cs-amount",
    )[
        input_el(
            type="number",
            name="amount",
            min="1",
            max="999",
            inputmode="numeric",
            aria_label=t("sheet.amount"),
            placeholder="0",
            class_="mono",
        ),
        button(type="submit", name="mode", value="damage", class_="btn btn-sm btn-dmg")[
            t("sheet.damage")
        ],
        button(type="submit", name="mode", value="heal", class_="btn btn-sm btn-heal")[
            t("sheet.heal")
        ],
        button(type="submit", name="mode", value="temp", class_="btn btn-sm")[t("sheet.temp")],
    ]
    quick = div(class_="cs-hpbtns")[
        act(
            sheet,
            "hp",
            {"mode": "damage", "amount": 5},
            "−5",
            cls="btn btn-dmg",
            label=t("sheet.damage_n", n=5),
        ),
        act(
            sheet,
            "hp",
            {"mode": "damage", "amount": 1},
            "−1",
            cls="btn btn-dmg",
            label=t("sheet.damage_n", n=1),
        ),
        act(
            sheet,
            "hp",
            {"mode": "heal", "amount": 1},
            "+1",
            cls="btn btn-heal",
            label=t("sheet.heal_n", n=1),
        ),
        act(
            sheet,
            "hp",
            {"mode": "heal", "amount": 5},
            "+5",
            cls="btn btn-heal",
            label=t("sheet.heal_n", n=5),
        ),
    ]
    death = None
    if sheet.is_dying:
        saves = sheet.character.state.death_saves
        death = div(class_="cs-death")[
            span(class_="eyebrow")[t("sheet.death_saves")],
            div(class_="cs-death-row")[
                span[t("sheet.successes")],
                span(class_="cs-pips")[
                    [span(class_=f"pip ok {'on' if i < saves.successes else ''}") for i in range(3)]
                ],
            ],
            div(class_="cs-death-row")[
                span[t("sheet.failures")],
                span(class_="cs-pips")[
                    [span(class_=f"pip bad {'on' if i < saves.failures else ''}") for i in range(3)]
                ],
            ],
            act(
                sheet,
                "death_save",
                {},
                [icon("dices"), span[t("sheet.roll_death_save")]],
                cls="btn btn-sm",
            ),
        ]
    hit_dice = div(class_="cs-hitdice")[
        [
            act(
                sheet,
                "hit_die",
                {"faces": pool.faces},
                [
                    span(class_="mono")[rules_text.dice(page, f"d{pool.faces}")],
                    span(class_="mono")[f"{pool.available}/{pool.total}"],
                ],
                cls="btn btn-sm",
                title=t("sheet.spend_hit_die"),
            )
            for pool in sheet.hit_dice
        ]
    ]
    return div(class_="cs-hpbox", data_m="play stats")[
        div(class_="cs-hprow", title=_value_title(page, sheet.hp_max))[
            span(class_=f"cs-hpnow mono {state}")[sheet.hp_text],
            span(class_="cs-hpmax mono")[f"/ {top if top is not None else '—'}"],
            span(class_="pill heal")[t("sheet.temp_hp", n=sheet.temp_hp)]
            if sheet.temp_hp
            else None,
        ],
        div(class_="hpbar")[span(class_=f"hpfill {state}", style=f"width:{ratio * 100:.0f}%")],
        _form_hp(page, sheet),
        quick,
        amount_form,
        death,
        _defeated(page, sheet),
        div(class_="cs-hd-line")[
            span(class_="eyebrow")[t("sheet.hit_dice")], hit_dice, _bandage(page, sheet)
        ]
        if sheet.hit_dice
        else None,
    ]


def _defeated(page: Page, sheet: Sheet) -> Node:
    """Defeated, not dead (2024): unconscious until a Greater Restoration or a sudden
    awakening after a long rest."""
    if not sheet.character.state.defeated:
        return None
    t = page.t
    return div(class_="notice cs-defeated", role="status")[
        icon("moon"),
        span[t("sheet.defeated", dc=AWAKENING_DC)],
        act(
            sheet,
            "wake",
            {},
            name_text(page, "spell", "Greater Restoration"),
            title=t("sheet.wake_hint"),
        ),
    ]


def _bandage(page: Page, sheet: Sheet) -> Node:
    """Healer's kit dependency: hit dice wait for a use of a healer's kit."""
    if "healers_kit" not in sheet.rules:
        return None
    t = page.t
    if sheet.character.state.bandaged:
        return span(class_="pill heal", title=t("sheet.bandaged_hint"))[t("sheet.bandaged")]
    kit = next(
        (
            line
            for line in sheet.character.inventory
            if line.quantity > 0 and line.item.name.lower() == HEALERS_KIT
        ),
        None,
    )
    if kit is None:
        return span(class_="field-hint")[t("sheet.no_kit")]
    return act(
        sheet,
        "bandage",
        {},
        [icon("heart"), span[t("sheet.bandage", n=KIT_USES - kit.charges_used)]],
        title=t("sheet.bandage_hint"),
    )


def form_pill(
    page: Page, beast: str, hp: tuple[int, int] | None = None, spell: str = ""
) -> Element:
    """A creature in another shape, as a pill: the beast, and a 2014 form's hit points;
    titled with the spell that holds it (Polymorph), else Wild Shape."""
    title = name_text(page, "spell", spell) if spell else page.t("sheet.wild_shape")
    return span(class_="pill magic", title=str(title))[
        icon("footprints", "xs"),
        page.t("sheet.wild_shape.form_hp", form=name_text(page, "monster", beast)),
        small(class_="mono")[f" {hp[0]}/{hp[1]}"] if hp else None,
    ]


def _form_hp(page: Page, sheet: Sheet) -> Node:
    """A 2014 Wild Shape form's own hit points, which damage takes first; or the shape a
    spell holds the character in, with its hit points and a way out."""
    held = sheet.spell_form
    if held is not None:
        hp = held.hp_now
        return div(class_="cs-formhp")[
            span(class_="eyebrow")[
                name_text(page, "spell", held.spell.partition("|")[0]),
                ": ",
                name_text(page, "monster", held.name),
            ],
            span(class_="mono")[f"{hp[0]} / {hp[1]}"] if hp else None,
            div(class_="hpbar")[span(class_="hpfill", style=f"width:{hp[0] / hp[1] * 100:.0f}%")]
            if hp
            else None,
            act(
                sheet,
                "polymorph",
                {"op": "end"},
                [icon("refresh-cw", "sm"), span[page.t("combat.polymorph.end")]],
                cls="btn btn-sm",
            )
            # Another's spell ends with its caster's concentration, or by the gamemaster.
            if held.own or (page.identity is not None and page.identity.is_gamemaster)
            else small(class_="muted")[page.t("combat.polymorph.not_yours")],
        ]
    view = sheet.wild_shape
    if view is None or view.form is None or view.form_hp is None:
        return None
    share = view.form_hp / view.form.hp if view.form.hp else 0
    return div(class_="cs-formhp")[
        span(class_="eyebrow")[
            page.t("sheet.wild_shape.form_hp", form=name_text(page, "monster", view.form.name))
        ],
        span(class_="mono")[f"{view.form_hp} / {view.form.hp}"],
        div(class_="hpbar")[span(class_="hpfill", style=f"width:{share * 100:.0f}%")],
    ]


def _ability(page: Page, sheet: Sheet, ability: AbilityView) -> Element:
    return act(
        sheet,
        "roll",
        {"kind": "check", "subject": ability.key},
        [
            span(class_="k")[page.t(f"abbr.{ability.key}")],
            span(class_="m mono")[f"{ability.modifier:+d}"],
            span(class_="s mono")[ability.score.text],
        ],
        cls=f"cs-ab {'is-override' if ability.score.overridden else ''}",
        title=f"{page.t(f'ability.{ability.key}')} · {page.t('sheet.roll_check')}",
    )


def _save_row(page: Page, sheet: Sheet, ability: AbilityView) -> Element:
    return act(
        sheet,
        "roll",
        {"kind": "save", "subject": ability.key},
        [
            span(class_=f"dot {'prof' if ability.save_proficient else ''}"),
            span(class_="nm")[page.t(f"ability.{ability.key}")],
            span(class_="md mono")[bonus_text(page, sheet, ability.save)],
        ],
        cls=f"cs-row {'is-override' if ability.save.overridden else ''}",
        title=_value_title(page, ability.save),
    )


def bonus_text(page: Page, sheet: Sheet, value: Value) -> str:
    """A roll's bonus as the sheet shows it: ``+5``, or under the proficiency dice variant
    the bonus without its proficiency and the dice rolled for it, ``+2 + d6``."""
    if "proficiency_dice" not in sheet.rules or value.value is None:
        return value.signed
    prof = sheet.proficiency.value or 0
    shown, sources = with_proficiency_dice(value.value, value.sources, prof, lambda _dice: 0)
    dice = next((s.partition(":")[2] for s, _ in sources if s.startswith("proficiency_die:")), "")
    if not dice:
        return value.signed
    return f"{shown:+d} + {dice.removeprefix('1')}".replace("d", _dice_letter(page))


def _dice_letter(page: Page) -> str:
    return page.t("rules.dice_letter")


def _proficiency_text(page: Page, sheet: Sheet) -> str:
    """The proficiency bonus, with its die under the variant (``+3 · d6``)."""
    prof = sheet.proficiency.value or 0
    if "proficiency_dice" not in sheet.rules or prof <= 0:
        return sheet.proficiency.signed
    return f"{sheet.proficiency.signed} · {_dice_letter(page)}{proficiency_die(prof)}"


def _left(page: Page, sheet: Sheet) -> Element:
    t = page.t
    first = (
        _stat(page, "sheet.spell_dc", sheet.spell_save_dc, accent="magic")
        if sheet.spell_save_dc is not None
        else _stat(page, "sheet.proficiency", sheet.proficiency, signed=True)
    )
    # The sheet's columns are its body, not asides: one landmark, the page's main.
    return div(class_="cs-left")[
        div(class_="cs-stats", data_m="stats")[
            _stat(page, "sheet.ac", sheet.armor_class, accent="accent"),
            first,
            _stat(page, "sheet.initiative", sheet.initiative, signed=True),
            _stat(page, "sheet.speed", sheet.speed, text=speed_text(page, sheet.speed)),
        ],
        _hp_box(page, sheet),
        section(class_="cs-block", data_m="stats")[
            h3(class_="eyebrow")[t("sheet.abilities")],
            div(class_="cs-ab6")[[_ability(page, sheet, ab) for ab in sheet.abilities]],
        ],
        section(class_="cs-block", data_m="stats")[
            h3(class_="eyebrow")[t("sheet.saves")],
            div(class_="cs-rows")[[_save_row(page, sheet, ab) for ab in sheet.abilities]],
        ],
        _extra_scores(page, sheet),
    ]


def _extra_scores(page: Page, sheet: Sheet) -> Node:
    """Honor and Sanity where the world plays them: a check, a save, and the score set
    once by the player, moved by the gamemaster (app/services/character_rules.py)."""
    if not sheet.extra_abilities:
        return None
    t = page.t
    gm = page.identity is not None and page.identity.is_gamemaster
    rows = []
    for ab in sheet.extra_abilities:
        if ab.score.value is None:
            url = _url(sheet, "/act/extra_score")
            rows.append(
                form(method="post", action=url, hx_post=url, class_="cs-extra inline-form")[
                    hidden("key", ab.key),
                    label(for_=f"cs-score-{ab.key}")[t(f"ability.{ab.key}")],
                    input_el(
                        id=f"cs-score-{ab.key}",
                        type="number",
                        name="score",
                        min="1",
                        max="20",
                        value="10",
                        inputmode="numeric",
                        class_="mono",
                    ),
                    button(type="submit", class_="btn btn-sm")[t("sheet.score_set")],
                ]
            )
            continue
        rows.append(
            div(class_="cs-extra")[
                _ability(page, sheet, ab),
                _save_row(page, sheet, ab),
                act(
                    sheet,
                    "extra_score",
                    {"key": ab.key, "delta": -1},
                    "−",
                    label=t("sheet.score_down"),
                )
                if gm
                else None,
                act(
                    sheet,
                    "extra_score",
                    {"key": ab.key, "delta": 1},
                    "+",
                    label=t("sheet.score_up"),
                )
                if gm
                else None,
            ]
        )
    return section(class_="cs-block", data_m="stats")[
        h3(class_="eyebrow")[t("sheet.extra_scores")],
        p(class_="field-hint")[t("sheet.score_ask")] if sheet.open_scores else None,
        div(class_="cs-rows")[rows],
    ]


# -- middle: what you do ---------------------------------------------------------------


def _attack_name(page: Page, name: str) -> Element:
    """An attack's name; the punch everyone has is named by the UI catalogue where the
    glossary has no name for it."""
    if name == UNARMED_STRIKE and not named(page, ITEM, name):
        return span(class_="nm", title=name)[page.t("sheet.unarmed_strike")]
    return name_span(page, ITEM, name)


def _attack_row(page: Page, sheet: Sheet, attack: AttackView) -> Element:
    t = page.t
    world = sheet.character.world_id
    properties: list[Node] = [
        a(href=ref_url("itemProperty", code, source, world), class_="ref rule")[
            rules_text.property_word(page, word)
        ]
        for word, (code, source) in zip(attack.properties, attack.property_refs, strict=True)
    ] or [rules_text.property_word(page, p) for p in attack.properties]
    meta: list[Node] = [
        rules_text.damage_word(page, attack.damage_type) if attack.damage_type else "",
        *properties,
    ]
    if attack.range:
        meta.append(page.u.text(f"{attack.range} ft."))
    if attack.ammo:
        # How many shots are left in the inventory (a bundle counted in).
        meta.append(
            span(class_="cs-ammo" + (" out" if not attack.ammo_left else ""))[
                t(
                    "sheet.ammo_left",
                    ammo=page.t.term("baseitem", attack.ammo.title()) or attack.ammo.title(),
                    count=attack.ammo_left or 0,
                )
            ]
        )
    mastery: Node = None
    if sheet.masters(attack):
        name, _, source = attack.mastery.partition("|")
        mastery = a(
            href=ref_url("itemMastery", name, source, sheet.character.world_id),
            class_="ref rule cs-mastery",
            title=page.t("sheet.mastery_title"),
        )[name_text(page, "itemMastery", name)]
    return div(class_="cs-item")[
        div(class_="cs-item-main")[
            _attack_name(page, attack.name),
            span(class_="meta")[[span[m] for m in meta if m], mastery],
        ],
        div(class_="cs-item-act")[
            act(
                sheet,
                "roll",
                {"kind": "attack", "subject": attack.name},
                [icon("target"), span(class_="mono")[bonus_text(page, sheet, attack.bonus)]],
                cls="roll",
                title=attack.bonus.explanation or t("sheet.attack_roll"),
            ),
            act(
                sheet,
                "roll",
                {"kind": "damage", "subject": attack.name},
                [icon("dices"), span(class_="mono")[rules_text.dice(page, attack.damage)]],
                cls="roll",
                title=t("sheet.damage_roll"),
            ),
            act(
                sheet,
                "roll",
                {"kind": "damage", "subject": attack.name, "versatile": "1"},
                [icon("dices"), span(class_="mono")[rules_text.dice(page, attack.versatile)]],
                cls="roll",
                title=t("sheet.versatile"),
            )
            if attack.versatile
            else None,
        ],
    ]


def _actions_pane(page: Page, sheet: Sheet, ctx: RenderContext | None = None) -> Element:
    t = page.t
    custom = form(
        method="post",
        action=_url(sheet, "/act/roll"),
        hx_post=_url(sheet, "/act/roll"),
        class_="cs-custom",
    )[
        hidden("kind", "custom"),
        input_el(
            type="text",
            name="expr",
            placeholder="2d6+3",
            aria_label=t("sheet.custom_roll"),
            autocomplete="off",
            spellcheck="false",
            class_="mono",
        ),
        button(type="submit", class_="btn btn-sm")[icon("dices"), span[t("sheet.roll")]],
    ]
    return section(class_="cs-pane", data_tab="actions", data_m="play")[
        div(class_="cs-pane-head")[
            h2(class_="eyebrow")[t("sheet.attacks")],
            act(
                sheet,
                "roll",
                {"kind": "initiative"},
                [icon("swords"), span[t("sheet.roll_initiative")]],
                cls="btn btn-sm",
            ),
        ],
        _bent_rolls(page, sheet),
        _wild_shape(page, sheet, ctx),
        _weapon_master(page, sheet),
        div(class_="cs-list")[[_attack_row(page, sheet, atk) for atk in sheet.attacks]],
        h2(class_="eyebrow cs-sub")[t("sheet.custom_roll")],
        custom,
    ]


def _cr_text(page: Page, cr: str) -> str:
    return page.t("sheet.wild_shape.cr", cr=cr)


def _form_link(page: Page, sheet: Sheet, form: Form) -> Element:
    return a(
        href=ref_url("monster", form.name, form.source, sheet.character.world_id), class_="ref"
    )[name_span(page, "monster", form.name)]


def _shape_form(page: Page, sheet: Sheet) -> Node:
    """While the character concentrates on Polymorph: whom it turns into what. The
    shapes offered are the world's books' (beasts for Polymorph), checked against the
    target when sent."""
    if not sheet.shape_targets:
        return None
    t = page.t
    list_id = f"shapes-{sheet.character.id}"
    return form(
        method="post",
        action=f"/characters/{sheet.character.id}/polymorph",
        class_="cs-shape",
        hx_post=f"/characters/{sheet.character.id}/polymorph",
        hx_target="#sheet",
        hx_swap="outerHTML",
    )[
        select(name="target", aria_label=t("sheet.polymorph.target"))[
            [option(value=key)[name] for key, name in sheet.shape_targets]
        ],
        input_el(
            type="text",
            name="shape",
            list=list_id,
            required=True,
            autocomplete="off",
            placeholder=t("combat.polymorph.shape_hint"),
            aria_label=t("combat.polymorph.shape"),
        ),
        datalist(id=list_id)[
            [
                option(
                    value=s.reference,
                    label=f"{page.t.term('monster', s.name) or s.name} · {t('combat.cr', cr=s.cr)}",
                )
                for s in sheet.shapes
            ]
        ],
        button(type="submit", class_="btn btn-sm")[
            icon("footprints", "sm"), span[t("combat.polymorph.submit")]
        ],
    ]


def _wild_shape(page: Page, sheet: Sheet, ctx: RenderContext | None) -> Node:
    """Wild Shape: the form the druid is in, with its statblock (its rolls go to this
    character's log), or the forms to take — and a 2024 druid's known forms to choose."""
    view = sheet.wild_shape
    if view is None:
        return None
    t = page.t
    rules = view.rules
    uses = next((r for r in sheet.resources if r.name == WILD_SHAPE), None)
    limits = [t("sheet.wild_shape.max_cr", cr=_fraction(rules.max_cr))]
    if not rules.fly:
        limits.append(t("sheet.wild_shape.no_fly"))
    if not rules.swim:
        limits.append(t("sheet.wild_shape.no_swim"))
    limits.append(t("sheet.wild_shape.hours", count=rules.hours))
    head = div(class_="cs-pane-head cs-ws-head")[
        h2(class_="eyebrow cs-sub")[t("sheet.wild_shape")],
        span(class_="muted mono")[f"{uses.available}/{uses.max}"] if uses else None,
    ]
    if view.form is not None:
        form_ = view.form
        facts = [
            t("sheet.wild_shape.ac", ac=sheet.armor_class.text),
            speed_text(page, sheet.speed),
        ]
        if view.form_hp is not None:
            facts.append(t("sheet.wild_shape.hp", hp=view.form_hp, max=form_.hp))
        block = (
            details(class_="cs-ws-block", open=True)[
                summary[t("sheet.wild_shape.statblock")],
                statblock(
                    page, ReferenceEntry("monster", form_.data, sheet.character.world_id), ctx
                ),
            ]
            if ctx is not None
            else None
        )
        return div(class_="cs-ws in-form")[
            head,
            div(class_="cs-ws-now")[
                span[t("sheet.wild_shape.in_form"), " ", _form_link(page, sheet, form_)],
                span(class_="muted")[" · ".join(facts)],
                act(
                    sheet,
                    "wild_shape",
                    {"op": "revert"},
                    [icon("refresh-cw"), span[t("sheet.wild_shape.revert")]],
                ),
            ],
            block,
        ]
    choices = view.choices
    url = _url(sheet, "/act/wild_shape")
    take = (
        form(method="post", action=url, hx_post=url, class_="cs-act cs-ws-take")[
            hidden("op", "assume"),
            select(name="form", aria_label=t("sheet.wild_shape.choose"))[
                [
                    option(value=f.reference)[
                        f"{name_text(page, 'monster', f.name)} ({_cr_text(page, f.cr)})"
                    ]
                    for f in choices
                ]
            ],
            button(
                type="submit",
                class_="btn btn-sm",
                disabled=uses is not None and uses.available <= 0,
            )[icon("footprints"), span[t("sheet.wild_shape.take")]],
        ]
        if choices
        else p(class_="cs-note muted")[
            t(
                "sheet.wild_shape.learn_first"
                if rules.known is not None
                else "sheet.wild_shape.none"
            )
        ]
    )
    return div(class_="cs-ws")[
        head,
        p(class_="cs-note muted")[" · ".join(limits)],
        take,
        _known_forms(page, sheet) if rules.known is not None else None,
    ]


def _known_forms(page: Page, sheet: Sheet) -> Element:
    """A 2024 druid's known forms: each to forget, and one more to learn while fewer than
    the level allows."""
    view = sheet.wild_shape
    assert view is not None and view.rules.known is not None
    t = page.t
    url = _url(sheet, "/act/wild_forms")
    rest = [f for f in view.forms if f not in view.known]
    return details(class_="cs-ws-known", open=len(view.known) < view.rules.known)[
        summary[t("sheet.wild_shape.known", n=len(view.known), total=view.rules.known)],
        ul(class_="cs-ws-list")[
            [
                li[
                    _form_link(page, sheet, f),
                    span(class_="muted")[f" {_cr_text(page, f.cr)}"],
                    act(
                        sheet,
                        "wild_forms",
                        {"op": "forget", "form": f.reference},
                        icon("x"),
                        cls="btn btn-sm btn-ghost",
                        label=t("sheet.wild_shape.forget", form=name_text(page, "monster", f.name)),
                    ),
                ]
                for f in view.known
            ]
        ],
        form(method="post", action=url, hx_post=url, class_="cs-act cs-ws-take")[
            hidden("op", "learn"),
            select(name="form", aria_label=t("sheet.wild_shape.learn"))[
                [
                    option(value=f.reference)[
                        f"{name_text(page, 'monster', f.name)} ({_cr_text(page, f.cr)})"
                    ]
                    for f in rest
                ]
            ],
            button(type="submit", class_="btn btn-sm")[t("sheet.wild_shape.learn")],
        ]
        if len(view.known) < view.rules.known and rest
        else p(class_="cs-note muted")[t("sheet.wild_shape.swap")],
    ]


def _fraction(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else str(value)


def _weapon_master(page: Page, sheet: Sheet) -> Node:
    """Weapon Master (2024): which kind of weapon's mastery the character uses — chosen
    here, and again after a long rest."""
    if not sheet.weapon_master:
        return None
    t = page.t
    if not sheet.mastery_open:
        return p(class_="cs-note muted")[
            t("sheet.weapon_master_set", kind=name_text(page, ITEM, sheet.mastery_kind))
        ]
    url = _url(sheet, "/act/mastery")
    return form(method="post", action=url, hx_post=url, class_="cs-act cs-mastery-pick")[
        label(for_="cs-mastery-kind")[t("sheet.weapon_master")],
        select(name="kind", id="cs-mastery-kind")[
            [
                option(value=kind, selected=kind == sheet.mastery_kind)[name_text(page, ITEM, kind)]
                for kind in sheet.mastery_choices
            ]
        ],
        button(type="submit", class_="btn btn-sm")[t("sheet.weapon_master_choose")],
    ]


def _spell_tags(page: Page, sheet: Sheet, spell: SpellView) -> list[Node]:
    t = page.t
    tags: list[Node] = []
    if spell.concentration:
        tags.append(span(class_="tag cond")[t("sheet.conc")])
    if spell.ritual:
        tags.append(span(class_="tag")[t("sheet.ritual")])
    dc = sheet.save_dc_for(spell)
    if spell.save and dc is not None:
        tags.append(span(class_="tag heal")[t("sheet.save_dc", ability=spell.save, dc=dc.text)])
    tags.extend(span(class_="tag dmg")[rules_text.damage_word(page, d)] for d in spell.damage_types)
    if spell.always:
        tags.append(span(class_="tag", title=t("sheet.always_title"))[t("sheet.always")])
    if spell.free.startswith("item:"):
        cost = int(spell.free.rsplit(":", 1)[1])
        item = name_text(page, ("item", "baseitem"), spell.origin)
        tags.append(
            span(class_="tag magic", title=t("sheet.item_spell_title", item=item))[
                item,
                " · ",
                t.plural("sheet.item_spell_cost", cost) if cost else t("sheet.cast_will"),
            ]
        )
        return tags
    if spell.origin:
        # Granted by a feat, species or background, cast with its own ability.
        origin = name_text(page, ("feat", "race", "subrace", "background"), spell.origin)
        ability = t(f"abbr.{spell.ability}") if spell.ability else ""
        tags.append(
            span(class_="tag magic", title=t("sheet.granted_title", origin=origin))[
                " · ".join(x for x in (origin, ability) if x)
            ]
        )
    return tags


def _roll_form_id(sheet: Sheet) -> str:
    return f"roll-{sheet.character.id}"


# Rules text as drawn, per loaded set of books (the resolver's index, gone with a reload):
# a sheet draws the same spells and features on every press, and the tag renderer is
# most of a sheet's time. Keyed by everything the drawing reads.
_DRAWN: weakref.WeakKeyDictionary[object, OrderedDict[tuple[object, ...], Markup]] = (
    weakref.WeakKeyDictionary()
)
_DRAWN_MOST = 4000
_DRAWN_LOCK = threading.Lock()


def _text(
    page: Page, entries: tuple[object, ...], fallback: tuple[str, ...], ctx: RenderContext | None
) -> Node:
    """Rules text through the tag renderer — links, roll chips — or plain when it can't."""
    if not entries or ctx is None:
        return [p[para] for para in fallback]
    index = getattr(ctx.resolver, "_index", None)
    stamp = getattr(page.t, "stamp", None)
    if index is None or stamp is None:
        return render_entries(list(entries), ctx)
    key = (
        stamp,
        ctx.source_set.identity if ctx.source_set is not None else None,
        ctx.world_id,
        ctx.roll_form,
        page.reader,
        ctx.units.system if ctx.units is not None else None,
        json.dumps(entries, sort_keys=True, default=str),
    )
    with _DRAWN_LOCK:
        drawn = _DRAWN.setdefault(index, OrderedDict())
        found = drawn.get(key)
        if found is not None:
            drawn.move_to_end(key)
            return found
    found = Markup(str(fragment[render_entries(list(entries), ctx)]))
    with _DRAWN_LOCK:
        drawn[key] = found
        if len(drawn) > _DRAWN_MOST:
            drawn.popitem(last=False)
    return found


def _spell_entries(page: Page, spell: SpellView) -> tuple[object, ...]:
    """A spell's text in the reader's language where translated (TRANSLATION.md §5)."""
    if page.lang == "en" or not spell.entries or not spell.source:
        return spell.entries
    split = spell.higher_from or len(spell.entries)
    data = {
        "entries": list(spell.entries[:split]),
        "entriesHigherLevel": list(spell.entries[split:]),
    }
    shown, _coverage = localized_data(page, "spell", spell.name, spell.source, data)
    return (*shown["entries"], *shown["entriesHigherLevel"])


def _cast_form(page: Page, sheet: Sheet, spell: SpellView) -> Element:
    """Damage, "Call for saves" and Cast in one form, so all three use the slot chosen —
    a leveled spell with more than one slot level open gets the choice (upcasting)."""
    t = page.t
    roll_url, cast_url = _url(sheet, "/act/roll"), _url(sheet, "/act/cast")
    choices: list[tuple[str, str]] = [
        (str(n), t("rules.spell_level", level=n)) for n in sheet.castable(spell)
    ]
    free = _free_castings(sheet, spell)
    if spell.free.startswith("item:"):
        # Cast from an item: its charges, not a slot (app/services/item_charges.py); a
        # charge more for each level above its own, where the item allows it.
        held = next((x for x in sheet.item_spells if x.key == spell.free), None)
        item = next((i for i in sheet.inventory if held and i.index == held.index), None)
        levels = held.levels(item.charges_left) if held and item and item.charges else []
        choices = [
            (
                spell.free if n == spell.level else f"{spell.free}:{n}",
                f"{t('rules.spell_level', level=n)} · "
                + t.plural("sheet.item_spell_cost", held.cost + n - spell.level),
            )
            for n in levels
            if held is not None
        ] or [(spell.free, "")]
        free = None
    if free is not None:
        # A granted spell's casting without a slot comes first: it is what it is for.
        choices.insert(
            0, ("free", t("sheet.cast_will") if free < 0 else t("sheet.cast_free", n=free))
        )
    slot: Node = (
        select(name="level", class_="cs-slot-pick", aria_label=t("sheet.slot_level"))[
            [option(value=value)[shown] for value, shown in choices]
        ]
        if len(choices) > 1
        else hidden("level", choices[0][0] if choices else str(spell.level))
    )

    def go(url: str, content: Node, title: str, cls: str = "roll magic") -> Element:
        return button(type="submit", formaction=url, hx_post=url, class_=cls, title=title)[content]

    heal: Node = None
    if spell.heal and sheet.allies:
        whom: Node = select(
            name="target", class_="cs-slot-pick", aria_label=t("sheet.heal_target")
        )[[option(value=cid)[name] for cid, name in sheet.allies]]
        if spell.heal_targets > 1:
            # Mass Cure Wounds: up to six — one box per character, the caster ticked.
            whom = fieldset(class_="cs-heal-group")[
                legend(class_="muted")[t("sheet.heal_up_to", n=spell.heal_targets)],
                [
                    label(class_="cs-heal-pick")[
                        input_el(type="checkbox", name="target", value=cid, checked=n == 0),
                        span[name],
                    ]
                    for n, (cid, name) in enumerate(sheet.allies)
                ],
            ]
        heal = [
            whom,
            go(
                _url(sheet, "/heal"),
                [icon("heart", "sm"), span[t("sheet.heal_cast")]],
                t("sheet.heal_title"),
                cls="roll heal",
            ),
        ]
    summon: Node = None
    summoned = sheet.summons.get(spell.reference.lower())
    if summoned is not None and sheet.in_fight:
        summon = [
            select(name="variant", class_="cs-slot-pick", aria_label=t("sheet.summon_variant"))[
                [option(value=v)[v] for v in summoned.variants]
            ]
            if summoned.variants
            else None,
            go(
                _url(sheet, "/summon"),
                [icon("user-plus", "sm"), span[t("sheet.summon")]],
                t("sheet.summon_title", name=summoned.name),
            ),
        ]
    fight: Node = None
    dc = sheet.save_dc_for(spell)
    if sheet.in_fight and spell.save and dc is not None:
        fight = go(
            _url(sheet, "/fight-spell"),
            [icon("shield-check"), span[t("sheet.spell_saves")]],
            t("sheet.spell_saves_title", dc=dc.text),
        )
    return form(method="post", action=cast_url, hx_post=cast_url, class_="cs-act cs-cast")[
        hidden("spell", spell.reference),
        hidden("subject", spell.reference),
        hidden("kind", "damage"),
        slot,
        go(
            roll_url,
            [icon("dices"), span(class_="mono")[rules_text.dice(page, spell.damage)]],
            t("sheet.damage_roll"),
        )
        if spell.damage
        else None,
        fight,
        heal,
        summon,
        go(
            cast_url,
            [icon("sparkles"), span[t("sheet.cast")]] if spell.level else t("sheet.cast"),
            t("sheet.cast_title", name=name_text(page, "spell", spell.name)),
        ),
    ]


def _free_castings(sheet: Sheet, spell: SpellView) -> int | None:
    """How many castings without a slot a granted spell has left: -1 at will, None for
    none (a class spell, or the uses spent)."""
    if spell.free == "will":
        return -1
    resource = next((r for r in sheet.resources if spell.free and r.name == spell.free), None)
    return resource.available if resource is not None and resource.available else None


def _spell_row(
    page: Page, sheet: Sheet, spell: SpellView, ctx: RenderContext | None = None
) -> Element:
    t = page.t
    level_label = (
        t("sheet.cantrip") if spell.level == 0 else t("rules.spell_level", level=spell.level)
    )
    if not spell.found:
        return div(class_="cs-spell missing", data_level=str(spell.level))[
            div(class_="cs-item-main")[
                name_span(page, "spell", spell.name),
                span(class_="meta")[
                    icon("triangle-alert"), span[t("sheet.not_in_books", ref=spell.reference)]
                ],
            ],
        ]
    held = sheet.concentration is not None and sheet.concentration.name == spell.name
    buttons: list[Node] = []
    attack = sheet.attack_for(spell)
    if spell.attack and attack is not None:
        buttons.append(
            act(
                sheet,
                "roll",
                {"kind": "attack", "subject": spell.reference},
                [icon("target"), span(class_="mono")[bonus_text(page, sheet, attack)]],
                cls="roll",
                title=t("sheet.attack_roll"),
            )
        )
    buttons.append(_cast_form(page, sheet, spell))
    if not sheet.can_cast(spell):  # a druid in Wild Shape
        buttons = [
            span(class_="pill neutral cs-no-cast")[
                icon("footprints", "xs"), t("sheet.wild_shape.no_spells")
            ]
        ]
    meta = [
        f"{level_label} {rules_text.school(page, spell.school_code) or spell.school}".strip(),
        rules_text.spell_time(page, spell),
        rules_text.spell_range(page, spell),
        rules_text.components(page, spell.components),
    ]
    return details(
        class_=f"cs-spell {'held' if held else ''}",
        data_menu=data_menu("spell", sheet.character.id, ref=spell.reference),
        data_level=str(spell.level),
        data_key=f"spell:{spell.reference}:{spell.free}"
        if spell.free
        else f"spell:{spell.reference}",
    )[
        summary[
            div(class_="cs-item-main")[
                name_span(page, "spell", spell.name),
                span(class_="meta")[[span[m] for m in meta if m], _spell_tags(page, sheet, spell)],
            ],
            div(class_="cs-item-act")[buttons],
        ],
        div(class_="cs-spell-body")[
            p(class_="cs-spell-facts")[
                " · ".join(
                    x
                    for x in (
                        rules_text.spell_duration(page, spell),
                        f"M: {spell.material}" if spell.material else "",
                        spell.source or "",
                    )
                    if x
                )
            ],
            _text(page, _spell_entries(page, spell), spell.text, ctx),
            a(
                href=ref_url("spell", spell.name, spell.source or "-", sheet.character.world_id),
                class_="cs-open-ref",
            )[icon("book-open"), span[page.t("ref.open")]],
        ],
    ]


def _spells_pane(page: Page, sheet: Sheet, ctx: RenderContext | None = None) -> Element:
    t = page.t
    levels = sorted({s.level for s in sheet.spells})
    return section(class_="cs-pane", data_tab="spells", data_m="play")[
        div(class_="cs-pane-head")[
            div(class_="cs-filter", role="group", aria_label=t("sheet.filter_level"))[
                button(type="button", class_="fchip", data_level="", aria_pressed="true")[
                    t("sheet.all")
                ],
                [
                    button(type="button", class_="fchip", data_level=str(lv), aria_pressed="false")[
                        t("sheet.cantrip") if lv == 0 else t("sheet.level_short", level=lv)
                    ]
                    for lv in levels
                ],
            ],
            _advantage(page),
        ],
        _bent_rolls(page, sheet),
        _prepare_strip(page, sheet),
        div(class_="cs-list")[[_spell_row(page, sheet, s, ctx) for s in sheet.spells]]
        if sheet.spells
        else p(class_="cs-empty")[t("sheet.no_spells")]
        if not sheet.item_spells
        else None,
        [
            h3(class_="eyebrow cs-item-spells")[t("sheet.item_spells")],
            div(class_="cs-list")[
                [_spell_row(page, sheet, x.spell, ctx) for x in sheet.item_spells]
            ],
        ]
        if sheet.item_spells
        else None,
    ]


def _prepare_strip(page: Page, sheet: Sheet) -> Node:
    """How many spells are prepared, and the way to change them after a long rest."""
    if not sheet.preparing:
        return None
    t = page.t
    short = sheet.prepared_count < sheet.prepare_limit
    return div(class_="cs-prepare")[
        span(class_="cs-prepare-count" + (" short" if short else ""))[
            t("sheet.prepared_n", n=sheet.prepared_count, limit=sheet.prepare_limit)
        ],
        a(href=f"/characters/{sheet.character.id}/prepare", class_="btn btn-sm")[
            icon("book-open", "sm"), span[t("sheet.prepare")]
        ],
    ]


def _bent_rolls(page: Page, sheet: Sheet) -> Node:
    """What the character's conditions do to its rolls, beside the advantage switch."""
    t = page.t
    lines = []
    for condition, effects in affected(c.key for c in sheet.conditions if c.active).items():
        parts = [
            t(
                "sheet.bent_adv" if direction > 0 else "sheet.bent_dis",
                what=t(f"sheet.bent_kind.{kind.replace(':', '_')}"),
            )
            for kind, direction in effects
        ]
        lines.append(f"{t(f'condition.{condition}')}: {', '.join(parts)}")
    level = sheet.character.state.exhaustion
    if level and sheet.edition == "2024":
        lines.append(t("sheet.bent_exhaustion_2024", level=level, penalty=2 * level))
    elif level:
        kinds = ["check"] + (["attack", "saves"] if level >= 3 else [])
        what = ", ".join(t(f"sheet.bent_kind.{k}") for k in kinds)
        lines.append(f"{t('sheet.exhaustion')} {level}: {t('sheet.bent_dis', what=what)}")
    if not lines:
        return None
    return p(class_="cs-bent", role="note")[icon("triangle-alert", "sm"), span["; ".join(lines)]]


def _advantage(page: Page) -> Element:
    t = page.t
    return div(class_="cs-adv")[
        span(class_="cs-adv-label")[t("sheet.roll_with")],
        div(class_="advset", role="group", aria_label=t("sheet.advantage"))[
            button(type="button", data_adv="-1", aria_pressed="false", class_="dis")[
                t("sheet.adv_dis")
            ],
            button(type="button", data_adv="0", aria_pressed="true")[t("sheet.adv_normal")],
            button(type="button", data_adv="1", aria_pressed="false", class_="advn")[
                t("sheet.adv_adv")
            ],
        ],
        # Rolled privately, the log keeps them between this player and the gamemaster
        # (documentation/PROTOCOL.md §4). sheet.js remembers it, as the advantage.
        button(
            type="button",
            class_="cs-private",
            data_private=True,
            aria_pressed="false",
            title=t("sheet.private_title"),
        )[icon("lock", "xs"), span[t("sheet.private")]],
    ]


def _dot_state(skill: SkillView) -> str:
    return "prof exp" if skill.expertise else "prof" if skill.proficient else ""


def _skill_row(page: Page, sheet: Sheet, skill: SkillView) -> Element:
    label = page.t(f"skill.{skill.key}")
    name = skill.name if label == f"skill.{skill.key}" else label
    return act(
        sheet,
        "roll",
        {"kind": "skill", "subject": skill.key},
        [
            span(class_=f"dot {_dot_state(skill)}"),
            span(class_="nm")[name],
            span(class_="ab")[page.t(f"abbr.{skill.ability}")],
            span(class_="md mono")[bonus_text(page, sheet, skill.value)],
        ],
        cls=f"cs-row {'is-override' if skill.value.overridden else ''}",
        title=_value_title(page, skill.value),
    )


def _kv(label: str, value: str) -> Element:
    return div(class_="cs-kv")[span(class_="k")[label], span(class_="v mono")[value]]


def defenses(page: Page, sheet: Sheet) -> list[tuple[str, list[Element]]]:
    """Resistances, immunities, vulnerabilities: the damage types in the reader's
    words, each titled with what grants it."""
    out: list[tuple[str, list[Element]]] = []
    for kind in ("resist", "immune", "vulnerable"):
        found = [d for d in sheet.defenses if d.kind == kind]
        if not found:
            continue
        origins: dict[str, list[str]] = {}
        for d in found:
            origins.setdefault(d.damage, []).append(d.origin)
        out.append(
            (
                page.t(f"ref.{kind}"),
                [
                    span(title=", ".join(dict.fromkeys(o for o in names if o)) or None)[
                        rules_text.damage_word(page, damage)
                    ]
                    for damage, names in origins.items()
                ],
            )
        )
    return out


def _skills_pane(page: Page, sheet: Sheet) -> Element:
    t = page.t
    items = sheet.training_items
    lists = [
        (t("sheet.languages"), [name_text(page, "language", n) for n in sheet.languages]),
        (t("sheet.tools"), [name_text(page, ITEM, n) for n in sheet.tools]),
        (
            t("sheet.armor_training"),
            [training_text(page, w, items) for w in sheet.armor_proficiencies],
        ),
        (
            t("sheet.weapon_training"),
            [training_text(page, w, items) for w in sheet.weapon_proficiencies],
        ),
    ]
    return section(class_="cs-pane", data_tab="skills", data_m="stats")[
        div(class_="cs-pane-head")[h2(class_="eyebrow")[t("sheet.skills")], _advantage(page)],
        _bent_rolls(page, sheet),
        div(class_="cs-rows cs-rows-2")[[_skill_row(page, sheet, s) for s in sheet.skills]],
        div(class_="cs-kvs")[
            _kv(t("sheet.passive_perception"), sheet.passive_perception.text),
            _kv(t("sheet.proficiency"), _proficiency_text(page, sheet)),
            _kv(t("sheet.spell_attack"), bonus_text(page, sheet, sheet.spell_attack))
            if sheet.spell_attack
            else None,
        ],
        [
            div(class_="cs-prof")[h3(class_="eyebrow")[label], p[", ".join(items)]]
            for label, items in lists
            if items
        ],
        [
            div(class_="cs-prof cs-defense")[h3(class_="eyebrow")[label], p[_comma(items)]]
            for label, items in defenses(page, sheet)
        ],
    ]


def _comma(items: list[Element]) -> list[Node]:
    out: list[Node] = []
    for index, item in enumerate(items):
        if index:
            out.append(", ")
        out.append(item)
    return out


UNIDENTIFIED_KINDS = frozenset(
    {"potion", "ring", "wand", "rod", "scroll", "staff", "wondrous", "item"}
)


def _item_name(page: Page, item: ItemView, gm: bool) -> Node:
    """An item's name: as it looks while unidentified — the gamemaster's words, or the
    kind of thing it is — with its real name beside it for the gamemaster alone."""
    if not item.unidentified:
        return name_span(page, ITEM, item.name)
    t = page.t
    kind = (
        t(f"items.kind.{item.seen_kind}")
        if item.seen_kind in UNIDENTIFIED_KINDS
        else name_text(page, ITEM, item.seen_kind)
    )
    looks = item.shown_as or t("items.unidentified", kind=kind)
    return span(class_="cs-item-name")[
        span(class_="nm", title=t("items.unidentified_hint"))[looks],
        small(class_="muted cs-true-name")[" (", name_span(page, ITEM, item.true_name), ")"]
        if gm
        else None,
    ]


def _item_gm(page: Page, sheet: Sheet, item: ItemView) -> Element:
    """The gamemaster's word on a carried item: identify it, lift its curse, or hand it
    out unidentified (with what the player sees) and say whether it is cursed."""
    t = page.t
    url = f"/characters/{sheet.character.id}/item"
    ref = item.true_name or item.name

    def keep(op: str) -> list[Node]:
        return [hidden("op", op), hidden("index", str(item.index)), hidden("ref", ref)]

    cursed = "book"
    if item.cursed_set is not None:
        cursed = "yes" if item.cursed_set else "no"
    return details(class_="cs-item-gm")[
        summary(class_="btn btn-sm btn-ghost", title=t("items.gm_title"))[
            icon("eye-off" if item.unidentified else "wand-sparkles", "sm")
        ],
        div(class_="cs-item-gm-body")[
            a(href=mind_url(sheet.character.id, item.index, ref), class_="btn btn-sm")[
                icon("brain", "sm"), span[t("sentient.open")]
            ],
            form(method="post", action=url, class_="inline-form")[
                keep("identify"),
                button(type="submit", class_="btn btn-sm btn-primary")[
                    icon("sparkles", "sm"), span[t("items.identify")]
                ],
            ]
            if item.unidentified
            else None,
            form(method="post", action=url, class_="inline-form")[
                keep("lift_curse"),
                button(type="submit", class_="btn btn-sm")[
                    icon("shield-check", "sm"), span[t("items.lift_curse")]
                ],
            ]
            if item.bound
            else None,
            form(method="post", action=url, class_="stack-form cs-item-secret")[
                keep("item_secret"),
                label(class_="field-check")[
                    input_el(
                        type="checkbox",
                        name="unidentified",
                        value="1",
                        checked=item.unidentified,
                        disabled=item.attuned and not item.unidentified,
                    ),
                    span[t("items.unidentified_box")],
                ],
                label(class_="field")[
                    span[t("items.shown_as")],
                    input_el(
                        type="text",
                        name="shown_as",
                        value=item.shown_as,
                        maxlength="80",
                        placeholder=t("items.shown_as_hint"),
                        autocomplete="off",
                    ),
                ],
                label(class_="field")[
                    span[t("items.cursed")],
                    select(name="cursed")[
                        [
                            option(value=v, selected=v == cursed)[t(f"items.cursed.{v}")]
                            for v in ("book", "yes", "no")
                        ]
                    ],
                ],
                button(type="submit", class_="btn btn-sm")[t("items.save")],
            ],
        ],
    ]


def _item_row(page: Page, sheet: Sheet, item: ItemView) -> Element:
    t = page.t
    gm = page.identity is not None and page.identity.is_gamemaster
    can_equip = item.kind in ("armor", "shield", "weapon") or item.equipped
    badges = [
        span(class_="tag")[f"×{item.quantity}"] if item.quantity != 1 else None,
        span(class_="tag magic")[t("sheet.attuned")]
        if item.attuned and not item.attunable
        else None,
        span(class_="tag")[_item_summary(page, item.summary)] if item.summary else None,
        span(class_="tag warn")[t("sheet.not_found")]
        if not item.found and "|" in item.name and not item.unidentified
        else None,
        span(class_="tag warn", title=t("items.bound_hint"))[t("items.bound")]
        if item.bound
        else span(class_="tag")[t("items.cursed_tag")]
        if item.cursed and gm
        else None,
        span(class_="tag")[t("items.unidentified_tag")] if item.unidentified and gm else None,
        span(class_="tag magic")[t("sentient.tag")]
        if item.mind is not None and (gm or not item.unidentified)
        else None,
    ]
    return div(
        class_=f"cs-item {'on' if item.equipped else ''}",
        data_menu=data_menu("item", sheet.character.id, str(item.index)),
    )[
        div(class_="cs-item-main")[
            _item_name(page, item, gm),
            span(class_="meta")[badges, span[item.notes] if item.notes else None],
            _scroll_acts(page, sheet, item) if item.scroll else None,
            _charges(page, sheet, item),
            sheet_mind(page, item, gm),
        ],
        div(class_="cs-item-act")[
            act(
                sheet,
                "attune",
                {"index": item.index},
                t("sheet.attuned_on") if item.attuned else t("sheet.attune"),
                cls=f"btn btn-sm {'is-on' if item.attuned else ''}",
                pressed=item.attuned,
                title=t("items.bound_hint") if item.bound else t("sheet.attune_title"),
                disabled=item.bound,
            )
            if item.attunable
            else None,
            act(
                sheet,
                "equip",
                {"index": item.index},
                t("sheet.equipped") if item.equipped else t("sheet.equip"),
                cls=f"btn btn-sm {'is-on' if item.equipped else ''}",
                pressed=item.equipped,
                title=t("items.bound_hint") if item.bound and item.equipped else None,
                disabled=item.bound and item.equipped,
            )
            if can_equip
            else None,
            act(
                sheet,
                "drink",
                {"index": item.index},
                [icon("heart", "sm"), span[t("sheet.drink")]],
                cls="btn btn-sm cs-drink",
                title=t("sheet.drink_title", dice=rules_text.dice(page, item.heal)),
            )
            if item.heal and not item.bound
            else act(
                sheet,
                "light",
                {"index": item.index},
                [icon("flame", "sm"), span[t("sheet.light")]],
                cls="btn btn-sm",
                title=t("sheet.light_title", time=remaining(page, item.light)),
            )
            if item.light
            else act(
                sheet,
                "use",
                {"index": item.index},
                [icon("check", "sm"), span[t("sheet.use")]],
                cls="btn btn-sm",
                title=t("sheet.use_title"),
            )
            if item.consumable and not item.bound
            else None,
            _item_gm(page, sheet, item) if gm else None,
        ],
    ]


def _attunement(page: Page, sheet: Sheet) -> Node:
    """How many items are attuned of the slots there are, while any item asks for it."""
    if not any(i.attunable for i in sheet.inventory):
        return None
    held = sum(1 for i in sheet.inventory if i.attuned)
    full = held >= sheet.attunement_slots
    return span(class_="tag magic" + (" full" if full else ""), title=page.t("sheet.attuned_hint"))[
        page.t("sheet.attuned_count", n=held, slots=sheet.attunement_slots)
    ]


def _charges(page: Page, sheet: Sheet, item: ItemView) -> Node:
    """A magic item's charges: what is left, when they come back, spend one or give
    one back (app/services/item_charges.py)."""
    charges = item.charges
    if charges is None:
        return None
    t = page.t
    left = item.charges_left
    when = (
        t(
            f"sheet.recharge.{charges.recharge}",
            amount=rules_text.dice(page, charges.amount)
            if charges.amount
            else t("sheet.charges_all"),
        )
        if charges.recharge in ("dawn", "dusk", "midnight", "restLong")
        else ""
    )
    pips = (
        span(class_="cs-pips", aria_hidden="true")[
            [span(class_="cs-pip" + (" on" if n < left else "")) for n in range(charges.most)]
        ]
        if charges.most <= 12
        else None
    )
    return div(class_="cs-charges")[
        pips,
        span(class_="mono cs-charges-n")[t("sheet.charges_left", left=left, most=charges.most)],
        span(class_="cs-charge-btns")[
            act(
                sheet,
                "charge",
                {"index": item.index, "op": "spend"},
                "−",
                cls="btn btn-sm btn-dmg",
                title=t("sheet.charge_spend"),
                disabled=left <= 0,
            ),
            act(
                sheet,
                "charge",
                {"index": item.index, "op": "regain"},
                "+",
                cls="btn btn-sm btn-heal",
                title=t("sheet.charge_regain"),
                disabled=left >= charges.most,
            ),
        ],
        small(class_="muted cs-recharge")[when] if when else None,
    ]


def _scroll_acts(page: Page, sheet: Sheet, item: ItemView) -> Element:
    """A spell scroll: the spell it holds, to cast or copy into a spellbook; or, for
    one found without, a box to write its spell in (app/services/spellbook.py)."""
    t = page.t
    url = f"/characters/{sheet.character.id}/scroll"

    def post(op: str, *content: Node) -> Element:
        return form(method="post", action=url, class_="inline-form cs-scroll")[
            hidden("op", op), hidden("index", str(item.index)), hidden("held", item.spell), content
        ]

    if not item.spell:
        return post(
            "inscribe",
            input_el(
                type="text",
                name="spell",
                placeholder=t("spellbook.which_spell"),
                aria_label=t("spellbook.which_spell"),
                class_="cs-scroll-spell",
            ),
            button(type="submit", class_="btn btn-sm")[t("spellbook.inscribe")],
        )
    name = item.spell.partition("|")[0]
    return div(class_="cs-scroll")[
        name_span(page, "spell", name),
        post(
            "cast",
            button(type="submit", class_="btn btn-sm", title=t("spellbook.cast_hint"))[
                icon("wand-sparkles", "sm"), span[t("spellbook.cast")]
            ],
        ),
        post(
            "copy",
            button(type="submit", class_="btn btn-sm", title=t("spellbook.copy_scroll_hint"))[
                icon("pencil", "sm"), span[t("spellbook.copy")]
            ],
        )
        if any(p.from_book for p in sheet.preparing)
        else None,
    ]


_ARMOR_SUMMARY = re.compile(r"AC (\+?)(\S+)")


def _item_summary(page: Page, summary: str) -> str:
    """An item's line in the reader's words: "RK 16", "1W6 Wucht" (the sheet keeps it in
    English: "AC 16", "1d6 bludgeoning")."""
    armor = _ARMOR_SUMMARY.fullmatch(summary)
    if armor:
        return f"{page.t('party.ac')} {armor.group(1)}{armor.group(2)}"
    dice_part, _, kind = summary.partition(" ")
    words = rules_text.damage_word(page, kind) if kind else ""
    return f"{rules_text.dice(page, dice_part)} {words}".strip()


def _load_line(page: Page, sheet: Sheet) -> Node:
    """Carried weight against carrying capacity, in the reader's units; past it, what that
    means. The title says what is counted."""
    load = sheet.load
    if load is None:
        return None
    t, u = page.t, page.u
    parts = [t("sheet.load_items", weight=u.weight(load.items))]
    if load.coins:
        parts.append(t("sheet.load_coins", weight=u.weight(load.coins)))
    if load.powerful_build:
        parts.append(t("sheet.load_powerful"))
    if load.unweighed:
        parts.append(t.plural("sheet.load_unweighed", load.unweighed))
    if load.variant:
        parts.append(
            t("sheet.load_variant", light=u.weight(load.encumbered), heavy=u.weight(load.heavy))
        )
    burden = (
        span(class_="tag warn")[
            t(
                "sheet.load_heavy" if load.burden == 2 else "sheet.load_encumbered",
                speed=u.distance(10 * load.burden),
            )
        ]
        if load.burden and not load.over
        else None
    )
    return p(class_=f"cs-load {'over' if load.over else ''}", title=" · ".join(parts))[
        span[
            t(
                "sheet.load",
                carried=u.weight(round(load.carried, 1)),
                capacity=u.weight(load.capacity),
            )
        ],
        " · ",
        span(class_="muted")[t("sheet.load_push", weight=u.weight(load.push))],
        span(class_="tag warn")[t("sheet.load_over", speed=u.distance(5))] if load.over else None,
        burden,
    ]


def _gear_pane(page: Page, sheet: Sheet) -> Element:
    t = page.t
    coins = sheet.character.currency
    return section(class_="cs-pane", data_tab="gear", data_m="gear")[
        div(class_="cs-pane-head")[
            h2(class_="eyebrow")[t("sheet.inventory")],
            _attunement(page, sheet),
        ],
        div(class_="cs-coins")[
            [
                div(class_="cs-coin")[
                    span(class_="v mono")[str(getattr(coins, c))],
                    span(class_="k")[t(f"treasure.coin.{c}")],
                ]
                for c in ("pp", "gp", "ep", "sp", "cp")
            ]
        ],
        _load_line(page, sheet),
        _lifestyle(page, sheet) if sheet.lifestyle_costs else None,
        sheet_upkeep(page, sheet.upkeep),
        div(class_="cs-list")[[_item_row(page, sheet, i) for i in sheet.inventory]]
        if sheet.inventory
        else p(class_="cs-empty")[t("sheet.no_items")],
    ]


def _lifestyle(page: Page, sheet: Sheet) -> Element:
    """How the character lives, and what a day of it costs (app/services/lifestyle.py)."""
    t = page.t
    url = _url(sheet, "/act/lifestyle")
    held = sheet.character.lifestyle
    costs = sheet.lifestyle_costs
    return form(method="post", action=url, hx_post=url, hx_trigger="change", class_="cs-lifestyle")[
        label[
            span(class_="eyebrow")[t("sheet.lifestyle")],
            select(name="level")[
                option(value="", selected=not held)[t("sheet.lifestyle_none")],
                [
                    option(value=level, selected=level == held)[
                        f"{t(f'lifestyle.{level}')} · "
                        + (
                            t("sheet.lifestyle_day", cost=coin_text(page, costs[level]))
                            if costs.get(level)
                            else t("sheet.lifestyle_free")
                        )
                    ]
                    for level in LIFESTYLES
                    if level in costs
                ],
            ],
        ],
        noscript[button(type="submit", class_="btn btn-sm")[t("sheet.lifestyle_set")]],
        small(class_="muted")[t("sheet.lifestyle_hint")],
    ]


def _feature_text(page: Page, feature: FeatureView) -> tuple[str | None, tuple[object, ...]]:
    """A feature's name (when its record translates it) and text in the reader's
    language, from the record it lives in (TRANSLATION.md §5)."""
    if page.lang == "en" or feature.text_at is None or not feature.entries:
        return None, feature.entries
    category, key, prefix = feature.text_at
    if not prefix:
        shown = page.t.overlay(category, key, {"entries": list(feature.entries)}).data
        return None, tuple(shown["entries"])
    value = {"name": feature.name, "entries": list(feature.entries)}
    part = page.t.overlay_at(category, key, prefix, value).data["value"]
    name = plain(str(part.get("name", ""))) if part.get("name") != feature.name else None
    return name, tuple(part.get("entries") or ())


def _feature_editor(page: Page, feature: FeatureView) -> Node:
    """The way to translate a feature's text, for the gamemaster."""
    if page.identity is None or not page.identity.is_gamemaster or feature.text_at is None:
        return None
    if page.lang == "en":
        return None
    category, key, _prefix = feature.text_at
    if category in COMPOSITE:
        url = translate_url("feature", category, key, back=page.path)
    else:
        name, _, source = key.partition("|")
        url = translate_url("ref", category, source, name, back=page.path)
    return a(href=url, class_="cs-open-ref")[icon("languages"), span[page.t("translate.text")]]


def _feature(page: Page, feature: FeatureView, ctx: RenderContext | None = None) -> Element:
    name, entries = _feature_text(page, feature)
    return details(class_="cs-feature", data_key=f"feature:{feature.origin}:{feature.name}")[
        summary[
            span(class_="nm", title=feature.name)[name]
            if name
            else name_span(page, FEATURE_CATEGORY.get(feature.kind, "feat"), feature.name),
            span(class_="pill neutral")[
                ", ".join(
                    page.t(f"creatures.damage.{c}") if c in DAMAGE_TYPES.values() else c
                    for c in feature.chosen
                )
            ]
            if feature.chosen
            else None,
            span(class_="meta")[origin_text(page, feature.origin)],
        ],
        div(class_="cs-spell-body")[
            _text(page, entries, feature.text, ctx), _feature_editor(page, feature)
        ],
    ]


def _features_pane(page: Page, sheet: Sheet, ctx: RenderContext | None = None) -> Element:
    t = page.t
    pc = sheet.character
    identity = [
        (t("sheet.pronouns"), pc.pronouns),
        (t("sheet.appearance"), pc.appearance),
        (t("sheet.backstory"), pc.backstory),
    ]
    notes_url = _url(sheet, "/act/notes")
    notes = div(class_="cs-prof cs-notes")[
        h3(class_="eyebrow")[t("sheet.notes")],
        form(method="post", action=notes_url, hx_post=notes_url, class_="stack")[
            textarea(
                name="text",
                rows="6",
                aria_label=t("sheet.notes"),
                placeholder=t("sheet.notes_hint"),
            )[pc.notes],
            button(type="submit", class_="btn btn-sm")[t("sheet.notes_save")],
        ],
    ]
    return section(class_="cs-pane", data_tab="features", data_m="gear")[
        div(class_="cs-pane-head")[h2(class_="eyebrow")[t("sheet.features")]],
        div(class_="cs-list")[[_feature(page, f, ctx) for f in sheet.features]]
        if sheet.features
        else p(class_="cs-empty")[t("sheet.no_features")],
        [
            div(class_="cs-prof")[h3(class_="eyebrow")[label], p[text]]
            for label, text in identity
            if text
        ],
        deity_field(page, sheet),
        notes,
        # Changed in its own fold, as a quest's or faction's picture: the sheet reads.
        details(class_="cs-token-edit")[
            summary[t("tokens.change")],
            token_panel(
                page,
                page.token_of("character", pc.world_id, pc.id),
                "character",
                pc.id,
                heading=False,
            ),
        ],
    ]


def _main(page: Page, sheet: Sheet, tab: str, ctx: RenderContext | None = None) -> Element:
    t = page.t
    tabs = [x for x in DESKTOP_TABS if x != "spells" or sheet.is_spellcaster]
    return section(class_="cs-main")[
        nav(class_="cs-tabs", aria_label=t("sheet.sections"))[
            [
                a(href=f"?tab={x}", data_tab_link=x, aria_current="page" if x == tab else None)[
                    t(f"sheet.tab.{x}")
                ]
                for x in tabs
            ]
        ],
        _actions_pane(page, sheet, ctx),
        _spells_pane(page, sheet, ctx) if sheet.is_spellcaster else None,
        _skills_pane(page, sheet),
        _gear_pane(page, sheet),
        _features_pane(page, sheet, ctx),
    ]


# -- right column: what you spend --------------------------------------------------------


def _slot_row(page: Page, sheet: Sheet, slot: SlotLevel, *, pact: bool = False) -> Element:
    t = page.t
    level_param = "pact" if pact else str(slot.level)
    pips = [
        act(
            sheet,
            "slot",
            {"level": level_param, "op": "spend" if i < slot.available else "recover"},
            "",
            cls=f"pip {'used' if i >= slot.available else ''}",
            label=t("sheet.slot_spend", level=slot.level)
            if i < slot.available
            else t("sheet.slot_recover", level=slot.level),
        )
        for i in range(slot.total)
    ]
    return div(class_="cs-slotrow")[
        span(class_="lv mono")[
            t("sheet.pact_short") if pact else t("sheet.level_short", level=slot.level)
        ],
        div(class_="cs-pips")[pips],
        span(class_="cnt mono")[f"{slot.available}/{slot.total}"],
    ]


def _resource_row(page: Page, sheet: Sheet, resource: ResourceView) -> Element:
    t = page.t
    return div(class_="cs-res")[
        span(class_="nm")[
            t("sheet.wild_shape") if resource.name == WILD_SHAPE else resource.name,
            span(class_="meta")[
                t("sheet.recharge.one_short")
                if resource.short_regain
                else t(f"sheet.recharge.{resource.recharge.value}")
            ],
        ],
        div(class_="cs-res-act")[
            act(
                sheet,
                "resource",
                {"name": resource.name, "op": "restore"},
                "−",
                cls="btn btn-sm",
                label=t("sheet.restore_one"),
            ),
            span(class_="mono cnt")[f"{resource.available}/{resource.max}"],
            act(
                sheet,
                "resource",
                {"name": resource.name, "op": "use"},
                t("sheet.use"),
                cls="btn btn-sm",
            ),
        ],
    ]


def _condition_pill(page: Page, sheet: Sheet, condition: ConditionView) -> Element:
    label = page.t(f"condition.{condition.key}")
    return act(
        sheet,
        "condition",
        {"key": condition.key},
        label,
        cls=f"cbtn {'on' if condition.active else ''}",
        title=" ".join(condition.text) or None,
        pressed=condition.active,
    )


# A natural 20 and a natural 1 stand out in every log (the gamemaster's cards too).
_OUTCOME_ICONS = {"crit": "sparkles", "fumble": "skull"}


def _right(page: Page, sheet: Sheet) -> Element:
    t = page.t
    state = sheet.character.state
    slots = None
    if sheet.slots or sheet.pact:
        slots = section(class_="cs-block", data_m="track")[
            h3(class_="eyebrow")[t("sheet.spell_slots")],
            div(class_="cs-slots")[
                [_slot_row(page, sheet, s) for s in sheet.slots],
                _slot_row(page, sheet, sheet.pact, pact=True) if sheet.pact else None,
            ],
        ]
    concentration = None
    if sheet.concentration is not None:
        concentration = div(class_="cs-conc", data_m="play track")[
            icon("hourglass"),
            span[t("sheet.concentrating", name=name_text(page, "spell", sheet.concentration.name))],
            act(sheet, "concentration", {"op": "drop"}, t("sheet.drop"), cls="btn btn-sm"),
            _shape_form(page, sheet),
        ]
    rest = section(class_="cs-block", data_m="track")[
        h3(class_="eyebrow")[t("sheet.rest")],
        div(class_="cs-restrow")[
            act(
                sheet,
                "rest",
                {"kind": "short"},
                [icon("hourglass"), span[t("sheet.rest_short")]],
                cls="btn btn-sm",
                title=t(
                    "sheet.rest_takes", time=remaining(page, rest_minutes(sheet.rules, "short"))
                ),
            ),
            act(
                sheet,
                "rest",
                {"kind": "long"},
                [icon("moon"), span[t("sheet.rest_long")]],
                cls="btn btn-sm",
                title=t(
                    "sheet.rest_takes", time=remaining(page, rest_minutes(sheet.rules, "long"))
                ),
            ),
        ],
    ]
    resources = None
    if sheet.resources:
        resources = section(class_="cs-block", data_m="track")[
            h3(class_="eyebrow")[t("sheet.resources")],
            [_resource_row(page, sheet, r) for r in sheet.resources],
        ]
    conditions = section(class_="cs-block", data_m="track")[
        h3(class_="eyebrow")[t("sheet.conditions")],
        div(class_="cs-conds")[
            [_condition_pill(page, sheet, c) for c in sheet.conditions],
            act(
                sheet,
                "rage",
                {},
                name_text(page, "classFeature", "Rage"),
                cls=f"cbtn cs-rage {'on' if state.raging else ''}",
                title=t("sheet.rage_hint"),
                pressed=state.raging,
            )
            if sheet.has_feature("Rage")
            else None,
        ],
        div(class_="cs-exh")[
            span[t("sheet.exhaustion")],
            act(
                sheet,
                "exhaustion",
                {"delta": -1},
                "−",
                cls="btn btn-sm",
                label=t("sheet.exhaustion_down"),
            ),
            span(class_=f"mono cnt {'on' if state.exhaustion else ''}")[str(state.exhaustion)],
            act(
                sheet,
                "exhaustion",
                {"delta": 1},
                "+",
                cls="btn btn-sm",
                label=t("sheet.exhaustion_up"),
            ),
        ],
        div(class_="cs-privation muted")[
            span[
                t(
                    "sheet.privation",
                    hunger=state.hunger_levels,
                    thirst=state.thirst_levels,
                )
            ],
            act(sheet, "fed", {"what": "both"}, t("sheet.fed"), cls="btn btn-sm"),
        ]
        if state.hunger_levels or state.thirst_levels
        else None,
    ]
    # A slice of the log (documentation/PROTOCOL.md §8): this character's entries, as
    # this reader may read them; "Clear" starts it afresh without deleting anything.
    log = section(id="sheet-log", class_="cs-block cs-logblock", data_m="log")[
        div(class_="cs-pane-head")[
            h3(class_="eyebrow")[t("sheet.dice_log")],
            act(sheet, "clear_log", {}, t("sheet.clear"), cls="btn btn-sm btn-ghost"),
        ],
        log_embed_slot(Filter("character", character=sheet.character.id)),
    ]
    afflictions = sheet_afflictions(page, sheet.character, sheet.clock)
    gifts = sheet_gifts(page, sheet.character)
    return div(class_="cs-right")[
        concentration,
        slots,
        resources,
        intervention_block(page, sheet),
        conditions,
        afflictions,
        gifts,
        rest,
        log,
    ]


# -- the whole sheet -------------------------------------------------------------------


def _head(page: Page, sheet: Sheet, *, file_label: str | None) -> Element:
    """The name, its line and the sheet's tools; for the gamemaster, which file holds the
    character is the name's title (to edit it by hand), not a line of its own."""
    t = page.t
    pc = sheet.character
    return header(class_="cs-head")[
        token(page.token_of("character", pc.world_id, pc.id), "lg"),
        div(class_="cs-who")[
            h1(class_="cs-name", title=file_label)[pc.name or t("play.unnamed")],
            span(class_="cs-summary")[
                summary_line(page, sheet.character) if sheet.summary else t("play.not_started")
            ],
        ],
        div(class_="cs-head-meta")[
            sheet_time(page, sheet.clock, sheet.character.world_id)
            if sheet.clock is not None
            else None,
            span(class_="pill neutral", title=_value_title(page, sheet.passive_perception))[
                t("sheet.passive_short", n=sheet.passive_perception.text)
            ],
            act(
                sheet,
                "inspiration",
                {},
                [icon("sparkles"), span[t("sheet.inspiration")]],
                cls=f"btn btn-sm {'is-on' if pc.state.inspiration else ''}",
                pressed=pc.state.inspiration,
            ),
            act(
                sheet,
                "hero_point",
                {},
                [icon("zap"), span[t("sheet.hero_points", n=sheet.hero_points)]],
                title=t("sheet.hero_point_hint"),
                disabled=sheet.hero_points < 1,
            )
            if sheet.hero_points is not None
            else None,
            a(href=f"/characters/{pc.id}/bastion", class_="btn btn-sm")[
                icon("vault", "sm"), span[t("bastion.short")]
            ]
            if pc.total_level >= 5 and "bastions" in sheet.world_features
            else None,
            sheet_followers_link(
                page, pc.id, sheet.followers, followers="followers" in sheet.world_features
            ),
            sheet_shop_link(page, pc.id, sheet.shop) if sheet.shop is not None else None,
            sheet_downtime_link(page, pc.id, sheet.downtime)
            if sheet.downtime is not None
            else None,
            # The X-card, for the player at the table (the gamemaster has no need of it).
            xcard_button(page, pc.world_id)
            if page.identity is not None
            and not page.identity.is_gamemaster
            and "safety" in sheet.world_features
            else None,
            span(class_="cs-live", data_live_indicator="1", title=t("sheet.live_title"))[
                span(class_="dot"), span[t("sheet.live")]
            ],
        ],
    ]


def _open_saves(page: Page, sheet: Sheet) -> Node:
    """Resilient taken before the file recorded its save: ask which one, once."""
    if sheet.open_saves < 1:
        return None
    t = page.t
    url = _url(sheet, "/act/saving_throw")
    return div(class_="notice cs-open-saves", role="status")[
        icon("shield-check"),
        span[t("sheet.resilient_ask", feat=name_text(page, "feat", "Resilient"))],
        form(method="post", action=url, hx_post=url, class_="inline-form cs-save-choice")[
            [
                button(type="submit", name="ability", value=a.key, class_="btn btn-sm")[
                    t(f"ability.{a.key}")
                ]
                for a in sheet.abilities
                if not a.save_proficient
            ]
        ],
    ]


def _open_resistances(page: Page, sheet: Sheet) -> Node:
    """A resistance the species or a feat lets the character choose, not chosen yet."""
    if not sheet.open_resistances:
        return None
    t = page.t
    url = _url(sheet, "/act/resistance")
    origin, options = sheet.open_resistances[0]
    shown = name_text(page, ("race", "subrace", "feat"), origin)
    return div(class_="notice cs-open-saves", role="status")[
        icon("shield-check"),
        span[t("sheet.resistance_ask", origin=shown)],
        form(method="post", action=url, hx_post=url, class_="inline-form cs-save-choice")[
            [
                button(type="submit", name="damage", value=d, class_="btn btn-sm")[
                    rules_text.damage_word(page, d)
                ]
                for d in options
            ]
        ],
    ]


def _level_up(page: Page, sheet: Sheet) -> Node:
    """A granted level to take (CHARGEN-WIZARD.md §9); for the gamemaster, the grant."""
    t = page.t
    pc = sheet.character
    if pc.status is not DraftStatus.READY:
        return None
    gamemaster = page.identity is not None and page.identity.is_gamemaster
    pending = pc.pending_levels
    xp = None if sheet.milestone else progress(pc)
    if not pending and not gamemaster and xp is None:
        return None
    take = (
        a(
            href=f"/characters/{pc.id}/level-up",
            class_="btn btn-primary btn-sm",
            data_cue=cue(page, "level", f"{pc.id}:{sheet.level}:{pending}"),
        )[icon("sparkles", "sm"), span[t("levelup.banner", level=sheet.level + 1)]]
        if pending
        else None
    )
    grant = None
    if gamemaster:
        grant = [
            form(method="post", action=f"/characters/{pc.id}/grant-level", class_="inline-form")[
                button(
                    type="submit",
                    class_="btn btn-ghost btn-sm",
                    disabled=sheet.level + pending >= 20,
                )[icon("plus", "sm"), span[t("levelup.grant")]]
            ],
            form(method="post", action=f"/characters/{pc.id}/withdraw-level", class_="inline-form")[
                button(type="submit", class_="btn btn-ghost btn-sm")[t("levelup.withdraw")]
            ]
            if pending
            else None,
        ]
    return div(class_="cs-levelup" + (" is-pending" if pending else ""), role="status")[
        _experience(page, xp) if xp is not None else None,
        span(class_="muted")[t.plural("levelup.pending", pending)] if pending else None,
        span(class_="pill cond")[t("levelup.xp_due", level=xp.reached)]
        if gamemaster and xp is not None and xp.due
        else None,
        take,
        grant,
    ]


def _experience(page: Page, xp: Progress) -> Element:
    """Experience points against the next level's threshold, as a bar."""
    t = page.t
    text = (
        t("sheet.xp_of", xp=t.number(xp.xp), next=t.number(xp.next))
        if xp.next is not None
        else t("sheet.xp_total", xp=t.number(xp.xp))
    )
    return div(class_="cs-xp", title=t("sheet.xp"))[
        span(class_="cs-xp-label")[t("sheet.xp")],
        span(class_="cs-xp-bar", aria_hidden="true")[
            span(class_="cs-xp-fill", style=f"width:{round(xp.fraction * 100)}%")
        ],
        span(class_="cs-xp-text mono")[text],
    ]


def sheet_fragment(
    page: Page,
    sheet: Sheet,
    *,
    tab: str = "",
    view: str = "play",
    spell_filter: str = "",
    flash: str | None = None,
    file_label: str | None = None,
    resolver: object | None = None,
    source_set: SourceSet | None = None,
) -> Element:
    """The ``#sheet`` element — the unit every update replaces.

    With a ``resolver``, rules text renders through the tag renderer: references link to
    their entries (in the character's world) and roll chips roll into this character's
    log through one hidden form, so they work without JavaScript too.
    """
    t = page.t
    tabs = [x for x in DESKTOP_TABS if x != "spells" or sheet.is_spellcaster]
    if tab not in tabs:
        tab = "spells" if sheet.is_spellcaster else "actions"
    if view not in MOBILE_VIEWS:
        view = "play"
    ctx = (
        localized_context(
            t,
            resolver=resolver,
            source_set=source_set,
            world_id=sheet.character.world_id,
            roll_form=_roll_form_id(sheet),
            readable=page.readable,
            units=page.u,
        )
        if resolver is not None
        else None
    )
    roll_url = _url(sheet, "/act/roll")
    return div(
        id="sheet",
        class_="cs",
        data_character=sheet.character.id,
        data_rev=sheet.revision or "",
        data_tab=tab,
        data_m=view,
        # The spell-level filter sheet.js applies; where the user left it.
        data_filter=spell_filter,
        hx_target="this",
        hx_swap="outerHTML",
    )[
        act_form(sheet),
        div(class_="alert", role="alert")[
            icon("triangle-alert"), span[t("sheet.file_error", error=sheet.file_error)]
        ]
        if sheet.file_error
        else None,
        div(class_="notice cs-flash", role="status")[icon("triangle-alert"), span[flash]]
        if flash
        else None,
        _head(page, sheet, file_label=file_label),
        _level_up(page, sheet),
        _open_saves(page, sheet),
        _open_resistances(page, sheet),
        [
            check_banner(
                page,
                call,
                sheet.character.id,
                act(
                    sheet,
                    "roll",
                    {"kind": call.kind, "subject": call.subject},
                    [icon("dices", "sm"), span[t("checks.roll")]],
                    cls="btn btn-sm",
                ),
            )
            for call in sheet.calls
        ],
        chase_banner(page, sheet.chase, sheet.character.id) if sheet.chase is not None else None,
        sheet_timers(page, sheet.character.id, sheet.clock, sheet.timers)
        if sheet.clock is not None
        else None,
        # The one form every roll chip in rules text submits (button form="…").
        form(
            id=_roll_form_id(sheet), method="post", action=roll_url, hx_post=roll_url, hidden=True
        )[hidden("kind", "custom")],
        div(class_="cs-grid")[
            _left(page, sheet), _main(page, sheet, tab, ctx), _right(page, sheet)
        ],
        nav(class_="cs-mtabs", aria_label=t("sheet.views"))[
            [
                a(href=f"?view={v}", data_view_link=v, aria_current="page" if v == view else None)[
                    icon(ic, "lg"), span[t(f"sheet.view.{v}")]
                ]
                for v, ic in MOBILE_TABS
            ]
        ],
    ]


def sheet_page(
    page: Page,
    sheet: Sheet,
    *,
    tab: str = "",
    view: str = "play",
    spell_filter: str = "",
    flash: str | None = None,
    file_label: str | None = None,
    resolver: object | None = None,
    source_set: SourceSet | None = None,
    combat_strip: Node = None,
    on_maps: OnMaps | None = None,
) -> Element:
    """The full page around the sheet; ``combat_strip`` shows the fights it is in,
    ``on_maps`` (the gamemaster's) where the character is pinned on the maps."""
    return app_shell(
        page,
        sheet.character.name or page.t("play.unnamed"),
        [
            combat_strip,
            sheet_fragment(
                page,
                sheet,
                tab=tab,
                view=view,
                spell_filter=spell_filter,
                flash=flash,
                file_label=file_label,
                resolver=resolver,
                source_set=source_set,
            ),
            on_maps_section(page, on_maps),
        ],
        extra_scripts=(
            "/static/js/htmx.min.js",
            "/static/js/sheet.js",
            "/static/js/combat-strip.js",
        ),
        main_class="shell-main shell-wide",
        world_id=sheet.character.world_id,
        player_bar=False,
        # The log opens on this character (PROTOCOL.md §5).
        log_scope=Filter("character", character=sheet.character.id),
    )


def character_missing_page(page: Page) -> Element:
    """The character does not exist, or is not this player's."""
    from app.ui.auth_pages import message_panel

    t = page.t
    home = "/gm/characters" if page.identity and page.identity.is_gamemaster else "/play"
    return app_shell(
        page,
        t("notfound.page_title"),
        message_panel(
            "users-round",
            t("notfound.character"),
            t("notfound.character_lede"),
            a(href=home, class_="btn btn-primary")[icon("arrow-left"), span[t("forbidden.back")]],
        ),
    )


__all__ = ["act", "character_missing_page", "sheet_fragment", "sheet_page"]
