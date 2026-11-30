"""The gamemaster's maps (documentation/MAPS.md).

* ``GET/POST /gm/worlds/{world_id}/maps`` — a world's maps; a new one, of the world or of
  one of its adventures (``adventure``), from an uploaded picture
* ``GET /gm/maps/{id}`` — the map in its viewer; a large one's tiles cut first
* ``GET /gm/maps/{id}/status`` — how far the cutting got (the page asks every second)
* ``GET /gm/maps/{id}/tiles/{z}/{x}/{y}.webp`` and ``/thumb`` — tiles, and a small picture
* ``POST /gm/maps/{id}/scale`` and ``/scale/clear`` — the scale given or taken away
* ``POST /gm/maps/{id}/view`` — where the user left it
* ``GET/POST /gm/maps/{id}/edit``, ``POST /gm/maps/{id}/image`` — name, notes, picture
* ``GET/POST /gm/maps/{id}/delete`` — into the trash, after asking
"""

from __future__ import annotations

import asyncio
import json
import re
from types import EllipsisType
from typing import Annotated, Any, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from pydantic import ValidationError

from app.dependencies import GamemasterDep, PageDep, RegistryDep
from app.models.gamestate import Adventure, MapRoute, NameLook, Scope, WorldMap
from app.routes import adventures as adventure_routes
from app.routes.auth import back_with_undo, html, redirect, safe_next
from app.routes.gm import travel_abundance, travel_choices, travel_plan
from app.routes.paravent_markdown import paravent_markdown
from app.services.i18n import Translatable
from app.services.map_picture import Hexes, Mark, area_of, render
from app.services.map_tiles import needs_tiles
from app.services.maps import GRID, LAYER_ROLES, TRAIL, MapError
from app.services.title_images import KINDS as TITLE_KINDS
from app.services.tokens import Token
from app.services.travel import Leg
from app.store.registry import StoreRegistry
from app.ui.clock_pages import clock_label
from app.ui.context import Page
from app.ui.encounter_pages import encounter_url
from app.ui.faction_pages import FACTIONS_URL
from app.ui.journal_pages import handout_url
from app.ui.library_links import (
    WORLDS_URL,
    adventure_url,
    chapter_url,
    character_url,
    location_url,
    media_url,
    npc_url,
    treasure_url,
)
from app.ui.map_pages import (
    MAPS_URL,
    PIN_SEARCH_LIMIT,
    Candidate,
    FrameView,
    LabelView,
    LayerView,
    MapContext,
    PinView,
    RouteView,
    map_delete_page,
    map_form_page,
    map_page,
    map_url,
    maps_page,
    pin_entries,
    tiling_panel,
    world_maps_url,
)
from app.ui.map_styles import PIN_KINDS, kind_icon, look_json
from app.ui.quest_pages import QUESTS_URL
from app.ui.session_pages import day_text, note_url
from app.ui.tags import ref_url
from app.ui.tokens import token

router = APIRouter(tags=["maps"])


def _map(registry: StoreRegistry, map_id: str) -> WorldMap:
    try:
        return registry.world_maps.get(map_id)
    except MapError as exc:
        raise HTTPException(status_code=404) from exc


def _adventure(registry: StoreRegistry, found: WorldMap) -> Adventure | None:
    ident = found.scope.adventure_id
    return registry.gamestate.adventures.find(ident) if ident else None


def _list(
    page: Page,
    registry: StoreRegistry,
    world_id: str,
    *,
    error: str | None = None,
    notice_text: str | None = None,
    new: bool = False,
    status_code: int = 200,
) -> HTMLResponse:
    world = registry.adventures.world(world_id)
    return html(
        maps_page(
            page,
            world,
            registry.world_maps.of_world(world_id),
            error=error,
            notice_text=notice_text,
            new=new,
        ),
        status_code=status_code,
    )


@router.get(f"{WORLDS_URL}/{{world_id}}/maps", response_class=HTMLResponse)
async def list_maps(
    _gm: GamemasterDep, page: PageDep, registry: RegistryDep, world_id: str, deleted: str = ""
) -> HTMLResponse:
    """A world's own maps."""
    notice_text = page.t("atlas.deleted") if deleted else None
    return _list(page, registry, world_id, notice_text=notice_text)


@router.post(f"{WORLDS_URL}/{{world_id}}/maps", response_class=HTMLResponse)
async def create_map(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    world_id: str,
    picture: Annotated[UploadFile, File()],
    name: Annotated[str, Form()] = "",
    adventure: Annotated[str, Form()] = "",
) -> Response:
    """A new map from the picture sent, then its page; refused, the dialog again with
    why (on the adventure's page for an adventure's map)."""
    try:
        found = await asyncio.to_thread(
            registry.world_maps.create,
            world_id,
            name,
            picture.filename or "",
            picture.file,
            adventure or None,
            layer_names(page),
        )
    except Translatable as exc:
        if adventure and registry.gamestate.adventures.find(adventure) is not None:
            return adventure_routes._adventure(
                page, registry, adventure, map_error=page.t.error(exc), status_code=422
            )
        return _list(page, registry, world_id, error=page.t.error(exc), new=True, status_code=422)
    return redirect(map_url(found.id))


def _number(text: str) -> float | None:
    """A number as typed, with a decimal point or comma; None when it is none."""
    try:
        return float(text.strip().replace(",", "."))
    except ValueError:
        return None


def _start_tiles(registry: StoreRegistry, found: WorldMap, *, retry: bool = True) -> bool:
    """Whether the map can be shown now; a large one's missing tiles start being cut.
    ``retry=False`` (a thumbnail, a tile) leaves a cutting that failed alone: only
    opening the map tries again, and says why it failed."""
    if not needs_tiles(found.width, found.height):
        return True
    tiles = registry.world_maps.tiles
    if tiles.ready(found.id, found.digest):
        return True
    job = tiles.job(found.id)
    if not retry and job is not None and job.digest == found.digest and job.error:
        return False
    source = registry.world_maps.source(found)
    if source is not None:
        tiles.ensure(found.id, found.digest, source, found.width, found.height)
    return False


_TAG = re.compile(r"\{@\w+ ([^}|]+)[^}]*\}")
_MARKS = re.compile(r"[#*_>`\[\]]")


def _excerpt(text: str) -> str:
    """The first line of a Markdown text, as plain words, at most 140 characters."""
    for line in text.splitlines():
        plain = " ".join(_MARKS.sub("", _TAG.sub(r"\1", line)).split())
        if plain:
            return plain if len(plain) <= 140 else plain[:139].rstrip() + "…"
    return ""


def _pin_target(registry: StoreRegistry, kind: str, target: str) -> tuple[Any, str | None]:
    """The record a pin points at and its page."""
    store = registry.gamestate
    if kind == "place":
        return store.locations.find(target), location_url(target)
    if kind == "npc":
        return store.npcs.find(target), npc_url(target)
    if kind == "treasure":
        return store.treasures.find(target), treasure_url(target)
    if kind == "encounter":
        return store.encounters.find(target), encounter_url(target)
    if kind == "adventure":
        return store.adventures.find(target), adventure_url(target)
    if kind == "chapter":
        return store.chapters.find(target), chapter_url(target)
    if kind == "map":
        return store.maps.find(target), map_url(target)
    if kind == "character":
        return store.characters.find(target), character_url(target)
    if kind == "quest":
        quest = store.quests.find(target)
        url = (
            f"{QUESTS_URL}?{urlencode({'world': quest.world_id})}#quest-{target}" if quest else None
        )
        return quest, url
    if kind == "faction":
        faction = store.factions.find(target)
        url = (
            f"{FACTIONS_URL}?{urlencode({'world': faction.world_id})}#faction-{target}"
            if faction
            else None
        )
        return faction, url
    if kind == "handout":
        return store.handouts.find(target), handout_url(target)
    if kind == "session":
        return store.session_notes.find(target), note_url(target)
    if kind == "reference":
        category, _, rest = target.partition("|")
        name, _, source = rest.partition("|")
        return None, ref_url(category, name, source)
    return None, None


def _reference_parts(target: str) -> tuple[str, str, str]:
    """An entry pin's ``category|name|source``, split."""
    category, _, rest = target.partition("|")
    name, _, source = rest.partition("|")
    return category, name, source


def _record_text(record: Any) -> str:
    """What a pin's card quotes a line of: the notes, summary, text or note it has."""
    for field in ("notes", "summary", "text", "note"):
        value = getattr(record, field, None)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def _pin_image(registry: StoreRegistry, kind: str, target: str, record: Any) -> str:
    """The picture a pin's hover card shows above its name: a place's, encounter's,
    quest's or faction's title image, an adventure's or chapter's cover, a map's
    thumbnail; "" without one. An NPC shows only its token, made from its portrait."""
    if kind in TITLE_KINDS:
        found = registry.title_images.of(kind, target)
        return media_url(*found) if found else ""
    if kind in ("adventure", "chapter") and record is not None and record.cover:
        return media_url(record.id, record.cover)
    if kind == "map" and record is not None:
        return f"{map_url(target)}/thumb"
    return ""


def layer_names(page: Page) -> dict[str, str]:
    """The four layers a new map starts with, named in the reader's language."""
    return {role: page.t(f"atlas.layer.role.{role}") for role in LAYER_ROLES}


def _pins(page: Page, registry: StoreRegistry, found: WorldMap) -> list[PinView]:
    """The map's pins as the viewer draws them; one whose target is gone, or no longer
    of this world, grey with the name it had."""
    world_id = found.scope.world_id
    style = registry.map_styles.of(world_id)
    out = []
    for pin in found.pins:
        record, url = _pin_target(registry, pin.kind, pin.target)
        gone = pin.kind != "note" and not registry.world_maps.shows(found, pin.kind, pin.target)
        if gone:
            record, url = None, None
        hit = registry.world_maps.target(pin.kind, pin.target) if not gone else None
        name = hit[0] if hit else pin.name
        if pin.kind == "session" and record is not None:
            name = day_text(page, record.day)
        notes = _record_text(record)
        if pin.kind == "reference" and url is not None:
            url = ref_url(*_reference_parts(pin.target), world_id)
        if pin.kind in ("npc", "place", "encounter", "treasure", "character") and not gone:
            tok = page.token_of(pin.kind, world_id, pin.target)
        elif pin.kind == "reference" and not gone:
            category, name_of, source = _reference_parts(pin.target)
            tok = (
                registry.monster_token(name_of, source, world_id)
                if category == "monster"
                else registry.tokens.of_entry(category, name_of, source)
            )
            tok = tok if tok.src else Token(pin.kind)
        else:
            tok = Token(pin.kind)
        out.append(
            PinView(
                id=pin.id,
                layer=pin.layer,
                x=pin.x,
                y=pin.y,
                kind=pin.kind,
                name=name,
                label=pin.label,
                url=url if pin.kind != "map" else None,
                map_url=url if pin.kind == "map" else None,
                token=str(token(tok, "sm", icon_name=kind_icon(style, pin.kind))),
                picture=str(token(tok, "xl", icon_name=kind_icon(style, pin.kind))),
                excerpt=_excerpt(pin.note if pin.kind == "note" else notes),
                gone=gone,
                note=pin.note,
                locked=pin.locked,
                image="" if gone else _pin_image(registry, pin.kind, pin.target, record),
            )
        )
    return out


def _candidates(page: Page, registry: StoreRegistry, found: WorldMap) -> list[Candidate]:
    """What may be pinned on the map, for the pin dialog."""
    world_id = found.scope.world_id
    service = registry.world_maps
    out: list[Candidate] = []

    def add(kind: str, ident: str, name: str, where: str = "") -> None:
        if service.shows(found, kind, ident):
            out.append(Candidate(kind, ident, name, where))

    adventures = registry.adventures.adventures(world_id)
    names = {a.id: a.name for a in adventures}

    def placed(kind: str, record: Any) -> None:
        # On a world map, one placed in an adventure says which.
        where = record.scope.adventure_id if record.scope else None
        add(kind, record.id, record.name, names.get(where, "") if where else "")

    for place in registry.locations.list(world_id):
        placed("place", place)
    for npc in registry.npcs.list(world_id):
        placed("npc", npc)
    for encounter in registry.encounters.list(world_id):
        placed("encounter", encounter)
    for treasure in registry.treasure.list(world_id):
        placed("treasure", treasure)
    for adventure in adventures:
        add("adventure", adventure.id, adventure.name)
        for chapter in registry.adventures.chapters(adventure.id):
            add("chapter", chapter.id, chapter.title, adventure.name)
    for other in registry.gamestate.maps.list(lambda m: m.scope.world_id == world_id):
        add("map", other.id, other.name)
    store = registry.gamestate
    for pc in sorted(store.characters.list(), key=lambda c: (c.name or c.id).casefold()):
        add("character", pc.id, pc.name or pc.id)
    for quest in sorted(store.quests.list(lambda q: q.world_id == world_id), key=_by_name):
        add("quest", quest.id, quest.name)
    for faction in sorted(store.factions.list(lambda f: f.world_id == world_id), key=_by_name):
        add("faction", faction.id, faction.name)
    for handout in sorted(
        store.handouts.list(lambda h: h.world_id == world_id),
        key=lambda h: h.created_at,
        reverse=True,
    ):
        add("handout", handout.id, handout.title or page.t("atlas.pin.kind.handout"))
    for note in sorted(
        store.session_notes.list(lambda n: n.world_id == world_id),
        key=lambda n: n.day,
        reverse=True,
    ):
        add("session", note.id, day_text(page, note.day))
    return out


def _by_name(record: Any) -> str:
    return str(record.name).casefold()


def _route_view(
    registry: StoreRegistry, found: WorldMap, route: MapRoute, *, stops: bool = True
) -> RouteView:
    """A route as the viewer draws it: its points, its stretches with their lengths, and
    the stops a journey along it may start or end at (none asked for, for players: a
    stop is named by a pin that may lie on a layer they do not see)."""
    service = registry.world_maps
    lengths = service.stretch_miles(found, route)
    return RouteView(
        id=route.id,
        layer=route.layer,
        name=route.name,
        kind=route.kind,
        points=[list(p) for p in route.points],
        stretches=[
            {
                "start": st.start,
                "terrain": st.terrain,
                "difficult": st.difficult,
                "miles": round(lengths[i], 3) if lengths is not None else None,
            }
            for i, st in enumerate(route.stretches)
        ],
        miles=round(sum(lengths), 3) if lengths is not None else None,
        locked=route.locked,
        stops=[{"at": x.at, "index": x.index, "name": x.name} for x in service.stops(found, route)]
        if stops
        else [],
    )


def _party(registry: StoreRegistry, found: WorldMap) -> dict[str, Any] | None:
    """Where the party is on this map: as placed there, by hand or by a journey along
    one of its roads (then which road, how far along and whither)."""
    spot = found.party
    if spot is None:
        return None
    out: dict[str, Any] = {"x": spot.x, "y": spot.y}
    if spot.route and any(r.id == spot.route for r in found.routes):
        out |= {"route": spot.route, "at": spot.route_at, "to": spot.route_to}
    return out


def _context(
    page: Page,
    registry: StoreRegistry,
    found: WorldMap,
    user_id: str,
    focus: str = "",
    pin_for: str = "",
) -> MapContext:
    service = registry.world_maps
    candidates = _candidates(page, registry, found)
    shown = service.shown(user_id, found)
    counts = service.counts(found)
    layers = [
        LayerView(
            id=layer.id,
            name=layer.name,
            role=layer.role,
            visible=layer.visible,
            shown=shown.get(layer.id, layer.visible),
            locked=layer.locked,
            from_zoom=layer.from_zoom,
            count=counts.get(layer.id, 0),
            players=layer.players,
        )
        for layer in found.layers
    ]
    labels = [
        LabelView(
            id=x.id,
            layer=x.layer,
            x=x.x,
            y=x.y,
            text=x.text,
            style=x.style,
            size=service.size_of(found, x),
            angle=x.angle,
            curve=x.curve,
            look=look_json(x.look),
            locked=x.locked,
        )
        for x in found.labels
    ]
    frames = [
        FrameView(
            child.id,
            child.name,
            map_url(child.id),
            child.frame.x,
            child.frame.y,
            child.frame.width,
            child.frame.height,
        )
        for child in service.framed_on(found.id)
        if child.frame is not None and child.scope.world_id == found.scope.world_id
    ]
    routes = [_route_view(registry, found, r) for r in found.routes]
    party = _party(registry, found)
    return MapContext(
        routes=routes,
        party=party,
        travel=registry.feature(found.scope.world_id, "travel") and found.scale is not None,
        pins=_pins(page, registry, found),
        frames=frames,
        path=service.path(found),
        candidates=candidates,
        pin_for=next((c for c in candidates if f"{c.kind}:{c.id}" == pin_for), None),
        framable=service.frame_candidates(found),
        disagree=service.scales_disagree(found),
        focus=focus if any(p.id == focus for p in found.pins) else "",
        layers=layers,
        labels=labels,
        grid=grid_view(registry, found, shown),
        trail=trail_view(page, found, shown),
    )


def trail_view(page: Page, found: WorldMap, shown: dict[str, bool]) -> dict[str, Any] | None:
    """The party's trail as the viewer draws it: each journey's line and what it says
    (when, how far), and whether this user shows it; None while the party went nowhere
    on this map."""
    if not found.trail:
        return None
    world_id = found.scope.world_id
    legs = [
        {
            "points": leg.points,
            "text": page.t(
                "atlas.trail.leg",
                start=clock_label(page, leg.started, world_id),
                end=clock_label(page, leg.ended, world_id),
                distance=page.u.miles(leg.miles),
            ),
        }
        for leg in found.trail
    ]
    return {"legs": legs, "shown": shown.get(TRAIL, True), "players": found.trail_players}


def grid_view(
    registry: StoreRegistry, found: WorldMap, shown: dict[str, bool]
) -> dict[str, Any] | None:
    """The hex grid as the viewer draws it: how far a hex is across in the original's
    pixels, which way it stands, a hex's centre, whether this user shows it, and its
    line as the world's map style draws it (an empty colour: the theme's)."""
    across = registry.world_maps.hex_px(found)
    if across is None or found.grid is None:
        return None
    style = registry.map_styles.of(found.scope.world_id)
    return {
        "across": round(across, 3),
        "orientation": found.grid.orientation,
        "x": found.grid.x,
        "y": found.grid.y,
        "shown": shown.get(GRID, True),
        "color": style.grid_color,
        "opacity": style.grid_opacity,
        "width": style.grid_width,
    }


@router.get(f"{MAPS_URL}/{{map_id}}", response_class=HTMLResponse)
async def show_map(
    gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    map_id: str,
    saved: str = "",
    error: str = "",
    pin: str = "",
    pin_for: str = "",
    travelled: str = "",
    shared: str = "",
    hidden: str = "",
) -> HTMLResponse:
    """The map in its viewer, where the user left it, or at ``pin``; after a journey
    along one of its roads, how it went. ``pin_for`` (``kind:id``) opens it ready to pin
    that, from the page of the thing pinned."""
    found = registry.world_maps.with_layers(_map(registry, map_id).id, layer_names(page))
    world = registry.adventures.world(found.scope.world_id)
    ready = _start_tiles(registry, found)
    notes = (
        paravent_markdown(page, registry, Scope(world_id=world.id), found.notes).html
        if found.notes.strip()
        else None
    )
    known = ("atlas.error.", "travel.error.", "clock.error.", "journal.error.")
    message = page.t(error) if error.startswith(known) else None
    notice_text = page.t("atlas.saved") if saved else None
    if shared:
        notice_text = page.t("atlas.players.shared")
    elif hidden:
        notice_text = page.t("atlas.players.hidden")
    journey = registry.clock.of(world.id).journey if travelled else None
    if journey is not None and journey.map_id == found.id:
        notice_text = page.t(
            "atlas.route.travelled_stopped"
            if journey.check is not None
            else "atlas.route.travelled",
            miles=page.u.miles(journey.miles),
            hours=journey.hours,
        )
    return html(
        map_page(
            page,
            found,
            world,
            _adventure(registry, found),
            ready=ready,
            job=registry.world_maps.tiles.job(found.id),
            view=registry.world_maps.view(gm.user.id, found.id),
            around=_context(page, registry, found, gm.user.id, pin, pin_for),
            notes=notes,
            notice_text=notice_text,
            travel_choices=travel_choices(registry, world.id)
            if registry.feature(world.id, "travel")
            else None,
            error=message,
            recipients=registry.handouts.recipients(world.id),
            style=registry.map_styles.of(world.id),
        )
    )


@router.get(f"{MAPS_URL}/{{map_id}}/status", response_class=HTMLResponse)
async def map_status(
    _gm: GamemasterDep, page: PageDep, registry: RegistryDep, map_id: str
) -> Response:
    """How far the cutting got; once the tiles are there, the page reloads."""
    found = _map(registry, map_id)
    if _start_tiles(registry, found):
        return Response(headers={"HX-Refresh": "true"})
    return html(tiling_panel(page, found, registry.world_maps.tiles.job(found.id)))


_TILE_HEADERS = {"Cache-Control": "private, max-age=31536000, immutable"}


@router.get(f"{MAPS_URL}/{{map_id}}/tiles/{{z}}/{{x}}/{{y}}.webp")
async def map_tile(
    _gm: GamemasterDep, registry: RegistryDep, map_id: str, z: int, x: int, y: int
) -> Response:
    """One tile. Its address changes with the picture (``?d=``), so it is cached for
    good."""
    found = _map(registry, map_id)
    path = registry.world_maps.tiles.tile(found.id, found.digest, z, x, y)
    if path is None:
        _start_tiles(registry, found, retry=False)  # a cache gone since the page was made
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="image/webp", headers=_TILE_HEADERS)


@router.get(f"{MAPS_URL}/{{map_id}}/thumb")
async def map_thumb(_gm: GamemasterDep, registry: RegistryDep, map_id: str) -> Response:
    """A small picture of the map for lists: a large map's thumbnail, made with its
    tiles, a small one's picture itself."""
    found = _map(registry, map_id)
    if needs_tiles(found.width, found.height):
        path = registry.world_maps.tiles.thumb(found.id, found.digest)
        if path is None:
            # A list shown with the cache gone sets the cutting going, as opening would.
            _start_tiles(registry, found, retry=False)
            raise HTTPException(status_code=404)
        return FileResponse(path, media_type="image/webp")
    source = registry.world_maps.source(found)
    if source is None:
        raise HTTPException(status_code=404)
    return FileResponse(source)


@router.post(f"{MAPS_URL}/{{map_id}}/scale")
async def set_scale(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    way: Annotated[str, Form()] = "line",
    amount: Annotated[str, Form()] = "",
    unit: Annotated[str, Form()] = "mi",
    x1: Annotated[str, Form()] = "",
    y1: Annotated[str, Form()] = "",
    x2: Annotated[str, Form()] = "",
    y2: Annotated[str, Form()] = "",
) -> Response:
    """Give the map its scale; refused, back to the map saying why."""
    found = _map(registry, map_id)
    try:
        value = _number(amount)
        if value is None:
            raise MapError("atlas.error.amount")
        line: list[float] = []
        if way == "line":
            parsed = [_number(v) for v in (x1, y1, x2, y2)]
            line = [v for v in parsed if v is not None]
        registry.world_maps.set_scale(found.id, way=way, amount=value, unit=unit, line=line)
    except Translatable as exc:
        return redirect(f"{map_url(found.id)}?{urlencode({'error': exc.key})}")
    return redirect(f"{map_url(found.id)}?saved=1")


@router.post(f"{MAPS_URL}/{{map_id}}/scale/clear")
async def clear_scale(_gm: GamemasterDep, registry: RegistryDep, map_id: str) -> Response:
    """Take the map's scale away."""
    found = _map(registry, map_id)
    registry.world_maps.clear_scale(found.id)
    return redirect(map_url(found.id))


@router.post(f"{MAPS_URL}/{{map_id}}/grid")
async def set_grid(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    amount: Annotated[str, Form()] = "",
    unit: Annotated[str, Form()] = "mi",
    orientation: Annotated[str, Form()] = "flat",
    x: Annotated[str, Form()] = "",
    y: Annotated[str, Form()] = "",
) -> Response:
    """Lay a hex grid over the map, or change it; refused, back to the map saying why."""
    found = _map(registry, map_id)
    try:
        value = _number(amount)
        if value is None:
            raise MapError("atlas.error.amount")
        registry.world_maps.set_grid(
            found.id,
            amount=value,
            unit=unit,
            orientation=orientation,
            x=_number(x),
            y=_number(y),
        )
    except Translatable as exc:
        return redirect(f"{map_url(found.id)}?{urlencode({'error': exc.key})}")
    return redirect(f"{map_url(found.id)}?saved=1")


@router.post(f"{MAPS_URL}/{{map_id}}/grid/clear")
async def clear_grid(_gm: GamemasterDep, registry: RegistryDep, map_id: str) -> Response:
    """Take the hex grid away."""
    found = _map(registry, map_id)
    registry.world_maps.clear_grid(found.id)
    return redirect(map_url(found.id))


@router.post(f"{MAPS_URL}/{{map_id}}/players")
async def show_to_players(
    gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    shown: Annotated[str, Form()] = "",
) -> Response:
    """Show the map to the players of its world, or hide it from them."""
    found = _map(registry, map_id)
    user = gm.user
    registry.world_maps.set_players(
        found.id, shown == "1", by=user.username, by_name=user.display_name or user.username
    )
    return redirect(f"{map_url(found.id)}?{'shared' if shown == '1' else 'hidden'}=1")


def _picture(
    page: Page,
    registry: StoreRegistry,
    found: WorldMap,
    *,
    area: list[str],
    whole: str,
    layers: list[str],
    grid: str,
    for_players: bool = False,
    trail: str = "",
    party: str = "",
) -> bytes:
    """The map drawn as one picture (documentation/MAPS.md §9b): the part in view, or
    the whole; the roads, names and pins of the layers chosen; the grid if asked.
    ``for_players`` (a handout) leaves out every pin players may not read, whatever its
    layer: a hidden quest's name, a handout's, a session's; the party's ``trail`` only when
    the players see it. ``party`` draws where the party is."""
    source = registry.world_maps.source(found)
    if source is None:
        raise HTTPException(status_code=404)
    numbers = [_number(v) for v in area]
    box = None if whole or None in numbers else [v for v in numbers if v is not None]
    chosen = set(layers)
    seen = (
        {p.id for p in found.pins if registry.world_maps.players_see(found, p.kind, p.target)}
        if for_players
        else None
    )
    marks = [
        Mark(pin.x, pin.y, pin.label or pin.name, pin.kind)
        for pin in _pins(page, registry, found)
        if pin.layer in chosen and not pin.gone and (seen is None or pin.id in seen)
    ]
    across = registry.world_maps.hex_px(found)
    hexes = (
        Hexes(across, found.grid.orientation, found.grid.x, found.grid.y)
        if grid and across is not None and found.grid is not None
        else None
    )
    return render(
        source,
        registry.settings.map_max_pixels,
        area=area_of(found.width, found.height, box),
        marks=marks,
        labels=[
            x.model_copy(update={"size": registry.world_maps.size_of(found, x)})
            for x in found.labels
            if x.layer in chosen
        ],
        routes=[r for r in found.routes if r.layer in chosen],
        hexes=hexes,
        style=registry.map_styles.of(found.scope.world_id),
        trail=[leg.points for leg in found.trail]
        if trail and (found.trail_players or not for_players)
        else (),
        party=(found.party.x, found.party.y) if party and found.party is not None else None,
    )


def _picture_name(found: WorldMap) -> str:
    """The file a map's picture is called by: its name in plain letters."""
    stem = re.sub(r"[^A-Za-z0-9]+", "-", found.name).strip("-").lower() or "map"
    return f"{stem}.png"


@router.post(f"{MAPS_URL}/{{map_id}}/picture")
async def map_picture(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    map_id: str,
    area: Annotated[list[str] | None, Form()] = None,
    whole: Annotated[str, Form()] = "",
    layers: Annotated[list[str] | None, Form()] = None,
    grid: Annotated[str, Form()] = "",
    trail: Annotated[str, Form()] = "",
    party: Annotated[str, Form()] = "",
) -> Response:
    """The map drawn as one picture with what lies on the layers chosen, to download."""
    found = registry.world_maps.with_layers(_map(registry, map_id).id)
    data = await asyncio.to_thread(
        _picture,
        page,
        registry,
        found,
        area=area or [],
        whole=whole,
        layers=layers or [],
        grid=grid,
        trail=trail,
        party=party,
    )
    return Response(
        data,
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="{_picture_name(found)}"'},
    )


@router.post(f"{MAPS_URL}/{{map_id}}/handout")
async def map_handout(
    gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    map_id: str,
    area: Annotated[list[str] | None, Form()] = None,
    whole: Annotated[str, Form()] = "",
    layers: Annotated[list[str] | None, Form()] = None,
    grid: Annotated[str, Form()] = "",
    trail: Annotated[str, Form()] = "",
    party: Annotated[str, Form()] = "",
    title: Annotated[str, Form()] = "",
    characters: Annotated[list[str] | None, Form()] = None,
) -> Response:
    """The map drawn as one picture, handed to the characters ticked: a handout in their
    journal (documentation/JOURNAL.md), then the handout."""
    found = registry.world_maps.with_layers(_map(registry, map_id).id)
    data = await asyncio.to_thread(
        _picture,
        page,
        registry,
        found,
        area=area or [],
        whole=whole,
        layers=layers or [],
        grid=grid,
        trail=trail,
        party=party,
        for_players=True,
    )
    try:
        made = registry.handouts.share_picture(
            found.scope.world_id,
            data,
            _picture_name(found),
            title.strip() or found.name,
            characters or [],
            gm,
        )
    except Translatable as exc:
        return redirect(f"{map_url(found.id)}?{urlencode({'error': exc.key})}")
    return redirect(f"{handout_url(made.id)}?shared=1")


@router.post(f"{MAPS_URL}/{{map_id}}/view", status_code=204)
async def keep_view(
    gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    x: Annotated[float, Form()],
    y: Annotated[float, Form()],
    zoom: Annotated[float, Form()],
) -> Response:
    """Remember where the user left the map."""
    found = _map(registry, map_id)
    try:
        registry.world_maps.keep_view(gm.user.id, found.id, x, y, zoom)
    except MapError as exc:
        raise HTTPException(status_code=422) from exc
    return Response(status_code=204)


def _form(
    page: Page,
    registry: StoreRegistry,
    found: WorldMap,
    *,
    name: str | None = None,
    notes: str | None = None,
    error: str | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    return html(
        map_form_page(
            page,
            found,
            registry.adventures.world(found.scope.world_id),
            _adventure(registry, found),
            name=found.name if name is None else name,
            notes=found.notes if notes is None else notes,
            error=error,
        ),
        status_code=status_code,
    )


@router.get(f"{MAPS_URL}/{{map_id}}/edit", response_class=HTMLResponse)
async def edit_map(
    _gm: GamemasterDep, page: PageDep, registry: RegistryDep, map_id: str
) -> HTMLResponse:
    """The map's form."""
    return _form(page, registry, _map(registry, map_id))


@router.post(f"{MAPS_URL}/{{map_id}}/edit", response_class=HTMLResponse)
async def save_map(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    map_id: str,
    name: Annotated[str, Form()] = "",
    notes: Annotated[str, Form()] = "",
) -> Response:
    """Save the map's name and notes."""
    found = _map(registry, map_id)
    try:
        registry.world_maps.update(found.id, name=name, notes=notes)
    except Translatable as exc:
        return _form(
            page, registry, found, name=name, notes=notes, error=page.t.error(exc), status_code=422
        )
    return redirect(f"{map_url(found.id)}?saved=1")


@router.post(f"{MAPS_URL}/{{map_id}}/image", response_class=HTMLResponse)
async def replace_image(
    _gm: GamemasterDep,
    page: PageDep,
    registry: RegistryDep,
    map_id: str,
    picture: Annotated[UploadFile, File()],
) -> Response:
    """Another picture under the map."""
    found = _map(registry, map_id)
    try:
        await asyncio.to_thread(
            registry.world_maps.replace_image, found.id, picture.filename or "", picture.file
        )
    except Translatable as exc:
        return _form(page, registry, found, error=page.t.error(exc), status_code=422)
    return redirect(f"{map_url(found.id)}?saved=1")


@router.get(f"{MAPS_URL}/{{map_id}}/delete", response_class=HTMLResponse)
async def confirm_delete_map(
    _gm: GamemasterDep, page: PageDep, registry: RegistryDep, map_id: str
) -> HTMLResponse:
    """Ask first."""
    return html(map_delete_page(page, _map(registry, map_id)))


@router.post(f"{MAPS_URL}/{{map_id}}/delete")
async def delete_map(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    next: Annotated[str, Form()] = "",  # noqa: A002 — the form field's name
) -> Response:
    """Into the trash; back where it was asked from, with Undo."""
    found = registry.world_maps.delete(_map(registry, map_id).id)
    undo = registry.trash.entry_of("map", found.id) or ""
    if found.scope.adventure_id:
        fallback = f"{adventure_url(found.scope.adventure_id)}#maps"
    else:
        fallback = world_maps_url(found.scope.world_id)
    return redirect(back_with_undo(next, fallback, undo, gone=map_url(found.id)))


# -- pins (documentation/MAPS.md §6) -------------------------------------------------


@router.post(f"{MAPS_URL}/{{map_id}}/pins")
async def add_pin(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    x: Annotated[str, Form()] = "",
    y: Annotated[str, Form()] = "",
    choice: Annotated[str, Form()] = "",
    label: Annotated[str, Form()] = "",
    note: Annotated[str, Form()] = "",
    place_name: Annotated[str, Form()] = "",
    layer: Annotated[str, Form()] = "",
) -> Response:
    """A pin where the map was tapped: to something of the world (``kind:id``), to a new
    place made here (``new``), or a note; then the map, at it."""
    found = _map(registry, map_id)
    px, py = _number(x), _number(y)
    try:
        if px is None or py is None:
            raise MapError("atlas.error.view")
        if choice == "new":
            here = found.scope
            where = f"a:{here.adventure_id}" if here.adventure_id else f"w:{here.world_id}"
            place = registry.locations.create(place_name, where, here.world_id)
            kind, target = "place", place.id
        elif choice == "note":
            kind, target = "note", ""
        else:
            kind, _, target = choice.partition(":")
        made = registry.world_maps.add_pin(
            found.id, x=px, y=py, kind=kind, target=target, label=label, note=note, layer=layer
        )
    except Translatable as exc:
        return redirect(f"{map_url(found.id)}?{urlencode({'error': exc.key})}")
    return redirect(f"{map_url(found.id)}?{urlencode({'pin': made.id})}")


@router.get(f"{MAPS_URL}/{{map_id}}/pin-search", response_class=HTMLResponse)
async def pin_search(
    _gm: GamemasterDep, page: PageDep, registry: RegistryDep, map_id: str, q: str = ""
) -> HTMLResponse:
    """Entries of the world's books (and the table's homebrew) a pin may point at, for
    the pin dialog: a creature's lair, where an item lies, a deity's temple."""
    found = _map(registry, map_id)
    world = registry.adventures.world(found.scope.world_id)
    result = registry.search.search(q, world.source_set, term=page.t.terms())
    hits = [
        hit
        for group in result.groups
        for hit in group.hits
        if hit.row.url is None and not hit.row.adventure  # entries, not headings or maps
    ]
    hits.sort(key=lambda h: h.rank)
    return html(pin_entries(page, hits[:PIN_SEARCH_LIMIT], q))


@router.post(f"{MAPS_URL}/{{map_id}}/pins/{{pin_id}}/move", status_code=204)
async def move_pin(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    pin_id: str,
    x: Annotated[float, Form()],
    y: Annotated[float, Form()],
) -> Response:
    """A pin dragged to another spot."""
    try:
        registry.world_maps.move_pin(_map(registry, map_id).id, pin_id, x, y)
    except MapError as exc:
        raise HTTPException(status_code=422) from exc
    return Response(status_code=204)


@router.post(f"{MAPS_URL}/{{map_id}}/pins/{{pin_id}}", status_code=204)
async def edit_pin(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    pin_id: str,
    label: Annotated[str, Form()] = "",
    note: Annotated[str, Form()] = "",
    layer: Annotated[str, Form()] = "",
) -> Response:
    """A pin's own name, a note's text, its layer."""
    try:
        registry.world_maps.edit_pin(
            _map(registry, map_id).id, pin_id, label=label, note=note, layer=layer
        )
    except MapError as exc:
        raise HTTPException(status_code=422) from exc
    return Response(status_code=204)


@router.post(f"{MAPS_URL}/{{map_id}}/pins/{{pin_id}}/delete", status_code=204)
async def remove_pin(
    _gm: GamemasterDep, registry: RegistryDep, map_id: str, pin_id: str
) -> Response:
    """A pin taken off the map."""
    try:
        registry.world_maps.remove_pin(_map(registry, map_id).id, pin_id)
    except MapError as exc:
        raise HTTPException(status_code=404) from exc
    return Response(status_code=204)


# -- maps within maps -----------------------------------------------------------------


@router.post(f"{MAPS_URL}/{{map_id}}/frames")
async def add_frame(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    child: Annotated[str, Form()] = "",
    x1: Annotated[str, Form()] = "",
    y1: Annotated[str, Form()] = "",
    x2: Annotated[str, Form()] = "",
    y2: Annotated[str, Form()] = "",
) -> Response:
    """Lay ``child`` on this map, in the rectangle drawn."""
    found = _map(registry, map_id)
    corners = [_number(v) for v in (x1, y1, x2, y2)]
    try:
        if any(v is None for v in corners):
            raise MapError("atlas.error.frame_corners")
        registry.world_maps.set_frame(child, found.id, [v for v in corners if v is not None])
    except Translatable as exc:
        return redirect(f"{map_url(found.id)}?{urlencode({'error': exc.key})}")
    return redirect(f"{map_url(found.id)}?saved=1")


@router.post(f"{MAPS_URL}/{{map_id}}/frame/clear")
async def clear_frame(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    next: Annotated[str, Form()] = "",  # noqa: A002 — the form field's name
) -> Response:
    """Take a map off the map it lies on; back to ``next`` (the larger map)."""
    found = _map(registry, map_id)
    registry.world_maps.clear_frame(found.id)
    return redirect(safe_next(next) or map_url(found.id))


# -- layers and names (documentation/MAPS.md §7) -------------------------------------


def _back(found: WorldMap, error: Translatable | None = None) -> Response:
    if error is not None:
        return redirect(f"{map_url(found.id)}?{urlencode({'error': error.key})}#layers")
    return redirect(f"{map_url(found.id)}#layers")


@router.post(f"{MAPS_URL}/{{map_id}}/layers")
async def add_layer(
    _gm: GamemasterDep, registry: RegistryDep, map_id: str, name: Annotated[str, Form()] = ""
) -> Response:
    """A new layer on top."""
    found = _map(registry, map_id)
    try:
        registry.world_maps.add_layer(found.id, name)
    except Translatable as exc:
        return _back(found, exc)
    return _back(found)


@router.post(f"{MAPS_URL}/{{map_id}}/layers/{{layer_id}}")
async def edit_layer(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    layer_id: str,
    name: Annotated[str, Form()] = "",
    visible: Annotated[str, Form()] = "",
    locked: Annotated[str, Form()] = "",
    players: Annotated[str, Form()] = "",
) -> Response:
    """A layer's name, whether a newcomer sees it, whether it is locked, whether the
    players see it."""
    found = _map(registry, map_id)
    try:
        registry.world_maps.edit_layer(
            found.id,
            layer_id,
            name=name,
            visible=bool(visible),
            locked=bool(locked),
            players=bool(players),
        )
    except Translatable as exc:
        return _back(found, exc)
    return _back(found)


@router.post(f"{MAPS_URL}/{{map_id}}/layers/{{layer_id}}/lock", status_code=204)
async def lock_layer(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    layer_id: str,
    locked: Annotated[str, Form()] = "",
) -> Response:
    """Lock a layer or unlock it, from the panel."""
    try:
        registry.world_maps.lock_layer(_map(registry, map_id).id, layer_id, locked == "1")
    except MapError as exc:
        raise HTTPException(status_code=422) from exc
    return Response(status_code=204)


@router.post(f"{MAPS_URL}/{{map_id}}/lock", status_code=204)
async def lock_map(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    locked: Annotated[str, Form()] = "",
) -> Response:
    """Lock the whole map against dragging anything on it, or unlock it, from its toolbar."""
    registry.world_maps.lock_map(_map(registry, map_id).id, locked == "1")
    return Response(status_code=204)


@router.post(f"{MAPS_URL}/{{map_id}}/{{what}}/{{item_id}}/lock", status_code=204)
async def lock_item(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    what: Literal["pins", "labels", "routes"],
    item_id: str,
    locked: Annotated[str, Form()] = "",
) -> Response:
    """Lock a single pin, name or road against moving, or unlock it, from its card."""
    try:
        registry.world_maps.lock_item(
            _map(registry, map_id).id, what.removesuffix("s"), item_id, locked == "1"
        )
    except MapError as exc:
        raise HTTPException(status_code=422) from exc
    return Response(status_code=204)


@router.post(f"{MAPS_URL}/{{map_id}}/layers/{{layer_id}}/zoom")
async def layer_zoom(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    layer_id: str,
    zoom: Annotated[str, Form()] = "",
) -> Response:
    """Show a layer only from a zoom in (``zoom``), or always (empty)."""
    found = _map(registry, map_id)
    try:
        registry.world_maps.set_layer_zoom(found.id, layer_id, _number(zoom))
    except Translatable as exc:
        return _back(found, exc)
    return _back(found)


@router.post(f"{MAPS_URL}/{{map_id}}/layers/{{layer_id}}/move")
async def move_layer(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    layer_id: str,
    step: Annotated[int, Form()] = 1,
) -> Response:
    """A layer one up or down."""
    found = _map(registry, map_id)
    try:
        registry.world_maps.move_layer(found.id, layer_id, step)
    except Translatable as exc:
        return _back(found, exc)
    return _back(found)


@router.post(f"{MAPS_URL}/{{map_id}}/layers/{{layer_id}}/delete")
async def delete_layer(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    layer_id: str,
    contents: Annotated[str, Form()] = "",
) -> Response:
    """Delete a layer; what is on it moves to the layer ``contents`` names, or goes."""
    found = _map(registry, map_id)
    try:
        registry.world_maps.delete_layer(found.id, layer_id, contents)
    except Translatable as exc:
        return _back(found, exc)
    return _back(found)


@router.post(f"{MAPS_URL}/{{map_id}}/layers/{{layer_id}}/shown", status_code=204)
async def show_layer(
    gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    layer_id: str,
    shown: Annotated[str, Form()] = "",
) -> Response:
    """The user showed or hid a layer; remembered for them alone."""
    try:
        registry.world_maps.set_shown(gm.user.id, _map(registry, map_id).id, layer_id, shown == "1")
    except MapError as exc:
        raise HTTPException(status_code=422) from exc
    return Response(status_code=204)


@router.post(f"{MAPS_URL}/{{map_id}}/labels")
async def add_label(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    x: Annotated[str, Form()] = "",
    y: Annotated[str, Form()] = "",
    text: Annotated[str, Form()] = "",
    style: Annotated[str, Form()] = "settlement",
    size: Annotated[str, Form()] = "",
    angle: Annotated[str, Form()] = "0",
    layer: Annotated[str, Form()] = "",
) -> Response:
    """A name written where the map was tapped."""
    found = _map(registry, map_id)
    px, py, big = _number(x), _number(y), _number(size)
    try:
        if px is None or py is None:
            raise MapError("atlas.error.view")
        registry.world_maps.add_label(
            found.id,
            x=px,
            y=py,
            text=text,
            style=style,
            size=big,
            angle=_number(angle) or 0,
            layer=layer,
        )
    except Translatable as exc:
        return redirect(f"{map_url(found.id)}?{urlencode({'error': exc.key})}")
    return redirect(map_url(found.id))


@router.post(f"{MAPS_URL}/{{map_id}}/labels/{{label_id}}", status_code=204)
async def edit_label(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    label_id: str,
    text: Annotated[str, Form()] = "",
    style: Annotated[str, Form()] = "settlement",
    size: Annotated[float | None, Form()] = None,
    angle: Annotated[float, Form()] = 0,
    curve: Annotated[float | None, Form()] = None,
    layer: Annotated[str, Form()] = "",
    own: Annotated[str | None, Form()] = None,
    look_color: Annotated[str, Form()] = "",
    look_font: Annotated[str, Form()] = "body",
    look_bold: Annotated[str, Form()] = "",
    look_italic: Annotated[str, Form()] = "",
    look_caps: Annotated[str, Form()] = "",
    look_spacing: Annotated[float, Form()] = 0,
    look_scale: Annotated[float, Form()] = 1,
    look_opacity: Annotated[float, Form()] = 1,
) -> Response:
    """A name's words, style, size, turn, curve, layer or own look, from its card;
    ``own`` "1" writes it in the look sent, "0" in its style's, absent as it was."""
    look: NameLook | None | EllipsisType = ...
    try:
        if own == "1":
            look = NameLook(
                color=look_color.lower(),
                font=look_font,  # held to its choices by the model
                bold=look_bold == "1",
                italic=look_italic == "1",
                caps=look_caps == "1",
                spacing=look_spacing,
                scale=look_scale,
                opacity=look_opacity,
            )
        elif own == "0":
            look = None
        registry.world_maps.edit_label(
            _map(registry, map_id).id,
            label_id,
            text=text,
            style=style,
            size=size,
            angle=angle,
            curve=curve,
            layer=layer,
            look=look,
        )
    except (MapError, ValidationError) as exc:
        raise HTTPException(status_code=422) from exc
    return Response(status_code=204)


@router.post(f"{MAPS_URL}/{{map_id}}/labels/{{label_id}}/move", status_code=204)
async def move_label(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    label_id: str,
    x: Annotated[float, Form()],
    y: Annotated[float, Form()],
) -> Response:
    """A name dragged to another spot."""
    try:
        registry.world_maps.move_label(_map(registry, map_id).id, label_id, x, y)
    except MapError as exc:
        raise HTTPException(status_code=422) from exc
    return Response(status_code=204)


@router.post(f"{MAPS_URL}/{{map_id}}/labels/{{label_id}}/delete", status_code=204)
async def remove_label(
    _gm: GamemasterDep, registry: RegistryDep, map_id: str, label_id: str
) -> Response:
    """A name taken off the map."""
    try:
        registry.world_maps.remove_label(_map(registry, map_id).id, label_id)
    except MapError as exc:
        raise HTTPException(status_code=404) from exc
    return Response(status_code=204)


# -- roads and travel (documentation/MAPS.md §8) -------------------------------------


def _json_list(text: str) -> list[Any]:
    try:
        value = json.loads(text or "[]")
    except ValueError:
        return []
    return value if isinstance(value, list) else []


@router.post(f"{MAPS_URL}/{{map_id}}/routes")
async def add_route(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    name: Annotated[str, Form()] = "",
    kind: Annotated[str, Form()] = "road",
    points: Annotated[str, Form()] = "",
    terrains: Annotated[str, Form()] = "",
    difficult: Annotated[str, Form()] = "",
    layer: Annotated[str, Form()] = "",
) -> Response:
    """A road drawn on the map: its points and each segment's terrain (JSON lists)."""
    found = _map(registry, map_id)
    drawn = [
        (float(p[0]), float(p[1]))
        for p in _json_list(points)
        if isinstance(p, list) and len(p) == 2 and all(isinstance(v, int | float) for v in p)
    ]
    try:
        registry.world_maps.add_route(
            found.id,
            name=name,
            kind=kind,
            points=drawn,
            terrains=[str(t) for t in _json_list(terrains)],
            difficult=[bool(d) for d in _json_list(difficult)],
            layer=layer,
        )
    except Translatable as exc:
        return redirect(f"{map_url(found.id)}?{urlencode({'error': exc.key})}")
    return redirect(map_url(found.id))


@router.post(f"{MAPS_URL}/{{map_id}}/routes/{{route_id}}", status_code=204)
async def edit_route(
    request: Request,
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    route_id: str,
) -> Response:
    """A road's name, kind, layer, and each stretch's terrain (``terrain_<n>``) and
    difficulty (``difficult_<n>``), from its card."""
    form = await request.form()
    found = registry.world_maps.with_layers(_map(registry, map_id).id)
    route = next((r for r in found.routes if r.id == route_id), None)
    if route is None:
        raise HTTPException(status_code=404)
    stretches = [
        (str(form.get(f"terrain_{i}", st.terrain)), form.get(f"difficult_{i}") == "1")
        for i, st in enumerate(route.stretches)
    ]
    try:
        registry.world_maps.edit_route(
            found.id,
            route_id,
            name=str(form.get("name", route.name)),
            kind=str(form.get("kind", route.kind)),
            layer=str(form.get("layer", "")),
            stretches=stretches,
        )
    except MapError as exc:
        raise HTTPException(status_code=422) from exc
    return Response(status_code=204)


@router.post(f"{MAPS_URL}/{{map_id}}/routes/{{route_id}}/points/{{index}}/{{action}}")
async def route_point(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    route_id: str,
    index: int,
    action: str,
    x: Annotated[str, Form()] = "",
    y: Annotated[str, Form()] = "",
) -> Response:
    """One of a road's points: ``move`` it, ``split`` the road there into a new stretch,
    or ``delete`` it."""
    service = registry.world_maps
    found = _map(registry, map_id)
    try:
        if action == "move":
            px, py = _number(x), _number(y)
            if px is None or py is None:
                raise MapError("atlas.error.view")
            service.move_route_point(found.id, route_id, index, px, py)
        elif action == "split":
            service.split_route(found.id, route_id, index)
        elif action == "delete":
            service.remove_route_point(found.id, route_id, index)
        else:
            raise HTTPException(status_code=404)
    except MapError as exc:
        raise HTTPException(status_code=422) from exc
    return Response(status_code=204)


@router.post(f"{MAPS_URL}/{{map_id}}/routes/{{route_id}}/delete", status_code=204)
async def remove_route(
    _gm: GamemasterDep, registry: RegistryDep, map_id: str, route_id: str
) -> Response:
    """A road taken off the map."""
    try:
        registry.world_maps.remove_route(_map(registry, map_id).id, route_id)
    except MapError as exc:
        raise HTTPException(status_code=404) from exc
    return Response(status_code=204)


@router.post(f"{MAPS_URL}/{{map_id}}/travel")
async def travel_route(
    request: Request, gm: GamemasterDep, page: PageDep, registry: RegistryDep, map_id: str
) -> Response:
    """The party travels along a road, from one stop to another (miles along it), each
    stretch at its terrain's pace; the clock, rations and encounters run as on any road,
    and where the party stops is kept for the map."""
    form = await request.form()
    found = _map(registry, map_id)
    world_id = found.scope.world_id
    route = next((r for r in found.routes if r.id == str(form.get("route", ""))), None)
    start, end = _number(str(form.get("from", ""))), _number(str(form.get("to", "")))
    user = gm.user
    try:
        if not registry.feature(world_id, "travel"):
            raise MapError("clock.error.switched_off")
        if route is None or start is None or end is None:
            raise MapError("atlas.error.route_gone")
        abundance = travel_abundance(form)
        legs = [
            Leg(miles, registry.terrain(world_id, terrain, abundance), hard)
            for miles, terrain, hard in registry.world_maps.legs(found, route, start, end)
        ]
        journey, covered = registry.travel.travel_route(
            world_id,
            travel_plan(registry, world_id, form),
            legs,
            path=route.kind != "",
            rules=registry.rules_of(world_id),
            resolve=registry.monster_resolve(world_id),
            by=user.username,
            by_name=user.display_name or user.username,
            weather=registry.weather(world_id),
        )
    except Translatable as exc:
        return redirect(f"{map_url(found.id)}?{urlencode({'error': exc.key})}")
    at = start + covered if end >= start else start - covered
    kept = journey.model_copy(
        update={"map_id": found.id, "route_id": route.id, "route_at": round(at, 3),
                "route_to": end}
    )  # fmt: skip
    registry.clock.keep(world_id, kept)
    registry.world_maps.add_trail(
        found.id, route.id, start, at, started=journey.started, ended=journey.ended
    )
    registry.world_maps.party_on_route(found.id, route.id, at, end, at=journey.ended)
    return redirect(f"{map_url(found.id)}?travelled=1")


@router.post(f"{MAPS_URL}/{{map_id}}/party")
async def move_party(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    x: Annotated[str, Form()] = "",
    y: Annotated[str, Form()] = "",
    trail: Annotated[str, Form()] = "",
) -> Response:
    """Put the party where the map was tapped, off any road; with ``trail``, the way
    from where it was joins the party's trail."""
    found = _map(registry, map_id)
    px, py = _number(x), _number(y)
    if px is None or py is None:
        return redirect(f"{map_url(found.id)}?{urlencode({'error': 'atlas.error.view'})}")
    minute = registry.clock.of(found.scope.world_id).minute
    try:
        registry.world_maps.move_party(found.id, px, py, at=minute, trail=trail == "1")
    except Translatable as exc:
        return redirect(f"{map_url(found.id)}?{urlencode({'error': exc.key})}")
    return redirect(map_url(found.id))


@router.post(f"{MAPS_URL}/{{map_id}}/party/clear")
async def clear_party(_gm: GamemasterDep, registry: RegistryDep, map_id: str) -> Response:
    """Take the party off the map."""
    found = _map(registry, map_id)
    registry.world_maps.clear_party(found.id)
    return redirect(map_url(found.id))


@router.post(f"{MAPS_URL}/{{map_id}}/style")
async def save_style(
    request: Request, _gm: GamemasterDep, registry: RegistryDep, map_id: str
) -> Response:
    """The world's map style from its dialog (documentation/MAPS.md §7b): saved for
    every map of the world, or back to the defaults."""
    found = _map(registry, map_id)
    world_id = found.scope.world_id
    form = {k: str(v) for k, v in (await request.form()).items()}
    if form.get("action") == "reset":
        registry.map_styles.reset(world_id)
        return redirect(f"{map_url(found.id)}?saved=1")

    def coloured(name: str) -> str:
        return form.get(name, "") if form.get(f"{name}_on") else ""

    names = []
    index = 0
    while f"names-{index}-name" in form:
        prefix = f"names-{index}-"
        names.append(
            {
                "key": form.get(prefix + "key", ""),
                "name": form.get(prefix + "name", ""),
                "color": coloured(prefix + "color"),
                "font": form.get(prefix + "font", "body"),
                "bold": form.get(prefix + "bold"),
                "italic": form.get(prefix + "italic"),
                "caps": form.get(prefix + "caps"),
                "spacing": form.get(prefix + "spacing", "0"),
                "scale": form.get(prefix + "scale", "1"),
                "opacity": form.get(prefix + "opacity", "1"),
                "drop": form.get(prefix + "drop"),
            }
        )
        index += 1
    kinds = {
        kind: {"icon": form.get(f"kind-{kind}-icon", ""), "color": coloured(f"kind-{kind}-color")}
        for kind in PIN_KINDS
    }
    try:
        registry.map_styles.save(
            world_id,
            names=names,
            grid={
                "color": coloured("grid_color"),
                "opacity": form.get("grid_opacity", ""),
                "width": form.get("grid_width", ""),
            },
            pin_text={
                "color": coloured("pin_color"),
                "size": form.get("pin_size", ""),
                "bold": form.get("pin_bold"),
                "italic": form.get("pin_italic"),
            },
            kinds=kinds,
        )
    except Translatable as exc:
        return redirect(f"{map_url(found.id)}?{urlencode({'error': exc.key})}")
    return redirect(f"{map_url(found.id)}?saved=1")


@router.post(f"{MAPS_URL}/{{map_id}}/trail/clear")
async def clear_trail(_gm: GamemasterDep, registry: RegistryDep, map_id: str) -> Response:
    """Forget where the party went on the map."""
    found = _map(registry, map_id)
    registry.world_maps.clear_trail(found.id)
    return redirect(map_url(found.id))


@router.post(f"{MAPS_URL}/{{map_id}}/trail/players")
async def trail_players(
    _gm: GamemasterDep,
    registry: RegistryDep,
    map_id: str,
    shown: Annotated[str, Form()] = "",
) -> Response:
    """Show the party's trail to the players too, or keep it the gamemaster's."""
    found = _map(registry, map_id)
    registry.world_maps.set_trail_players(found.id, shown == "1")
    return redirect(map_url(found.id))


__all__ = ["router"]
