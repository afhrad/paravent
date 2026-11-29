"""NPCs and treasure in a world (documentation/ADVENTURES.md §4).

* ``/gm/worlds/{id}/npcs``          — the world's NPCs; ``POST`` adds one (``name``, ``place``)
* ``/gm/npcs/{id}``                 — read; ``/edit``, ``/delete``, ``/portrait``
* ``/gm/worlds/{id}/treasure``      — the world's treasure; ``POST`` adds one
* ``/gm/treasure/{id}``             — the treasure, with the item picker (``?q=``);
  ``POST`` saves name, place, coins and notes
* ``POST /gm/treasure/{id}/items``  — add ``ref=Name|SOURCE``; ``/items/{i}`` sets a count

``place`` is a scope (``w:``/``a:``/``c:`` + id, :mod:`app.services.scope`). Creating from
a chapter's or adventure's panel passes its own scope; either way the new NPC or treasure
opens, since the next thing to do is fill it in.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, Response

from app.dependencies import GamemasterDep, PageDep, RegistryDep
from app.models.gamestate import Coins, Scope, SourceSet
from app.routes.auth import back_with_undo, html, redirect
from app.routes.map_links import on_maps
from app.routes.paravent_markdown import paravent_markdown
from app.services import scope
from app.services.adventures import EditConflict, text_version
from app.services.i18n import Translatable
from app.services.media import MAX_BYTES, MediaError
from app.services.naming import Naming, NamingError, creature_races
from app.services.naming_workshop import races
from app.services.npc_gen import edition_for
from app.services.npcs import ObjectError
from app.services.play import Actor
from app.services.references import ReferenceNotFound
from app.services.treasure_roll import THEMES, TreasureRollError, roller_for, tables_for
from app.store.registry import StoreRegistry
from app.ui.cast_pages import (
    NEW_NPC_NAME_URL,
    RollForm,
    coins_text,
    new_npc_name_field,
    npc_delete_page,
    npc_form_page,
    npc_page,
    npcs_page,
    treasure_delete_page,
    treasure_page,
    treasures_page,
    world_npcs_url,
    world_treasure_url,
)
from app.ui.context import Page
from app.ui.library_links import NPCS_URL, TREASURE_URL, WORLDS_URL, npc_url, treasure_url
from app.ui.markdown import Rendered
from app.ui.tags import localized_context

router = APIRouter(tags=["cast"])

ITEMS_GROUP = "items"


def _notes(page: Page, registry: StoreRegistry, here: Scope, text: str) -> Rendered:
    """Render an object's notes as if written where the object is placed."""
    return paravent_markdown(page, registry, here, text)


# -- NPCs ------------------------------------------------------------------------------


def _npcs(
    page: Page,
    registry: StoreRegistry,
    world_id: str,
    *,
    selected: str = "",
    error: str | None = None,
    notice_text: str | None = None,
    status_code: int = 200,
    new: bool = False,
) -> HTMLResponse:
    world = registry.adventures.world(world_id)
    npcs = registry.npcs
    rows = [(n, npcs.place(n).names) for n in npcs.list(world_id)]
    styles = registry.naming_for(world_id).entries()
    return html(
        npcs_page(
            page,
            world,
            rows,
            scope.choices(registry.adventures, world_id),
            selected=selected or f"w:{world_id}",
            error=error,
            notice_text=notice_text,
            new=new,
            races=[g.race for g in races(styles) if g.race],
            styles=styles,
        ),
        status_code=status_code,
    )


def _style_for(
    registry: StoreRegistry, naming: Naming, books: SourceSet, race: str, edition: str, lang: str
) -> str:
    """The naming style for a people or creature: the people a style serves, else a
    creature of the world's books by its name and subtype ("goblinoid"), as the encounter
    builder names one (NAMES.md), else the default."""
    found = naming.find(race, "", edition, lang)
    if not found.fallback or not race.strip():
        return found.key
    creature = registry.references.resolver().resolve("monster", race.strip(), books).entry
    if creature is None:
        return found.key
    seen = registry.encounters.monster(creature.name, creature.source)
    tags = seen.kind.tags if seen is not None else ()
    return naming.for_creature(creature_races(creature.name, tags), edition, lang).key


@router.post(NEW_NPC_NAME_URL, response_class=HTMLResponse)
async def roll_new_npc_name(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    request: Request,
    race: Annotated[str, Form()] = "",
    name: Annotated[str, Form()] = "",
    style: Annotated[str, Form()] = "",
) -> Response:
    """A name for the NPC the new-NPC dialog makes, nothing saved: in the style chosen,
    else the one the people or creature written finds (NAMES.md), none of the world's
    NPCs named so already. From HTMX the name field alone, swapped in place."""
    world = registry.table.world()
    if world is None:
        return redirect("/gm/npcs")
    naming = registry.naming_for(world.id)
    edition = edition_for(world.source_set, registry.npc_tables)
    key = style or _style_for(registry, naming, world.source_set, race, edition, page.lang)
    taken = [n.name for n in registry.npcs.list(world.id)]
    try:
        rolled = naming.names(key, count=1, avoid=taken, language=page.lang)
    except NamingError:
        rolled = []
    if request.headers.get("HX-Request") != "true":
        return redirect("/gm/npcs?tool=npc")
    return html(new_npc_name_field(page, rolled[0] if rolled else name, naming.entries(), style))


@router.get(f"{WORLDS_URL}/{{world_id}}/npcs", response_class=HTMLResponse)
async def list_npcs(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    world_id: str,
    place: str = "",
    deleted: str = "",
) -> HTMLResponse:
    """A world's NPCs (``?tool=npc`` opens the dialog for a new one, without the script)."""
    notice_text = page.t("npcs.deleted") if deleted else None
    return _npcs(page, registry, world_id, selected=place, notice_text=notice_text)


@router.post(f"{WORLDS_URL}/{{world_id}}/npcs", response_class=HTMLResponse)
async def create_npc(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    world_id: str,
    name: Annotated[str, Form()] = "",
    place: Annotated[str, Form()] = "",
    notes: Annotated[str, Form()] = "",
    race: Annotated[str, Form()] = "",
    statblock_from: Annotated[str, Form()] = "",
) -> Response:
    """Add an NPC where ``place`` says (the new-NPC dialog: the world), with the people
    or creature its name was rolled for and a first note if given, then open its form.
    With ``statblock_from`` ticked, a creature of the world's books gives it its
    statblock."""
    npcs = registry.npcs
    try:
        npc = npcs.create(name, place or f"w:{world_id}", world_id)
        if race.strip():
            npc = registry.gamestate.npcs.update(npc.id, race=race.strip())
        if statblock_from and race.strip():
            books = registry.adventures.world(world_id).source_set
            creature = registry.references.resolver().resolve("monster", race.strip(), books)
            if creature.entry is not None:
                ref = f"{creature.entry.name}|{creature.entry.source}"
                npc = registry.gamestate.npcs.update(npc.id, statblock=ref)
                registry.copy_statblock_picture(npc.id)  # its own copy of the picture
        if notes.strip():
            npc = npcs.update(
                npc.id,
                name=npc.name,
                scope_value=place or f"w:{world_id}",
                roles=list(npc.roles),
                statblock=npc.statblock or "",
                notes=notes,
            )
    except Translatable as exc:  # an empty name, or a place not in this world
        return _npcs(
            page,
            registry,
            world_id,
            selected=place,
            error=page.t.error(exc),
            status_code=422,
            new=True,
        )
    return redirect(f"{npc_url(npc.id)}/edit")


@router.get(f"{NPCS_URL}/{{npc_id}}", response_class=HTMLResponse)
async def show_npc(
    _gm: GamemasterDep, page: PageDep, registry: RegistryDep, npc_id: str, saved: str = ""
) -> HTMLResponse:
    """One NPC."""
    npcs = registry.npcs
    npc = npcs.get(npc_id)
    world = registry.adventures.world(npc.scope.world_id)
    creature = None
    if npc.statblock:
        name, _, source = npc.statblock.partition("|")
        try:
            creature = registry.references.get("monster", source or "-", name, world.id)
        except ReferenceNotFound:
            creature = None  # a book removed from the corpus: the NPC stays, unstatted
    ctx = localized_context(
        page.t,
        resolver=registry.references.resolver(),
        source_set=world.source_set,
        world_id=world.id,
        units=page.u,
    )
    return html(
        npc_page(
            page,
            npc,
            world,
            npcs.place(npc).names,
            _notes(page, registry, npc.scope, npc.notes),
            creature,
            ctx,
            notice_text=page.t("npcs.saved") if saved else None,
            now=registry.clock.of(world.id).minute,
            on_maps=on_maps(registry, "npc", npc.id, world.id),
        )
    )


@router.post(f"{NPCS_URL}/{{npc_id}}/attitude")
async def npc_attitude(
    _gm: GamemasterDep,
    registry: RegistryDep,
    npc_id: str,
    op: Annotated[str, Form()] = "",
    attitude: Annotated[str, Form()] = "",
) -> Response:
    """Set how the NPC stands toward the party (``set``), or that the party met them now
    by the world's clock (``seen``)."""
    npc = registry.npcs.get(npc_id)
    if op == "seen":
        registry.npcs.seen(npc_id, registry.clock.of(npc.scope.world_id).minute)
    elif op == "set":
        registry.npcs.set_attitude(npc_id, attitude)
    return redirect(npc_url(npc_id))


def _npc_form(
    page: Page,
    registry: StoreRegistry,
    npc_id: str,
    *,
    values: dict[str, object] | None = None,
    base: str | None = None,
    conflict: str | None = None,
    error: str | None = None,
    notice_text: str | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    npc = registry.npcs.get(npc_id)
    current: dict[str, object] = {
        "name": npc.name,
        "place": scope.encode(npc.scope),
        "roles": npc.roles,
        "statblock": npc.statblock or "",
        "notes": npc.notes,
        "race": npc.race,
        "culture": npc.culture,
    } | (values or {})
    groups = races(registry.naming_for(npc.scope.world_id).entries())
    roles = current["roles"]
    books = registry.references.source_set(npc.scope.world_id)
    picker = registry.search.search("", books, group="bestiary", term=page.t.terms())
    return html(
        npc_form_page(
            page,
            npc,
            registry.adventures.world(npc.scope.world_id),
            scope.choices(registry.adventures, npc.scope.world_id),
            name=str(current["name"]),
            place=str(current["place"]),
            roles=list(roles) if isinstance(roles, list) else [],
            statblock_ref=str(current["statblock"]),
            notes=str(current["notes"]),
            race=str(current["race"]),
            culture=str(current["culture"]),
            races=[g.race for g in groups if g.race],
            cultures=sorted({c for g in groups for c in g.cultures}),
            base=text_version(npc.notes) if base is None else base,
            conflict=conflict,
            error=error,
            notice_text=notice_text,
            result=picker,
        ),
        status_code=status_code,
    )


@router.post(f"{NPCS_URL}/{{npc_id}}/statblock")
async def pick_statblock(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    npc_id: str,
    ref: Annotated[str, Form()] = "",
) -> Response:
    """The creature picker without the script: the creature becomes the NPC's statblock
    at once (with a copy of its picture where the NPC has no portrait), back to its form."""
    npc = registry.npcs.get(npc_id)
    try:
        saved = registry.npcs.update(
            npc_id,
            name=npc.name,
            scope_value=scope.encode(npc.scope),
            roles=list(npc.roles),
            statblock=ref,
            notes=npc.notes,
        )
    except Translatable as exc:
        return _npc_form(page, registry, npc_id, error=page.t.error(exc), status_code=422)
    if saved.statblock and saved.statblock != npc.statblock:
        registry.copy_statblock_picture(npc_id)
    return redirect(f"{npc_url(npc_id)}/edit")


@router.get(f"{NPCS_URL}/{{npc_id}}/edit", response_class=HTMLResponse)
async def edit_npc(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    npc_id: str,
    uploaded: str = "",
    error: str = "",
) -> HTMLResponse:
    """The NPC form."""
    message = None
    if error.startswith("media.error."):
        message = page.t(error, mb=MAX_BYTES // (1024 * 1024))
    notice_text = page.t("adventures.uploaded", path=uploaded) if uploaded else None
    return _npc_form(page, registry, npc_id, error=message, notice_text=notice_text)


@router.post(f"{NPCS_URL}/{{npc_id}}/edit", response_class=HTMLResponse)
async def save_npc(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    npc_id: str,
    name: Annotated[str, Form()] = "",
    place: Annotated[str, Form()] = "",
    roles: Annotated[list[str] | None, Form()] = None,
    statblock: Annotated[str, Form()] = "",
    notes: Annotated[str, Form()] = "",
    base: Annotated[str, Form()] = "",
    race: Annotated[str, Form()] = "",
    culture: Annotated[str, Form()] = "",
) -> Response:
    """Save an NPC; notes changed elsewhere since the form opened are shown beside the
    typed ones instead of being overwritten. A statblock newly given to an NPC without a
    portrait brings a copy of its creature's picture."""
    before = registry.npcs.get(npc_id)
    try:
        saved = registry.npcs.update(
            npc_id,
            name=name,
            scope_value=place,
            roles=roles or [],
            statblock=statblock,
            notes=notes,
            base=base or None,
            race=race,
            culture=culture,
        )
    except Translatable as exc:
        conflict = exc.current if isinstance(exc, EditConflict) else None
        values: dict[str, object] = {
            "race": race,
            "culture": culture,
            "name": name,
            "place": place,
            "roles": roles or [],
            "statblock": statblock,
            "notes": notes,
        }
        return _npc_form(
            page,
            registry,
            npc_id,
            values=values,
            base=text_version(conflict) if conflict is not None else base,
            conflict=conflict,
            error=page.t.error(exc),
            status_code=409 if conflict is not None else 422,
        )
    if saved.statblock and saved.statblock != before.statblock:
        registry.copy_statblock_picture(npc_id)
    return redirect(f"{npc_url(npc_id)}?saved=1")


@router.post(f"{NPCS_URL}/{{npc_id}}/portrait")
async def upload_portrait(
    _gm: GamemasterDep,
    registry: RegistryDep,
    npc_id: str,
    file: Annotated[UploadFile, File()],
) -> Response:
    """Store and use a portrait."""
    data = await file.read(MAX_BYTES + 1)
    back = f"{npc_url(npc_id)}/edit"
    try:
        relative = registry.npcs.upload_portrait(npc_id, file.filename or "portrait", data)
    except MediaError as exc:
        return redirect(f"{back}?{urlencode({'error': exc.key})}")
    return redirect(f"{back}?{urlencode({'uploaded': relative})}")


@router.post(f"{NPCS_URL}/{{npc_id}}/portrait/clear")
async def clear_portrait(_gm: GamemasterDep, registry: RegistryDep, npc_id: str) -> Response:
    """Show the NPC without a portrait."""
    registry.npcs.clear_portrait(npc_id)
    return redirect(f"{npc_url(npc_id)}/edit")


@router.get(f"{NPCS_URL}/{{npc_id}}/delete", response_class=HTMLResponse)
async def confirm_delete_npc(
    _gm: GamemasterDep, page: PageDep, registry: RegistryDep, npc_id: str
) -> HTMLResponse:
    """Ask first."""
    return html(npc_delete_page(page, registry.npcs.get(npc_id)))


@router.post(f"{NPCS_URL}/{{npc_id}}/delete")
async def delete_npc(
    _gm: GamemasterDep,
    registry: RegistryDep,
    npc_id: str,
    next: Annotated[str, Form()] = "",  # noqa: A002 — the form field's name
) -> Response:
    """Delete an NPC; back where it was asked from (a context menu), with Undo."""
    npc = registry.npcs.delete(npc_id)
    undo = registry.trash.entry_of("npc", npc.id) or ""
    fallback = world_npcs_url(npc.scope.world_id)
    return redirect(back_with_undo(next, fallback, undo, gone=npc_url(npc.id)))


# -- treasure ----------------------------------------------------------------------------


def _treasures(
    page: Page,
    registry: StoreRegistry,
    world_id: str,
    *,
    selected: str = "",
    error: str | None = None,
    notice_text: str | None = None,
    status_code: int = 200,
    new: bool = False,
) -> HTMLResponse:
    world = registry.adventures.world(world_id)
    service = registry.treasure
    rows = [(x, service.place(x).names) for x in service.list(world_id)]
    return html(
        treasures_page(
            page,
            world,
            rows,
            scope.choices(registry.adventures, world_id),
            selected=selected or f"w:{world_id}",
            error=error,
            notice_text=notice_text,
            new=new,
        ),
        status_code=status_code,
    )


@router.get(f"{WORLDS_URL}/{{world_id}}/treasure", response_class=HTMLResponse)
async def list_treasure(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    world_id: str,
    place: str = "",
    deleted: str = "",
) -> HTMLResponse:
    """A world's treasure (``?tool=treasure`` opens the dialog for a new one)."""
    notice_text = page.t("treasure.deleted") if deleted else None
    return _treasures(page, registry, world_id, selected=place, notice_text=notice_text)


@router.post(f"{WORLDS_URL}/{{world_id}}/treasure", response_class=HTMLResponse)
async def create_treasure(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    world_id: str,
    name: Annotated[str, Form()] = "",
    place: Annotated[str, Form()] = "",
    notes: Annotated[str, Form()] = "",
) -> Response:
    """Add a treasure, with a first note if given (the new-treasure dialog), and open it,
    so its items can be picked."""
    service = registry.treasure
    try:
        treasure = service.create(name, place or f"w:{world_id}", world_id)
        if notes.strip():
            treasure = service.update(
                treasure.id,
                name=treasure.name,
                scope_value=place or f"w:{world_id}",
                coins=treasure.coins,
                notes=notes,
            )
    except Translatable as exc:
        return _treasures(
            page,
            registry,
            world_id,
            selected=place,
            error=page.t.error(exc),
            status_code=422,
            new=True,
        )
    return redirect(treasure_url(treasure.id))


def _roll_form(
    registry: StoreRegistry,
    source_set: SourceSet | None,
    kind: str,
    cr: int,
    book: str,
    themes: Sequence[str] = (),
) -> RollForm | None:
    """The roll form's defaults: the world's tables unless another was chosen."""
    books = tuple(sorted(registry.loot.books()))
    if not books:
        return None
    chosen = book if book in books else tables_for(source_set, set(books))
    return RollForm(
        kind if kind in ("individual", "hoard") else "hoard",
        max(0, min(30, cr)),
        chosen,
        books,
        tuple(t for t in themes if t in THEMES),
    )


def _treasure(
    page: Page,
    registry: StoreRegistry,
    treasure_id: str,
    *,
    q: str = "",
    all_books: bool = False,
    error: str | None = None,
    notice_text: str | None = None,
    status_code: int = 200,
    kind: str = "hoard",
    cr: int = 0,
    book: str = "",
    themes: Sequence[str] = (),
    notes_text: str | None = None,
    base: str | None = None,
    conflict: str | None = None,
) -> HTMLResponse:
    service = registry.treasure
    treasure = service.get(treasure_id)
    world = registry.adventures.world(treasure.scope.world_id)
    result = registry.search.search(
        q[:100],
        world.source_set,
        group=ITEMS_GROUP,
        all_books=all_books,
        term=page.t.terms(),
    )
    return html(
        treasure_page(
            page,
            treasure,
            world,
            service.place(treasure).names,
            service.lines(treasure),
            result,
            scope.choices(registry.adventures, world.id),
            _notes(page, registry, treasure.scope, treasure.notes),
            roll=_roll_form(registry, world.source_set, kind, cr, book, themes),
            trade_goods=registry.trade_goods(world.id),
            notes_text=notes_text,
            base=text_version(treasure.notes) if base is None else base,
            conflict=conflict,
            error=error,
            notice_text=notice_text,
            characters=[
                (pc.id, pc.name or page.t("play.unnamed"))
                for pc in registry.characters.in_world(world.id)
                if not pc.in_wizard
            ],
            on_maps=on_maps(registry, "treasure", treasure.id, world.id),
        ),
        status_code=status_code,
    )


@router.get(f"{TREASURE_URL}/{{treasure_id}}", response_class=HTMLResponse)
async def show_treasure(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    treasure_id: str,
    q: str = "",
    all: str = "",  # noqa: A002 — the query parameter's name
    saved: str = "",
    kind: str = "hoard",
    cr: int = 0,
    themes: str = "",
) -> HTMLResponse:
    """A treasure, with the item picker and the roll form (``kind``/``cr``/``themes``
    prefill it)."""
    notice_text = (
        (page.t("treasure.coins_saved") if saved == "coins" else page.t("treasure.saved"))
        if saved
        else None
    )
    return _treasure(
        page,
        registry,
        treasure_id,
        q=q,
        all_books=all == "1",
        notice_text=notice_text,
        kind=kind,
        cr=cr,
        themes=[t for t in themes.split(",") if t],
    )


@router.post(f"{TREASURE_URL}/{{treasure_id}}/share", response_class=HTMLResponse)
async def share_treasure(
    request: Request,
    gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    treasure_id: str,
) -> HTMLResponse:
    """Share the treasure out: items to characters, coins split evenly; each character's
    file gets its share and its player is told."""
    form = await request.form()
    treasure = registry.treasure.get(treasure_id)
    present = {pc.id for pc in registry.characters.in_world(treasure.scope.world_id)}
    given = {
        index: str(form.get(f"item.{index}", ""))
        for index in range(len(treasure.items))
        if str(form.get(f"item.{index}", "")) in present
    }
    split = [str(c) for c in form.getlist("coins_to") if str(c) in present]
    # Magic handed out unidentified, its name the gamemaster's (app/services/identify.py).
    hidden = {index for index in given if form.get(f"unid.{index}") == "1"}
    handed: dict[str, list[tuple[str, int]]] = {}
    for index, whom in given.items():
        item = treasure.items[index]
        handed.setdefault(whom, []).append(
            (f"?{item.ref}" if index in hidden else item.ref, item.count)
        )
    _, shares = registry.treasure.share(treasure_id, given, split)
    by = Actor(gm.user.display_name or gm.user.username, username=gm.user.username)
    for character_id, (_items, coins) in shares.items():
        registry.characters.receive(
            character_id, handed.get(character_id, []), coins.model_dump(), by
        )
    notice_text = page.t("treasure.shared", count=len(shares)) if shares else None
    return _treasure(page, registry, treasure_id, notice_text=notice_text)


@router.post(f"{TREASURE_URL}/{{treasure_id}}/roll", response_class=HTMLResponse)
async def roll_treasure(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    treasure_id: str,
    kind: Annotated[str, Form()] = "hoard",
    cr: Annotated[int, Form(ge=0, le=30)] = 0,
    book: Annotated[str, Form()] = "",
    theme: Annotated[list[str] | None, Form()] = None,
) -> HTMLResponse:
    """Roll on the treasure tables and put the result into the treasure."""
    treasure = registry.treasure.get(treasure_id)
    world = registry.adventures.world(treasure.scope.world_id)
    form = _roll_form(registry, world.source_set, kind, cr, book, theme or ())
    if form is None:
        return _treasure(page, registry, treasure_id, error=page.t("treasure.no_tables"))
    roller = roller_for(registry.compendium, registry.loot, world.source_set, form.book)
    try:
        rolled = roller.roll(
            "individual" if form.kind == "individual" else "hoard", cr, form.book, form.themes
        )
    except TreasureRollError:
        return _treasure(page, registry, treasure_id, error=page.t("treasure.no_tables"))
    registry.treasure.add_rolled(treasure_id, rolled)
    found = coins_text(page, Coins(**rolled.coins))
    summary = page.t(
        "treasure.rolled",
        coins=found or page.t("treasure.no_coins"),
        items=len(rolled.items) + len(rolled.unresolved),
        detail=" · ".join(rolled.lines),
    )
    return _treasure(
        page,
        registry,
        treasure_id,
        notice_text=summary,
        kind=form.kind,
        cr=cr,
        book=form.book,
        themes=form.themes,
    )


def _count(value: str) -> int:
    return int(value) if value.strip().isdigit() else 0


@router.post(f"{TREASURE_URL}/{{treasure_id}}", response_class=HTMLResponse)
async def save_treasure(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    treasure_id: str,
    part: Annotated[str, Form()] = "",
    name: Annotated[str, Form()] = "",
    place: Annotated[str, Form()] = "",
    notes: Annotated[str, Form()] = "",
    pp: Annotated[str, Form()] = "0",
    gp: Annotated[str, Form()] = "0",
    ep: Annotated[str, Form()] = "0",
    sp: Annotated[str, Form()] = "0",
    cp: Annotated[str, Form()] = "0",
    base: Annotated[str, Form()] = "",
) -> Response:
    """Save a treasure's coins (``part=coins``), or its name, place and notes
    (``part=details``), or all of them; notes changed elsewhere since the form opened are
    shown beside the typed ones instead of being overwritten."""
    treasure = registry.treasure.get(treasure_id)
    coins = Coins(pp=_count(pp), gp=_count(gp), ep=_count(ep), sp=_count(sp), cp=_count(cp))
    if part == "coins":
        name, place, notes, base = (
            treasure.name,
            scope.encode(treasure.scope),
            treasure.notes,
            text_version(treasure.notes),
        )
    elif part == "details":
        coins = treasure.coins
    try:
        registry.treasure.update(
            treasure_id, name=name, scope_value=place, coins=coins, notes=notes, base=base or None
        )
    except Translatable as exc:
        conflict = exc.current if isinstance(exc, EditConflict) else None
        return _treasure(
            page,
            registry,
            treasure_id,
            error=page.t.error(exc),
            status_code=409 if conflict is not None else 422,
            notes_text=notes,
            base=text_version(conflict) if conflict is not None else base,
            conflict=conflict,
        )
    if part == "coins":
        return redirect(f"{treasure_url(treasure_id)}?saved=coins#coins")
    return redirect(f"{treasure_url(treasure_id)}?saved=1")


@router.post(f"{TREASURE_URL}/{{treasure_id}}/items")
async def add_item(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    treasure_id: str,
    ref: Annotated[str, Form()] = "",
    q: Annotated[str, Form()] = "",
    all: Annotated[str, Form()] = "",  # noqa: A002 — the form field's name
) -> Response:
    """Add one of an item, then come back to the same search."""
    try:
        registry.treasure.add_item(treasure_id, ref)
    except ObjectError as exc:
        return _treasure(page, registry, treasure_id, error=page.t.error(exc), status_code=422)
    params = urlencode({k: v for k, v in (("q", q.strip()), ("all", all)) if v})
    return redirect(f"{treasure_url(treasure_id)}{'?' + params if params else ''}#picker")


@router.post(f"{TREASURE_URL}/{{treasure_id}}/trade")
async def add_trade_goods(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    treasure_id: str,
    ref: Annotated[str, Form()] = "",
    count: Annotated[int, Form(ge=1, le=999)] = 1,
) -> Response:
    """Add trade goods of the world's guide (so many pounds of salt, a cow)."""
    treasure = registry.treasure.get(treasure_id)
    offered = {r for r, _name, _cost in registry.trade_goods(treasure.scope.world_id)}
    if ref not in offered:
        return _treasure(
            page, registry, treasure_id, error=page.t("treasure.error.trade"), status_code=422
        )
    registry.treasure.add_item(treasure_id, ref, count)
    return redirect(f"{treasure_url(treasure_id)}#trade-h")


@router.post(f"{TREASURE_URL}/{{treasure_id}}/items/{{index}}")
async def set_item_count(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    treasure_id: str,
    index: int,
    count: Annotated[int, Form()] = 0,
) -> Response:
    """Change how many of one item there are; 0 takes it out."""
    try:
        registry.treasure.set_count(treasure_id, index, count)
    except ObjectError as exc:
        return _treasure(page, registry, treasure_id, error=page.t.error(exc), status_code=422)
    return redirect(f"{treasure_url(treasure_id)}#plan")


@router.get(f"{TREASURE_URL}/{{treasure_id}}/delete", response_class=HTMLResponse)
async def confirm_delete_treasure(
    _gm: GamemasterDep, page: PageDep, registry: RegistryDep, treasure_id: str
) -> HTMLResponse:
    """Ask first."""
    return html(treasure_delete_page(page, registry.treasure.get(treasure_id)))


@router.post(f"{TREASURE_URL}/{{treasure_id}}/delete")
async def delete_treasure(
    _gm: GamemasterDep,
    registry: RegistryDep,
    treasure_id: str,
    next: Annotated[str, Form()] = "",  # noqa: A002 — the form field's name
) -> Response:
    """Delete a treasure; back where it was asked from (a context menu), with Undo."""
    treasure = registry.treasure.delete(treasure_id)
    undo = registry.trash.entry_of("treasure", treasure.id) or ""
    fallback = world_treasure_url(treasure.scope.world_id)
    return redirect(back_with_undo(next, fallback, undo, gone=treasure_url(treasure.id)))


__all__ = ["router"]
