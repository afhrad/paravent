# The players' journal

**Scope:** what the gamemaster hands to the players — a letter, a note, a read-aloud text,
a picture — and where the players read it.

**Date:** 2026-11-05 · **Status:** built (`app/services/handouts.py`, `app/routes/journal.py`,
`app/ui/journal_pages.py`). Replaces the "Player journal: later" of ADVENTURES.md §1.

> **One sentence:** a share button on every box and picture of a chapter hands a frozen
> copy of it to the characters the gamemaster ticks; their players read it in the journal.

---

## 1. Decisions (the user's, 2026-11-04)

| Question | Decided |
| --- | --- |
| Who receives | **Characters** of the world. A player reads what any of their characters received |
| After an edit of the chapter | **A frozen copy**: players keep what was handed over; later edits and new secrets never reach them. Sharing again hands over the new text |
| What has a share button | **Every box** of a chapter's text but `[!secret]` (read-aloud, handout, sidebar, variant, quote …) and **every picture**. Not chosen: NPC and place cards, free messages, whole chapters |
| How players learn of it | **A live toast** and the journal, where it stays marked *new* until opened |

A message from the gamemaster is a box: write it as `> [!handout] Title` in the chapter
and share it.

## 2. Sharing

On a chapter's page (not in the editor's preview) each box but a secret and each picture
carries a send button (`share` in `MarkdownContext`). It opens `/gm/share`: the box or
picture as the players will read it, a title (the box's own, else empty), and the world's
characters in play, all ticked — drafts in the wizard and retired characters are not
offered. **Share** makes the handout and opens it, saying to whom it went.

A box is named by **its own lines** (`callout_key`), not by its position, so the same box
reads the same in a chapter's own text and in a book section's woven notes, and a box
moved in the text keeps its button. `callouts(text)` finds them with the same parser the
page renders with.

**The copy** (`Handout` in `library/handouts.json`):

- a box keeps its kind and its Markdown as it read then; a `[!secret]` nested in it is
  taken out;
- every picture the box shows is copied to `library/handouts/<id>/` and named there by
  its file name; a picture keeps its effects (`map.png|torn`, ADVENTURES.md §5.5);
- the characters it went to, who shared it, and the usernames that opened it.

**A published adventure's own text** (2026-11-05): in a chapter based on a book, its
read-aloud boxes, sidebars, variants and quotes carry the button too, and so do its
pictures, now shown from the 5eTools image folder when it holds them (a placeholder
otherwise, without a button). A book box is named by its id, else by its content
(`book_key`), and found in the section **as it reads in the gamemaster's language**; the
handout keeps that entry as 5eTools JSON (`Handout.entry`) and the players read it through
the entries renderer, in the world's books. A book picture is copied from the image folder.
**A book's maps** (2026-11-12, ADVENTURES.md §7): the maps listed on an adventure started
from a book each share from the chapter that shows them — the player version where the
book prints one (the map without its secrets), else the map.

**A map as a picture** (2026-11-27, MAPS.md §9b): a gamemaster's map drawn with the pins,
names and roads of the layers chosen, shared from the map's *Picture* dialog to the ticked
characters (`share_picture`); it belongs to no chapter.

**The toast**: sharing writes one log entry per character (`EntryKind.HANDOUT`, private,
the character as subject, the title as note), which the log's own rules pop up on that
player's screen and file in their log (PROTOCOL.md §6). A tap on that toast, or on the
entry's line in the log panel, opens the handout itself (`data-href` on the card), not the
panel (2026-11-23).

## 3. Reading

`/journal` — in a player's bottom bar and top bar as **Journal**, with the count of
unopened handouts on it (`Page.unread_handouts`, raised live by `protocol.js` as a handout's
toast arrives); on a phone page without the bottom bar (the sheet) as a letter button in
the top bar, beside the log (2026-11-23); for the gamemaster on
*Journal* in the top bar, the table's world (documentation/CURRENT-WORLD.md) — lists what the reader may read, newest first. A
player's list marks what they have not opened; the gamemaster's names who each went to.

`/journal/<id>` shows the handout as its players read it:

- in its world's books, and only with links a player may open (PLAYER-VIEW.md);
- **campaign links as plain words** (`plain` in `MarkdownContext`): an NPC, a place or a
  chapter the players have no page for is its name, never a link to the gamemaster's
  pages nor the "not found" mark; a card alone on its line shows nothing;
- its pictures from its own folder, `/journal/<id>/img/<name>`, readable by those who may
  read the handout, rendered with their effects (`?fx=`).

Opening it marks it read for that player. The gamemaster also sees to whom it went and who
opened it, can return to the chapter, and **withdraw** it: gone from every journal, its
pictures with it. Withdrawing asks first, as deleting does (2026-11-29, `GET
/journal/<id>/delete`).

**Party notes** (2026-11-15, `app/services/party_notes.py`): above the handouts, one
text per world the reader plays in (the gamemaster: every world), written together by
the world's players and the gamemaster (`library/party_notes.json`). A save carries the
version it was written over; one made over a newer text is refused, the writer's text
kept in the box and the saved one shown beside it.

## 4. Not built (yet)

- NPC and place cards, free messages and whole chapters (offered, not chosen).
- Changing a handout's recipients after sharing (withdraw and share again).
