"""Paravent's MCP server: Claude reads the table and writes a draft adventure
(documentation/MCP.md).

Thin, as routes are: every tool asks the services. Built per app by
:func:`build_server`, which takes how to reach the app's stores, so tests can build as
many apps as they like. Served over streamable HTTP at ``/mcp`` behind
:class:`app.mcp.auth.BearerGuard`.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from fractions import Fraction
from importlib.resources import files
from typing import TYPE_CHECKING, Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from app.mcp.backgrounds import register_backgrounds
from app.mcp.common import (
    current_or,
    needs,
    party_levels,
    rating_answer,
    resolve_monsters,
    tool_errors,
)
from app.mcp.creatures import register_creatures
from app.mcp.drafts import register_drafts
from app.mcp.history import register_history
from app.mcp.items import register_items
from app.mcp.maps import register_maps
from app.mcp.models import (
    AdventureSummary,
    AfflictionInfo,
    Attack,
    BookInfo,
    BudgetAnswer,
    BuiltEncounterAnswer,
    CampaignObject,
    ChasePlan,
    ChaseRunnerInfo,
    FactionInfo,
    GeneratedNames,
    JourneyPlan,
    MonsterAnswer,
    MonsterInfo,
    MonsterInput,
    NamingStyleInfo,
    PartyAnswer,
    PartyCharacter,
    QuestSummary,
    RatingAnswer,
    ReferenceAnswer,
    RolledEncounterAnswer,
    SearchAnswer,
    SearchMatch,
    SettlementRoll,
    ShopOffer,
    ShopStockAnswer,
    SoundInfo,
    SpellKnown,
    StorySeeds,
    TrapInfo,
    UnservedPeople,
    WorldOverview,
    WorldSummary,
)
from app.mcp.spells import register_spells
from app.models.gamestate import Follower, Location, Npc, SourceSet, Treasure, World
from app.models.naming import SUBJECTS, Subject
from app.services import features
from app.services.activities import RARITIES
from app.services.afflictions import read_affliction
from app.services.calendar import date_words
from app.services.clock import DAY
from app.services.dice import Dice
from app.services.difficulty import rules_for
from app.services.encounter_gen import EncounterGenerator, bands_of, pool_of
from app.services.encounter_roll import EncounterRoller
from app.services.naming import GENDERS, FoundStyle, NamingError
from app.services.naming_workshop import race_names
from app.services.npc_gen import edition_for
from app.services.search import GROUP_KEYS, Row
from app.services.settlement_gen import SettlementGenerator, plays_2024
from app.services.story_seeds import KINDS, SeedGenerator
from app.services.traps import read_trap
from app.services.travel import ENCOUNTER_ON, PACES, TRAVEL_DAY
from app.ui.affliction_pages import afflicts
from app.ui.insert import tag_maker
from app.ui.tags import ENTITY_CATEGORY

if TYPE_CHECKING:
    from app.store.registry import StoreRegistry

MAX_NAMES = 50

INSTRUCTIONS = """\
Paravent is the gamemaster's D&D 5e table: worlds with declared books, player characters,
adventures written in Markdown, NPCs, encounters and treasure.

Use these tools to write adventures that fit the table exactly:
- The table plays in one world at a time, the one `list_worlds` marks `current`; its
  characters belong to no world and play in it. Write for that world unless the
  gamemaster names another; a tool given an empty `world_id` (or `current`) uses it.
- Read the world (`world_overview`) and the party (`party`) first. Write everything the
  table reads in the world's language.
- The world's own NPCs, places, encounters and treasure (scope `world`) are ready-made: when
  one fits, link it into the draft with `use_ready_made` instead of making another — the
  innkeeper of the last adventure can keep her inn.
- Follow the gamemaster's instructions for the world (`world_overview.instructions`):
  `setting` says which world this is — use your knowledge of it, its places, people and
  creatures — and each kind (`npc`, `encounter`, …) how those should be made.
- A creature of the setting that 5e lacks is a reskin: a creature from the books that
  fits, under the setting's name (`label` on an encounter's monster).
- A creature no book has a fitting stand-in for is designed with `create_creature`
  (`creature_guide` first) and can then fight in the draft's encounters by its name.
- Creatures, spells and items come only from the world's books: find them with
  `find_monsters`, `search_reference` and `get_reference`, and refer to them by tag
  (`markdown_guide` explains the chapter Markdown).
- Rate every fight with `rate_encounter` for the party before you settle on it.

To write an adventure: `create_adventure` (a draft, for the chosen characters), then
`create_npc`, `create_encounter` and `create_treasure` (into the draft or one of its
chapters), then `write_chapter` for each chapter, naming those objects by tag. Mend
every problem `write_chapter` reports, then call `check_adventure` once everything exists.
`check_world` reads the whole world the same way (what the gamemaster sees under Check
links): use it after a revision of an accepted adventure, whose names other adventures may
use, or when asked to look over a world. You can change only drafts you created; the
gamemaster reviews a draft and takes it over by giving it another status.
"""

NEW_ADVENTURE = """\
Write a new adventure in Paravent for the world "{world}", for {characters}, to fill
{sessions}. The idea: {idea}.

Work in this order:

1. Read the table. `list_worlds` and `world_overview` for the world: its language, its
   books, its adventures, the NPCs and places that already exist, and above all the
   gamemaster's `instructions` — the setting (which world this is: draw on what you know
   of it) and how each kind of thing should be made. Follow them throughout.
   `campaign_history` for what
   happened at the table so far — the gamemaster's session notes above all, then which
   chapters were played, the fights, who fell, who went down, the levels gained — and
   let the new adventure follow on from it (a foe
   who escaped, a debt unpaid, a place the party never reached). `party` for
   the characters: their levels and classes, what they are good and bad at, and their
   backstories — weave at least one character's story into the plot.
2. Read `markdown_guide`. Everything the table reads is written in the world's language;
   tag targets stay English.
3. Plan before writing anything: the premise, the villain and what they want, how the
   party gets involved, a beginning, a middle with choices, an ending that depends on what
   the party does. One chapter per scene or location group; about two to four chapters
   per session. Call `party_budget` and plan the fights against it: varied difficulties,
   not every scene a fight, and at least one problem that can be solved without one.
4. `create_adventure` with the characters' ids and a level range.
5. Name people with `generate_names`, giving each one's race and culture, unless the
   world's instructions give their names. If it answers `fallback`, no style serves that
   people: follow `naming_style_rules` to draft one for the world (`world_id`) and tell
   the gamemaster; it works once they accept it, and joins the world's styles then. A
   world whose names keep coming from styles that do not fit it (orcs named
   like another setting's) may be given its own with `set_world_naming_styles`; say so.
   Keep the race and culture on each NPC in `create_npc`.
   Create the places with `create_place` — each with what it looks like, who is there
   and what happens there, naming its NPCs and fights — and the cast with `create_npc`:
   who they are, what they want and know, how they speak, what they do if the party
   fails. Give a statblock from the books where they may fight (`find_monsters`). Mark
   the villain with the role "villain" or "boss".
6. Create every fight with `create_encounter`. Choose creatures with `find_monsters` that
   fit the place and the story (environment, type), check the rating it answers with and
   adjust until it sits where you want it. Put terrain, tactics, morale and how it can
   end in its notes. `build_encounter` puts a fight together at a difficulty and in a
   shape (a boss with minions, a horde) from the world's books when no creature is
   fixed by the story: keep what fits, reskin with a label, swap the rest.
   `random_encounter` can supply travel encounters.
7. Create rewards with `create_treasure` (items from the books by name) or
   `roll_treasure` for a hoard of the right challenge rating.
8. Write each chapter with `write_chapter`: read-aloud text in `> [!read]`, secrets in
   `> [!secret]`, an NPC's card where they first enter, an encounter's card where the
   fight starts, the treasure where it is found, `{{@creature …}}`, `{{@spell …}}` and
   `{{@item …}}` references where the text mentions them. Mend every problem it reports
   and write the chapter again with the version it gave you. `list_sounds` shows what
   `{{@sound …}}` can play, for a tavern's noise or a fight's music, if any fits.
9. Call `check_adventure`, which also reads every note and catches names that did not
   exist yet when you wrote them. Mend what it reports. For a revision, also call
   `check_world`: a rename in the draft can leave other texts of the world pointing at the
   old name. Report what is outside your draft; do not change it. If the gamemaster
   gave the draft maps (`list_maps` with its id), pin its places, and where the story
   happens, with `pin_on_map`, on the names written on the map where they match, and put
   the party where the adventure starts with `place_party`.
10. Finish with a short report: the premise in two sentences, the chapters, the NPCs, the
   fights with their difficulty, and anything you could not resolve.

Never invent rules text or statblocks: everything mechanical comes from the books through
tags. Do not change anything outside the draft you created.
"""


def level_gap_warning(levels: Sequence[int]) -> str:
    """What a party's bands hide when its levels lie far apart; "" when they don't."""
    if not levels or max(levels) - min(levels) < LEVEL_GAP:
        return ""
    return (
        f" Levels here run from {min(levels)} to {max(levels)}: the bands add them up, so a "
        "fight rated medium can kill the lowest character in one hit. Check its hit points "
        "against what the creatures deal, and give it something else to do."
    )


GUIDE = files("app.mcp").joinpath("guide.md")
NAMING_RULES = files("app.mcp").joinpath("naming_rules.md")
# How many characters of a character's backstory and notes the party tool hands over.
STORY_LIMIT = 1500
MONSTER_LIMIT = 200
# How far apart levels must be for the budget to warn that its bands average them.
LEVEL_GAP = 4


def _books(registry: StoreRegistry, source_set: SourceSet) -> list[BookInfo]:
    out = []
    for code in source_set.sources:
        book = registry.books.get(code)
        out.append(
            BookInfo(
                code=code,
                title=book.name if book else code,
                rules_2024=bool(book and book.is_2024),
            )
        )
    return out


def naming_request(
    description: str = "",
    category: str = "",
    race: str = "",
    culture: str = "",
    setting: str = "",
    language: str = "",
) -> str:
    """The task the `new_naming_style` prompt opens with: what to draft, as asked."""
    subject = category.strip().lower()
    if subject and subject not in SUBJECTS:
        subject = ""
    who = ", ".join(x for x in (race.strip(), culture.strip()) if x)
    lines = ["Research and draft a naming style."]
    if description.strip():
        lines.append(f"What the gamemaster asked for: {description.strip()}")
    if subject:
        lines.append(f"It names: {subject} (draft_naming_style's `subject`).")
    else:
        lines.append(
            "Read from the request what it names: people (`person`) or a kind of place "
            "(`settlement`, `water`, `landscape`, `building`); ask if it is unclear."
        )
    if who:
        lines.append(f"Whose names: {who}.")
    if setting.strip():
        lines.append(f"Setting: {setting.strip()}.")
    if language.strip():
        lines.append(f"Made for the language {language.strip()!r} (`language`).")
    return "\n".join(lines) + "\n\n"


def follower_line(follower: Follower, loyalty: int | None = None) -> str:
    """A follower in a line: "Ash (mount, Riding Horse)", with its Loyalty Score where
    the gamemaster keeps one ("loyalty 6", secret from the players)."""
    parts = (follower.kind, follower.monster.partition("|")[0])
    kind = ", ".join(x for x in parts if x)
    if loyalty is not None:
        kind += f", loyalty {loyalty}"
    return f"{follower.name} ({kind})"


def build_server(stores: Callable[[], StoreRegistry]) -> MCPServer:
    """The server and its tools, reading the stores ``stores()`` returns at call time."""
    server = MCPServer(name="paravent", title="Paravent", instructions=INSTRUCTIONS)

    def world_of(world_id: str) -> World:
        registry = stores()
        with tool_errors():
            return registry.worlds.get(current_or(registry, world_id))

    # -- the table ----------------------------------------------------------------

    @server.tool()
    def list_sounds() -> list[SoundInfo]:
        """What `{@sound Name}` can play: the sound desk's scenes and sounds, every world's."""
        library = stores().sounds
        return [SoundInfo(name=s.name, kind="scene") for s in library.all_scenes()] + [
            SoundInfo(name=s.name, kind=s.kind) for s in library.all()
        ]

    @server.tool()
    def list_worlds() -> list[WorldSummary]:
        """Every world: its language, declared books and adventures, and which one the
        table plays in (``current``), whose world the characters play in."""
        registry = stores()
        current = registry.table.world_id()
        return [
            WorldSummary(
                id=world.id,
                name=world.name,
                language=world.language,
                books=_books(registry, world.source_set),
                current=world.id == current,
                characters=registry.worlds.character_count(world.id),
                adventures=len(registry.adventures.adventures(world.id)),
            )
            for world in registry.worlds.list()
        ]

    @server.tool()
    def world_overview(world_id: str) -> WorldOverview:
        """A world's description, books, adventures, NPCs, places, treasure and characters."""
        registry = stores()
        world = world_of(world_id)
        adventures = registry.adventures.adventures(world.id)
        names = {a.id: a.name for a in adventures}
        dated = registry.calendar_of(world.id)
        today, season = date_words(dated, registry.clock.of(world.id).minute)
        names_of = {pc.id: pc.name or pc.id for pc in registry.gamestate.characters.list()}

        def placed(item: Npc | Treasure | Location) -> CampaignObject:
            scope = item.scope
            return CampaignObject(
                id=item.id,
                name=item.name,
                scope=scope.level,
                adventure=names.get(scope.adventure_id or ""),
                roles=list(getattr(item, "roles", None) or getattr(item, "tags", [])),
                statblock=getattr(item, "statblock", None),
                attitude=getattr(item, "attitude", None),
                last_seen=date_words(dated, seen)[0]
                if (seen := getattr(item, "last_seen", None)) is not None
                else "",
            )

        return WorldOverview(
            id=world.id,
            name=world.name,
            language=world.language,
            description=world.description,
            rules=rules_for(world.source_set),
            books=_books(registry, world.source_set),
            adventures=[
                AdventureSummary(
                    id=a.id,
                    name=a.name,
                    status=a.status,
                    summary=a.summary,
                    level_start=a.level.start if a.level else None,
                    level_end=a.level.end if a.level else None,
                    chapters=registry.adventures.chapter_count(a.id),
                )
                for a in adventures
            ],
            npcs=[placed(n) for n in registry.npcs.list(world.id)],
            places=[placed(x) for x in registry.locations.list(world.id)],
            treasures=[placed(t) for t in registry.treasure.list(world.id)],
            encounters=[
                CampaignObject(
                    id=e.id,
                    name=e.name,
                    scope=e.scope.level if e.scope is not None else "world",
                    adventure=names.get(e.adventure_id or ""),
                )
                for e in registry.encounters.list(world.id)
            ],
            party=[
                f"{pc.name}, level {pc.total_level}"
                for pc in registry.characters.in_world(world.id)
                if pc.total_level > 0
            ],
            instructions=registry.instructions.given(registry.instructions.get(world.id)),
            today=today,
            calendar=dated[0].key if dated else "",
            season=season,
            factions=[
                FactionInfo(
                    name=f.name,
                    note=f.note,
                    renown={names_of.get(cid, cid): n for cid, n in f.renown.items() if n},
                    ranks=[f"{r.renown}: {r.title}" for r in f.ranks],
                    rewards=f.table,
                )
                for f in registry.factions.of(world.id)
                if registry.feature(world.id, "factions")
            ],
            quests=[
                QuestSummary(
                    id=q.id,
                    name=q.name,
                    status=q.status,
                    giver=q.giver,
                    faction=next(
                        (f.name for f in registry.factions.of(world.id) if f.id == q.faction_id),
                        "",
                    ),
                    steps_done=sum(1 for s in q.steps if s.done),
                    steps=len(q.steps),
                    adventure=names.get(q.adventure_id or "", ""),
                )
                for q in registry.quests.of(world.id)
                if registry.feature(world.id, "quests")
            ],
            features=sorted(features.switched_on(world)),
        )

    @server.tool()
    def party(
        world_id: str,
        character_ids: Annotated[
            list[str] | None,
            Field(description="The characters to describe; all of the world's when omitted"),
        ] = None,
    ) -> PartyAnswer:
        """The characters an adventure is for: levels, defences, skills, spells, story."""
        registry = stores()
        world = world_of(world_id)
        present = {pc.id: pc for pc in registry.characters.in_world(world.id)}
        wanted = character_ids or [i for i, pc in present.items() if pc.total_level > 0]
        out, missing = [], []
        for character_id in wanted:
            pc = present.get(character_id)
            if pc is None:
                missing.append(character_id)
                continue
            sheet = registry.characters.sheet(pc)
            out.append(
                PartyCharacter(
                    id=pc.id,
                    name=pc.name,
                    player=pc.player,
                    level=sheet.level,
                    species=sheet.species_name,
                    classes=sheet.class_line,
                    background=sheet.background_name,
                    armor_class=sheet.armor_class.value,
                    hit_points=sheet.hp_max.value,
                    speed=sheet.speed.value,
                    passive_perception=sheet.passive_perception.value,
                    abilities={a.key: a.score.value for a in sheet.abilities},
                    saving_throws={a.key: a.save.value for a in sheet.abilities},
                    proficient_skills={s.name: s.value.value for s in sheet.skills if s.proficient},
                    spell_save_dc=sheet.spell_save_dc.value if sheet.spell_save_dc else None,
                    spells=[
                        SpellKnown(name=s.name, level=s.level, concentration=s.concentration)
                        for s in sheet.spells
                    ],
                    attacks=[
                        Attack(
                            name=a.name,
                            bonus=a.bonus.value,
                            damage=a.damage,
                            damage_type=a.damage_type,
                        )
                        for a in sheet.attacks
                    ],
                    features=list(dict.fromkeys(f.name for f in sheet.features)),
                    languages=list(sheet.languages),
                    defenses=[f"{d.kind} {d.damage} ({d.origin})" for d in sheet.defenses],
                    appearance=pc.appearance[:STORY_LIMIT],
                    backstory=pc.backstory[:STORY_LIMIT],
                    notes=pc.notes[:STORY_LIMIT],
                    followers=[
                        follower_line(f, registry.followers.loyalty(f))
                        for f in registry.followers.of(pc.id)
                    ],
                    quests=[
                        f"{q.name} ({q.status})"
                        for q in registry.quests.of(pc.world_id or "")
                        if not q.characters or pc.id in q.characters
                    ],
                    contacts=[f"{c.name or '?'} ({c.kind})" for c in registry.contacts.of(pc.id)],
                    renown={
                        f.name: f.renown[pc.id]
                        for f in registry.factions.of(pc.world_id or "")
                        if f.renown.get(pc.id)
                    },
                )
            )
        return PartyAnswer(characters=out, missing=missing)

    # -- the books ----------------------------------------------------------------

    @server.tool()
    def search_reference(
        world_id: str,
        query: str,
        group: Annotated[
            str | None,
            Field(description=f"Narrow to one group: {', '.join(GROUP_KEYS)}"),
        ] = None,
    ) -> SearchAnswer:
        """Search the world's books by name: spells, creatures, items, options, rules."""
        registry = stores()
        world = world_of(world_id)
        result = registry.search.search(query, world.source_set, group=group)
        tag = tag_maker(registry.references.resolver(), world.source_set)
        matches = []
        for found in result.groups:
            for hit in found.hits:
                written = tag(hit.row)
                if written is None:
                    continue
                matches.append(
                    SearchMatch(
                        name=hit.row.name,
                        category=hit.row.category,
                        source=hit.row.source,
                        tag=written,
                    )
                )
        return SearchAnswer(matches=matches, outside_books=result.outside)

    @server.tool()
    def find_monsters(
        world_id: str,
        cr_min: Annotated[str | None, Field(description='Lowest CR, e.g. "1/4" or "3"')] = None,
        cr_max: Annotated[str | None, Field(description="Highest CR")] = None,
        creature_type: Annotated[
            str | None, Field(description="undead, fey, humanoid, dragon…")
        ] = None,
        environment: Annotated[
            str | None, Field(description="forest, swamp, underdark, urban…")
        ] = None,
        name: Annotated[str | None, Field(description="Part of the name")] = None,
        limit: Annotated[int, Field(ge=1, le=MONSTER_LIMIT)] = 40,
    ) -> MonsterAnswer:
        """Creatures in the world's books by challenge rating, type and environment."""
        registry = stores()
        world = world_of(world_id)
        query = registry.compendium.monsters().in_books(world.source_set)
        if cr_min is not None or cr_max is not None:
            query = query.cr_between(cr_min or "0", cr_max or "30")
        if creature_type:
            query = query.of_type(creature_type)
        if environment:
            query = query.environment(environment)
        if name:
            query = query.named(name)
        found = sorted(
            query.all(),
            key=lambda m: (m.cr.value if m.cr else Fraction(-1), m.name.casefold()),
        )
        tag = tag_maker(registry.references.resolver(), world.source_set)
        return MonsterAnswer(
            monsters=[
                MonsterInfo(
                    name=m.name,
                    source=m.source,
                    cr=m.cr.text if m.cr else None,
                    xp=m.cr.xp if m.cr else None,
                    type=m.kind.text,
                    size=list(m.sizes),
                    armor_class=m.ac,
                    hit_points=m.hp,
                    environments=list(m.environments),
                    legendary=m.legendary,
                    tag=tag(Row("monster", m.name, m.source, m.entry)) or "",
                )
                for m in found[:limit]
            ],
            total=len(found),
        )

    @server.tool()
    def get_reference(
        world_id: str,
        kind: Annotated[
            str, Field(description="The tag name: creature, spell, item, condition, feat…")
        ],
        name: str,
        source: Annotated[str | None, Field(description="The book, when it matters")] = None,
    ) -> ReferenceAnswer:
        """One entry resolved through the world's books, as 5eTools JSON."""
        registry = stores()
        world = world_of(world_id)
        categories = ENTITY_CATEGORY.get(kind.lower())
        if categories is None:
            return ReferenceAnswer(found=False, outcome=f"unknown kind {kind!r}")
        resolver = registry.references.resolver()
        outcome = "not found"
        for category in categories:
            result = resolver.resolve_parts(category, name, source, world.source_set)
            if result.entry is None:
                outcome = str(result.outcome)
                continue
            entry = result.entry
            data: dict[str, Any] = entry.model_dump(by_alias=True, exclude_none=True)
            row = Row(category, str(entry.name), str(entry.source), entry)
            return ReferenceAnswer(
                found=True,
                outcome=str(result.outcome),
                name=str(entry.name),
                source=str(entry.source),
                category=category,
                tag=tag_maker(resolver, world.source_set)(row),
                entry=data,
            )
        return ReferenceAnswer(found=False, outcome=outcome)

    # -- balance --------------------------------------------------------------------

    @server.tool()
    def rate_encounter(
        world_id: str,
        monsters: list[MonsterInput],
        character_ids: Annotated[
            list[str] | None,
            Field(description="The party; the world's characters when omitted"),
        ] = None,
        party_size: Annotated[int | None, Field(ge=1, le=12)] = None,
        party_level: Annotated[int | None, Field(ge=1, le=20)] = None,
    ) -> RatingAnswer:
        """Rate a fight for a party under the rules the world's books imply; saves nothing.

        The party is the characters named, else a stated size and level, else every
        character of the world.
        """
        registry = stores()
        world = world_of(world_id)
        planned, unresolved = resolve_monsters(registry, world, monsters)
        levels = party_levels(registry, world, character_ids, party_size, party_level)
        rating, lines = registry.encounters.rate_plan(world, planned, levels)
        return rating_answer(rating, lines, levels, unresolved)

    @server.tool()
    def party_budget(
        world_id: str,
        character_ids: Annotated[
            list[str] | None,
            Field(description="The party; the world's characters when omitted"),
        ] = None,
    ) -> BudgetAnswer:
        """How much fighting a party can take: one encounter's XP at each difficulty,
        and under 2014 rules the adjusted XP of a whole adventuring day."""
        registry = stores()
        world = world_of(world_id)
        levels = party_levels(registry, world, character_ids)
        rules = rules_for(world.source_set)
        difficulty = registry.encounters.difficulty
        day = difficulty.day_budget(rules, levels)
        if not difficulty.has_tables(rules):
            advice = (
                "2014 rules, but their thresholds and adventuring day are tables of the "
                "2014 Dungeon Master's Guide, which is not in the table's 5eTools data: "
                "there is nothing to rate against. Add the book, or rate the encounters "
                "under the 2024 rules."
            )
        elif rules == "classic":
            advice = (
                "2014 rules: an adventuring day's encounters together reach about day_xp "
                "(adjusted XP) before the party needs a long rest — typically six to eight "
                "medium or hard encounters with two short rests. Fewer, harder fights "
                "drain less of the party's resources and feel easier than the XP says."
            )
        else:
            advice = (
                "2024 rules: rate each encounter against its budget (low, moderate, high); "
                "the 2024 guide sets no daily budget. Mix difficulties, and give high "
                "encounters room to breathe with rests or story beats between them."
            )
        advice += level_gap_warning(levels)
        return BudgetAnswer(
            rules=rules,
            party_levels=levels,
            encounter_bands={b.key: b.xp for b in difficulty.bands(rules, levels)},
            day_xp=day,
            advice=advice,
        )

    @server.tool()
    def random_encounter(
        world_id: str,
        environment: Annotated[
            str,
            Field(description='A table as "Name|SOURCE"; an unknown one lists the tables'),
        ],
        character_ids: Annotated[
            list[str] | None,
            Field(description="The party; the world's characters when omitted"),
        ] = None,
    ) -> RolledEncounterAnswer:
        """Roll the books' random-encounter table of an environment for the party's
        level; the row's creatures are resolved in the world's books and rated."""
        registry = stores()
        world = world_of(world_id)
        tables = registry.encounter_tables
        env = tables.get(environment)
        if env is None:
            raise ToolError(
                "No such table. The tables are: " + ", ".join(e.key for e in tables.all())
            )
        levels = party_levels(registry, world, character_ids)
        level = round(sum(levels) / len(levels)) if levels else 1
        resolver = registry.references.resolver()

        def resolve(name: str, source: str | None) -> tuple[str, str] | None:
            entry = resolver.resolve_parts("monster", name, source, world.source_set).entry
            return (str(entry.name), str(entry.source)) if entry is not None else None

        rolled = EncounterRoller(resolve).roll(env, level)
        if rolled is None:
            raise ToolError(f"{env.key} has no table for level {level}.")
        monsters = [MonsterInput(name=n, source=s, count=c) for n, s, c in rolled.monsters]
        rating = None
        if monsters:
            planned, _ = resolve_monsters(registry, world, monsters)
            found, lines = registry.encounters.rate_plan(world, planned, levels)
            rating = rating_answer(found, lines, levels)
        return RolledEncounterAnswer(
            table=f"{rolled.environment} ({rolled.source})",
            roll=rolled.roll,
            text=rolled.text,
            monsters=monsters,
            unresolved=rolled.unresolved,
            rating=rating,
        )

    @server.tool()
    def plan_journey(
        world_id: str,
        days: Annotated[
            float,
            Field(
                gt=0,
                le=30,
                description="Travelling days: 8 hours on the road each, 24 for a vessel "
                "sailing around the clock",
            ),
        ],
        pace: Annotated[str, Field(description="slow, normal or fast")] = "normal",
        difficult: Annotated[bool, Field(description="Difficult terrain halves the pace")] = False,
        mounted: Annotated[
            bool, Field(description="Riding: twice the distance in each day's first hour")
        ] = False,
        vessel: Annotated[
            str, Field(description="A ship or airship of the world's books; empty on land")
        ] = "",
        around_the_clock: Annotated[
            bool, Field(description="A vessel's crew sails in shifts, 24 hours a day")
        ] = False,
        checks: Annotated[int, Field(ge=0, le=3, description="Encounter checks a day")] = 1,
        character_ids: Annotated[
            list[str] | None,
            Field(description="The party; the world's characters when omitted"),
        ] = None,
    ) -> JourneyPlan:
        """Work out a stretch of road for a chapter: how far the party gets, what it
        eats and drinks, how likely an encounter is, and the world's encounter tables,
        vessels and weather. Nothing is saved: the gamemaster travels it from the party
        view's clock, which rolls the checks, rations, water and weather as it goes."""
        registry = stores()
        world = world_of(world_id)
        needs(registry, world.id, "travel")
        party = len(party_levels(registry, world, character_ids)) or 1
        ships = registry.vessels(world.id)
        ship = next((v for v in ships if v.name.lower() == vessel.strip().lower()), None)
        if vessel.strip() and ship is None:
            raise ToolError("No such vessel. The world's are: " + ", ".join(v.name for v in ships))
        if ship is None and pace not in PACES:
            raise ToolError("pace is slow, normal or fast.")
        day_hours = 24 if ship is not None and around_the_clock else TRAVEL_DAY
        hours = round(days * day_hours)
        mph = ship.mph if ship is not None else PACES[pace] / (2 if difficult else 1)
        whole = max(1, round(days + 0.4999))
        bonus = mph * whole if mounted and ship is None else 0
        miles = round(mph * hours + bonus, 1)
        miss = ((ENCOUNTER_ON - 1) / 20) ** (checks * whole)
        # Minutes from setting out to arriving: around the clock straight through, else
        # each travelling day followed by its night, the last day cut short.
        on_the_way = (
            hours * 60
            if day_hours == 24
            else (whole - 1) * DAY + max(0, hours - (whole - 1) * TRAVEL_DAY) * 60
        )
        return JourneyPlan(
            travelling_days=round(days, 2),
            hours=hours,
            miles=miles,
            pace=ship.name if ship is not None else pace,
            rations=party * whole,
            water_gallons=float(party * whole),
            encounter_chance=round(1 - miss, 2) if checks else 0.0,
            environments=[e.key for e in registry.encounter_tables.all()],
            vessels=[f"{v.name} ({v.mph:g} mph)" for v in ships],
            weather=registry.weather(world.id) is not None,
            arrival=date_words(
                registry.calendar_of(world.id), registry.clock.of(world.id).minute + on_the_way
            )[0],
            advice=(
                "Write the road into the chapter: where it leads, its landmarks, and the "
                "encounter table that fits. Each check comes up on a d20 of 18 or more. "
                "A character without rations goes hungry and, after a few days, tires; "
                "half water or none costs a level of exhaustion by the world's rules. "
                "For a fixed fight on the way, make an encounter as usual."
            ),
        )

    @server.tool()
    def find_traps(
        world_id: str,
        query: Annotated[str, Field(description="Part of a name; empty for all")] = "",
        character_ids: Annotated[
            list[str] | None,
            Field(description="The party, for traps that scale; the world's characters"),
        ] = None,
        automatic_only: Annotated[
            bool, Field(description="Only those Paravent springs by itself")
        ] = False,
    ) -> list[TrapInfo]:
        """The traps and hazards of the world's books. Write one's `tag` alone on a line
        in a chapter: the gamemaster gets its text and a "Spring it" button there, which
        rolls its saves or attack on the ticked characters and deals the damage (an
        `automatic` one; the rest are run by the table), scaled to the party's level."""
        registry = stores()
        world = world_of(world_id)
        levels = party_levels(registry, world, character_ids) or [1]
        level = round(sum(levels) / len(levels))
        wanted = query.strip().lower()
        out: list[TrapInfo] = []
        for category in ("trap", "hazard"):
            for entry in registry.compendium.all(category):
                name, source = str(getattr(entry, "name", "")), str(getattr(entry, "source", ""))
                if wanted and wanted not in name.lower():
                    continue
                if not world.source_set.is_unrestricted and (
                    source.lower() not in world.source_set.normalized
                ):
                    continue
                effect = read_trap(
                    entry.model_dump(by_alias=True, exclude_none=True),
                    registry.spell_data(world.id),
                )
                if automatic_only and not effect.automatic:
                    continue
                scaled = effect.at_level(level)
                lines = [
                    f"DC {x.dc} {x.ability.upper()} save"
                    + (f", {x.damage} {x.damage_type}".rstrip() if x.damage else "")
                    + (" (half on a success)" if x.half else "")
                    + (f", {', '.join(x.conditions)}" if x.conditions else "")
                    for x in scaled.saves
                ]
                if scaled.attack is not None:
                    lines.insert(
                        0,
                        f"attack {scaled.attack.bonus:+d}, "
                        f"{scaled.attack.damage} {scaled.attack.damage_type}".rstrip(),
                    )
                out.append(
                    TrapInfo(
                        tag=f"{{@{category} {name}|{source}}}",
                        name=name,
                        source=source,
                        kind=category,
                        automatic=effect.automatic,
                        effect=lines,
                        checks=[f"{c.skill.title()} DC {c.dc}" for c in effect.checks],
                    )
                )
                if len(out) >= 60:
                    return out
        return out

    @server.tool()
    def find_afflictions(
        world_id: str,
        query: Annotated[str, Field(description="Part of a name; empty for all")] = "",
        kind: Annotated[str, Field(description="disease, poison, or empty for both")] = "",
    ) -> list[AfflictionInfo]:
        """The diseases and poisons of the world's books. Write one's `tag` alone on a
        line in a chapter: the gamemaster gets its text and an "Afflict" button there,
        which puts it on the ticked characters (their catching save rolled, or rolled by
        the players), and the world's clock and rests run its course."""
        registry = stores()
        world = world_of(world_id)
        wanted = query.strip().lower()
        out: list[AfflictionInfo] = []
        for category in ("disease", "item"):
            for entry in registry.compendium.all(category):
                data = entry.model_dump(by_alias=True, exclude_none=True)
                found = afflicts(category, data)
                if found is None or (kind and found != kind):
                    continue
                name, source = str(data.get("name", "")), str(data.get("source", ""))
                if wanted and wanted not in name.lower():
                    continue
                if not world.source_set.is_unrestricted and (
                    source.lower() not in world.source_set.normalized
                ):
                    continue
                effect = read_affliction(data, found)
                lines: list[str] = []
                catch = effect.catch
                if catch is not None:
                    lines.append(
                        f"DC {catch.dc} {catch.ability.upper()} save to avoid it"
                        + (f", {catch.damage} {catch.damage_type}".rstrip() if catch.damage else "")
                        + (" (half on a success)" if catch.half else "")
                        + (f", {', '.join(catch.conditions)}" if catch.conditions else "")
                    )
                units = {1: "minutes", 60: "hours", 1440: "days"}
                if effect.lasts:
                    lines.append(f"lasts {effect.lasts} {units.get(effect.lasts_unit, 'minutes')}")
                if effect.onset:
                    lines.append(
                        f"symptoms after {effect.onset} {units.get(effect.onset_unit, 'minutes')}"
                    )
                if effect.exhaustion or effect.conditions:
                    lines.append(
                        "symptoms: "
                        + ", ".join(
                            ([f"{effect.exhaustion} exhaustion"] if effect.exhaustion else [])
                            + list(effect.conditions)
                        )
                    )
                if effect.course and effect.dc is not None:
                    when = "each dawn" if effect.course == "dawn" else "each long rest"
                    lines.append(
                        f"DC {effect.dc} {str(effect.ability).upper()} save {when} ({effect.rule})"
                    )
                tag_kind = "disease" if found == "disease" else "item"
                out.append(
                    AfflictionInfo(
                        tag=f"{{@{tag_kind} {name}|{source}}}",
                        name=name,
                        source=source,
                        kind=found,
                        effect=lines,
                    )
                )
                if len(out) >= 60:
                    return out
        return out

    @server.tool()
    def roll_settlement(
        world_id: str,
        size: Annotated[str, Field(description="village, town or city")] = "village",
    ) -> SettlementRoll:
        """Roll a settlement on the world's guide's tables: who leads it, what defines it,
        what it is known for, its trouble, a tavern and shops. Nothing is saved: use what
        fits in a place's notes (`create_place`), in the world's language."""
        registry = stores()
        world = world_of(world_id)
        generator = SettlementGenerator(
            lambda caption, books: registry.book_table(world.id, caption, books),
            Dice(),
            new_rules=plays_2024(world.source_set.sources),
        )
        chosen = next((s for s in generator.sizes() if s.key == size), None)
        if chosen is None:
            raise ToolError("size is village, town or city")
        parts = generator.roll()
        return SettlementRoll(
            size=chosen.name,
            population=chosen.population,
            parts=parts,
            books={p: generator.source_of(p) for p in parts},
        )

    @server.tool()
    def roll_story_seeds(
        world_id: str,
        kind: Annotated[str, Field(description="villain or adventure")] = "adventure",
        level: Annotated[
            int, Field(ge=1, le=20, description="The party's level, for a 2024 situation")
        ] = 1,
    ) -> StorySeeds:
        """Roll seeds for a story on the world's guides: for a villain, its kind, scheme,
        methods and weakness (2014 guide); for an adventure, a situation for the party's
        level or the party's goal, a hook, patron, ally, villain, framing event, moral
        quandary, twist, climax and what it leads on to. Nothing is saved: take what fits
        as inspiration for a draft, written in the world's language. A part whose table
        the world's books lack is left out."""
        registry = stores()
        world = world_of(world_id)
        if kind not in KINDS:
            raise ToolError("kind is villain or adventure")
        generator = SeedGenerator(
            lambda caption, books: registry.book_table(world.id, caption, books),
            Dice(),
            kind=kind,
            new_rules=plays_2024(world.source_set.sources),
            level=level,
        )
        parts = generator.roll()
        return StorySeeds(
            kind=kind,
            level=level if "situation" in parts else None,
            parts=parts,
            books={p: generator.source_of(p) for p in parts},
        )

    @server.tool()
    def plan_chase(
        world_id: str,
        environment: Annotated[str, Field(description="urban or wilderness")] = "urban",
        creatures: Annotated[
            list[str] | None,
            Field(description='Who runs besides the party: "2 Thug", "Guard|XMM"'),
        ] = None,
    ) -> ChasePlan:
        """Plan a chase for a chapter: the world's complication table for the place and
        the numbers the chase uses for the creatures named. Nothing is saved: write the
        chase into the chapter (who flees, who pursues, the head start, where it runs),
        and the gamemaster starts it from the party view, which rolls initiative,
        Dashes, complications and the escape checks."""
        registry = stores()
        world = world_of(world_id)
        needs(registry, world.id, "chases")
        if environment not in ("urban", "wilderness"):
            raise ToolError("environment is urban or wilderness.")
        rows, die = registry.chase_complications(world.id, environment)
        caption = f"{environment.title()} Chase Complications"
        source = "XDMG" if die == 12 else "DMG"
        runners: list[ChaseRunnerInfo] = []
        unresolved: list[str] = []
        for line in creatures or []:
            found = registry.chase_runner(world.id, line, "pursuer")
            if not found or not found[0].monster:
                unresolved.append(line)
                continue
            runners.extend(
                ChaseRunnerInfo(
                    name=r.name,
                    reference=r.monster,
                    con=r.con_mod,
                    stealth=r.stealth,
                    passive_perception=r.passive,
                )
                for r in found
            )
        return ChasePlan(
            environment=environment,
            complications=f"{caption}|{source} (d{die})" if rows else "",
            runners=runners,
            unresolved=unresolved,
            advice=(
                "A chase needs a quarry and pursuers and a head start in feet. Each "
                "participant Dashes freely 3 + its Constitution modifier times; past that a "
                "DC 10 Constitution roll or a level of exhaustion. A complication die is "
                "rolled at the end of each turn and hits the next participant. At the end of "
                "each round a quarry out of sight makes a Stealth check against the "
                "pursuers' best passive Perception to escape. Name the place's features "
                "(alleys, crowds, a river) in the chapter so the complications fit."
            ),
        )

    @server.tool()
    def shop_stock(
        world_id: str,
        rarity: Annotated[
            str,
            Field(description="common, uncommon, rare, very rare or legendary; empty for none"),
        ] = "",
        count: Annotated[int, Field(ge=0, le=20, description="How many to draw")] = 3,
        items: Annotated[
            list[str] | None,
            Field(description='Magic items to price, by name or "Name|SOURCE"'),
        ] = None,
    ) -> ShopStockAnswer:
        """Suggest magic items for a shop the party visits, priced by the world's rules
        (its rarity's value, halved for a consumable, a scroll twice its scribing cost):
        drawn at random from the world's books by rarity, and the items named. Nothing
        is saved — put the ones you want into a treasure of the draft (create_treasure);
        during play the gamemaster stocks the world's shop from that treasure."""
        registry = stores()
        world = world_of(world_id)
        needs(registry, world.id, "shops")
        resolver = registry.references.resolver()
        offers: list[ShopOffer] = []
        unresolved: list[str] = []

        def add(name: str, source: str) -> None:
            entry = registry.compendium.find("item", name, source)
            data = entry.model_dump(by_alias=True, exclude_none=True) if entry else {}
            offers.append(
                ShopOffer(
                    name=name,
                    source=source,
                    rarity=str(data.get("rarity", "")),
                    price_gp=registry.magic_price(world.id, name, source) // 100,
                )
            )

        for asked in items or []:
            name, _, source = asked.partition("|")
            found = resolver.resolve_parts("item", name.strip(), source or None, world.source_set)
            if found.entry is None:
                unresolved.append(asked)
                continue
            add(str(found.entry.name), str(found.entry.source))
        if rarity:
            if rarity not in RARITIES:
                raise ToolError("rarity is one of: " + ", ".join(RARITIES))
            for ref, _price in registry.magic_roll(world.id, rarity, count):
                name, _, source = ref.partition("|")
                add(name, source)
        return ShopStockAnswer(
            items=offers,
            unresolved=unresolved,
            advice=(
                "Name the shop and its keeper in the chapter, and keep its stock in a "
                "treasure of the draft; the gamemaster opens the shop on the party view "
                "and stocks it from that treasure, at the prices shown or their own."
            ),
        )

    @server.tool()
    def build_encounter(
        world_id: str,
        difficulty: Annotated[
            str,
            Field(description="2014: easy, medium, hard, deadly; 2024: low, moderate, high"),
        ],
        shape: Annotated[
            str,
            Field(
                description="Boss, Boss with Minions, Duo, Trio or Horde; empty for any "
                "(an unknown one lists them)"
            ),
        ] = "",
        habitat: Annotated[
            str,
            Field(
                description='Where its creatures live as the books say: "forest", "swamp", '
                '"underdark", "planar, feywild"; empty for anywhere (an unknown one lists '
                "the world's)"
            ),
        ] = "",
        character_ids: Annotated[
            list[str] | None,
            Field(description="The party; the world's characters when omitted"),
        ] = None,
        party_size: Annotated[int | None, Field(ge=1, le=12)] = None,
        party_level: Annotated[int | None, Field(ge=1, le=20)] = None,
    ) -> BuiltEncounterAnswer:
        """Put a fight together at a difficulty for the party, from the world's books, in
        one of the corpus's shapes — what the builder's "Build a fight" does; saves
        nothing. Each try differs: call again for another. Then rename what does not fit
        the story with a label (a reskin), and pass the monsters to create_encounter."""
        registry = stores()
        world = world_of(world_id)
        rules = rules_for(world.source_set)
        difficulty_rules = registry.encounters.difficulty
        if not difficulty_rules.has_tables(rules):
            raise ToolError(
                "This world plays the 2014 rules, but the table's 5eTools data lacks the "
                "2014 Dungeon Master's Guide: nothing to rate a fight against."
            )
        if difficulty not in bands_of(rules):
            raise ToolError(
                f"Under these rules the difficulty is one of {', '.join(bands_of(rules))}."
            )
        shapes = registry.encounter_tables.shapes()
        chosen = [s for s in shapes if not shape or s.name.lower() == shape.strip().lower()]
        if not chosen:
            raise ToolError("No such shape. The shapes are: " + ", ".join(s.name for s in shapes))
        monsters = registry.compendium.monsters().in_books(world.source_set)
        _all, habitats = pool_of(monsters)
        if habitat and habitat.strip().lower() not in habitats:
            raise ToolError(
                "No creature of this world lives there. Habitats: " + ", ".join(habitats)
            )
        if habitat:
            monsters = monsters.environment(habitat.strip().lower())
        pool, _ = pool_of(monsters)
        levels = party_levels(registry, world, character_ids, party_size, party_level)
        made = EncounterGenerator(difficulty_rules).generate(
            pool, levels, rules, difficulty, chosen
        )
        if made is None:
            raise ToolError("No fight could be built: no party, or no creatures for it.")
        found = [MonsterInput(name=n, source=s, count=c) for n, s, c in made.monsters]
        planned, _ = resolve_monsters(registry, world, found)
        rating, lines = registry.encounters.rate_plan(world, planned, levels)
        return BuiltEncounterAnswer(
            shape=made.shape, monsters=found, rating=rating_answer(rating, lines, levels)
        )

    @server.tool()
    def list_naming_styles(
        race: Annotated[str, Field(description="Only this race; empty for all")] = "",
        culture: Annotated[str, Field(description="Only this culture; empty for all")] = "",
        subject: Annotated[
            str,
            Field(description="Only styles of person, settlement, water, landscape or building"),
        ] = "",
        world_id: Annotated[
            str, Field(description="Only the styles this world uses; empty for every style")
        ] = "",
    ) -> list[NamingStyleInfo]:
        """The naming styles `generate_names` can use: the books' tables, Paravent's
        starters and the gamemaster's own, each with three examples. A key `race:Name`
        rolls among all that race's styles, `subject:water` among a kind of place's.
        A world may limit its names to some styles; give `world_id` to see only those,
        which are all `generate_names` accepts for that world."""
        naming = stores().naming_for(world_of(world_id).id) if world_id else stores().naming
        wanted_race, wanted_culture = race.strip().casefold(), culture.strip().casefold()
        return [
            NamingStyleInfo(
                key=entry.key,
                name=entry.style.name if entry.style else entry.label or "Any 2024 style",
                race=entry.race,
                aliases=list(entry.style.aliases) if entry.style else [],
                culture=entry.culture,
                subject=entry.subject,
                language=entry.language,
                kind=entry.kind,
                summary=entry.style.summary if entry.style else "",
                examples=naming.sample(entry.style, count=3) if entry.style else [],
            )
            for entry in naming.entries()
            if (not wanted_race or entry.of_race(wanted_race))
            and (not wanted_culture or entry.culture.casefold() == wanted_culture)
            and (not subject or entry.subject == subject)
        ]

    @server.tool()
    def unserved_peoples(world_id: str) -> list[UnservedPeople]:
        """The peoples of a world's NPCs and characters that none of its naming styles
        serves, as the workshop lists them: a people met under its English and its
        translated name is one. For each, draft a style with `draft_naming_style(…,
        world_id)` after `naming_style_rules`, unless `alias_style` says an existing style
        would do with another name, `related_styles` names styles for a kind of the people
        that may (ask the gamemaster), or `drafts_waiting` shows one is already proposed."""
        registry = stores()
        world = world_of(world_id)
        workshop = registry.naming_workshop
        found = workshop.unserved(
            world.id,
            registry.naming_for(world.id),
            edition_for(world.source_set, registry.npc_tables),
            race_names(registry.glossary, world.language),
        )
        drafts = [s for s in workshop.styles() if s.draft and s.for_world == world.id]
        out = []
        for people in found:
            names = {people.race.casefold(), *(a.casefold() for a in people.aliases)}
            waiting = [
                s.name
                for s in drafts
                if s.race.casefold() in names or names & {a.casefold() for a in s.aliases}
            ]
            out.append(
                UnservedPeople(
                    race=people.race,
                    aliases=list(people.aliases),
                    met=list(people.met),
                    alias_style=people.alias_style[1] if people.alias_style else "",
                    alias=people.alias,
                    related_styles=[name for _id, name in people.related],
                    drafts_waiting=waiting,
                )
            )
        return out

    @server.tool()
    def naming_style_rules() -> str:
        """How to research a people's names and draft a naming style."""
        return NAMING_RULES.read_text(encoding="utf-8")

    @server.tool()
    def generate_names(
        world_id: str,
        style: Annotated[
            str | None,
            Field(description="A key from list_naming_styles; omit to find one by race"),
        ] = None,
        gender: Annotated[str, Field(description="any, female or male")] = "any",
        count: Annotated[int, Field(ge=1, le=MAX_NAMES)] = 10,
        race: Annotated[str, Field(description="The person's race")] = "",
        culture: Annotated[str, Field(description="The person's culture")] = "",
        parent: Annotated[
            str, Field(description="An NPC or character of the world this person descends from")
        ] = "",
        subject: Annotated[
            Subject,
            Field(description="person, or a kind of place: settlement, water, landscape, building"),
        ] = "person",
    ) -> GeneratedNames:
        """Names for a race and culture, or in a style, none already an NPC, character or
        place of the world. Styles made for the world's language come first. With neither,
        or nothing that fits, the books' default: see `fallback`. Places take `subject`."""
        registry = stores()
        world = world_of(world_id)
        if gender not in GENDERS:
            raise ToolError(f"Gender is one of: {', '.join(GENDERS)}.")
        naming = registry.naming_for(world.id)
        edition = edition_for(world.source_set, registry.npc_tables)
        found = (
            FoundStyle(style)
            if style
            else naming.find(race, culture, edition, world.language, subject)
        )
        key = found.key
        used = [
            *(n.name for n in registry.gamestate.npcs.list(lambda n: n.scope.world_id == world.id)),
            *(c.name for c in registry.gamestate.characters.of_world(world.id)),
            *(x.name for x in registry.locations.list(world.id)),
        ]
        workshop = registry.naming_workshop
        wanted = parent.strip().casefold()
        refs = [ref for ref, name in workshop.relatives(world.id) if name.casefold() == wanted]
        if wanted and not refs:
            raise ToolError(f"{parent!r} has no name made by Paravent in this world.")
        kin = workshop.kin_parts(refs[0]) if refs else {}
        try:
            made = naming.made(
                key, gender, count, used, spread=True, kin=kin, language=world.language
            )
            return GeneratedNames(
                style=key,
                fallback=found.fallback,
                names=[m.text for m in made],
                parts=[m.parts for m in made],
            )
        except NamingError:
            raise ToolError(
                f"No naming style {key!r} in this world; list_naming_styles with its world_id"
                " shows them."
            ) from None

    # -- writing ------------------------------------------------------------------

    @server.tool()
    def markdown_guide() -> str:
        """How chapters are written: tags, objects alone on a line, callouts, links."""
        return GUIDE.read_text(encoding="utf-8")

    @server.resource("paravent://guide/naming-styles", mime_type="text/markdown")
    def naming_rules_resource() -> str:
        """How to research a people's names and draft a naming style."""
        return NAMING_RULES.read_text(encoding="utf-8")

    @server.prompt(title="New naming style")
    def new_naming_style(
        description: Annotated[
            str,
            Field(
                description='What the names are for, in your own words: "German dwarven '
                'holds of the north", "harbour taverns of a pirate coast"'
            ),
        ] = "",
        category: Annotated[
            str,
            Field(
                description="What it names: person, settlement, water, landscape or "
                "building; empty to read it from the description"
            ),
        ] = "",
        race: Annotated[str, Field(description="The people, as the setting names them")] = "",
        culture: Annotated[str, Field(description="A group within them, or nothing")] = "",
        setting: Annotated[str, Field(description="Where they are from")] = "",
        language: Annotated[
            str,
            Field(description='The language the names are made for ("de"); empty for any'),
        ] = "",
    ) -> str:
        """Research names from a description and draft a naming style for the
        gamemaster: for a people, or for a kind of place."""
        return naming_request(description, category, race, culture, setting, language) + (
            NAMING_RULES.read_text(encoding="utf-8")
        )

    @server.resource("paravent://guide/markdown", mime_type="text/markdown")
    def guide_resource() -> str:
        """Paravent's chapter Markdown."""
        return GUIDE.read_text(encoding="utf-8")

    @server.prompt(title="New adventure")
    def new_adventure(
        world: Annotated[str, Field(description="The world's name or id")],
        characters: Annotated[
            str, Field(description="Who it is for, by name; empty for every character")
        ] = "",
        sessions: Annotated[
            str, Field(description="How many evenings of play; empty for the world's instructions")
        ] = "",
        idea: Annotated[str, Field(description="Tone, theme, a premise — or nothing")] = "",
    ) -> str:
        """Write a new adventure for a party in a world, ready to review in Paravent."""
        return NEW_ADVENTURE.format(
            world=world,
            characters=characters or "every character of the world",
            sessions=f"{sessions} session(s) of play"
            if sessions
            else "as many sessions of play as the world's instructions name, else one",
            idea=idea or "your choice, fitting the world and the characters' stories",
        )

    register_history(server, stores)
    register_drafts(server, stores)
    register_creatures(server, stores)
    register_items(server, stores)
    register_spells(server, stores)
    register_backgrounds(server, stores)
    register_maps(server, stores)
    return server


__all__ = ["INSTRUCTIONS", "build_server"]
