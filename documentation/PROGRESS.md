# Project Progress Scope

Status legend: **[x]** done · **[~]** partially done · **[ ]** not started

## Data foundation

- [x] **Two-root split** — `reference/` (read-only corpus) and `library/` (everything authored
      in Paravent). Replaced `compendium/` + `homebrew/` + `gamestate/`. Settings are now
      `PARAVENT_REFERENCE_DIR`, `PARAVENT_LIBRARY_DIR`, `PARAVENT_REFERENCE_CACHE_DIR`
      — TECHSTACK.md §3. `homebrew_dir`/`media_dir`/`i18n_dir` are derived from
      `library_dir`, so relocating the library moves everything inside it
- [x] **Reference root is write-protected** — `StoreRegistry.assert_reference_readonly()` runs
      on every `load()` and raises `ReferenceRootViolation` if a writable root lies inside the
      corpus; derived artefacts go to `reference-cache/`
- [x] **An unconfigured corpus is a reported state, not a crash** — `reference_dir` has no
      default, `Settings.reference_configured` says so, and startup logs how to fix it. A fresh
      checkout runs with homebrew only, as a data-neutral tool should
- [x] **Load the full corpus.** Every one of the corpus's 93 top-level keys is accounted for
      (2026-11-12): 89 read, four not content (`languageScript`'s fonts, `linkedLootTables`, the
      card maker's `reducedItemProperty`/`reducedItemType`), each named by the corpus check.
      47 categories + 19 fluff keys load — 21,981 entries
      (3,559 of them the specific magic items made from variants) from 186 files, plus
      6,725 fluff records (5eTools 2.41.0).
      **2.41.0** (2026-11-13): a new book with 13 classes of its own; some creatures
      write ability scores as text (`{"special": …}`), which the models now keep (`score_of`, a dash on the statblock with the text beneath);
      no new top-level keys, the same 8 dead references upstream.
      Its classes copy 2024 classes (`_copy` now resolved for classes too) and list
      the features they borrow under the class that prints them; the sheet, wizard and
      level-up find each feature by the owner its reference names
      (`app/services/class_refs.py`), and a class offers the subclasses of the class it
      takes them from (`includeSubclassesFrom`), a borrowed caster subclass with the spell
      list filed under its own class. The same reading gave the 2014
      subclasses filed under the 2024 classes (a 2024 barbarian's PHB Berserker) their
      features, which the sheet had left out: an empty source in a reference is the PHB.
      **A class's own spells** (2026-11-13): those a class record grants (the 2024 paladin's
      Divine Smite and Find Steed, a ranger's Hunter's Mark) are always prepared on the
      sheet, uncounted, and one cast without a slot once a day is a resource Cast spends;
      the wizard no longer offers them to prepare (`granted_spells.always_prepared`) and
      names them on its spell step as "Always prepared", with the class or subclass;
      level-up leaves them out of a 2024 bard's, sorcerer's or warlock's new spells.
      **Wild Shape** (2026-11-14, `app/services/wild_shape.py`): a druid's forms on
      the sheet's Actions tab — any beast of the world's books the level allows (CR,
      swimming, flying; the Circle of the Moon's higher CR), a 2024 druid's known forms
      chosen there; taking one spends a use (a resource; 2024: one back on a short rest)
      and shows its statblock, rolling into the character's log, with its AC and speed;
      a 2024 form gives temporary HP (the Moon's AC 13 + WIS), a 2014 form has its own
      hit points that take damage first, the rest carrying over. The form shows on
      the party card, the tracker's row and its character panel, and by name alone on
      the players' fight view; in the tracker the druid fights with the beast's
      attacks, rolled like a monster's. A form casts no spells (refused, and marked on
      the sheet and in the tracker), but for Beast Spells from level 18 (2014: no
      material component; 2024: none with a price or consumed) and the 2024 Circle of
      the Moon's circle spells.
      **Polymorph and True Polymorph** (2026-11-15, `app/services/polymorph.py`, COMBAT.md
      §3): a character or a monster turned into a creature the world's books allow (no
      stronger than the target, a beast for Polymorph), from the tracker's ⋯ menu or the
      caster's sheet; it fights as the shape (statblock, attacks, AC), with the shape's own
      hit points (2014) or temporary ones (2024), and ends with the caster's concentration;
      one that ends by itself ends the caster's concentration too. **Concentration**
      (2026-11-15): a character at 0 HP or under an incapacitating condition (Incapacitated,
      Paralyzed, Petrified, Stunned, Unconscious) loses it, logged; so does a monster
      stunned in the tracker. **Shapechange** (2026-11-15) through the same shapes, for
      its caster alone and still casting; a player sees their own character's shape hit
      points on the fight view. **Summoned creatures** (2026-11-15,
      `app/services/summons.py`): Summon Beast and the other summoning spells put their
      creature into the caster's fight, scaled to the slot from the corpus's text (AC, HP,
      attacks, damage, DCs, attack count), gone with the concentration.
      Phased in TECHSTACK.md §6b:
  - [x] **Phase 1 complete.** `class` (30), `subclass` (315), `classFeature` (677),
        `subclassFeature` (1,397), `legendaryGroup` (171), both `generated/` lookups, and
        all **5,984 fluff records** across 19 categories. Every count matches the raw
        files; 0 validation errors, 0 unresolved copies throughout
  - [x] Phase 2 — psionics, vehicles, facilities, charoptions, cults/boons, magic variants and
        the rest of the item model, encounter tables, loot tables, names/life, decks,
        creature-builder sources, the `cr` table. **Magic variants done 2026-10-19**
        (`app/store/magicvariants.py`): the 214 generic variants load as `magicvariant`
        (book, rarity and text lifted out of `inherits`), and make **3,469 specific items**
        at load (~0.2 s) — "+1 Longsword", "Flame Tongue Greatsword", "Mithral Plate
        Armor" — by their `requires`/`excludes`/`inherits` rules: name prefix/suffix,
        rarity, attunement, bonuses, `{=…}` placeholders filled, `valueExpression` prices.
        A variant applies to base items of its own edition (one with none takes its book's;
        a variant from neither rules set makes each name once, from the 2014 base). The
        generic's `reprintedAs` is pointed at the specific reprint, so a world resolves
        "+1 Longsword" to its own printing. An item the books print under the same name
        and source is kept as printed. Searchable, on reference pages, in treasure, and on
        the sheet: the +1 counts in attack, damage and AC. **Treasure tables
        and rolling done 2026-10-19** (`app/store/loot.py`, `app/services/treasure_roll.py`):
        the DMG's individual and hoard tables, gems, art objects and magic item tables of
        both editions, plus the item groups. A treasure's page rolls individual treasure
        or a hoard for a CR on the world's tables (2024 when declared, else 2014, or as
        chosen) and adds it — coins, items in the world's books — to edit before handing
        out; a fight's summary opens a new treasure ready to roll at its highest CR. Rows
        that offer a choice resolve: one of a list, of a generic variant's items, of an
        item group, or 2024's "a rare item" via a rolled theme. Every item of 1,600 hoards
        per edition resolves. **Treasure preferences and trade goods** (2026-11-25): a
        hoard's "rare item" drawn from the themes ticked on the roll form (arcana,
        armaments, implements, relics), a fight's treasure ticking its creatures'
        preferences (the 2024 Monster Manual's `treasure`); the 2024 guide's trade goods
        added to a treasure by the pound or the head. **Random-encounter
        tables done 2026-10-19** (`app/store/encounter_tables.py`,
        `app/services/encounter_roll.py`): the 42 environments of `encounters.json`. The
        builder rolls the environment's table for the party's level (the world's books
        listed first); the row's prose is read for creatures — one of its " or "
        alternatives, each `{@creature}` with the number or `{@dice}` written before it —
        which replace the plan and are rated at once; the row heads the notes, and
        creatures outside the world's books are named there, not invented. A row with no
        creatures is an event. **NPC generator** (2026-10-19, `app/store/npc_tables.py`,
        `app/services/npc_gen.py`): `names.json` by ancestry, gender and culture, the 2024
        guide's name styles, the guides' "Detailed NPCs" tables (2024 where it has them,
        else 2014, each row naming its book) and `life.json`'s trinkets; every part
        rerolls alone, the ticked ones become the name and notes, with a humanoid
        statblock from the world's books. **Creature builder** (2026-10-19,
        `app/store/creature_tables.py`, `app/services/creature_builder.py`,
        `/gm/creatures`): `msbcr.json`, `monsterfeatures.json` and
        `makebrew-creature.json`. A design (`library/creatures.json`) starts blank —
        AC, hit dice, Strength and a slam sized so it plays at its CR (all but CR 0) —
        or from a printed creature, whose numbers are linked to its scores
        (`{@hit <$to_hit__str$>}`, the corpus's own placeholders) where they match, so
        a new CR scales them. The CR it plays at is worked out by the guide's method
        (effective HP and AC, damage per round read from the actions, features by
        5eTools's expressions in a small evaluator, never `eval`); "Fit to CR" sets AC
        and hit dice. Publishing writes every design to
        `library/homebrew/bestiary/bestiary-paravent.json` as source `Homebrew` and
        reloads, adding Homebrew to the books of each design's world. **The item builder**
        (2026-11-25, `app/services/item_builder.py`, `/gm/items`, `library/item_designs.json`):
        magic items of the table's own, blank or from a printed magic item ("Make my own
        from this" on its page); only what the sheet applies typed — attack/damage, AC,
        save, spell attack and DC, check bonuses, resistances, immunities and
        vulnerabilities, ability scores set or raised (attuned), charges with what restores
        them, spells cast at will or for charges — the rest its text; a weapon, armour,
        shield, ammunition or staff on a base item of the world's books; priced by its
        rarity in the world's guide unless set; published to `homebrew/items/
        items-paravent.json` (items are now also read from `items/items-*.json`), Homebrew
        added to its world's books. Claude drafts them over MCP (`create_item`,
        `update_item`), accepted in the builder. The sheet now also counts worn items'
        ability scores (Gauntlets of Ogre Power, an Ioun stone's +2 up to 20), printed
        ones too; Claude's revisions of an accepted item (`start_item_revision`).
        **The spell builder** (2026-11-25, `app/services/spell_builder.py`, `/gm/spells`): spells
        blank or from a printed one, typed as Cast uses them — header, effect (save or
        attack with damage, or healing; a cantrip's growth, a slot's upcast) — with the
        effect's sentence and "at higher levels" written in the world's language, and the
        classes whose lists it joins (homebrew `generated/gendata-spell-source-lookup.json`,
        which the lookups now merge across roots); healing typed in the record (`healing`),
        read by the sheet before the English words. **The background builder** (2026-11-25,
        `app/services/background_builder.py`, `/gm/backgrounds`): skills, tools and languages
        fixed or of choice, equipment and gold, a 2014 feature or the 2024 abilities and
        origin feat, offered by the wizard (backgrounds are now also read from
        `backgrounds/backgrounds-*.json`); a skill choice from a list ("one of Arcana,
        Nature, Religion"). Both drafted by Claude over MCP, and revised like items
        (`start_spell_revision`, `start_background_revision`; one shared
        `app/services/design_revisions.py`). Reference pages name backgrounds, feats,
        species, classes, options, deities, languages, traps, hazards, diseases and gifts
        by their kind instead of "Rule". **A review of the builders** (2026-11-25): a
        world's item, spell and background designs travel with its export and duplicate
        (the table's own of a name kept, a revision copy left behind); deleting a design
        takes its open revision along; the library check reads what each design names
        (base item, spells, classes, feat, equipment, what it began from — creature
        designs too); an ability raise needs attunement, as the sheet applies it; homebrew
        items, spells and backgrounds read as the table's own, with no "not translated"
        note. **Settled 2026-11-25:** an encounter's notes read above its plan; an
        unidentified weapon's or armour's plain bonus counts, unnamed
        (`identify.quiet_bonuses`); Game Master 5e townsfolk come in as plain NPCs with the
        book creature they name, or the design their fight made; item, spell and
        background designs copy and move to another world like creature designs; in a
        world without training rules the gamemaster sets a training's days; a player ends
        only a shape their own character cast; the sheet's buttons share one form (102
        buttons, 35 forms left), their values in their address. Each world reads only its own
        designs: they publish under its own source (TECHSTACK.md §3), and a moved design keeps
        its name. **Over MCP**
        (2026-11-11, MCP.md §10): Claude drafts
        creatures from a description, a world's setting and a CR (`create_creature`,
        `update_creature`), spells and equipment from the world's books; a draft is
        published only once the gamemaster accepts it. A picture by web address
        (`image_url`) or uploaded in the builder, shown in fights' Details. Claude's creature
        fights in its draft adventures, rated from its statblock, and is accepted with it. **Revisions** (2026-11-12): a draft copy of an accepted creature, written back onto it when the gamemaster accepts it. **Its ready-made texts translated** (2026-11-12, TRANSLATION.md §6 note): traits, actions and monster features as a translatable "book", placeholders held like tags; Claude adds them by name over MCP (`ready_made`). **The long tail**
        (2026-10-19): `psionic` (52), `vehicle` (39), `vehicleUpgrade` (31), `facility`
        (53), `charoption` (44), `cult` (30), `boon` (12), `deck` (34) and `card` (711)
        load as categories — every count matches the files, 0 errors. Searchable (vehicles
        and decks with items, psionics and character options with options, facilities,
        cults and boons with the world), linked from their tags, and each with its own
        block on the reference page: a vehicle's hull, capacity, pace and parts (helm,
        stations, weapons with their attacks), a facility's prerequisite, space, hirelings
        and orders, a cult's goal and signature spells, a discipline's psi modes.
        **Cards are keyed with their deck**: 32 `(name, source)` pairs repeat, and
        `{@card Sun|Deck of Many Things}` names the deck in slot 2 (like `{@deity}`'s
        pantheon). A card has no page: the tag resolves its deck through the world's
        books and links to the card on the deck's page, whose preview shows the card; a
        deck lists its cards, the 13-card variant drawing from the full deck. What a card
        mentions counts for its deck in the backlinks. **Item groups and the books' tables**
        (2026-10-26): `itemGroup` (108, "Artisan's Tools", "Ioun Stone") loads as a
        category that `{@item}` resolves to, its page listing its items in the world's
        books; `generated/gendata-tables.json` adds the 2,234 tables printed in books and
        adventures to `table` (which had 13, and rendered them empty), each page showing
        the table and linking to the heading it sits under in the rulebook chapter, its
        preview the first rows. The corpus check's dead references fell from 91 to 25,
        the rest typos upstream. **The rest of the item model** (2026-10-26):
        `itemEntry` — 122 items' text is a `{#itemEntry Absorbing Tattoo|TCE}` reference
        to shared text with gaps (`{{item.detail1}}`, `{{getFullImmRes item.resist}}`),
        expanded at load from the item or what a variant hands down
        (`app/store/item_entries.py`); `itemProperty` (26) and `itemType` (67) as
        categories keyed by their **abbreviation** (`v|xphb`), which is what items,
        `{@itemProperty}` tags (273), `reprintedAs` and `_copy` name — `ref_name` on the
        model, used by the name index and supersession; the page shows the name. An item
        prints its properties through their own templates ("Versatile (1d10)",
        "Ammunition (Range 150/600 ft.; Arrow)"), each linked, its type linked where the
        type has rules text; the sheet links its attacks' properties (and the Lance's
        `{"uid": "2H|XPHB", "note": …}` is no longer lost). **`lifeClass` and
        `lifeBackground`** (2026-10-26): the wizard's Details step rolls a backstory on
        them (CHARGEN-WIZARD.md §8 step 7). **`itemTypeAdditionalEntries`** (2026-11-12):
        Xanathar's text on gaming sets and musical instruments, shown on the type's page
        and its items' as "More from XGE" where the world has the book. **`encounterShape`** (2026-11-12): the five
        shapes (Boss, Boss with Minions, Duo, Trio, Horde) drive the builder's **Build a
        fight** (`app/services/encounter_gen.py`): a difficulty, a shape (or any) and a
        habitat (or anywhere) give a fight from the world's books — named people left
        out — filled group by group to its share of the XP and rated by the builder's
        own arithmetic, the best of sixty tries kept; it replaces the plan and heads the
        notes. Phase 2 is complete
  - [x] Phase 3 — `book/` and `adventure/` long-form text + the bookref indices, then the
        long tail. **Rulebooks done 2026-10-19** (`PublishedBooks` in
        `app/store/published.py`, read on demand like adventures): `/books` (the world's
        books by group, in the navigation for gamemaster and players), a book's contents,
        a chapter with its headings by depth, anchors and a contents list (folded on a
        phone). Search finds every heading of every book (15,336, the bodies read once,
        ~0.2 s), linking to its anchor; the page and the search share one heading rule.
        Book chapters refer in the backlink index too. **The reference screens** (2026-10-19,
        `ReferenceScreens`): `/screen` shows 5eTools's DM screen and the players' quick
        reference (`generated/bookref-*.json`, made from the 2014 books — a 2024-only
        world is told so) on one page each, with a section list; linked from the Books
        page and as "Rules" from the combat tracker; kept out of search and backlinks,
        whose sections only repeat the books. Wide tables in book text scroll in their
        box on a phone. **The long tail** (2026-11-12): `recipe` (316, the cookbooks)
        and `crochetPattern` (20) as categories with their tags, search and pages — a
        recipe's ingredients with their amounts written in ("1½ teaspoons"), equipment,
        instructions and cook's notes; a pattern's yarn, hooks, notions, gauge and steps
        — their text translatable, the amounts held like tags. `converterSample` is the
        sample text of 5eTools's converter page, not content: the corpus check files it
        with the demo files
        **The last of it** (2026-11-12): `tableGroup` (22, tables printed together under one
        name, such as the DMG's "Treasure Hoard: Challenge 0—4"), the 14 rules 5eTools cuts
        out of book sections (`generated/gendata-variantrules.json`, "Weapon Mastery
        Properties"), and `legendaryGroupTemplate`: a legendary shadow dragon keeps its own
        kind's lair actions and gains the shadow dragon's. **Subrace links** resolve by the
        name 5eTools composes ("Elf (Wood)", "Race (Region; Line)"). The corpus check's
        dead references fell from 112 (296 uses) to 8 (13), all upstream:
        a race the data lacks, typos, and two links into the wrong book
        **Maps** (2026-11-12, `generated/gendata-maps.json`, ADVENTURES.md §7): the 1,302 maps
        of the adventures and rulebooks, by chapter, on an adventure started from a book and
        a rulebook's contents, each leading to where it sits, with its player version; a
        map's numbered areas link to their text, in rulebook chapters too (2026-11-14);
        rulebook chapters show their pictures;
        search finds them by title, leading to the world's chapter at the map.
        For reading, not play
- [x] **Corpus check** — 2026-10-26, `app/services/corpus_check.py`: `python -m app.cli
      corpus check` (`--references`, `--strict`, `--json`; exit 1 on an error) and
      `/gm/corpus` under the settings gear, run in the background, with the 5eTools version
      from `changelog.json`. Files, keys, validation with file and error path, counts per
      category, fluff/lookups/tables/book bodies, tags; changes since the last check
      (TECHSTACK.md §8 note). Found and fixed: monster templates never applied (208
      creatures), and a malformed file crashing the fluff and lookup loads
      **The library against a release** (2026-11-02, `app/services/library_check.py`,
      TECHSTACK.md §8 note): translations, glossary, declared books, records and every
      campaign text's links, each finding linking to where it is mended; since 2026-11-16
      also quest rewards, followers and sidekick classes, factions' renown tables,
      bastion facilities, shop shelves, the spells on scrolls and a clock's calendar. **Moving a
      translation** (2026-11-02): `/gm/translations` lists those whose entry is gone, the
      likely new one filled in, and Move re-points them, passages unchanged
- [x] **Exclude `foundry-*.json`** from indexing — VTT payloads, not content; they are the sole
      cause of all 676 phantom `item`/`spell` duplicate keys. Filtered in `is_vtt_payload`,
      one rule covering every category present and future
- [x] **Composite keys where `(name, source)` is not unique** — `Subclass`, `ClassFeature` and
      `SubclassFeature` define their own `key`; `key_of` uses it. **Also fixed the `_copy`
      index**, which keyed on `(name, source)` and so read a cross-class copy as a cycle —
      the Artificer's Alchemist (classSource EFA) copying the one with classSource TCE.
      That silently dropped 199 records. `composite_key()` now carries the discriminators
  - [x] Book/adventure index and body files do not share a keyspace: neither is a
        compendium category; `PublishedBooks` and `PublishedAdventures` key the index by
        id and read each body on demand (`app/store/published.py`)
- [x] **`app/store/reference.py`** — the bare-name candidate index, built on every load
      alongside the compendium's exact keyspace. 8,239 distinct names; the composite-key
      feature categories are deliberately excluded (see §6c "two traps")
- [x] **Source-set resolver** (documentation/TECHSTACK.md §6c) — four steps: explicit source →
      filter by the declared set → drop `reprintedAs`-superseded candidates → one survivor, the
      "not in your books" state, or a declaration-order tiebreak flagged `AMBIGUOUS`.
      **Correction:** the earlier "resolves 100%" claim held only for spells/creatures/items.
      Measuring every category found a residue the corpus leaves unlinked — 136 names under a
      2014 set, mostly deities and legendary groups. An entry is always returned, so there are
      no dead links; the gap surfaces as a choice
- [x] **`SourceSet` on `World`** (+ optional `Adventure.source_set` override and
      `effective_source_set()`) — empty means "everything imported", so a fresh install works
      unconfigured. `identity` is the order-independent cache key downstream of resolution;
      `editions` derives the rule edition from the declared books rather than a separate flag
- [x] **Supersession must be visible, not silent** — `Resolution.alternatives` carries the
      declared printings supersession set aside; since 2026-10-21
      `ReferenceService.other_printings` offers them: "PHB version" in the preview, "Also in
      your books: PHB" on the reference page, and "Your world uses: XPHB" on a set-aside one
- [x] **Backlink index** — 2026-10-19, `app/services/backlinks.py`: every entity tag in
      every loaded entry, filed under the entry that contains it (a creature's spellcasting
      counts for that creature), built once per load in ~0.7 s, lazily; a page's question
      takes ~1 ms. Resolved per world when asked (TECHSTACK.md §6c): a bare
      `{@spell fireball}` counts for the printing the world resolves it to, a tag naming its
      book for that book; owners outside the world's books are left out; with no world, a
      bare name counts for every printing. The reference page lists "Referenced by", grouped
      by kind (long groups fold), and — for the gamemaster only — "In your campaign":
      chapters and NPC/treasure notes by their tags, NPC statblocks, treasure items and
      encounter monsters by their references, read live
- [x] **Fluff join** — `app/store/fluff.py`. A parallel keyspace reached through
      `fluff.for_entry(category, model)`, not a searchable category. Keys are discovered by
      the `<thing>Fluff` convention, so a new book needs no code change. 1,310 of 5,984
      records are `_copy` shells, resolved within the fluff keyspace.
      **`subclassFluff` needs `className`/`classSource`** — a subclass name does not say
      whose subclass, and a two-part key joined 0 of 148 records while reporting success.
      Orphan fluff (253 monster, 153 item, 81 race) is **reported, not pruned**: some
      records describe creature groups with no statblock, some are `_copy` parents
- [x] **`generated/` lookups** — `app/store/lookups.py`. Spell-list membership is read from
      **both** `class` and `classVariant`: 119 of 936 records carry only the latter (Tasha's
      adding Mind Sliver to Sorcerer/Warlock/Wizard), so reading `class` alone emptied their
      class lists. `include_variants=False` serves a table that has not adopted the expanded
      lists, and `variant_sources()` says which book added a spell
- [x] **Section model** — the `data` arrays inside book/adventure files. **Adventures done**
      (`app/store/published.py`): read on demand, a typed view over the corpus's own dicts with
      an id index, used by published-adventure chapters. Books (`book/book-*.json`) read the
      same way since 2026-10-19 (`PublishedBooks`), by position: their ids are not unique.
      Both 5eTools layouts are read, the old bare `data` and 2.39's wrapped `bookData`/
      `adventureData` (TECHSTACK.md §8 note)

## Framework Development

- [x] **Base UI stack** — htpy `document()`/`app_shell()` in `app/ui/layout.py`, served with the
      design reference's token CSS (`static/css/`) rather than a Tailwind/DaisyUI build, which
      would need Node (decision recorded under TECHSTACK.md's stack table). Light/System/Dark
      toggle, inlined Lucide sprite with `icon()` raising on unknown names (`app/ui/icons.py`).
      The PWA (2026-10-19): `/manifest.webmanifest` (standalone, start `/`), the icon suite
      in `static/icons/` (favicon, apple-touch-icon 180, 192/512 and a maskable 512), the
      root icon paths iOS asks for, all public before login. No service worker: no offline
      mode, as decided (TECHSTACK.md §7).
      **The top bar remembers where you were** (2026-10-21, `app/ui/nav.py`): each item
      covers a section (Worlds includes its adventures, chapters, NPCs and treasure) and
      links back to the last page read there, its root while you are inside it. A cookie
      written by `NavMemoryMiddleware` from full-page GETs: only pages that loaded, never
      an edit/delete/new step, a 4xx forgets it. Arriving through the nav also restores
      the page's scroll position, and of boxes that scroll on their own such as the
      tracker's order (`data-scroll-keep`; `ui.js`, per tab);
      an address a page changes in place (the tracker's selected combatant, `?sel=`) is
      remembered from the next HTMX request's `HX-Current-URL`.
      **Logging in again carries on where you left off** (2026-10-25,
      `app/services/places.py`): the same memory is kept per user on the server
      (`library/places.json`) with the last page read and each character sheet's tab,
      phone view and spell filter. Login (without a `next`) and `/`, where the
      installed app starts, return to that page, on any device; scroll positions are
      kept in localStorage and restored on that return. A write to `places.json` alone
      reloads only itself, not every collection and tracker
      **A settings gear** (2026-10-21) between search and the user menu, the gamemaster's
      only: pages that set the game up rather than run it. Players moved there from the bar,
      the glossary from the user menu
      **The player on a phone** (2026-10-25): one compact top row — the logo alone (back to the
      characters), search, the user menu — and a bottom bar with the sections; the home page is the
      running fight and the list, its heading left out. The sheet and the wizard keep their own bottom bars.
      **The user menu, simplified** (2026-10-25): one row of icon switches — DE / EN
      (the units follow), sun / moon (no "System": until chosen the device's setting
      shows), dice sounds on / off — then "New character" (moved from the player's bar),
      the creature builder for the gamemaster, log out. **The sheet's dice log** sits in the top bar
      (2026-10-25), in reach from every view: on a phone it opens the log view (the
      bottom bar keeps four), wider it jumps to the log in the right-hand column
- [x] **The log (Protokoll)** — documentation/PROTOCOL.md, designed 2026-10-25 with the
      user's decisions: one append-only log per world (`library/protocol/<world>.jsonl`),
      entries as facts with the dice, the advantage and its reasons, every bonus by source,
      visibility (public / private / gm; monster rolls result only), scope (world,
      adventure, chapter, fight, or global); newest on top; reached from a top-bar button
      on every page, toasts that dismiss themselves; the character and combat logs
      become views of it. Five steps (§9). **Step 1 built 2026-10-25**: the entry, the
      append-only store (`app/store/protocol.py`), bonus sources on the sheet's numbers,
      and the sheet's and the tracker's writes — beside the old logs. **Step 2 built
      2026-10-25**: a log button with a badge in every top bar opens the panel (side on
      wide screens, a sheet from the bottom on a phone): entries newest first with the
      result in a box, the dice and every bonus by source, ADV/DIS with its reasons,
      dividers by round, fight and session, filters (All / Me / This fight / This
      character / Monsters), older pages, live over one stream; read-side visibility
      enforced (players: results only for monsters, no DC/AC, no bookkeeping); dice
      chips on reference pages rolled on the server and logged privately. **Step 3
      built 2026-10-25**: a "Private" switch on the sheet for rolls, the gamemaster's
      chips behind the screen, and Reveal in the panel for anything the players read
      less of (hidden, private, a monster's numbers, a DC). **Step 4 built
      2026-10-25**: toasts — at most three, newest on top, gone after about six
      seconds or by ✕, a tap opens the panel; "mine / all / off" per account in the
      user menu. **Step 5, first half, built 2026-10-25**: the sheet's dice log and the
      tracker's fold read the log; the recap too, uncapped; the old logs are copied in on
      start. **Step 5, second half, built 2026-10-25**: the old `log` fields left the
      character and combat formats; the fight's open attacks and save effects are its
      `pending`, a sheet roll in a fight belongs to the fight, initiative from the sheet,
      players' saves, dice sounds and the party card read the log
- [x] JSON Database handling (CRUD) service — `app/store/jsonfile.py`, `app/store/gamestate.py`
- [x] Generate datamodel (Pydantic) for all 5eTools JSON files — `app/models/`: 43 lossless
      models for the 47 compendium categories (21,981 entries, 0 failures), fluff joined onto
      its entry, and typed readers for the books, adventures, treasure, encounter, name and
      creature-builder files. Every top-level key of the corpus is read or named as not
      content by the corpus check (2026-11-12)
- [x] **Browse and search across the whole reference set** — `app/services/search.py`, one
      ranked query over 24 categories in six groups (spells, bestiary, items, character options,
      rules, world), the best-matching group first; 1–15 ms warm. Scoped to the world's books
      with one printing per entry, the same rule as the resolver; what that hides is counted
      and "search all imported books" shows every printing. Features, subclasses and legendary
      groups are not searched — their names repeat and they are reached through their parent
  - [x] **The ⌘K palette** (DESIGN.md §4) — `app/ui/palette.py`, `static/js/palette.js`. A
        native `<dialog>` on every signed-in page, opened by ⌘K/Ctrl+K, `/` or the bar's
        search field; results follow typing, ↑↓ and ↵ navigate, category chips narrow. Full
        screen on a phone. `GET /search` serves the fragment (`partial=1`) and the same form as
        a page, which is also what works without JavaScript. Scoped to the page's world: the
        sheet, the reference page and the filtered party view pass theirs
  - [x] The "add a monster to this encounter" picker — the same endpoint: `pick=<encounter
        id>` searches `group=bestiary` in the world's books; `pick=<treasure id>` items
- [x] **Normalized projections** — `app/store/projections.py`. `cr` (string, four dict shapes,
      `"Unknown"`, absent), `type` (string, dict, `{"choose": …}`, tags as strings or objects),
      `size`, `environment`, AC, HP, spell level/school/concentration/ritual, item kind/rarity.
      Built once per load, 0.19 s; the reference page now reads CR and type through them too
- [x] **Typed filter API over the projections** — `app/store/query.py`:
      `compendium.monsters().cr_between(3, 7).of_type("dragon").in_books(world.source_set)`,
      plus spells and items. Immutable, lazy, mypy-checked; `in_books` applies the resolver's
      source-set + supersession rule to browsing. Deliberately **not** a string query language
- [x] **Tooltip preview endpoint** — `GET /ref/{category}/{source}/{name}/preview`, per-type
      projections (DESIGN.md §7). The world travels in `?world=`, so the client cache, keyed by
      URL, is keyed by the source set too — never by the name alone
- [x] **Search pop-ups** — 2026-10-26: the ⌘K search as a pop-up that inserts instead of
      opens, in every Markdown editor (ADVENTURES.md §5.6) — the world's books and its own
      NPCs, encounters, treasure and chapters, each result inserting its tag, as short as
      the world allows, with words selected before keeping as its label. The picker
      variant (monsters into an encounter or fight, items into a treasure) was already there.
      **The drop-down while typing** (`{@creature gob`) and **folded
      references** (`{@spell Fireball}` alone on a line, opening to the whole entry) —
      ADVENTURES.md §5.4, §5.6. The drop-down also lists the kinds before a name (`{@`,
      `> [!`) and creates
      an NPC, encounter or treasure named in the text where it is written. **The chapter
      check** beside the preview: references that lead nowhere (with the nearest names),
      missing NPCs/encounters/treasure (create), empty encounters, unknown blocks, missing
      images, unclosed blocks, each with its line (ADVENTURES.md §5.7). **Images dropped
      or pasted** into the editor are stored and written at the cursor (§5.5). **A toolbar**,
      full-width writing, and a preview that follows the cursor (§5.6). **One syntax, `{@…}`**
      (2026-10-26, §5.4): a tag alone on its line is the object — the encounter, NPC,
      treasure or party card, a reference folded open — and `{@character}` names a
      player character; the `:::` embeds are rewritten as such tags on start. **⌘Z undoes every
      insertion**, and **a save from an older text is refused** with both texts shown,
      in chapters, adventures and NPC and treasure notes; ⌘B/⌘I, list and link buttons;
      a `{@character}` card stays live (§5.4, §5.6). **Obsidian's Markdown** (2026-10-26,
      §5.3): its callouts with their aliases, folded with `-`/`+`; `[[#Heading]]` and
      `[[Chapter#Heading]]` links; `![[map.png|300]]` images found by name in the world;
      a newline is a line break; the check names unknown callouts, headings that are not
      there and missing images
- [x] **Login, sessions and roles** — `app/services/auth.py`, `app/routes/auth.py`. bcrypt
      hashing (passlib dropped: unmaintained, broken on bcrypt 5), JWT in an HttpOnly cookie
      naming a server-side `Session` record so logout is real, role guards as dependencies
      (`GamemasterDep`, `PlayerDep`) that return 403 rather than hiding buttons. First run
      opens `/setup` to create the gamemaster, then closes. `python -m app.cli user add|list|passwd`
      manages accounts until the gamemaster screen can
- [x] **Role screens** — `/gm` and `/play`, routed to by role from `/` and after login (or
      to the page last read). `/play` lists the player's own characters and the running
      fight; `/gm` is the gamemaster's table below
  - [x] **The gamemaster's table** at `/gm` — a live party overview: one card per character
        with HP, AC, initiative, passive Perception, spell DC, speed, conditions,
        concentration, inspiration, death saves, slots and the last roll, each card swapped
        the moment its character changes (one SSE stream for the whole party, measured
        ~0.05–0.1 s from a player's button or a hand edit). Filterable by world.
        **The gamemaster acts on the cards**: damage, healing, temporary HP and a conditions
        menu, through the same rules as the sheet (temp HP first, concentration saves, death
        saves); the log names the gamemaster; the player's sheet follows in ~0.3 s
  - [x] **Worlds with declared books** at `/gm/worlds` — create, edit, delete; books picked
        from what the corpus actually holds, titled from `books.json`/`adventures.json`,
        grouped core / supplements / settings / adventures, 2024 books marked. Characters
        are placed in a world from the character list; their references then resolve
        against its books (TECHSTACK.md §6c). **Superseded 2026-11-19 by the current world**
        (next entry): characters belong to no world, and worlds are made, chosen, set up
        and deleted from the world menu
  - [x] **The current world** (2026-11-19, documentation/CURRENT-WORLD.md): the gamemaster
        selects one world for the whole table from a world menu at the left of the top bar
        (choose, **New world**, **World settings** as a dialog with the world form, names,
        Claude's instructions, delete), and everything plays in it. The Worlds item is gone;
        the top bar links the world's Adventures, NPCs, Places, Treasure, Encounters,
        Combat, Quests, Factions, Journal and Sessions, by width as words, icons or under
        **More** (`/gm/adventures`, `/gm/npcs`, … showing the current world). A page of
        another world says so, with **Switch**. The party view, encounters, quests,
        factions, the session page, the journal and the clock show the table's world, their
        pickers gone. **Characters belong to no world**: the character store serves each in
        the table's world and never writes one, so every character is in the party and uses
        the world's books; a new character is made in it. Open pages (a player's phone, another
        screen) learn of a switch at once and offer to reload (2026-11-20). **A world to
        take along** (2026-11-20, `app/services/world_transfer.py`): Export world as one
        zip, Import world from one (here or at another table, every id given anew, the play
        so far optional), Duplicate world for a second group Claude's tools: `list_worlds`
        marks the current world, an empty `world_id` means it. **One piece into another world** (2026-11-22, `app/services/world_copy.py`,
        CURRENT-WORLD.md §9c): Copy to world… and Move to world… for an adventure (its
        chapters, pictures and what is placed in it), an NPC, place, treasure, encounter,
        quest, faction or creature design, with new ids and links rewritten; what its texts
        name comes along unless the target has it by name; a name the target has takes
        " (2)"; the target's missing books are listed first; a move deletes into the trash.
        **Several at once** from a list's Select…, and **as a file** for another table
        (`*.paravent-pieces.zip`), read in with Import into this world in the world menu.
        **From Game Master 5e** (2026-11-21, `app/services/gm5_import.py`, CURRENT-WORLD.md
        §9b): a campaign of a backup becomes a new world, its creatures and items matched in
        the books chosen, home-made creatures as designs begun from the book creature in their
        name, scenes as chapters with their fights
  - [x] **What a player may read** (2026-11-03, documentation/PLAYER-VIEW.md,
        `app/services/player_view.py`): per world the books players may read ("Players" on
        each book of the world form; the handbooks and supplements by default), only player
        material in them (no creatures, magic items, traps, GM tables), and whatever their
        character has. Held on the server: reference pages and previews 404, links to the
        rest are plain text, search leaves it out, `/books` lists only player books, the DM
        screen is the gamemaster's. The gamemaster's "View as player" shows a page as a
        player reads it
  - [x] **The players' journal** (2026-11-05, documentation/JOURNAL.md): a send button on
        every box but a secret and every picture of a chapter hands a frozen copy to the
        characters ticked (pictures copied with their effects); a private log entry per
        character pops up as a toast, a tap on it opening the handout; `/journal` lists a
        player's handouts, new until opened, counted on its links and on a letter button
        in the sheet's top bar on a phone (2026-11-23), and the gamemaster's with recipients, who opened them, and Withdraw
        **The books' own boxes and pictures** too, in chapters of a published adventure,
        the pictures now shown from the image folder (2026-11-05). **Party notes**
        (2026-11-15, `app/services/party_notes.py`): one shared text per world on the
        journal, written by its players and the gamemaster, a stale save refused with
        both texts shown
  - [x] **Checks outside a fight** (2026-11-15, `app/services/checks.py`): "Call for a
        check" on the party view asks the ticked characters for a skill, an ability check
        or a save, with a DC the players don't see and optionally as a group check (half
        must succeed); the call shows on each asked sheet, any roll of that check there
        answers it, and the totals arrive live with ✓/✗. "Roll secretly" rolls it at once
        with each sheet's numbers, private to the gamemaster
  - [x] **Sharing out treasure** (2026-11-15, `TreasureService.share`): each item to a
        character or kept, the coins split evenly among the ticked (the remainder stays);
        it lands in the files through the play rules' `receive`, stacks joined, logged
        for the players
  - [x] **Safety tools** (2026-11-15, `app/services/safety.py`, `/safety`): per world the
        lines and veils the gamemaster keeps, players' anonymous suggestions to take or
        drop, and the X-card on the player's sheet and fight view, which tells only the
        gamemaster, always as a toast, with no name in the log
        **Session zero** (2026-11-25, `TableSafety`): on the same page, the 2024 guide's
        Game Expectations sheet and "Setting the Stage" — the gamemaster's theme and
        flavor, potentially sensitive elements, starting location and key events, house
        rules (the world's optional rules named beneath), how the party came together
        (the guide's five ways, linked) and the starting level; each player's sheet
        (fine / soft / hard per element, anything else to avoid, hopes, concerns) kept
        under an HMAC token of their name, changeable, never named; everyone reads the
        sheets gathered (limits counted per element, the rest sorted), and the
        gamemaster takes a limited element as a line or a veil
  - [x] **Bastions** (2026-11-15, `app/services/bastions.py`): from level 5 a character's
        special facilities of the world's books up to its level (2/4/5/6 by level), an
        order each for the next turn, and the gamemaster's bastion turn into the log;
        basic facilities, defenders and events are left to the table
  - [x] **The world's clock** (2026-11-15, `app/services/clock.py`): per world a day and
        time in the game (Day 1, 08:00 to start) on the party view, moved on by ten
        minutes to a day, any span with a reason, set outright, or a party's short (1 h)
        or long rest (8 h) that rests every character of the world; a fight adds its
        rounds when it ends. Against it run timers: a torch, candle, lamp or lantern lit
        on the sheet (a torch burns away, a lantern a flask of oil), a spell cast with a
        duration of a minute or more (a concentration spell ends with it, one dropped
        early goes quietly), and the gamemaster's own reminders; each runs out in the
        log. The sheet shows the time and its own timers, to put out early. A bastion
        turn falls due seven days after the last
  - [x] **Travel** (2026-11-15, `app/services/travel.py`): from the party view's clock,
        hours or travelling days of eight hours at a slow, normal or fast pace (2, 3 or 4
        miles an hour, half in difficult terrain), through one of the world's
        random-encounter tables, with up to three checks a day (a d20 of 18 or more);
        a check that comes up stops the party there, its table rolled for the party's
        level, and the gamemaster makes it an encounter in one press. Each travelling
        evening every character eats a day's rations from the pack; one without goes
        hungry, and hunger brings exhaustion by the world's rules (2014: after 3 + CON
        days; 2024: from the fifth day), which the night's long rest does not take away.
        The journey stays on the panel and goes into the log. **More of the road**
        (2026-11-15): water (enough, half or none: 2014 a DC 15 Constitution save on half,
        2024 a level only below half), the weather rolled each day on the world's guide
        (`app/services/book_tables.py` reads the books' small tables), mounted (twice the
        distance in each day's first hour) or aboard a ship of the world's books at its
        speed, around the clock if crewed in shifts, a check at night that wakes the party,
        and a day left partway carried into the next stretch, so supper comes at its end
  - [x] **Downtime** (2026-11-15, `app/services/downtime.py`): the gamemaster grants the
        party days (the clock moves on after a long rest); each character spends them on
        its downtime page on crafting an item the shop sells (materials half its price,
        5 gp of progress a day under the 2014 rules, a day per 10 GP under the 2024
        rules; the item lands in the pack), training in a language or tool (250 days at
        1 gp a day, then known), research (1 gp a day), recuperating (three days, then a
        DC 15 Constitution save is rolled), working or anything else. **By the books**
        (2026-11-15): crafting needs proficiency with the tool the world's tools list for
        the item (`app/services/crafting.py`, read from the 2024 tools' "Craft:" lists; an
        item none lists is the gamemaster's call); training follows *Xanathar's Guide*
        where the world has it (10 workweeks less INT, 25 gp a week), else the 2014
        handbook, and in a 2024-only world the gamemaster's days; scribing a spell scroll
        by the world's Spell Scroll Costs table. **The book's activities**
        (`app/services/activities.py`): carousing, crime, gambling, pit fighting,
        religious service, research, work, selling and buying magic items, each a
        workweek resolved at once, the checks rolled on the sheet into its log, the
        result read from the book's table, coins won or lost, complications rolled; what
        a buyer finds or a seller is offered waits to be taken
  - [x] **A shop during play** (2026-11-15, `app/services/shop.py`): the gamemaster opens
        a named shop for the world's characters or those ticked, at a share of the list
        price and buying back at another; the sheet shows it while open, and the shop
        page sells the wizard's mundane gear of the world's books and buys back what the
        books price, paid from the purse with change (`app/services/coins.py`), logged.
        The sheet's own action route can no longer hand out goods or coins. **Magic items
        on the shelf** (2026-11-15): put there by name, rolled by rarity from the world's
        books, or from a treasure's items, at their rarity's value by the world's guide
        (halved for a consumable, a scroll twice its scribing cost), with a count or no
        end of them. **On a phone** (2026-11-22) the shelves wait for a shelf, a search or
        **All** (each chip counting its wares), the rows stacked compactly; on a wider
        screen every ware shows, a row each
  - [x] **Bastions, the rest** (2026-11-15): basic facilities with their space, Bastion
        Defenders on a roster, and the Maintain order, whose turn rolls the 2024
        guide's Bastion Events table from the corpus and shows the event's text; an
        attack rolls 6d6 and loses a defender per 1, and with none left shuts a special
        facility for the next turn. **Orders that yield** (2026-11-15,
        `app/services/bastion_orders.py`): each facility's options are read from its text
        — a Barrack's four defenders up to its room, a Gaming Hall's d100 winnings, a
        Garden's harvest by type, a Menagerie's creatures at their price, the Armory's
        cost, a Smithy's or Workshop's craft by its tools (a long one arriving on a later
        turn) — and carried out on the turn; what the text leaves to the table is shown
        as such. Basic facilities past the first two are paid and built in the guide's
        time, and enlarged a step the same way. **Every event carried out** (2026-11-16,
        `app/services/bastion_events.py`): visitors, refugees and guests pay or join, lost
        hirelings shut a facility, treasure rolls an art object or a magic item of the
        world's books; a bribe, an opportunity, a request for aid and a magical discovery
        wait for the player's decision. **A Workshop's tools** (2026-11-16): the six kinds of Artisan's Tools it
        is equipped with, chosen from its text's list, decide what it crafts
  - [x] **Lifestyle, hunger's hold and tool checks** (2026-11-16): each character keeps a
        lifestyle on its sheet's gear (`app/services/lifestyle.py`), and every day the
        world's clock passes off the road charges it from the purse (the 2014 handbook's
        table, or under the 2024 rules an inn stay and three meals of that quality),
        what the purse lacks logged as owed. Exhaustion from hunger or thirst stays
        through rests until the character has eaten or drunk its fill
        (`hunger_levels`, `thirst_levels`). A tool check (`kind=tool`) rolls with the
        tool's proficiency in the roll: crime's thieves' tools, work with a tool
  - [x] **Chases** (2026-11-16, `app/services/chase.py`): from the party view, the
        world's characters and creatures of its books as quarry and pursuers, initiative,
        the distance, free Dashes (3 + CON) and the DC 10 Constitution roll past them,
        the complication die on the guide's urban or wilderness table falling on the
        next participant, and the quarry's Stealth against the pursuers' passive
        Perception at the end of each round. **On the runners' sheets** (2026-11-16): a
        character in the chase sees the round, the distance, whose turn it is, its
        Dashes and the complication on it, and on its own turn Dashes and ends it there;
        a complication reads in the reader's language where the table is translated
  - [x] **Traps and hazards in play** (2026-11-16, `app/services/traps.py`): "Spring it"
        beside a trap or hazard in a chapter or on its page reads its save or attack,
        damage, half on a save and conditions from the text (a 2024 trap scaled by its
        *At Higher Levels* table to the party's level), rolls the saves on the ticked
        characters' sheets and applies the damage with their defences; its Perception
        or Investigation checks are called for in one press. 73 of the corpus's 110
        traps and hazards spring by themselves (Xanathar's effect and countermeasures
        fields read, and shown on their pages; damage with no save; darts counted per
        hit; a spotting DC written as prose); since 2026-11-16 76, with a trap that
        works as a spell (its save and damage from the spell) and a check that fails
        into a condition; the rest are the table's. **The players
        roll the saves** (2026-11-16) if the gamemaster says so: a check call naming the
        trap on each sheet, the DC hidden, the totals coming in on the form, sprung with
        them (whoever has not rolled is rolled for)
  - [x] **A calendar per world** (2026-11-16, `app/services/calendar.py`): the setting
        calendars the world's books print (five, each read from its own table)
        on the clock panel; with one chosen and today's date set, every clock label
        reads a date ("14 Mirtul 1492 DR"), holidays by name, with the season, which
        also turns the weather's rain or snow; a leap day the calendar marks every fourth year
  - [x] **Contacts and favours** (2026-11-16, `app/services/contacts.py`): carousing's
        allies and enemies, religious service's favours and the rivals behind the book's
        starred complications become a character's contacts on its downtime page, named,
        noted and called on there; anyone else written down by hand
  - [x] **Factions and renown** (2026-11-16, `app/services/factions.py`, `/gm/factions`):
        a world's factions by hand, from a book's renown table (its rewards by score)
        or the 2014 guide's example factions (titles by renown); the gamemaster raises
        or lowers each character's renown, logged; the character's downtime page shows
        its renown, title and the rewards reached; a contact may belong to a faction
  - [x] **The session page** (2026-11-16, `app/services/play_session.py`,
        `/gm/session`): before play, the last session's note, the date and timers,
        bastion turns due, lifestyle owed since last time, unnamed contacts, downtime
        days to spend and whatever is still open; started and ended there, the end
        writing the day's session note from its fights' recap and what the log says
        happened since the start (time, miles, encounters, chases, traps, contacts,
        lifestyle)
  - [x] **Quests** (2026-11-16, `app/services/quests.py`, `/gm/quests`): who gave a
        quest (anyone, or a faction it serves), its text and steps, who is on it, and
        its reward — XP each, gold shared out, items to the characters picked, renown
        with the faction; players read the quests shown to them in their journal;
        marking one done hands the reward out through the play rules, once; failed or
        taken up again; on the session page and in its note
  - [x] **Marks of prestige** (2026-11-25, `app/services/prestige.py`, `library/marks.json`):
        the guides' titles, parcels of land, strongholds (2024: fortifications), medals,
        letters of recommendation, special favors and rights, and training, granted by the
        gamemaster on a character's Story page with who granted it and what it allows, the
        kind linked to its heading in the world's guide; told in the log, the Story's
        moments and the session note. A favor is called in once (by its player too), a mark
        taken back by the gamemaster. A quest may carry one as its reward, granted to each
        character on it when done (from its giver), also through Claude's quest tools
  - [x] **Milestone levelling** (2026-11-16): a world's switch; no XP is awarded after
        fights or quests, nor shown on the sheet
  - [x] **Roll as a settlement** (2026-11-21, `app/services/settlement_gen.py`,
        ADVENTURES.md §4): a place's size and the guide's settlement tables — government,
        leader, relations, trait, fame, calamity, tavern, shops — read from the world's books
        by caption, each part rerolled alone, the ticked ones kept in its notes; its name
        rolled by the world's styles there too, the tavern by the world's own style for
        buildings where it has one; for Claude `roll_settlement`, and NPCs' attitudes in
        `world_overview`, `create_npc` and `update_npc`
  - [x] **Award XP** (2026-11-21, `app/ui/xp_pages.py`, `POST /gm/xp`): experience for a
        challenge that was no fight from the party view, the same to each character ticked
        or a total shared out, logged with its reason; none in a milestone world
  - [x] **Attitude** (2026-11-21, `app/ui/attitude.py`): how an NPC or a character's
        contact stands toward the party (friendly, indifferent, hostile) and when the party
        last met them by the world's clock (**Seen now**), on the NPC's page and in the list,
        and on the downtime page's contacts
  - [x] **Madness** (2026-11-21, `app/services/madness.py`, `POST /gm/madness`): from the
        party view, a save the gamemaster sets, psychic damage for mental stress, and for
        whoever fails a short-term, long-term or indefinite madness, each rolled on its own
        on the 2014 guide's tables where the world has them (their conditions put on), else
        as the 2024 guide's effects; carried as an affliction, worn off by the clock
  - [x] **Villains and adventure ideas** (2026-11-21, `app/services/story_seeds.py`,
        ADVENTURES.md §4): **Roll as a villain** on an NPC (kind, scheme, methods, weakness)
        and **Roll ideas** on an adventure (situation by party level or goal, hook,
        patron, ally, villain, framing event, quandary, twist, climax, what it leads on to)
        on the world's guides, each part again on its own, the ticked ones kept in the
        notes or a secret box; for Claude `roll_story_seeds`
  - [x] **Context menus** (2026-11-21, documentation/CONTEXT-MENUS.md,
        `app/routes/menus.py`, `static/js/menu.js`): a right-click, long press (450 ms, a
        bottom sheet on a phone), the ContextMenu key or the **⋯** on list rows (NPCs,
        places, treasure, encounters, adventures, chapters), campaign and missing links,
        party cards, tracker rows and the sheet's items and spells. Deletes from a menu come
        back with Undo, or ask in a dialog what goes with them; Duplicate, Move up, New …
        here, create a missing link in the chapter, adventure or world. **The rest**
        (2026-11-22): session notes, creature designs, sounds, naming styles and the
        character lists (a player's too) with ⋯ menus and a confirmation dialog; pictures
        in a chapter (share, the original, framing, where else they are used) and log
        entries (reveal, only this character or fight, also in the log panel); **Give to …**
        and **Drop …** on the sheet's items (`app/routes/handing.py`): to another character
        of the party with its charges, scroll and secret, how many of a stack, logged once
  - [x] **Supernatural gifts** (2026-11-21, `app/services/gifts.py`): **Grant** beside a
        blessing, charm or boon of the world's books gives it to the ticked characters,
        its uses ("has 3 charges", "used three times", "once used") and how long it lasts
        read from its text and changeable; the sheet's Track view and the party card list
        them, a charm's uses spent on the sheet, gone with the last or by the world's
        clock; the gamemaster takes one back; logged
  - [x] **Crafting magic items** (2026-11-21, `app/services/magic_crafting.py`): the
        gamemaster gives a magic item's formula from its page; the character's downtime
        page crafts it by the world's guide — the 2024 table (Arcana, the tool of the
        *Magic Item Tools* table, its spells prepared, a weapon's or armour's price on
        top), *Xanathar's* (workweeks, the ingredient's challenge) or the 2014 guide's
        (minimum level, spell slots, 25 gp a day) — consumables halved, the item in the
        pack when done
  - [x] **Followers** (2026-11-16, `app/services/followers.py`, a character's
        Followers page): skilled and untrained hirelings at the handbook's wage, paid
        from the purse every day the clock passes (logged with what is owed); companions,
        mounts and sidekicks from the world's books with their own hit points, healed by
        the party's long rest, joining the character's fight on its side under their
        name; a sidekick's level adds its hit die's average and CON; the travel form
        rides when every character has a mount
        **Loyalty** (2026-11-25): the guides' Loyalty Score per follower, kept by the
        gamemaster in secret (`Follower.loyalty`): up to the party's highest Charisma,
        starting at half, moved by the book's reasons (+1d4, −1d4, −2d4) or set; loyal
        from 10, tenuous below, disloyal at 0; logged for the gamemaster alone, and in
        Claude's `party`. **Crews** (2026-11-25): a hireling crewing a ship; half a crew at
        loyalty 0 is a mutiny, told to the gamemaster; **Berth** lets the disloyal leave
  - [x] **Spell scrolls and spellbooks** (2026-11-16, `app/services/spellbook.py`): a
        scroll keeps the spell it holds (scribed, or written in for a found one); cast
        from the sheet when on one of the character's lists, with the check above its
        level; a wizard copies a spell into the spellbook from a scroll (Arcana check)
        or another book (the prepare page), at 50 GP a level
  - [x] **Climate on the road** (2026-11-16, `app/services/travel.py`): a stretch
        through extreme cold or heat calls a Constitution save at the end of each
        travelling hour (cold DC 10; heat DC 5 rising by the hour, under the 2014 rules
        only without enough water), a failure a level of exhaustion, spared by
        resistance or immunity (or cold weather gear); at high altitude a day covers half
        the way; the journey links the books' hazards it met, the day's strong wind and
        heavy precipitation among them
  - [x] **Navigation, foraging and surprise on the road** (2026-11-22,
        `app/services/travel.py`): a terrain (from the encounter table or chosen) reads
        the world's guide — the 2024 *Travel Terrain* table (fastest pace, encounter
        distance, foraging and navigation DCs) or the 2014 *Wilderness Navigation* and
        *Foraging DCs* (by the land's abundance), `StoreRegistry.terrain`; a navigator's
        Wisdom (Survival) each travelling morning (2014: ±5 by pace, advantage with a map
        or the sky, 1d6 hours astray per failure; 2024: advantage slow, disadvantage fast,
        the day's way 1d6 × 10 % longer), the miles astray on the journey; foragers at the
        day's end (2014: not at a fast pace), 1d6 + WIS pounds of food each eaten instead of
        rations and as many gallons counted toward the day's water; under the 2024 rules
        the terrain caps the pace. An encounter rolls its distance and works out surprise
        as a suggestion — who the creatures' lowest Stealth would catch (passive Perception,
        −5 fast; under the 2014 rules the navigator and foragers are not watching), and
        which creatures a stealthy party would catch unaware — shown on the journey and
        written into the encounter made from it. Also fixed: a character hungry or thirsty
        past six levels of exhaustion no longer fails to save
  - [x] **Encounter checks in a dungeon** (2026-11-24, `app/services/delve.py`): **Dungeon**
        on the clock panel sets an encounter table of the world's books (or none), a check
        every 10 minutes to 8 hours and the d20 it comes up on (18+ by default); every move
        of the clock but the road's (steps, rests, a fight's rounds, downtime) rolls the
        checks it passes, the remainder carried, a clock set back counting from there;
        **Check now** rolls one at once. One that comes up rolls the table for the party's
        level, is made an encounter in one press, and holds further checks until **Dealt
        with**. The gamemaster's alone, in the panel and the log; counted in the session
        note's wandering encounters
  - [x] **Features per world** (2026-11-24, `app/services/features.py`, CURRENT-WORLD.md):
        World settings switches what the world plays with — travel and its survival, dungeon
        checks, shops, lifestyle, followers, downtime, bastions, quests, factions, chases,
        madness, safety tools. One switched off is gone from the party view, the clock panel,
        the navigation, the session page, the sheet, the Story and downtime pages, the
        journal and the user menu, its pages answer 404 and Claude's tools refuse it; the
        clock charges no lifestyle or wages and eats no rations for it, and runs no dungeon
        checks; saving closes an open shop, ends a chase and leaves the dungeon. Records are
        kept. Worlds from before have every feature; a new one the basics (travel, shops,
        quests, safety tools). The guides' variant rules keep their own switches
  - [x] **Hazards by level** (2026-11-24, `app/services/hazards.py`,
        `app/ui/hazard_pages.py`): **Hazard** on the party view — a collapse, fire, lightning,
        acid, cold, poison gas, psychic, thunder or necrotic blight, its damage and DC from
        the world's guide at the party's level (the 2014 *Damage Severity by Level* and *Trap
        Save DCs*, or the 2024 *Damage Severity and Level* and *Building a Trap*, read from
        the books), or a fall by its height (1d6 per 10 feet, at most 20d6); save, damage
        type, DC and dice changeable. Sprung through the trap's form (`improvised`): saves on
        the sheets or by the players, defences counted, logged. A feature of its own
        **Wild magic** (2026-11-24, `app/services/wild_magic.py`, `app/ui/wild_pages.py`):
        beside it, a surge rolled on the characters ticked on the handbooks' *Wild Magic
        Surge* table (the world's rules' first), its dice rolled into the effect, told to
        everyone; and the 2024 guide's wild magic zone (`WorldClock.wild_magic`), in which
        every spell slot a character spends from the sheet (healing spells too) rolls a d20,
        a 20 surging. Switching hazards off leaves the zone. Also: a tool dialog opened from
        the start (`?tool=`, after its form) opens as a modal, centred however far the page
        is scrolled
  - [x] **Planes** (2026-11-24, `app/services/planes.py`, `app/ui/plane_pages.py`): **Plane**
        on the party view puts the party on a plane (`WorldClock.plane`) and lists its rules
        from the world's guides, each linked to its heading (`StoreRegistry.heading_url`).
        Carried out: saves at the end of each long rest (Psychic Dissonance on the Upper and
        Lower Planes, Pervasive Goodwill and Evil, Overwhelming Joy, Abyssal Corruption,
        Vile Transformation, Imposing Order), each hour of the clock (Pandemonium's Mad
        Winds, a day's worth at most per move), on leaving (the Feywild's Memory Loss and
        Time Warp after a day, Arborea's Intense Yearning at DC 5 + days), and at the
        gamemaster's call (Shadowfell Despair, a psychic wind's location and mind effects,
        an ether cyclone), with exhaustion, the books' tables or a word in the log; despair,
        corruption and yearning are carried as afflictions (`plane`) that a long rest's
        save ends (rule `one`). Characters keep no alignment, so who a rule spares is ticked
        per rule. Rules that simply hold are listed to apply. A feature of its own
        (Exploration); switched off, the party is back on the Material Plane
  - [x] **Deities and Divine Intervention** (2026-11-24, `app/services/intervention.py`,
        `app/ui/intervention_pages.py`): a character's deity (the file's `deity`) chosen on
        the sheet from the world's books, narrowed by the world's **Pantheons** (World
        settings); a cleric from level 10 calls on it in the Track view — 2014: d100 against
        the cleric level (always from 20), answered locks it seven days of the world's clock,
        no answer a long rest; 2024: a cleric spell up to level 5, not a reaction, cast
        without a slot once per long rest (Wish from 20, then 2d4 long rests), from its own
        page. Logged for the table, the outcome said on the sheet. Also fixed: the
        registry's catalogue lacked the spell lookups, so it knew no class's spells
  - [x] **Running costs** (2026-11-24, `app/services/upkeep.py`, `app/ui/upkeep_pages.py`,
        `library/properties.json`): **Upkeep** on the party view gives a character a
        property — priced by the guides' *Maintenance Costs* (the world's rules' guide
        first, the other's rows besides), or by hand in gold — and takes it back; each day
        the world's clock passes, the road included, the owner pays it from the purse, what
        it lacks logged as owed (and on the session page); the owner sees it on the Gear
        view. A feature of its own under Money
  - [x] **Help pages per world** (2026-11-24, `app/services/help.py`): passages of the help
        files marked `<!-- feature: … -->` (a world's features, character and combat rules;
        several keys mean any) are left out where the table's world plays without them,
        the numbered sections numbered again; the same markers in every language, held by a
        test
  - [x] **Sentient items and artifacts** (2026-11-24, `app/services/sentient.py`,
        `app/ui/sentient_pages.py`, CHARACTER-FORMAT.md): **Mind and properties** on a carried
        item (its panel or ⋯ menu) gives it a mind — Intelligence, Wisdom and Charisma 4d6
        with the lowest dropped, alignment, communication, senses and special purpose rolled
        on the world's guide (the 2014 *Sentient Magic Item* tables or the 2024 *Sentient
        Item's*), each part rolled again or written over, languages and personality by hand
        — and an artifact up to four minor and two major beneficial and detrimental
        properties from either guide's tables, or written; kept on the item, handed on with
        it. **Conflict** rolls the 2014 contest of Charisma checks or the 2024 Charisma save
        (DC 12 + the item's modifier), logged; **Take control** charms the bearer on a failed
        save for 1d12 hours, an affliction (`charm`) the world's clock wears off. The player
        sees that it is sentient, how it speaks to them, and the artifact's properties
  - [x] **Optional combat rules** (2026-11-22, `app/services/combat_rules.py`, COMBAT.md
        §3): the 2014 guide's variants as world switches in World settings, kept by a fight
        from its start. **Massive damage** rolls the DC 15 Constitution save and, on a
        failure, the *System Shock* table, carried out (a drop to 0, stable where it says so;
        a condition until the end of the creature's next turn). **Lingering injuries** are
        offered after a critical hit on a character or a drop to 0, rolled on the guide's
        table and kept on the character as an affliction. **Morale** reminds a group at half
        its number, or a lone creature at half its HP, to make its DC 10 Wisdom save, once.
        **Mob attacks** gang a group up on one target by the *Mob Attacks* table, each hit
        applied. **Side initiative** gives each side one d20. A rule whose table the world's
        books lack is not offered. Also fixed: a world's milestone switch was never written
        into its file, so a restart turned milestone levelling off
  - [x] **Variant rules for characters** (2026-11-22, `app/services/character_rules.py`,
        CHARACTER-FORMAT.md §3): world switches in World settings. A **rest variant**
        (epic heroism 5 min/1 h, gritty realism 8 h/7 days) sets how long a party rest
        moves the clock (a night on the road only a short rest under gritty realism) and
        what the sheet's rest buttons say; **hero points** (5 + half the level, renewed
        at each level) add a d6 to the newest attack, check or save, or make a failed
        death save a success, one per roll, a check called for answered again with the
        new total; **Honor** and **Sanity** as scores with checks and saves, set once by
        the player and moved by the gamemaster; **slow natural healing** (a long rest
        restores no HP); **healer's kit dependency** (hit dice wait for a use of a kit,
        ten to a kit); and the 2024 guide's **defeated, not dead** (a third failed death
        save leaves the character unconscious at 1 HP, woken by Greater Restoration or
        a DC 20 Constitution save after a long rest). **Proficiency dice** (2026-11-24): a
        die instead of the proficiency bonus on every check, attack and save the sheet or the
        tracker rolls, twice for expertise, shown as "+2 + d6" and in the log as "Prof 1d6";
        DCs and passive scores keep the bonus
  - [x] **Objects and doors in the tracker** (2026-11-22, `app/services/objects.py`,
        COMBAT.md §3): a door from the 2024 guide's *Doors* table (AC, HP, DC to open) or
        an object by the 2014 guide's substance and size tables joins a fight; it takes
        no turn, is on no side, earns no XP, takes no poison or psychic damage and shows
        Broken at 0. **Siege equipment** too: the books' objects with an action (ballista,
        cannon, ram, cauldron) on a side, their attacks and save effects rolled from their
        panel like a monster's, fired by the crew on its turns
  - [x] **The session note to the players** (2026-11-16): "Send to the players" puts the
        note, as it reads, into every character's journal as a handout
  - [x] **Sidekick classes** (2026-11-16): a sidekick may take one of the books' sidekick
        classes (Tasha's Expert, Spellcaster, Warrior); its followers row shows its level,
        proficiency bonus, the class features gained and the spellcaster's counts; its
        choices are the table's
  - [x] **Between the fights, in the app** (2026-11-16, `app/help/between.<lang>.md`,
        `/help/between`): a gamemaster's walkthrough of the session page, the clock and
        calendar, the road, downtime, the bastion, contacts, factions, quests, followers,
        chases, traps and levelling, linked from the session page and the start guide
  - [x] **How playing works, in the app** (2026-11-19, `app/help/player.<lang>.md`,
        `/help/player`): a player's walkthrough of the sheet's views, rolling, hit points
        and rests, spells, gear and magic items (attunement, charges, spells from items),
        the fight view, checks called for them, the time between sessions and the safety
        tools; linked from the player's home page and the user menu
  - [x] **A character's story** (2026-11-16, `app/services/story.py`, a Story button on
        the sheet): its quests, its factions with renown and title, contacts, followers
        and bastion, and the log's moments that changed it (experience, levels, renown,
        contacts, spells copied); a player sees only the quests shown to it
  - [x] **Secrets stay behind the screen** (2026-11-16): a session note sent to the
        players leaves out its `[!secret]` boxes
  - [x] **A review of what pays and rewards** (2026-11-16): a follower keeps the wounds it
        took when a fight ends (once); a quest and a fight's XP are marked handed out
        before they pay, so a second press never pays twice; a deleted faction leaves its
        quests finishable; a trap's player-rolled saves spring it once; a bastion's
        discovery takes only an uncommon potion or scroll of the world's books; a scroll
        button refuses when the pack has changed under it; a day's lifestyle and wages
        are charged once though the clock is set back; a sidekick levels at the
        gamemaster's word, up to 20
  - [x] **A review of the table's money and of what players may send** (2026-11-16): a
        page's buttons read the character after their form, so a double press finds the
        first's result; a sale, a downtime offer and a shop shelf's edit name the item they
        were drawn for and refuse another in its place; a bastion turn runs once from its
        page; an activity checks its choices before it charges; a shop buys back for no
        more than it sells. On the road, an encounter at the day's end still brings supper,
        and exhaustion gained on the way counts the next day; a chase counts the
        exhaustion a character brings, and a runner out on its turn passes it on. A player
        writes a scroll's spell once and of its level, adds a creature follower up to
        challenge rating ½ (the gamemaster any), recruits defenders only through a
        Barrack, and cannot rebuild a shut facility; a monster's Polymorph keeps to the
        world's books
  - [x] **An evening played through, phones and German** (2026-11-16): a test plays a whole
        evening through the routes, the gamemaster and two players (`tests/test_an_evening.py`:
        session, road, a fight from it, XP, treasure shared, a chase, downtime, the shop, a
        bastion turn, a level), every page read along the way. The session note now also
        tells the experience awarded, levels taken, what each character received, bastion
        turns and downtime granted. A phone pass in both languages of the pages between the
        fights: the clock's buttons in rows, form fields in the page's face, German spell
        components (V, G, M), level chips and the Unarmed Strike; the session, quests and
        factions pages open a table's only world when none is named
  - [x] **Diseases, poisons and curses** (2026-11-18, `app/services/afflictions.py`):
        **Afflict** beside a disease or a poison of the world's books (its page, or folded
        open in a chapter) puts it on the ticked characters, their saves rolled on their
        sheets or caught outright. What its text says in numbers is read as the trap
        reader reads it: the save that catches it, a poison's damage (half on a save where
        it says so, resistances counted) and conditions for their time ("poisoned for 24
        hours", "4d6 hours"); a disease's incubation, its symptoms (a level of exhaustion,
        conditions) and its course — a save at the end of each long rest or at each dawn,
        cured after three successes, by exhaustion down to none, or by a DC that falls by
        a roll. Kept on the character (`state.afflictions`) and run by the world's clock and
        rests: symptoms show at their hour (until then only the gamemaster sees it), a
        poison wears off, each save is rolled on the sheet and logged; the exhaustion it
        holds stays through rests. The sheet's Track view lists them, the party card shows
        them, the gamemaster ends one (cured) or puts a curse of their own on, with a name
        and what it does. All 29 diseases and 40 poisons of the corpus read; whatever else
        a text says (disadvantage, a fit of laughter, an herb's cure) stays the table's
        **The rest** (2026-11-19): the players may roll the catching save on their sheets,
        as for a trap (the totals come in on the form; whoever has not rolled is rolled
        for); the library check names an affliction carried whose entry a new release
        dropped; and Claude finds the world's diseases and poisons over MCP
        (`find_afflictions`) to write into a draft's chapters
  - [x] **Tutorial videos** (2026-11-16, `website/film/`, website/README.md "Videos"): six
        episodes recorded in real browsers from scripts, in English and German — a fight on two
        screens, a player's evening on the phone, writing an adventure, between the fights, the
        first evening, and a short session of an adventure of our own (SRD creatures only)
        played by a game master and two phones. Chrome streams each window's frames; Pillow
        composes them at 1:1 with captions and title cards in the Tome theme's fonts, ffmpeg
        encodes MP4 with WebVTT captions, a poster and GIF loops. The server rolls from a fixed
        seed (`PARAVENT_DICE_SEED`, `Settings.dice_seed`), so a take repeats. The videos go to
        the server with the site, not into git
  - [x] **Image effects** (2026-11-04, ADVENTURES.md §5.5, `app/services/image_effects.py`):
        `torn`, `fade`, `oval`, `sepia`, `aged`, `mono`, `banner` written beside an image
        (`![[tavern.jpg|torn sepia]]`, `cover: media/x.jpg|fade`), rendered once with
        Pillow into the cache as WebP with transparency, so it fits every theme; the cover's
        effects ticked in the images panel
  - [x] **Frames and the image dialog** (2026-11-19, ADVENTURES.md §5.5,
        `app/ui/image_pages.py`, `static/js/image_editor.js`): covers, title images and
        pictures in a chapter's text are dropped, chosen or picked from the world's
        pictures (a browser grouped by where they live), framed in a chosen shape and
        dressed with effects; the frame is kept beside the path (`crop:x_y_w_h`) and
        rendered from the original, so it can be moved again later. **Tags** on a
        world's pictures (`app/services/media_tags.py`), typed in the dialog or given to
        a selection in the browser, which finds by name, tag and shape; its grid shows
        shrunk previews from the cache. **Where each picture is used** (2026-11-19,
        `app/services/media_uses.py`): a count on each, its uses listed for the one ticked,
        **Rename** writing every use again, **Delete** only while unused
  - [x] **Missing links offer to be made** (2026-11-20, ADVENTURES.md §5.2): a link to an
        NPC, place, treasure or encounter the world lacks shows as a dashed + link on the
        gamemaster's pages; a click asks to create it where the text is and opens it, or
        offers what the text probably meant. The chapter check suggests the nearest names;
        **Check links** in the world menu lists every broken link of the world, mended with
        one press, renamed or created, and what nothing uses, to delete together (§5.7).
        **Deleted objects wait 30 days** (`app/services/trash.py`) under *Recently deleted*,
        to restore where they were — chapters and adventures with what went with them, and
        from the create page of a link to one, or with **Undo** right after the delete, then erased from `library/.trash/`; Claude lists them over MCP and restores what
        it deleted from its own drafts. Every rename reaches the notes and quest givers. **What's new in Paravent** (2026-11-20,
        `app/services/news.py`): the commits' `News:` lines, written to `app/news.json` by
        the website build, on the gamemaster's home page until read
  - [x] **Ready-made objects in an adventure** (2026-11-19, `app/services/holdings.py`):
        the world's own NPCs, places, encounters and treasure added to an adventure from
        a list (linked in its `uses`, staying the world's); taken out of it, never
        deleted — a linked one unlinked, its own moved up to the world; taken out of
        a chapter, up to its adventure
  - [x] **A new place, NPC or treasure in one dialog** (2026-11-19): **New place**,
        **New NPC** and **New treasure** beside a world's lists open it — name, where it is
        placed, a first note (a place's tags and picture, an NPC's roll). The places,
        NPCs, treasure, creature builder and sound library had their "new" form floating
        off the page's corner (a drop-down menu's style), out of sight. **The treasure page
        laid out for editing** (2026-11-20): what it holds (items, the picker, the coins
        saved on their own) and its details (name and place side by side, the notes at the
        column's full width, how they read folded beneath) in the wide column; sharing out,
        rolling and the token beside them. **The encounter builder** the same way: its
        settings open in the wide column under the monsters and the search (name and
        place, rules and sound side by side, the stated party only when ticked, the notes
        at full width, how they read folded beneath), the title image in its own panel
        beside the rating, building and rolling. **The party view's tools in dialogs**
        (2026-11-20, `app/ui/tool_dialog.py`): travel, time and calendar, opening a shop,
        its magic-item shelf (open while stocking) and starting a chase each open a roomy
        dialog with labelled fields, the panels keeping their summaries (`?tool=` opens one
        without the script). **Factions' forms** styled like the rest, renown −1 · score ·
        +1 beside each name. **The creature builder** on the wide page, the live
        statblock right under the CR estimate, roomier action texts; **a new quest** in a
        dialog from the page head, its labels like every other form's. **A new creature**
        in a dialog too: in the table's world, blank or begun from a creature picked in the
        world's books (the encounter builder's picker, `pick=new-creature`), at that
        creature's own CR unless another is chosen. **An NPC's statblock** picked the
        same way on its form (the picker fills the field, `SearchTarget.fill`).
        **Every list's New … opens a dialog** (2026-11-20, DESIGN.md §4): adventures,
        chapters, characters, encounters, factions, players, session notes, sounds,
        Claude's keys and the adventure's holdings joined places, NPCs, treasure, quests
        and creatures; **CR badges** frame a creature's challenge rating everywhere it is
        judged (DESIGN.md §4)
  - [x] **Title images** (2026-11-18, TOKENS.md §6, `app/services/title_images.py`): tokens
        of the table's own only for NPCs, creatures, characters and treasure; places,
        encounters, quests and factions take a title image, dropped or chosen on their page,
        drawn at its head (a banner on a quest's or faction's panel) and as a small square
        in lists and chapter cards
  - [x] **Tokens** (2026-11-12, documentation/TOKENS.md, `app/services/tokens.py`): a round
        token for every element — the table's own upload (an NPC, character, builder
        creature, place, encounter or treasure; any picture, cropped round), else a
        5eTools token from the image folder (creatures, vehicles, objects), else the
        kind's disc in the theme's colours. In the tracker and the players' fight view
        (a numbered label's number on the token), the encounter builder, the lists and
        party cards, the campaign link previews, and on reference pages and previews;
        the players' Details card, the sheet's fight strip, the recap and the journal.
        **To the table** (2026-11-12): an encounter's tokens printed at their true size
        on a 20/25/30 mm grid, or as a ZIP of PNGs for a virtual tabletop, numbered
        and sized by the creature (`app/services/token_export.py`)
  - [x] **Themes** (2026-11-04, documentation/THEMES.md): the whole look as a folder —
        `theme.json`, `tokens.css`, `skin.css`, fonts, pictures, optionally a complete icon
        sprite — shipped in `app/themes/` or dropped into `library/themes/`; the table's
        theme set by the gamemaster, each reader's own on `/themes`. A Content Security
        Policy on every page keeps styles, fonts and pictures to this server. **Tome**
        ships: parchment and leather, the books' statblocks, read-aloud boxes and rules,
        OFL fonts (Libre Baskerville, Cinzel, Alegreya Sans)
  - [x] **Player management** at `/gm/players` — `app/services/players.py`,
        `app/routes/players.py`. Create, edit (name, language, password reset, active),
        delete with a confirmation page. Players only: a gamemaster account cannot be edited
        or deleted there. Deleting **keeps the player's characters**, unassigned; a password
        reset or deactivation ends the player's sessions
  - [x] **Encounters** at `/gm/encounters` — `app/services/encounters.py`,
        `app/services/difficulty.py`, `app/routes/encounters.py`. Create one in a world, add
        monsters through the ⌘K search in picker mode (creatures from the world's books;
        Enter adds the highlighted one and the cursor stays for the next), change counts,
        and see the difficulty live: 2014 rules (thresholds, multiplier with the party-size
        shift) or 2024 rules (budgets), chosen by the world's books or set per encounter.
        Rated against the characters in the world, or a stated party size and level.
        Monsters are stored as `Name|SOURCE` references, so a corpus update re-rates them.
        **A new encounter takes place in the table's world** (2026-11-19,
        documentation/CURRENT-WORLD.md): the form names it and asks for none.
        **2024 ratings corrected** (2026-11-12): a fight is the lowest budget it fits
        within — the XDMG spends "as much of your XP budget as you can without going
        over" — no longer the highest it reaches, which made High a single number and
        a fight just under Low "Trivial". **Build a fight** to a difficulty, from the
        corpus's encounter shapes (phase 2 note above)
  - [x] **Adventures and chapters** (documentation/ADVENTURES.md) — all five steps of its
        §8 done (2026-10-16), the maps added 2026-11-12. Step 1:
        `app/store/prose.py` keeps worlds, adventures and chapters as `.md` files with YAML
        front matter, one folder per world under `library/worlds/`, with the character
        store's rules for hand edits (ids written back, copies re-id'd, a broken edit keeps
        the last good version, moves keep ids). `worlds.json`/`adventures.json` migrate once
        on start. Images: `app/services/media.py` — confined to the world folder, sniffed by
        content, no SVG; `GET /media/{id}/{path}` for the gamemaster. **The Markdown dialect**
        (`app/ui/markdown.py`): CommonMark + tables, raw HTML escaped, 5eTools tags,
        `{@npc}`/`{@encounter}`/`{@treasure}`/`{@chapter}`, `[!read]`/`[!sidebar]`/`[!secret]`
        callouts, `:::` embeds and `:::: at` anchors, confined images, headings with a table
        of contents. **The pages**: world → adventures → chapters, ordered, with covers and
        images; a chapter reads with a table of contents and updates live from any edit; an
        editor with live preview. **NPCs and treasure** with a scope (world, adventure or
        chapter), found nearest first from where a name is written; bosses on the world
        page; treasure items through the ⌘K picker; encounters placed the same way; a rename
        rewrites every `{@npc …}`/`::: npc …` in the world. **Published adventures as a base**:
        "start from the book" makes a chapter per section of any of the 99 adventures; the
        book's text is read from the corpus, the gamemaster's notes woven in after the
        entries they name (`:::: at 00e`), lost anchors kept at the end, the creatures each
        section names one click from an encounter
  - [x] **The combat tracker** (documentation/COMBAT.md) — step 1 done: `Combat` records in
        `combats.json`, run from an encounter; `app/services/combat.py` applies the rules —
        groups of one kind on one initiative, the derived turn order, next/previous with
        rounds, temporary HP, bloodied/critical/down, concentration saves owed and rolled,
        conditions with round counts, split, hide, add, remove, end with XP. Characters
        stay in their files and are changed through the play rules. Step 2 done: the
        tracker at `/gm/combat/{id}` — "Run" from the builder or a chapter's embedded
        encounter, the order with groups, HP and conditions per row, the statblock beside
        it, live between devices. Step 3 done: an initiative rolled on the sheet lands in
        the tracker (the newest roll or typed value wins), and `/gm` shows the running
        fights with who still has to roll. Step 4 done: the player view — a strip above
        the sheet and `/play/combat/{id}` with the order, state words, "Your turn!", built
        from a projection that carries no numbers. Since 2026-10-25 the fight view has no
        heading — the round leads — and a switch beside it, character | fight, which also
        heads the strip on the sheet, so the two are one tap apart. A tap on a row of the players' view picks it as the character's target, offered first for the gamemaster's Hit, or shows its details: what anyone sees of a creature (size and kind, movement, gear, the books' description and picture, or the table's own picture of its kind), never a number; and what the party saw it do, learned from the log per world and kind (its attacks and abilities, what each damage type did to it), and what the gamemaster tells them from the statblock — actions, traits, spells, defences, AC and CR as bands, a note — or makes them forget; a creature's spells are cast from the tracker, spending its slots and daily uses — a save spell waits for targets with the statblock's DC, an attack spell for Hit or Miss — and a condition it is immune to is logged (COMBAT.md §5). Step 5 done: the combat log on the
        board, the summary with XP per defeated monster, finished fights listed on their
        encounter, delete. **Awarding XP** (2026-10-19): once per fight, written to each
        character's `experience`; a level reached is offered to the gamemaster to grant,
        never granted by itself; an XP bar on the sheet. **Lair actions and turn-start
        reminders** (2026-10-19): a lair turn on 20 losing ties, switchable; legendary
        actions, recharge rolls, regeneration and concentration shown as each turn starts.
        **Friend and foe** (2026-10-21, COMBAT.md §3): a side per group, switched from the
        row and chosen when adding; tokens tinted by side, each row's background its hit
        point bar coloured by health (2026-10-25; on the players' view a friend's real
        share, a foe's bar full in its state's colour), a "Dead" skull pill, damage
        controls on their own line; the round head rates the fight live from those still
        standing, allies counted as party members of their CR; XP only from fallen foes;
        the order scrolls under the round head; a character's side panel shows its
        fighting stats from the sheet, live, with a button to the full sheet
        **Statblock attacks** (2026-10-22, `app/services/monster_attacks.py`): every action
        with a `{@hit}` gets Attack / Adv / Dis buttons in the side panel; one press rolls
        to hit and the damage the action's tags name ("plus" adds a roll, "or" ends the
        list), dice doubled on a natural 20, no damage on a natural 1 — one log entry,
        coloured for a crit or fumble, with the dice sounds. It then waits under "Attacks to
        resolve" for **Hit** (on a target, opponents first: damage applied, a monster's
        immunities, resistances and vulnerabilities counted per type) or **Miss**.
        **Save effects**: an action with a DC, save and damage (a breath weapon) rolls its
        damage once; each target is then left out, fails, saves, or has its save rolled —
        full damage, half or none, defences counted, a log line each. A condition a failure
        imposes (Frightened for 1 minute, Restrained) is put on with its timer, condition
        immunity respected; condition-only actions get "Call for saves" (559 in the corpus)
        **Players roll their own saves** on the fight view and the strip above the sheet (no
        DC shown); the roll fills in the gamemaster's choice. **Repeated saves**: a
        condition its creature may shake off ("repeat the save at the end of each of its
        turns") is asked on its turn, on the board and the player's phone; a success ends it
        **Players' sheet attacks** in a running fight roll their damage too and wait for the
        gamemaster's Hit or Miss; **save spells** (Fireball, Hold Person) go to the fight from
        the sheet as save effects with the caster's DC, cast with the slot chosen — upcast
        damage from `{@scaledamage}`. A gamemaster's walkthrough ships in the app
        (`app/help/combat.<lang>.md`, `/help/combat`, the **?** in the tracker's round bar).
        **Weapon mastery** (2024): `itemMastery` loads (8 entries); the sheet links a
        weapon's mastery for characters with Weapon Mastery; after a hit Topple calls a
        CON save against prone, the others are noted in the log (Graze after a miss).
        **Healing from the sheet**: a one-creature healing spell (tagged HL, with dice) heals
        a character of the caster's world — slot spent, `{@scaledice}` upcast, the casting
        modifier where the spell adds it; healing potions have Drink. Group healing ("up to
        six creatures") ticks several characters, one roll for all; Heal's fixed 70 (+10 a
        slot in 2024) too. Mass Heal's divided 700 stays with the sheet's HP buttons.
        **Recap** of a fight or a whole session from the logs — dealt, taken, healed,
        natural 20s and 1s, who went down, the biggest hit, conditions — with a text block for
        the gamemaster's notes. **Conditions bend rolls** (`app/services/condition_rolls.py`):
        Blinded, Frightened, Poisoned, Prone, Restrained give disadvantage on the character's
        attacks (Frightened and Poisoned on checks too, Restrained on DEX saves), Invisible
        advantage; combined with the sheet's switch (one of each cancels), named in the log
        line and above the attacks and skills. Monsters' own conditions too. **Exhaustion by
        edition** (2014 levels; 2024 −2 a level and −5 ft.), on rolls, speed and HP. A target's
        condition shows in the attack's target list, and **Critical** makes a hit a crit. A phone pass of
        the recap, help and healing pages put the purse and item lines into German A phone pass of the sheet and wizard
        (all 390px) put weapon properties and damage types into German
  - [x] **Backups** — 2026-10-26, `app/services/backup.py`: the library (never the
        corpus or the cache) zipped into `PARAVENT_BACKUP_DIR` daily at
        `PARAVENT_BACKUP_AT`, the newest `PARAVENT_BACKUP_KEEP` kept, skipped when nothing
        changed; `python -m app.cli backup run|list`; files owner-only (they hold password
        hashes and the signing key); a folder inside the library or the corpus is refused.
        Docker: `/data/backups` mounted, `TZ` with `tzdata` in the image. **Backups**
        under the settings gear (`/gm/backups`): the folder, the schedule and the next
        run, the backups kept, and "Back up now" for the gamemaster
  - [x] **Login rate limiting** — 2026-10-19, `app/services/ratelimit.py`: per username
        and per client address, the first 5 failures in 15 minutes are free, then each
        further one doubles the wait (2 s, 4 s, …, at most 15 minutes). A waiting attempt
        is refused with 429 and `Retry-After` before the password is checked, and the page
        says how long; unknown names count the same, so nothing reveals which accounts
        exist. First-run setup is limited per address. Counters are in memory; a
        forwarded-for header is not trusted
- [x] Develop 5eTools crossreferencing methods that also spans multiple languages
      — **solved by design** (TRANSLATION.md §3): tags in translated text resolve through the
      English keyspace, so cross-referencing never waits on a translation existing; the
      glossary gives a link its label in the reader's language (2026-10-19), and translated
      passages keep the English record's tags (2026-10-21). Held by `tests/test_tags.py`
      against the corpus for a 2014 and a 2024 world
- [x] **The `{@tag}` renderer** — `app/ui/tags.py` (in `ui/`, not `services/` as first planned:
      it produces markup). A recursive parser (tags nest) and handlers driven by the 110-tag
      catalogue: entity tags resolve through the world's books into links, or grey text that
      says why they don't; roll tags become chips (on a sheet they roll into the character's
      log through one hidden form, without JavaScript too; elsewhere `roll.js` rolls
      locally); shorthand (`{@h}`, `{@atk}`, the 2024 `{@actSave}` family) and formatting,
      colours mapped to tokens. An entries renderer for named traits, lists, tables (with
      roll ranges), insets and quotes. Measured: all 13,081 corpus entries, 16,994 text
      blocks, render in 8.6 s with 0 errors and 0 raw tags left
- [x] **Reference page** `/ref/{category}/{source}/{name}` — spells with their header, creatures
      as statblocks (every attack, damage, HP formula and ability rollable; standard
      legendary header supplied where the 2014 data omits it), items with type, rarity,
      attunement, weight and value; everything else as text. `?world=` keeps links inside
      the entry in the same books. The character sheet's spell and feature text now renders
      through the same renderer, with an "Open full entry" link
  - [x] Hover/tap previews on references (DESIGN.md §7), `static/js/tooltips.js`. Mouse:
        opens after 350 ms, closes 180 ms after leaving, click pins. Touch: a tap opens a bottom
        sheet and never navigates. Keyboard: Tab opens, Esc closes and returns focus. Mode is
        chosen by `(hover: hover) and (pointer: fine)`, never by width. Inside a preview
        references are text and dice are static. Unresolved references explain themselves in
        the same card instead of a native `title`
  - [x] Previews of the campaign's own links — 2026-10-31, `app/routes/library_preview.py`:
        an NPC, place, encounter, treasure, chapter or character shows a card on hover or
        tap, with Open; found from where the link leads (`GET /library/preview?href=`), so
        every link has one without markup of its own
  - [x] Lair actions and regional effects (from `legendaryGroup`) on statblocks —
        2026-10-19, on the reference page and in the tracker
  - [x] Label substitution for translated tag labels (TRANSLATION.md §3) — 2026-10-19
- [~] **MCP server** (documentation/MCP.md, 2026-10-26) — Claude writes a draft adventure
      for a chosen party in a world. User's decisions: streamable HTTP at `/mcp` behind a
      gamemaster's key, writes only into a draft adventure Claude made, monsters from the
      world's books only. **Step 1 built**: keys at `/gm/mcp` (shown once, kept hashed,
      revoked, failures throttled), the reading tools (worlds, overview, party, search,
      monsters by CR/type/environment, an entry as 5eTools JSON, encounter rating for any
      party, the Markdown guide). **Step 2 built**: the `draft` status, an adventure's
      `party` (chosen in its form; its fights are rated for them) and `drafted_by`; the
      writing tools — a draft adventure, chapters (with the chapter check's problems and
      a version check), NPCs, encounters (rated), treasure, deleting — each refusing
      anything that is not a draft written through MCP. **Step 3 built**: the
      `new_adventure` prompt, the party's budget (with the 2014 *Adventuring Day XP*
      table, now extracted from the DMG), random encounters and rolled treasure; a
      scripted run on a copy of the real library. **Reviewing a draft** (a panel over it:
      the key, the party, each chapter's check, each fight's difficulty and their XP
      against the party's day, Accept / Discard) and **campaign memory**
      (`campaign_history`: adventures and their chapters' status, per day of play the
      fights recapped from the log and the XP and levels gained). **Session notes**
      (2026-10-27, ADVENTURES.md §4b): a note per day of play on the world, started from
      that day's recap, read by Claude in `campaign_history`. **Paravent Markdown**
      (2026-10-28): the dialect's name; one helper renders NPC, treasure, encounter and
      session notes where their object is placed; encounter notes rendered and edited
      like chapters on the builder, and folded under the board in the tracker. **Places**
      (2026-10-28, ADVENTURES.md §4): `{@place Name}` — a record with a scope, tags, a
      picture and notes; its page lists what its notes name; a card alone on a line;
      created from the editor, in the holdings panel, written by Claude. Encounter cards
      in a chapter carry their notes folded. **Instructions for Claude** (2026-10-28,
      MCP.md §5): per world the setting plus one text per kind, handed over in
      `world_overview`; **reskins** — an encounter line shown under the setting's name
      ("Mire Lurker" for a Kuo-toa), rated and run as the book creature. **Deleting with
      contents** (2026-10-29): an adventure's or chapter's delete page offers to remove
      its NPCs, places, encounters and treasure too, with their counts; Claude's own
      draft delete always does. **First full run** (2026-11-02): `new_adventure` over a live
      connection on the real library, every tool in order, "Der Takt unter dem Damm". **Revisions** (MCP.md §9): a draft copy of an accepted
      adventure, its changes shown, written back onto the original when accepted. **The road
      and the shop** (2026-11-15): `plan_journey` works a stretch of road out for a chapter
      (distance, rations, water, the chance of an encounter, the world's tables and
      ships), and `shop_stock` suggests priced magic items for a shop, kept in a draft's
      treasure that the gamemaster stocks the shop from. **The table's new pieces**
      (2026-11-16): `world_overview` gives the date by the world's calendar, the season
      and the factions with the characters' renown; `plan_journey` the date on arrival;
      `find_traps` the traps of the world's books with their tags (Spring it in the
      chapter) and `plan_chase` a chase's complication table and runners. **Quests, followers
      and renown** (2026-11-16): `create_quest` writes a quest for a draft (hidden until
      shown, gone with the draft), `update_quest` changes one, `world_overview` lists
      the quests, `party` each character's followers, renown, quests and contacts
- [x] **Maps, step 1** (2026-11-27, MAPS.md §11; `app/services/maps.py`,
      `app/services/map_tiles.py`, `app/routes/maps.py`, `app/ui/map_pages.py`,
      `static/js/map.js`): the gamemaster's own maps of a world (*Maps*, `/gm/maps`, in More)
      and of an adventure (on its page), `library/maps.json` (`WorldMap`). The original is
      streamed into the scope's `media/maps/` as sent (JPEG, PNG, WebP; 200 MB, and
      `PARAVENT_MAP_MAX_PIXELS`, default 250 MP, read from its header before anything
      decodes). Up to 4,096 px it shows whole; larger, a background job cuts a 256 px WebP
      pyramid and a thumbnail into `PARAVENT_MAP_CACHE_DIR` (default `map-cache` beside the
      library, outside the backups; a write root), the page showing its progress. Leaflet
      1.9.4 (vendored, `L.CRS.Simple`) zooms and drags; each user's view is kept in
      `places.json`. The scale (a line drawn over the scale bar or a hex, or the width; mi,
      km, ft, m by Paravent's factors) is stored as feet per pixel; the ruler sums any path
      in the reader's units and says the days at each pace. An adventure's maps stick to
      it: deleted, copied, moved and restored with it, never moved up; a world's map copies
      or moves to another world alone; the trash forgets a map's picture with it
- [x] **Maps, step 2: pins and maps within maps** (2026-11-27, MAPS.md §6): a map's
      pins (`WorldMap.pins`) point by id at a place, NPC, encounter, treasure, adventure,
      chapter or another map of its world, or are a note; *Pin* and a tap open a filtered
      list, *New place here* or a note. Drawn as the element's token, the name beside it
      when zoomed in; a card opens the target, renames the pin, removes it; dragged pins
      move. A pin whose target is gone, or left in another world, stays grey with the name
      it had. A place's page lists *On the map*, each opening the map at the pin. *Lay a
      map on it* draws where another map lies (`parent`, `frame`): its outline opens it,
      the map shows the path of maps it lies in and says when the frame and its own scale
      disagree by more than a tenth; never on itself or what lies in it, nor a world's map
      on an adventure's. A sharper picture stretches pins and frames along
- [x] **Maps, step 3: layers and names** (2026-11-27, MAPS.md §7): every pin and name sits
      on a layer (`WorldMap.layers`, `MapLayer`); a new map starts with *Places*, *Names*,
      *Roads* and *Notes* in the gamemaster's language, and a map from before gets them on
      first opening. The panel beside the map shows or hides each layer for the user alone
      (`Place.map_layers`), locks one against moving what is on it, chooses the one the
      tools add to, and under ⋯ renames, sets what a newcomer sees, shows it only from the
      current zoom in, moves it up or down, deletes it (its contents moved or deleted).
      *Name* writes words on the map (`MapLabel`) in four theme styles, sized in the
      picture's pixels so they scale with the map, turned for a river or a range, hidden
      below 5 px; dragged to move, a card to edit or remove
- [x] **Maps, step 4: roads and travel** (2026-11-27, MAPS.md §8): roads, trails, rivers,
      sea routes and ways across country drawn on a map (`MapRoute`), on *Roads*, their
      stretches by terrain (`RouteStretch`, the 2024 travel terrains, difficult or not)
      chosen while drawing, lengths from the scale; drag their points, split or shorten
      them. *Travel* walks a road between two of its points or from where the party is,
      stretch by stretch through the travel service (`travel_route`, `Leg`, `speed`,
      `Plan.minutes`), each at its terrain's pace with its navigation (none on a path),
      foraging and encounter distance, nights falling between stretches; the journey is
      kept as one with the party's place on the road (`Journey.route_at`), which the map
      marks. Drawing tools read the pointer before anything on the map, so a drag draws
      over roads, pins and names too
- [x] **Maps: pins to every object** (2026-11-27, MAPS.md §6): characters, quests,
      factions, handouts, session notes and entries of the world's books (searched in the
      pin dialog, homebrew included) besides the first seven kinds; players never see pins
      to handouts, session notes or hidden quests. The ⌘K search's five unnamed kinds
      (item groups, weapon masteries, table groups, recipes, crochet patterns) got names.
      A world map now takes the places, NPCs, encounters and treasure of every adventure,
      named with their adventure; an adventure's map keeps to the world's and its own
- [x] **Maps: "On the map" everywhere** (2026-11-27, MAPS.md §3): the pages of places,
      NPCs, encounters, treasure, characters and handouts, and each quest and faction, list
      the pins to them and offer *Pin on a map*, which opens the map ready to pin it. Under
      Docker the tiles have a volume of their own (`paravent-maps`), so a rebuilt container
      (`sync-server.sh`) no longer loses them
- [x] **Maps: the players hear of a shown map** (2026-11-27, MAPS.md §9): a public log
      entry whose toast reaches every player and opens the map. Players now read the
      table's world's log too (characters are world-free, so they read none before)
- [x] **Maps: the party's trail** (2026-11-27, MAPS.md §8c): each journey along a road
      kept as a dotted line with when and how far, shown per user, to players at the
      gamemaster's word, cleared under its ⋯
- [x] **A monthly budget for the Claude API** (2026-11-27, TRANSLATION.md §7 note):
      `PARAVENT_TRANSLATE_BUDGET`; nothing is sent once the month's estimate reaches it,
      runs stop saying why, the overview shows what is left
- [x] **Maps: the party anywhere, finding, journeys in the note** (2026-11-27, MAPS.md
      §6, §8c): the *Party* tool puts the party off the roads, drawing the way onto the
      trail if wanted; a search field finds pins, names, roads and framed maps; *End the
      session* lists the trail's journeys with the places nearest their ends
- [x] **Maps: curved names** (2026-11-27, MAPS.md §7): a *Curve* slider on a name's card
      bends it along an arc as it is dragged, drawn the same in the map's picture. Menus
      of the page no longer fall beneath a map (its panes kept in their own stacking)
- [x] **Maps: the world's map style** (2026-11-28, MAPS.md §7b): editable and own name
      styles, the hex grid's colour, the pins' names, each kind of pin's icon and colour,
      for all of a world's maps and their pictures; a hover card on every pin; a name may
      take its own look (height, colour, font, spacing, opacity) over its style's; the cards on
      the map move by their heading and close with Esc
- [x] **Maps: locks for one thing and for the whole map** (2026-11-29, MAPS.md §7): a lock on the card of a
      pin, name or road keeps that one from being dragged or reshaped, whatever its
      layer; its other edits stay open. **Lock map** in the toolbar does it for the whole
      map, so panning never drags a pin or a name; a pin's hover card shows its title
      image, cover or map thumbnail above its token
- [x] **Accessible, faster, and the site shows it** (2026-11-30): axe-core run over 28
      screens at desktop and phone width; mended — the top bar's log, journal and search
      named by their words (the counts hidden from a screen reader), the editor's buttons
      named by hidden words beside their glyphs, the log's filter links say which is
      chosen with aria-current, an empty result list is no listbox and its "show all" and
      book links are choices, the chapter pager at a chapter's head is no second landmark
      and the sheet's columns no asides, a downed or dead combatant's row keeps full
      strength (grey token, muted name) so its chips and buttons stay readable, the map
      toolbar's hidden words stay readable to a screen reader, and a skip link leads past
      the bar. The tracker's damage form takes the sheet's sizes and the mono face, its −
      and + named. Pages travel gzipped (a page of 130 KB is 23 on the wire, the
      stylesheet 256 → 53 KB) and versioned assets are kept for a year; the glossary
      ranks the linked names once (603 → 71 ms a page). The website's screenshots are
      taken again from the app as it is now
- [x] **The themes checked** (2026-11-30, THEMES.md): 36 screens, the gamemaster's and a
      player's, at desktop and phone width, in Paravent light and dark and Tome dark (Tome
      light was the audit's): nothing the unification brought breaks in either theme or
      scheme, and the text of labels, captions, hints, chips, the pager and the
      destructive button keeps at least 5.3 : 1 against its ground in all four. Found and
      mended: a player's map without a scale left its finder alone at the toolbar's end;
      it now fills the bar
- [x] **Maps reviewed, the party in pictures and for Claude** (2026-11-30, MAPS.md §9,
      §9b, §9c): a review of the map work found no leak in the players' routes, and these
      mended — a picture handed to characters drew pins players may not read (now left
      out, the trail too unless shown); a quest of particular characters showed on a map
      every player sees; an entry of the books showed without the player books' check;
      the names of frames, roads and trail legs reached the page as markup (now text); a
      model without a price escaped the month's budget (now counted at the dearest rate).
      The picture draws the party and its trail when ticked. Claude reads where the party
      is and its trail (`list_maps`) and starts it on a draft's map (`place_party`). The
      players' map on a phone: no "No scale yet", a shorter map box
- [x] **Tidying** (2026-11-30): 17 CSS classes nothing used removed, near-twin breakpoints
      merged (767 → 760, 600 → 640, 1180 → 1199, 999/1000 → 1023/1024); the chapter
      editor's Save sticks to the screen's foot while its form is in view; the sheet and
      the party cards share one hit point form; the sheet's file path is the name's title
      for the gamemaster, not a line of its own
- [x] **The unification's leftovers** (2026-11-30, DESIGN.md §2 *As built*): one stat
      tile for the sheet, the party cards and the wizard (four looks before); one pager for
      books and adventures (`app/ui/pager.py`); the wizard, level-up and prepare spells on
      the common header (*Character*); drop-downs in a row as wide as their longest choice;
      the translation editor numbers its passages (the path as the title), shows no English
      as a placeholder and grows its fields with the text; the sound library's row laid
      out for a phone and one to a line on a desktop
- [x] **Touch, type, colour and the phone** (2026-11-30, DESIGN.md §2 *As built*): on a
      touch screen every small button, field and select is 44 px, and a chip in a line of
      text gets a 44 px tap area around it; the glossary saves its page with one sticky
      Save (`POST /glossary/terms`, only what changed); the X-card is big on the safety
      page. Type: ten size tokens instead of 29 values, radii only the three tokens,
      tabular figures everywhere. Phone: rows keep their chips, the player home its title
      and *New character*, the wizard one bar at its foot, no scroll box inside the page
      (prepare spells, search), *What's new* folded, the table's tools as tiles, a smaller
      statblock head, tables and search chips that scroll and say so. Colour: hit points
      neutral, red when hurt; info notes neutral. Components: empty states for quests,
      factions and followers, empty texts that name their button, a positive one on
      *Check links*; the wizard's choice cards framed again (a picker's reset had reached
      them); sliders in the accent and file fields with a real button; the log's rows
      without a number lose their dotted box; folded panels without a gap; two levels of
      heading; the book reader's pager at the head too and its A–Z in a row; roll tables
      keep their ranges on one line and roll their die
- [x] **One frame for every page** (2026-11-29, DESIGN.md §3 *The page frame*): every
      page opens with one header (`page_head`, `app/ui/heading.py`): the area it lies in
      from a fixed list (*The table, World, Adventure, Character, Settings, Homebrew,
      Books, Help*), its one h1 — 33 screens had none: the sheet, log, search, help, every
      form and confirm — and its actions on the right, however long the lede. Width by
      kind of page: lists, tools and dashboards 1320 px with two columns of rows where they
      fit; prose 760 (help, journal, log, search); forms and questions 640, centred.
      Form pages share `form_page` (the title above the panel, not inside it); asking
      before deleting shares `confirm_page`: the question as h1, one solid button, one
      Cancel; withdrawing a handout asks too. One primary per view (a section's *New …*
      and a row's *Open* are plain buttons). A reference entry has a rail from 1280 px for
      what links to it and its names; long lists of short entries in the books flow into
      columns. Help pages take their title from the text
- [x] **Fixes from the UI audit** (2026-11-29, TODO.md): the world's settings opened as
      a page go to its edit page instead of the dialog's bare fragment (the dialog asks
      as htmx does); a character without a name is "Unnamed character", not "?", on its
      followers, story, bastion, level-up, prepare spells and the tracker; the
      translations' and the 5eTools data page's tables were clipped to nothing (a
      `width:0` wrapper); skills, actions, senses, subspecies and objects carry their own
      kind, not "Rule"; a book chapter without a name is linked by its book's; More lights
      only where it holds the current section; the books' entries light *Books*; one
      `.page-head` rule instead of two
- [x] **Maps: a tidier screen** (2026-11-29, MAPS.md §4): one toolbar with the drawing
      tools and the map's settings in two groups and the finder at its end (settings as
      icons below 1200 px, scrolling on a phone); the scale badge beside the title; the
      map fills the window; what a tool says is a chip over the map and the road's
      terrain bar floats over it; the layer panel with a quiet heading, the current
      layer marked, rows aligned
- [x] **Maps: a cache gone is cut again** (2026-11-27, MAPS.md §4): a missing thumbnail
      or tile starts the cutting as opening the map does (a failed one only by opening);
      `python -m app.cli maps tiles` cuts every large map's missing tiles at once. Found
      on the way: a map whose cache went while the server ran was never cut again
- [x] **Maps: the hex grid** (2026-11-27, MAPS.md §8b): a hex grid over a map sized by its
      scale (`MapGrid`: across flat to flat, on a side or a corner, lined up with a tap on a
      printed hex), drawn on a canvas beneath the layers, shown or hidden per user as a
      layer; the ruler counts hexes
- [x] **Maps: the players' view** (2026-11-27, MAPS.md §9; `app/routes/player_maps.py`):
      *Show to players* on a map, *Players see it* on a layer (new maps: names and roads);
      players find the table's world's shown maps under **Maps**, with only what lies on
      their layers (pins as their kind's disc and name, a note's text, no target notes or
      links), frames and paths of shown maps, the party, the ruler and the grid; held on
      the server, tiles and picture included
- [x] **Maps: a map as a picture** (2026-11-27, MAPS.md §9b; `app/services/map_picture.py`):
      the part in view or the whole map drawn by Pillow with the layers ticked and the grid,
      downloaded or shared as a handout (`HandoutService.share_picture`)
- [x] **Maps: Claude's pins** (2026-11-27, MAPS.md §9c; `app/mcp/maps.py`): `list_maps`,
      `pin_on_map` (by name, on a name written on the map or at pixels) and
      `remove_map_pin` on the maps of Claude's own drafts
- [x] Wizard state when going back a step — checked 2026-11-02 (CHARGEN-WIZARD.md §6): answers
      live in the draft's file, a step is a GET of them, and a changed answer marks later
      steps for review without dropping them. Typed text followed by a footer click now
      saves and goes, rather than losing the click to the form's swap
- [x] Develop watcher in ALL JSON files to be re-read if anything changes — `app/store/watcher.py`;
      UI update on change still pending, as there is no UI yet

## Translation (TRANSLATION.md)

- [x] **What the Claude API cost** (2026-11-27, TRANSLATION.md §7 note;
      `app/services/api_costs.py`): each answer of the machine drafts and name suggestions
      priced by its tokens and model; a run's cost in its progress and in a toast as it
      ends; the months' sums beside the translations, on the overview. The API exposes no
      credit balance, so the month is to compare with what was topped up
- [x] **Translations sent alone to the server** (2026-11-27, README *Updating the server*):
      `./sync-server.sh --translations` sends only the library's `i18n/` folder, for a
      server without a translation key; no code, no rebuild, no restart (the stores follow
      their files' times), the server's translations backed up first, nothing there
      deleted, files newer there listed
- [x] **UI string catalogue** — shipped `app/i18n/en.json` + `de.json`, overridable and
      extensible from `library/i18n/ui/<lang>.json` (TRANSLATION.md §5 note). Per-key English
      fallback, plurals, translatable errors. A language selector on every page, logged in or
      not; the choice is stored on the account and in a cookie. Completeness is tested
- [x] **Term glossary** — 2026-10-19: `library/i18n/<lang>/_glossary.json`,
      `{category: {English: name}}`, read again when the file changes (an import is a file
      dropped in). Named on any reference page by the gamemaster, or on `/gm/glossary`
      (settings gear), which lists the most-linked unnamed entries first (a 0.2 s count of
      every entity tag in the corpus). Conditions and skills take the UI catalogue's names
      without a glossary entry. Search and the ⌘K palette match localized names; titles and
      tooltip headers show them, with the English name beneath; so do the sheet, the party
      cards, the encounter builder, the combat tracker and the players' fight view.
      Paravent ships no names. `python -m app.cli glossary fill de` lists every name
      still to give as `"-"`, which reads as missing everywhere, and `/gm/glossary/open`
      lists them by category, 100 to a page, to type in and save together, with names
      suggested through the machine translation's API key, taken only when saved (2026-10-25)
- [x] **Label substitution in the tag renderer** — 2026-10-19: the target resolves in
      English, the label comes from the glossary (before slot 3). Entity tags only
- [x] **Statblock words** — 2026-10-21, `app/ui/rules_text.py` + `rules.*` in the UI
      catalogue: spell school, level, casting time, range, duration; creature size, type
      (gender agreement), alignment, tags, speed, senses, damage types, condition
      immunities, saves, skills, CR/EP, legendary sentence; on reference pages, previews,
      the sheet and the search palette (TRANSLATION.md §4 note); dice as "2W6" in German; attack, hit,
      save, DC and recharge labels; composed names for made magic items ("Langschwert
      +1"); feature texts on the sheet from their records, class features with an editor
      of their own
- [x] **Translation store + per-passage fallback** — 2026-10-21, `app/services/translations.py`:
      every string of a record's text is a passage addressed by its path, falling back to
      English one by one; `library/i18n/<lang>/<category>.json`, one file per book or
      adventure. Shown on reference pages, statblocks (tracker too), previews, rulebook
      chapters, adventure sections, sheet spells and features, and the creature
      descriptions players read in Details, and the DM screen and quick reference
      and fluff on reference pages, and the wizard's descriptions, subclasses and
      subspecies included (TRANSLATION.md §5 note)
- [x] **Staleness per passage** — each passage keeps the hash of the English it translates;
      changed English still renders, marked; a vanished passage is an orphan, counted on
      `/gm/translations`, never dropped
- [x] **Translation UI** — 2026-10-21: the side-by-side editor with tag chips
      (`/gm/translate/…`, "Translate the text" on each page), and `/gm/translations`:
      coverage per category and book, the most-linked untranslated first, outdated and
      orphaned translations
- [x] **Machine drafts** — 2026-10-21, `app/services/machine_translation.py`: the Claude
      API (`PARAVENT_TRANSLATE_API_KEY`), glossary terms supplied, tags verified, stored as
      drafts and marked until confirmed; per record or in the background for the
      most-linked entries, a rulebook or an adventure. **Drafts to review** and **partly
      translated** records (2026-11-03): each listed, opened at its open passages, confirmed
      or machine-translated again at once; and one run over everything players read
- [x] **Import a 5eTools-format translated corpus** — 2026-11-11,
      `python -m app.cli translations import <folder> <lang>` (`app/services/corpus_import.py`):
      matched on `(category, name, source)` (the English name from `ENG_name` where the
      corpus translates names), entries, descriptions, rulebook chapters and adventure
      sections; a passage kept where its links are the English's; drafts unless
      `--reviewed`, the table's own translations kept unless `--replace`, names into the
      glossary; also from `/gm/translations`, checked first, run in the background (TRANSLATION.md §7 note)

### Units — a separate system, not a language feature

- [x] **Per-user unit preference** for typed fields — 2026-10-19, `app/services/units.py`:
      stored on the account (`User.units`). **Since 2026-10-25 set by the language
      switch** (English feet, otherwise metres; `units_for_language`), the separate
      "Units" menu and `POST /units` gone. Statblock speeds and senses, spell ranges
      (reference page, sheet, tooltip), weapon ranges, item weights, the sheet's and party cards' speed, the wizard's speed
      and darkvision. `Page.u` formats; decimals take the language's separator
- [x] **Use the official German conversion `1 ft = 0.3 m`**, never `1/3.28` — printed German books
      say 18 m for 60 ft, not 18.3 m. Also 1 mile = 1.5 km and 1 lb = 0.5 kg
- [x] Prose units are **left alone**. 39,315 unit mentions sit in untagged prose and `{@area}` is a
      map link, not a distance. Optional render-time annotation only; never a rewrite
      **Metric hints** (2026-11-12, `UnitFormat.prose_hints`): a reader in metres sees
      "60 feet (18 m)" beside each clear mention, the text unchanged (TRANSLATION.md §6 note)

## Player Character

- [x] **Wizard UX specified** — CHARGEN-WIZARD.md + `design-reference/13-chargen-wizard.html`:
      both edition orders, mobile-first shell, per-step data sources, validation and back-navigation
- [x] `app/models/pc.py` — the character record (documentation/CHARGEN.md G6). Stores
      **chosen options, not resolved state**: no HP, AC or DC field exists, so a corpus update
      or a change to the declared books re-derives the sheet instead of corrupting it. A test
      asserts no derived field is even present. Stored as **one file per character** in
      `library/characters/` — see the character sheet entry below
- [x] **The choice engine** — `app/services/chargen/` (CHARGEN-WIZARD.md §8 step 1): what the
      world's books offer, one reader for `choose`/`weighted`/`defaultData`, prerequisites, the
      level plan (subclass, ASIs, optional features, spells) and the steps of a draft, its
      answers kept in `choices` so an earlier change shows what it invalidated
  - [x] **The wizard** — `/chargen/new` from `/play` or `/gm/characters`, a draft saved from
        the first step, one form per step with the derived panel live; Species and Class done
        (CHARGEN-WIZARD.md §8 step 2), Abilities (array, point buy, a logged roll final unless
        the world allows re-rolls, manual) and Background with the 2024 +2/+1 (step 3); the
        other steps on the generic question renderer; Features — increases or feats, class
        options with their text, hit points average or rolled (step 4); Skills with where each
        comes from, Equipment packages worn as they are chosen (step 5); Spells with counts,
        level chips and previews, subclass lists included (step 6); Details, a review with every
        derivation, and Finish into a ready character (step 7). The gaps still open are listed
        at the end of CHARGEN-WIZARD.md §8
- [x] `app/services/character.py` — derived stats (documentation/CHARGEN.md G2): proficiency
      bonus, HP, AC (unarmoured, light/medium/heavy, and both Unarmoured Defense variants),
      saves, skills, passive Perception, spell save DC and attack bonus, plus an evaluator for
      the `preparedSpells` formula. Every value carries its **derivation** (`"Chain Mail 16 +
      no DEX (heavy) + shield +2"`) so the wizard can explain itself rather than just report.
      Hit dice, the skill→ability map and armour AC are **read from the corpus**; only the
      formulas are hardcoded, because only they are prose upstream
  - [x] Multiclass spell slots (G3) — the hardcoded multiclass table in `app/services/sheet.py`,
        used only when more than one class casts; a single caster reads its own class table
- [x] `data/rules/abilityscoregen.json` — standard array, 27-point budget, cost table and the
      roll method (documentation/CHARGEN.md G1). The cost table was read out of
      `variantrules.json`'s rendered table rather than retyped; the array and budget are prose
      upstream, so they are hand-authored with their provenance recorded in `_meta`
- [x] **Character file format** — documentation/CHARACTER-FORMAT.md, `character.schema.json`
      (generated; a test keeps it current) and a worked example. One readable JSON file per
      character, editable by hand: compact `"Name|SOURCE"` references, a `state` block for play,
      and `overrides` for values the rules cannot derive (a Ring of Protection, a homebrew class),
      shown on the sheet as overrides. `app/store/characters.py` — a broken hand edit keeps the
      last valid version and says why; a dropped-in file appears; a deleted one disappears.
      **Ownership is by username** (`"player": "tenewaja"`), readable in the file; renaming a
      player follows into their files, and old `player_id` files are converted on start.
      Second example: `documentation/examples/brunhild-ironvow.json`, a level 8 dwarf paladin
      **Maximum HP** comes from `hit_points` — `average` or `rolled` with one result per level,
      CON added per level — and is written to `state.hp_max` on every change; a long rest
      restores `hp` to it
  - [x] **Features that change numbers** — `app/services/traits.py`, by feature name and
        book: Aura of Protection, Diamond Soul/Disciplined Survivor, Jack of All Trades,
        Remarkable Athlete (2014), Unarmored/Fast Movement, Dwarven Toughness, Draconic
        Resilience, Dance bard defense, Defense, Tough, Alert, Mobile, Speedy, Observant.
        Brunhild no longer needs overrides. Chosen options (fighting styles…) now show on the
        sheet. **Resilient** (2026-10-22): the save of the ability it raised, kept in the
        file's `saving_throws` by the wizard and level-up; a file without it is asked once
        on the sheet. **Worn magic items**: equipped,
        and attuned where required, an item adds its typed saving throw, spell attack, spell
        save DC and ability check bonuses, named in the explanation (Cloak of Protection,
        Wand of the War Mage, Rod of the Pact Keeper, Stone of Good Luck); a worn AC item
        now needs its attunement too. **Damage resistances, immunities, vulnerabilities**
        (2026-10-22): from the species, subspecies, feats and worn (attuned where required)
        items, as their records type them, each titled with its source; on the skills pane
        and the tracker's character panel, and counted when a rolled attack hits the
        character. A choice — a dragonborn's ancestry, Boon of Energy Resistance — is asked
        once on the sheet and kept in `resistances`; **Rage** is a switch on the sheet and in
        the tracker (`state.raging`, ended by a rest) that resists bludgeoning, piercing and
        slashing; **Evasion** applies to Dexterity save effects
- [x] **Character sheet** (design-reference/16) at `/characters/{id}` — three columns on desktop,
      two on iPad, five views on a phone. `app/services/sheet.py` derives everything from the file
      plus the corpus: AC from equipped gear, HP across multiclass levels, slots (own table,
      multiclass table, pact magic, subclass casters), attacks, spells with real data and cantrip
      scaling, class/subclass/species/background features. `app/services/play.py` applies the
      rules behind every button: damage/heal/temp HP, concentration saves, death saves, slots,
      casting, resources, conditions, exhaustion, short and long rests, hit dice, and every roll
      with three-state advantage. The player opens only their own characters; the gamemaster
      opens all of them and manages them at `/gm/characters`. **Carrying** (2026-11-12): carried weight, coins included, against carrying capacity (Powerful Build doubling it) on the gear pane (CHARACTER-FORMAT.md §4). **Magic items** (2026-11-19, `app/services/item_charges.py`): attunement set on the gear pane, at most three items (an artificer four to six), its count shown; an item's charges as its book types them, spent and given back with a tap, back at each dawn, dusk or midnight the world's clock passes or after a long rest, each logged; the party cards show each character's attuned and charged items with what is left. **Spells from items** (2026-11-19): the spells an item casts (`attachedSpells`: at will, or for so many charges) are listed on the spells pane under "From items", attuned where the item asks, cast like the character's own — damage, saves sent to the fight, healing — the charges spent instead of a slot; an item naming a printing outside the world's books casts the world's own. **Unidentified and cursed items** (2026-11-21, `app/services/identify.py`, CHARACTER-FORMAT.md §3): handed out unidentified, seen as its looks and working as its base item until the gamemaster identifies it; a cursed item binds its bearer once attuned until the curse is lifted. An item states its own save DC ("save {@dc 15}"), and where its text allows a charge more for each level (up to "no more than 3 charges"), the cast form offers the levels with their cost; attuning keeps to who the item asks for (`reqAttuneTags`: a class, a species, a spellcaster; alignment and the like left to the table). **Deleting** (2026-10-21):
      from either list, after a confirmation that says it cannot be undone (and if the
      character is in a running fight); a player only their own, the gamemaster any
- [x] **Live updates** — `app/services/events.py`: every change, from a button, another screen
      or a hand edit of the file, reaches every open sheet over Server-Sent Events (measured:
      ~60 ms from a button, ~0.2–0.6 s from saving the file). The shared dice log shows the
      gamemaster a player's roll as it happens. HTMX 2.0.4 vendored in `static/js/`
      **Dice sounds** (2026-10-22, `static/js/sound.js`, `app/routes/rolls.py`): the device
      that rolled hears the dice, made with the Web Audio API (no files); a natural 20 adds a
      chime, a natural 1 a "wah-wah". Told by an `HX-Trigger` on the roll's answer — sheet,
      party card, tracker, and the reference page's local chips. On/off per device in the
      user menu. A natural 20 or 1 lights up its row in the sheet's log and the party card
      **The players' cues** (2026-11-23, `app/ui/cues.py`, `static/js/sound.js`): made the
      same way, heard on a player's device when something arrives for them — a handout
      (parchment and two bells), their turn in a fight or a chase (a drum and a gong), a
      check or save called for them (a horn call), a level granted (a fanfare), a shop
      opened or a chase begun (a bell) — and on the gamemaster's only the X-card's faint
      tick. An element carries `data-cue="<sound>|<key>"`; the script plays a key the first
      time it appears after the page loaded (never at load, never twice, the most urgent
      of several), under the same switch as the dice
- [x] **First wizard for character generation** — built 2026-10-18 (CHARGEN-WIZARD.md §8): any
      starting level, both rule editions, from a draft to a ready character with its sheet
      **The last gaps** (2026-11-02, §8): an ability increase past 20 refused, here and on level
      up; a 2014 background's personality, ideal, bond and flaw tables, in the translation
      where it has them; a Path of the Giant's and an Arcane Archer's cantrip; height and
      weight rolled into the appearance. Left: the other choices a feat brings
- [x] **The sound desk** — 2026-10-31, documentation/SOUND.md: a library shared by every
      world (`library/sounds/`, in the backups), a slide-over with pads, a speaker page
      on the device by the loudspeaker, layered loops, crossfaded music, scenes,
      `{@sound Name}` in texts and a sound when a fight starts. Tested by the user
      2026-11-02
- [x] **Naming styles** — 2026-11-01, documentation/NAMES.md: a pattern for the full name
      and a definition of each part, so any setting's names can be built; the books' tables
      as styles (in memory), six starters, the table's own in `library/naming_styles.json`;
      the NPC generator through them; `list_naming_styles` and `generate_names` over MCP.
      **The workshop** at `/gm/names`: a form and raw text, thirty samples to reject,
      starters copied; used by the generator,
      the wizard's "Suggest a name" and Claude; **race and culture** replaced the per-world
      choice the same day: a style and an NPC carry them, a fallback serves what has no
      style, the workshop is a race index with search, and MCP has research rules. **Invented sounds** (groups and syllable
      templates) and checks: banned sounds and words, consonant clusters, samples that
      run out or start alike. **Learned names** from pasted examples, **kin** from a parent
      chosen when naming, with each person's name parts kept, and **Claude's drafts**,
      offered nowhere until accepted. **Languages, creatures and places** (2026-11-09):
      a style made for one language comes first for its readers and never by itself for
      others; a creature of an encounter finds its style by its subtype, name or a
      style's alias, and "Shown as" rolls a name with a dice button and a menu of other
      styles; a style may name settlements, waters, landscape or taverns, with nine
      starters and the same dice in a place's name; a group named one by one, in the builder and the tracker. **A world's styles** (2026-11-09, NAMES.md §5b): a world ticks the styles its names come from, nothing ticked being all; every roll and menu in it keeps to them; the workshop keeps to a world and names its peoples no style serves, joining a people's English and translated name and offering the alias, or a draft researched by Claude through the API, for every such people at once if asked (three at a time), and listed for Claude over MCP (`unserved_peoples`); Claude drafts styles for a world and may choose a world's styles
- [x] **Fluff in the wizard** — 2026-11-01, CHARGEN-WIZARD.md §8: a line of what the books
      say on each species, class, subclass and background card, all of it with its picture
      folded above the cards once chosen
- [x] **Starting gold and the shop** — 2026-10-31, CHARGEN-WIZARD.md §4 Equipment: a 2014
      class's `goldAlternative` rolled instead of the packages, logged and final; a shop on
      the step for any purse (the 2024 gold packages too), kept in `choices` and derived
      into the inventory and coins, with a purse that stays in view
- [x] **Levelling up** — CHARGEN-WIZARD.md §9: the gamemaster grants a level (one character or
      the party), the player answers only what it brings — subclass, increase or feat, new
      options and spells, hit points — on any character, wizard-made or hand-written.
      **Multiclassing**: which class gains the level, the open classes by their minimum
      scores (2014 `requirements`, 2024 `primaryAbility`), a new class's reduced
      proficiencies on the sheet and its skill or tool asked, its spells counted as if
      it were alone. A 2024 bard/sorcerer/warlock's prepared list grows on level up;
      one spell, invocation, maneuver or Metamagic option may be replaced, and a 2024 Fighter's Fighting Style. **The other choices a feat brings** (2026-11-09, `app/services/chargen/feat_choices.py`): a feat's maneuvers, invocation, style or Metamagic, Weapon Master's weapons (the file's new `weapons`) and prose choices such as Elemental Adept's damage type, in the wizard and on level-up; the sheet counts species' and feats' armor and weapon training; a repeatable feat taken twice asks its choice and its ability increase each time; the 2024 Weapon Master's weapon kind is chosen on the sheet until a long rest
- [x] **Spells from feats, species and backgrounds** — 2026-10-26,
      `app/services/granted_spells.py`: Magic Initiate (the 2024 Acolyte's, Guide's and
      Sage's origin feat, or taken later), a high elf's cantrip, a tiefling's Hellish
      Rebuke… asked in the wizard and on level-up, kept in `spells.granted`; on the sheet
      each is tagged with its grant and cast with its own ability (save DC, attack,
      healing modifier), and a once-per-rest casting without a slot is a resource
      ("Bless (Magic Initiate)") that Cast spends ("Free") and a rest restores
- [x] **Choices between features** — 2026-10-26, `app/services/feature_options.py`:
      Hunter's Prey, Totem Spirit, Divine Order and the rest, and a subclass spell list
      (Circle of the Land): asked in the wizard and on level-up, kept in the class's
      `options`; the sheet shows only the option taken
- [x] **Preparing spells** — CHARGEN-WIZARD.md §10: `/characters/{id}/prepare` from the
      sheet, from the class list or the spellbook, the count from the class's
      progression or formula (the 2014 half casters' division now read); a subclass's
      always-prepared spells on the sheet, marked and not counted
- [x] **Expertise** — CHARGEN-WIZARD.md §11: asked in the wizard and on level up, from the
      proficiencies held; class features from `data/rules/expertise.json` (prose upstream,
      checked against the corpus), feats from their own `expertise`. A feat taken on level
      up now asks its own skills, tools and languages too

## Tests

- [x] JSON Database handling — `tests/test_jsonfile.py`, `tests/test_gamestate_store.py`
- [x] Reading 5eTools Datamodels — `tests/test_models.py`, `tests/test_copyresolver.py`,
      `tests/test_compendium_store.py`
- [x] Reference root never written — `tests/test_two_roots.py`, 16 tests: derived paths, the
      configured/unconfigured split, the write guard (including library == corpus), change
      routing for homebrew-under-library, and an end-to-end write landing in `library/`
- [x] Full-corpus load: every key read or named, 0 validation failures — the corpus check
      (`python -m app.cli corpus check --strict`, exit 1 on an error) holds the real corpus;
      `tests/test_corpus_check.py` holds its rules (loaded, skipped, unknown keys, validation,
      counts), `tests/test_classes.py` (40 tests) the class group and both lookups
- [x] Resolver: for each measured source set, every name with several printings in its books
      resolves to one entry from them — `tests/test_resolver_corpus.py` (2026-10-21). Six
      names fall back to declaration order, flagged `AMBIGUOUS`, and are listed in the test
      so a new one fails: the Shadow Mastiff and five adamantine ammunitions (TECHSTACK.md §6c)
- [x] Resolver: a reference outside the declared set yields the "not in your books" state, not a
      wrong entry and not an exception — same file, down to the rendered link
- [x] Supersession picks the reprint and still exposes the superseded printing —
      `tests/test_printings.py`
- [x] Projections: `cr`/`type`/`size` coerce correctly from every shape, absent included —
      `tests/test_projections.py`; search and palette — `tests/test_search.py`
- [x] Translation fallback: an untranslated passage renders English and is marked, never
      empty — `tests/test_translations.py`
- [x] Tag label substitution keeps the English target: `{@spell fireball}` in German prose still
      resolves to Fireball and still respects the source set — `tests/test_tags.py`
      (2026-10-22), against the corpus for a 2014 and a 2024 world
- [x] `source_hash` mismatch flags but does not suppress a translation —
      `tests/test_translations.py`
- [x] Unit conversion matches the published German values (60 ft → 18 m, 5 ft → 1,5 m) —
      `tests/test_units.py`
- [x] Encounter difficulty — `tests/test_encounters.py`: the committed tables equal a fresh
      extraction from the books, the DMG's four-goblin example, every multiplier step
- [x] Popup Elements — `tests/test_insert_search.py`
- [x] Login, authentication, role guards — `tests/test_auth.py` (service + CLI),
      `tests/test_auth_routes.py` (setup, login, logout, guards, screens, static assets)
- [x] Character format, store, sheet, play rules, live updates — `tests/test_character_format.py`,
      `test_character_store.py`, `test_sheet.py` (incl. Lyra, multiclass, Warlock, 2014 vs 2024
      Paladin, Eldritch Knight against the real corpus), `test_play.py`,
      `test_dice_text_events.py`, `test_character_routes.py`
- [x] Player management and language switching — `tests/test_players.py`; catalogues and
      negotiation — `tests/test_i18n.py`

2756 tests, about seven minutes for the whole suite in one process (14 before 2026-11-12). What made it
slow, found by profiling: a character sheet dumped every class and subclass feature to
plain data for each build (now `CompendiumStore.dumps`, once per load — a sheet takes
5 ms instead of 21, which the tracker and party cards feel too); every test app built the
MCP server's forty tools (now on first use, `tests/conftest.py`, the `mcp_server` mark for
tests that talk to `/mcp`); passwords hashed at the app's bcrypt cost (cost 4 in tests).
`pytest -n auto` (pytest-xdist) runs it on every core in about 2½ minutes. In the app, the
tracker keeps each character's sheet per state (`CharacterService.sheet`): a click built up
to 26 sheets for four characters, and took 60–134 ms; now 25–37 ms. Measured again
2026-11-16 (three characters, the real corpus): a tracker click 16 ms, the sheet 38 ms
(33 since its spell and feature texts are kept as drawn, per books, language and glossary),
the party view 23 ms (from 59: the world's ships are kept per set of books, and the
books' small tables are indexed by caption once per load instead of walked on every page).

---

## What was built in the data layer

- **Pydantic models for 47 compendium categories** (43 models) plus the library's schema.
  Validated against the full corpus: 21,981 entries, 0 failures (5eTools 2.41.0).
  The compendium models are deliberately *lossless*: unknown upstream fields are preserved
  rather than dropped, because the 5eTools schema grows with every published book.
- **`_copy` inheritance resolution.** 25% of the bestiary (1,144 entries) is a patch against
  another entry rather than a record. All `_mod` modes that occur in the corpus, the twelve of
  `_copy` and the eight of monster templates, are implemented; an unrecognised mode is reported rather than silently skipped.
- **In-memory compendium store** with ranked substring search across every loaded category.
- **Atomic-write JSON CRUD** for game state, safe under concurrent writes.
- **File watcher** that reloads on any JSON change without a restart.
- **FastAPI app** exposing read endpoints for the compendium.

## Measured against the real corpus

| Metric | Value |
| --- | --- |
| Corpus size | 499 files, ~114 MB, 94 entry keys, 26,918 entries |
| Entry keys loaded | 89 of 93 read, the other four not content (2026-11-12) |
| Entries loaded | 21,981 distinct in 47 categories (3,559 made from magic variants), from 186 files (2.41.0) |
| Fluff records | 6,725 from 144 files, 19 categories, 0 failures |
| Class group | 30 classes, 315 subclasses, 677 + 1,397 features — every count matches the files |
| Validation failures | 0 |
| Unresolved `_copy` directives | 0 |
| Unknown `_copy` modes | 0 |
| Cold load time | ~3.8 s (everything: compendium, fluff, lookups, indices, library); ~1 s from the snapshot |
| Search latency | ~10 ms over every category; 1–15 ms scoped to a world |

Coverage is complete (2026-11-12) and the cold load stays under four seconds; a restart
with nothing changed takes about one, from the parsed snapshot in `reference-cache/`
(TECHSTACK.md §3, 2026-11-12), not a database.

## Translation

**No longer a blocker.** The earlier entry here said cross-language work was blocked until a
German corpus existed. The design in TRANSLATION.md removes that dependency: a translation is a
**text-only lookup over the English record**, and tags in translated text resolve through the
English keyspace. Cross-referencing therefore works at 0% translation coverage and at 100%, with
no code path that waits for a corpus to appear.

Scope reminder: **pure 5eTools format only.** A translated corpus in 5eTools format imports
directly on `(category, name, source)`. Foreign schemas (Foundry VTT and the like) are explicitly
out of scope — they carry no `{@...}` tags and no join key, which is the whole reason the overlay
model exists.

What is still true: Paravent ships no translation, exactly as it ships no 5e content.

## Next, in dependency order

> **Done 2026-10-09:** the two-root split; **all of corpus Phase 1** (5 class categories, both
> `generated/` lookups, the 5,984-record fluff join); and **the reference index + source-set
> resolver** with `SourceSet` on `World`/`Adventure`. 313 tests, 95% coverage.
>
> Four silent bugs fixed on the way — a `_copy` index that dropped 199 records, a spell lookup
> that emptied 119 spells' class lists, a fluff join that reached 0 of 148 subclass records, and
> `{@deity}` parsing that read the pantheon as a source. All reported a clean load; each was only
> visible by checking results against the raw files. One documented claim was also corrected:
> see the resolver entry above.

1. ~~**`app/services/chargen.py`** — the choice engine~~ — **done 2026-10-18** as
   `app/services/chargen/`: walk `choose`/`weighted`/`defaultData`
   uniformly, evaluate prerequisites, keep the back-navigable stack. Two confirmed traps:
   `defaultData` keys are `a`/`b` **and** `A`/`B`/`C` **and** an undocumented `_` in 14 places;
   eight `equipmentType` deferred pickers must expand into filtered item lists.
2. ~~**The wizard UI**~~ — **done 2026-10-18** (CHARGEN-WIZARD.md §8): one form per step,
   htpy fragments, the draft in `library/`.
3. ~~Normalized projections~~ — **done 2026-10-16**, with the typed filter API, search and
   the ⌘K palette. ~~Encounters~~ — **done 2026-10-16**, with difficulty under both rule
   editions. ~~Worlds, adventures and chapters~~ — **done 2026-10-16** (ADVENTURES.md §8
   steps 1–5). ~~The combat tracker~~ — **done 2026-10-18** (COMBAT.md §8, all five
   steps); lair actions and awarding XP wait on the `legendaryGroup` work and on
   experience tracking.
4. ~~The recursive `{@...}` parser~~ — **done 2026-10-15** as `app/ui/tags.py`, with the reference page.
5. ~~Theme + base page~~, ~~icon helper~~, ~~auth~~ — **done 2026-10-15**: token CSS instead of a
   Tailwind build, `app/ui/icons.py`, `app/ui/layout.py`, login/setup/logout and role guards.
6. ~~The gamemaster screen and the character screen~~ — **done 2026-10-15**: the live sheet,
   the live party overview, worlds with declared books. Next on this path: adventures and
   encounters inside a world, then the combat tracker.
7. ~~`combatant_card()` in htpy~~ — **done 2026-10-18** as the tracker's rows (COMBAT.md).
8. ~~`GET /ref/.../preview` — the tooltip fragment endpoint~~ — **done 2026-10-15**, with
   hover/tap previews.
9. ~~Translation~~ — **done**, all six steps of TRANSLATION.md §8 (2026-11-12), in its
   order: UI strings → glossary + label substitution → translation store → translation UI →
   unit preference → metric hints in prose. Steps 1–2 alone already deliver a
   tool that feels German, and nothing in the chain blocks on a complete translation existing.
