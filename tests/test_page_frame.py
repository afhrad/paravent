"""The frame every page shares (documentation/DESIGN.md §3): one header with the area and
the page's h1, the width by the kind of page, and one way to ask before deleting."""

from __future__ import annotations

import html
import re

from httpx import AsyncClient

from app.store.registry import StoreRegistry
from tests.conftest import requires_corpus
from tests.test_travel_downtime_shop import table

__all__ = ["table"]


def _h1s(page: str) -> list[str]:
    return re.findall(r"<h1[^>]*>(.*?)</h1>", page, re.S)


def _main_class(page: str) -> str:
    found = re.search(r'<main class="([^"]*)" id="main"', page)
    assert found is not None
    return found.group(1)


@requires_corpus
async def test_a_question_before_deleting(table: tuple[AsyncClient, StoreRegistry, str]) -> None:
    ac, registry, lyra = table
    world = registry.gamestate.characters.get(lyra).world_id or ""
    ilse = registry.npcs.create("Mother Ilse", f"w:{world}", world)
    page = html.unescape((await ac.get(f"/gm/npcs/{ilse.id}/delete")).text)
    # The question is the page's one title, under the area it lies in; a narrow column.
    assert len(_h1s(page)) == 1 and "Mother Ilse" in _h1s(page)[0]
    assert '<span class="eyebrow">World</span>' in page
    assert "shell-form" in _main_class(page)
    # One solid button that deletes, one Cancel, and no second way back above them.
    assert page.count('class="btn btn-destructive"') == 1 and "btn-dmg" not in page
    main = page[page.index('id="main"') : page.index("</main>")]
    assert main.count(">Cancel<") == 1 and 'class="backlink"' not in main


@requires_corpus
async def test_every_page_has_one_title_and_an_area(
    table: tuple[AsyncClient, StoreRegistry, str],
) -> None:
    ac, registry, lyra = table
    world = registry.gamestate.characters.get(lyra).world_id or ""
    for address in (
        "/gm",
        "/gm/characters",
        "/gm/encounters",
        "/gm/npcs",
        "/gm/quests",
        "/gm/factions",
        f"/gm/worlds/{world}/edit",
        "/gm/worlds/new",
        "/gm/players",
        "/log",
        "/search",
        "/help/between",
        f"/characters/{lyra}",
    ):
        page = html.unescape((await ac.get(address)).text)
        assert len(_h1s(page)) == 1, address
        # The role is never the area; the world's name is never a list's title.
        assert '<span class="eyebrow">Gamemaster</span>' not in page, address
    assert _h1s(html.unescape((await ac.get("/gm/quests")).text)) == ["Quests"]


@requires_corpus
async def test_the_width_follows_the_kind_of_page(
    table: tuple[AsyncClient, StoreRegistry, str],
) -> None:
    ac, registry, lyra = table
    world = registry.gamestate.characters.get(lyra).world_id or ""
    assert _main_class((await ac.get("/gm/npcs")).text) == "shell-main"
    for address in ("/log", "/search", "/help/between"):
        assert "shell-read" in _main_class((await ac.get(address)).text), address
    assert "shell-read" in _main_class((await ac.get(f"/gm/worlds/{world}/edit")).text)
    assert "shell-form" in _main_class((await ac.get("/gm/players/new")).text)
    # A help page's own "# Title" heads the page once, not twice.
    helped = (await ac.get("/help/between")).text
    assert _h1s(helped) == ["Between the fights"]


@requires_corpus
async def test_a_reference_entry_with_its_rail(
    table: tuple[AsyncClient, StoreRegistry, str],
) -> None:
    ac, _registry, _lyra = table
    page = (await ac.get("/ref/condition/PHB/Prone")).text
    main_at, rail_at = page.index('class="ref-main"'), page.index('class="ref-rail"')
    assert main_at < page.index('class="panel statblock') < rail_at
    assert page.index('class="panel ref-backlinks"') > rail_at


@requires_corpus
async def test_empty_lists_say_so_one_way(table: tuple[AsyncClient, StoreRegistry, str]) -> None:
    ac, _registry, _lyra = table
    quests = html.unescape((await ac.get("/gm/quests")).text)
    assert '<div class="empty">' in quests and "“New quest”" in quests
    links = html.unescape((await ac.get("/gm/world/links")).text)
    assert '<div class="empty">' in links and "leads somewhere" in links


@requires_corpus
async def test_a_long_chapter_pages_from_its_head_and_its_foot(
    table: tuple[AsyncClient, StoreRegistry, str],
) -> None:
    ac, _registry, _lyra = table
    chapter = (await ac.get("/books/PHB/11")).text
    # The way at the foot is the page's chapter navigation; the copy at its head is
    # the same links again, not a second landmark.
    assert re.findall(r'<nav class="(chapter-nav[^"]*)"', chapter) == ["chapter-nav"]
    assert '<div class="chapter-nav chapter-nav-head">' in chapter
    assert "toc-letter" in chapter
    assert "entry-list-columns" in chapter


@requires_corpus
async def test_the_keyboard_and_a_screen_reader_find_their_way(
    table: tuple[AsyncClient, StoreRegistry, str],
) -> None:
    ac, _registry, _lyra = table
    page = (await ac.get("/gm")).text
    # The first stop skips the bar; the log is named by its word, its count hidden.
    assert page.index('class="skip-link"') < page.index('class="topbar')
    assert 'href="#main"' in page and 'id="main"' in page
    log = page[page.index('class="btn btn-ghost shell-log"') :][:600]
    assert '<span class="sr-only">Log</span>' in log and 'aria-hidden="true"' in log
    # An empty result list is no listbox.
    empty = (await ac.get("/search")).text
    assert 'id="palette-results" class="results" role="listbox"' not in empty
