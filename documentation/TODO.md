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

Proposed 2026-11-29 after the UI audit, built 2026-11-29 and 2026-11-30 (PROGRESS.md).
Nothing of it is left open.

Not chosen 2026-11-27: **explored hexes** (marking hexes of a grid explored, the players
seeing only those clear). The user said to ignore it.

## Known compromises

- **Accessibility, left after the axe pass of 2026-11-30:** the sheet's spell rows put
  their Cast and dice buttons inside the row's summary (nested controls); moving them out
  means laying a button group of varying width over a row that wraps on a phone. And some
  Markdown texts (help, chapters) skip a heading level; that is the text's, not the
  frame's. The glossary's first page after a start ranks the linked names once (~2 s).

- **The month's Claude budget can be overshot** by the requests already in flight: it is
  asked before each, and a run sends up to four drafting and three suggestion batches at
  once (about $0.64 of output each at most). A request that fails after tokens were billed
  is not counted. (Review of 2026-11-30.)
- **Map pins, from the same review, within the spec:** a character pin may point at a
  character of another world; the party's data names the road it stands on even when the
  road lies on a layer the players do not see (an id and numbers); a trail the players see
  traces the shape of a hidden road.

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
