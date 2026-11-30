# To do

The working list: corrections found and not yet made, the next steps proposed, and the
questions still open. Nothing is lost between sessions: whatever is proposed or found goes
in here, and leaves when it is built (into PROGRESS.md) or dropped. The longer backlog of
ideas, from the Dungeon Master's Guides and from reviews, is [IDEAS.md](IDEAS.md).
Sizes are rough — **S** a day's change, **M** a few, **L** a feature of its own.

## Next, agreed or recommended

Nothing agreed is waiting; see the proposals below.

## Proposed, not yet chosen

Paused 2026-11-22 while the user playtests; their findings come first.

Proposed 2026-11-27, after the party anywhere:

1. **A review pass over the day's map work (S–M).** Pins to every kind, *On the map*,
   the players' toast, the trail, the party, the finder and the budget were all built
   on one day; a read-through for bugs and leaks to players before playtesting them.
2. **The trail and the party in the map's picture (S).** *Picture* (download or handout,
   MAPS.md §9b) draws pins, names, roads and the grid, but not the trail or the party.
3. **The players' map on a phone (S).** The toolbar has grown (ruler, finder) and the
   layer panel has more rows; a pass at phone width over `/maps/<id>`.
4. **Claude and the party (S).** MCP tools to read where the party is and its trail, and
   to move it, so a drafted adventure can start the party somewhere.

Proposed 2026-11-29, after a UI audit of 215 screens (170 gamemaster, 45 player; every
screen crawled from the demo table, shot at 1440 and 390 px, measured, reviewed). No phone
screen scrolls sideways, no script errors. The bugs it found are fixed (PROGRESS.md);
the unification in steps (the frame, 6–8, built 2026-11-29: PROGRESS.md):

6. **Left over from the page frame (S).** The chapter editor's save as a sticky bar (it
   still sits above the Cover and Images panels). `.pv-page` (the players' fight view,
   640 px) and the sheet keep their own widths by design.
9. **Left over from the unification (S–M).** Built 2026-11-30 (PROGRESS.md): touch,
   type scale, colour, phone shell and most shared components. Still open:
   - one stat, ability and HP tile for the sheet, the tracker's panel and the wizard
     (three designs today);
   - one pager for books and adventures (`.bk-pager`, `.chapter-nav`);
   - the wizard's header (the world's name as its eyebrow, `cg-head`) onto `page_head`;
   - selects that cut their text (the polymorph rules, the encounter's chapter);
   - the translation editor's raw passage paths and placeholder English;
   - the sound library's row on a phone.
14. **Clean-up (S).** 136 CSS classes are named nowhere in the code; some are composed at
    runtime (`md-*`, `map-route-*`, `map-label-*`), the rest look dead (`cb-log-*`,
    `drawer*`, `m-tabs`, `masthead`, `nav-r1/2`). 30 breakpoints, near-twins among
    them (760/767, 1023/1024, 640/600): settle on 640, 1024, 1280.

Not chosen 2026-11-27: **explored hexes** (marking hexes of a grid explored, the players
seeing only those clear). The user said to ignore it.

## Known compromises

- **The Undo bar hides every other notice on its page** (`main:has(.undo-notice)`). Since
  a delete from a context menu returns to the page it was asked from (2026-11-21), that
  page's own notice, if it shows one, waits until the next load.
  Revisit if a delete ever lands on a page with a notice of its own.
- **Restore works in any world** since the Undo (2026-11-20); Check links still lists only
  the table's world's trash.
- **A trash entry's files outlive it by nothing**: both go after 30 days. Earlier backups
  keep them.
- **Commit 4f9f851** (What's new) lacks `app/news.json`, which came with the rebuild after
  it; that one commit alone fails its test. Pushed history, left as is.
