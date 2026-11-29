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
the unification in steps:

6. **One page header everywhere (M).** `page_head` gets `crumbs=`/`back=` and is used by
   every page: 33 screens have no h1 (sheet, players' fight view, log, search, help,
   settings, forms, every confirm). The eyebrow names the scope from a fixed list
   (World, Adventure, Character, Settings, Library, Help), never the role
   ("Gamemaster") and never swapped with the title (quests, factions, session put the
   world in the h1). The primary action always top right (the builders put it under the
   lede); one primary per view (table home has 9, `/gm/characters` 4 "Open").
7. **Width by kind of page, not by page (M).** Today 960 (190 screens), 1320, 820, 770,
   760, 630, 560: the left edge jumps between tabs of one menu. Three tokens: form/confirm
   640, reading 760 (help, journal, `/ref` prose, book text), work wide (lists, tables,
   tracker, sheet, wizard, editors, dashboards). A powerful desktop gets two columns where
   it pays: `/ref` with *Referenced by* and actions in a right rail from 1280 px, the
   book reader with its contents rail, the chapter editor with its preview beside it and
   a sticky save bar; long link lists (book chapters' spell lists) in CSS columns.
8. **One confirm page (S).** Centred card, the question as h1, the consequence, then a
   solid danger button and one Cancel (today Cancel twice, and `btn-dmg`, a pale pink
   fill, reads weaker than a normal button). Withdraw on a handout uses it too; one
   destructive style instead of `btn-dmg` / `btn-danger btn-ghost`.
9. **Touch sizes (S–M).** 790 of 7051 phone targets are under 32 px (spec: 44). A
   `pointer:coarse` rule lifts `.btn-sm`, `.btn-xs`, chips and dice chips to 44; HP
   buttons larger. Worst: glossary (162: a Save per row → one form, one sticky Save, as
   *Names to give*), tracker (99: Prev/Next/End `btn-sm`), `/screen` (47), translations
   (40), the X-card on `/safety` (a small button: make it big).
10. **Type scale and radii (M).** 35 rendered font sizes, 29 px values in the CSS, much of
    it 9–12.5 px under the 13 px minimum (source lines 11.5, JSON paths in the
    translation editor ~9). A scale of six steps as tokens; statblock prose 13.5
    (today 14.5), long prose 15 at ~68ch (today 14.5 across 820 px, ~110 characters a
    line). Radii 5/8/12 only (2, 3, 4, 6, 9 px in use). Every changing number mono
    tabular (sheet AC/speed tiles, wizard rail, ability modifiers are not).
11. **Shared components where screens grew their own (M–L).**
    - Empty states: `empty_state` everywhere (quests, factions, bastion, story,
      followers use bare text or a framed sentence), copy that matches ("add below"
      with the button above), a positive one for "nothing wrong" (`/gm/world/links`).
    - Section headings: two levels instead of three styles on one page (adventure page).
    - Forms: label above, help below, width from the type; buttons primary, secondary,
      Cancel; a styled file input (copy import, gm5 import, chapter edit), range sliders
      in the accent (`/gm/sounds` blue), selects that do not cut words (polymorph).
    - List rows: at most one action outside ⋯, the same facts on phone (chips vanish
      today on `/gm/characters`, adventures, player home).
    - Choice cards with border and selected state for the wizard (species, class, ability
      method look like loose text), as `/prepare` already has.
    - Stat, ability and HP tiles shared by sheet, tracker panel and wizard (three designs).
    - One pager for books and adventures (`.bk-pager`, `.chapter-nav`), at top and bottom.
    - One roll table: range column nowrap, die header always a chip, neutral striping.
    - Collapsible report panel (corpus page: empty padding under closed summaries).
    - One editable list (glossary, sounds, translation editors): stacks on a phone.
    - The log's rows without a roll lose the empty die box ("·"); same on the sheet.
12. **Colour used for meaning only (S).** Full health is a green bar (green = healing),
    "Hurt" amber (amber = condition), "Call for saves" violet, the corpus's pink *Note*,
    olive table stripes: neutral, accent or red when low instead.
13. **Phone shell (M).** One bottom bar per page (the sheet swaps its own tabs into the
    players' bar; the wizard stacks a summary strip over its footer, ~250 of 844 px), no
    scroll box inside the scrolling page (`/prepare`, tracker order), a page's primary
    action full width at the list's end (player home hides its h1 and *New character*),
    toolbars overflow into ⋯ (table home's seven buttons wrap), *What's new* folded to a
    line, `/ref` headers with the token beside the eyebrow (long titles wrap 2–4 lines),
    tables in a scroller (`/screen` clips its third column), the search's chips with a
    scroll cue.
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
