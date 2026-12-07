# Deferred designs (skipped for now)

> Added 2026-12-07. To ship the simplest version first, the app skips the **story canon** (the structured "memory" of each book) and everything built on it. Each image is instead drawn from the book's text up to the reader's position, through one prompt (PRODUCT.md §8 "Simple path").
>
> This file keeps the full designs, **word for word as they were in PRODUCT.md**, with the same § numbers, so they can be brought back later. Nothing here is built. PRODUCT.md is still the source of truth for what we build now; where the two disagree, PRODUCT.md wins.

## What's skipped, and what replaces it for now

| Skipped (full design below) | Simple version (PRODUCT.md) |
|---|---|
| §3 Offline understanding of the book: canon, versions, moment cards | §3: the text up to the reader's position goes into one prompt at request time |
| §7 Snapping to beats; the picture score picks the default moment | §7: the cutoff is the bottom of the page; the prompt writer picks what to draw near it |
| §7 Describe a moment (beat embeddings, hybrid search) | Not available: photo, phrase, page or chapter only |
| §8 Story canon: entities, aliases, facts, versions, beats, scenes, summaries, bios, defaults, extraction passes A–F, self-checks, canon versions | §8 "Simple path": a spoiler-safe text window and one prompt-writer call |
| §9 Looks, edits as checkboxes, the Look editor, traits, reference sheets per Look | §9: Styles and one-off Tweaks only |
| §10 Moment cards, reference sheets, prompt assembly from cards, many-character fix-ups, the VLM check, `render_key` from the card | §10: prompt writer → image model; a simpler render key; no VLM check |
| §11 Cast and Look editor screens; beat cards on Confirm | §11: no Cast or Look editor; Confirm shows chapter and page |
| §12 Canon tables, extraction artifacts, Cast/Edits/Looks endpoints, `ingest rerun`, canon steps in ingestion | §12: a book is ready once parsed; renders take a position, not a beat |

**Known cost of skipping:** a character can look different from one image to the next, because nothing remembers what the book said about them earlier. "Character looks wrong" reports measure how much this matters.

**Linear:** the canon issues stay in Backlog with their descriptions unchanged: RUT-9, RUT-13, RUT-14, RUT-16, RUT-20, RUT-22, RUT-24, RUT-25, RUT-26, RUT-27, RUT-28, RUT-29, RUT-30, RUT-31 and RUT-32. Their descriptions refer to sections that now live in this file.

---

## §3 The core model: generation strategy

**Generation strategy that follows from this** (revised 2026-11-23):

The split is **context offline, images in real time.**

- **Offline, once per book, no images:** process and store the *understanding* of the book.
  - Scene and moment segmentation, the canon (facts tagged with where they're revealed), forward-only summaries and the page map.
  - Per-paragraph **scene-state changes**, folded offline into **versions** of each character, place and item (§8). From these, a **moment card** can be read for *any* paragraph at request time with plain lookups and no LLM call. A moment card is a structured, cutoff-safe description of who's there, the setting, time of day, lighting, mood, actions and what each character is wearing at that point. See §8.
  - This context is maintained over time: re-run when the extraction gets better, or fix it by hand.
- **Real time, per request, all image generation:**
  - Resolve the position, load the moment card, merge in the user's Look and Style, build the prompt, render, and run the VLM check.
  - Because users can customize characters and ask for any moment, rendering can't be done ahead of time in general.
- **Character reference sheet per user:** generated in real time the first time a character appears in that user's Look and Style, then reused for consistency.
- **Cache:** every render is stored by a hash of `(moment card, resolved Looks, style, resolved tweaks)`, and an identical request is served from the cache. See §10.

**Resolved in §10:**
- **Pre-warming:** default reference sheets only, made at ingestion.
- **Latency target:** about 10–15 s, with steps shown on screen.

## §7 Books & progress: snapping to beats, Describe a moment

#### Snap to boundaries (added 2026-11-24)
The whole book is preprocessed when it's registered (§8 extraction), so **scene and beat boundaries are already known before any user takes a photo.** Matching uses them. It doesn't need to pin down an exact word, only **which beats are on the page**.

```
OCR text ─► fuzzy match ─► matched paragraphs on the page (first to last)
         ─► the beats that overlap those paragraphs = the moments on this page
         ─► default = the beat with the highest picture score (§8)   ◄── what we offer to draw
         ─► the other beats on the page = one-tap alternatives
         ─► cutoff and progress = the last matched paragraph (bottom of page)
```

**Why not simply the bottom of the page** (revised 2026-11-26): a page holds about 10 paragraphs and 3–5 beats in the first test book. The last beat is often the talk *after* the kiss, the entrance or the blow, and the reader who photographs the page usually wants the event itself.
- Each beat carries a **picture score** from 0 to 3, written at ingestion (§8).
- **The default is the highest-scoring beat on the page.** On a tie, the later beat wins, because it's closer to where the reader is.
- **The Confirm card shows the default and lists the other moments on the page** in reading order, each with its one-line label. Picking another one is a single tap.
- **Spoiler safety is unchanged.** Every beat on the page starts at or before the bottom of the page, and each card is built only from text up to that beat's first paragraph.
- **Measure:** how often users pick a different moment on the page. A high rate means the picture score needs tuning.

Why this helps:
- **More robust.** OCR noise, a few missing lines or slight edition differences don't matter as long as the match lands in the right beat. A beat usually spans several paragraphs (§8).
- **Clearer confirm cards.** The card describes a *scene and beat* ("Ch 12 · The masquerade · Kael stops her leaving") rather than a raw paragraph.
- **Fewer, cleaner candidates.** Medium-confidence results collapse to distinct beats. Three candidate paragraphs in the same beat become one candidate.
- **Better cache sharing.** Every request lands on a beat, the same unit the moment card and `render_key` use (§10).

Rules:
- **Snap to the beat, never to the end of the scene.** A scene can run 10+ pages, and snapping to its end would show what the user hasn't read yet (§6: the cutoff is the exact point).
- **A page that crosses a scene break** has beats from both scenes among its moments. The default is still the highest-scoring one, and the Confirm card labels each with its scene.
- **A typed phrase** resolves to the single beat containing that phrase, with no alternatives, since the reader pointed at an exact line.
- **Coarse inputs** (chapter + Start/Middle/End, or a page number) also snap to the nearest beat start at or before that point. That way they never round *forward* into unread text.
- `furthest_seq` records the **last paragraph of the matched page**, not the end of the beat. This keeps progress exact for the Cast view.

#### Describe a moment (added 2026-11-25)
A reader can type "the scene where they dance at the masquerade" instead of photographing a page. This is the only place the system uses embeddings (vectors that capture meaning), and they are an **index over the beats, never the stored state** (§8).

```
typed text ─► try the phrase match first (it may be a line from the page)
           ─► no strong match? treat it as a description:
                embed the text
                search this book's beats WHERE first_seq ≤ furthest_seq
                rank by meaning + by keywords, merged
           ─► group the hits by scene
           ─► top 3 scenes, each with its best-matching beat ─► Confirm card (candidates)
```

- **What is searched:** each beat's `search_text` (§8), which is its brief with names filled in plus the place and scene label. One embedding per beat, stored in Postgres with `pgvector`.
- **Spoiler rule:** the search covers only beats that start at or before the user's `furthest_seq`. The filter runs in SQL before ranking, so unread beats can never be returned or even scored.
- **It never moves progress forward.** A description always resolves to something already read. With no progress yet, the app asks for a page first.
- **Hybrid ranking:** meaning (embedding distance) and keywords (Postgres full-text search) are merged with reciprocal rank fusion. Keywords matter for names like "Kael", which embeddings handle poorly.
- **Names the user knows:** before searching, names in the query are expanded with the aliases that user has already seen revealed. So "when Kael first walks in" also matches a chapter 1 beat whose text says "the stranger", but only for a user who is past the reveal.
- **Always confirmed, never speculative.** Results are shown as candidates, and rendering waits for the tap (§10).
- **Nothing found:** "I couldn't find that in what you've read so far. Try a photo of the page."
- **Grouped by scene:** "the scene where they dance" matches many beats of one scene. Showing three beats from the same scene would be useless, so each scene appears once, with its best-matching beat and its other high-scoring beats one tap away.
- **Scale:** 1,000–2,000 beats per book, so an exact scan filtered by book takes milliseconds. No approximate index is needed in v1.

## 8. Section 3: Story canon (Decided 2026-11-23)

The canon is everything we *understand* about the book, stored so that any position `P` can be answered with "what is true and known as of P". It's built offline and fully automatically. At request time it's only queried, with no LLM call.

### Decisions
| Topic | Decision |
|---|---|
| What's tracked | **Characters, places, and key items or creatures** (dragons, familiars, signature weapons, jewelry) |
| When the book is silent | **An LLM creates a default version, and the user edits on top of it** (§4 Look). The default is made once per book and shared by all users, so everyone starts from the same base. It's always marked as *not from the book*. |
| Human review | **Never, anywhere in the system.** The books themselves are already published and are taken as-is; we never review or verify them. Quality of *our extraction* (the canon our AI builds) comes only from automated self-checks and from in-app "this looks wrong" reports, which are also processed automatically. |
| User edits that contradict the book | **Always allowed, never blocked.** Canon facts are stored, but the user's Look wins. If an edit contradicts a known fact (e.g. the book says green eyes and the user picks blue), the image renders the user's version and shows a small collapsed note under it: *"Differs from the book · tap to see."* The note only mentions facts revealed by the moment's cutoff, so the note itself can never be a spoiler. |
| Official art | Covers and official character art can be used as optional reference inputs for defaults. Licensing doesn't drive decisions for now. |

### Core rule: no quote, no fact
Every fact must carry a **short supporting quote**, which code checks against the cited paragraph with a string match.
- `revealed_at` is set to the paragraph where that quote sits.
- So spoiler-safety is **enforced by code, not by trusting the model**.
- A fact whose quote can't be found is dropped.
- Inferred facts (e.g. "it's night" from "moonlight on the water") still cite the quote they were inferred from.
- LLM-created defaults are the only facts without a quote. They're marked `source: "default"` and apply from the start of the book.

### Entities
```jsonc
{ "id": "ch_kael", "type": "character|place|item|creature",
  "importance": "main|supporting|minor",
  "aliases": [
    { "name": "the stranger", "revealed_at": "c01.p010" },
    { "name": "Kael",         "revealed_at": "c04.p022" },
    { "name": "the Shadow Prince", "revealed_at": "c19.p003" } ],
  "age_band": "adult|unknown|..." }
```
- **A merge can itself be a spoiler.** If "the stranger" turns out to be Kael in chapter 19, a user at chapter 10 must see two separate people. Each alias carries a `revealed_at`, and the Cast view shows only identities revealed by the cutoff.
- `importance` decides how much work goes into an entity. Main characters get full trait extraction and bio snapshots; minor ones get only what the scenes need.

### Facts
```jsonc
{ "entity": "ch_elena", "attr": "eye_color", "value": "green",
  "kind": "trait|state|relation|description",
  "quote": "her green eyes narrowed", "evidence": "c02.p014",
  "revealed_at": "c02.p014",
  "superseded_at": null,              // set when a later state replaces this one
  "source": "book|inferred|default|official_art",
  "confidence": 0.93, "canon_version": 3 }
```
- **Trait:** stable physical traits like eyes, hair, height, build, skin, apparent age and marks.
- **State:** changes over time, like outfit, injuries, a haircut, an accessory, or a transformation. Each new state supersedes the previous one.
- **Relation:** e.g. Elena is Kael's rival, later his betrothed. Used for poses and closeness in scenes and for Cast bios.
- **Description:** what places, items and creatures look like, e.g. "the throne room has black glass windows".

### Scene state: versions and moment cards (revised 2026-11-25)
**The idea:** every character, place and item has a chain of immutable **versions**, like commits. A new version is written only when something lasting about it changes. A beat where nothing changes simply points at the last version.

**Offline:**
1. Pass B writes a small *change event* for each paragraph: who enters or leaves, location changes, time of day or weather changes, outfit and state changes, and what's happening. It also lists who **acts, speaks or is directly seen** in that paragraph. Each is quote-checked.
   - **Only what is physically happening in the current scene becomes an event.** A figure of speech ("her eyes were daggers"), a memory, something imagined, or a story told in dialogue produces no event. This one rule replaces any finer labeling.
2. Code (no LLM) folds those events, in reading order, into versions and beats.

**At request time,** the moment card for position `P` is read with lookups: `P` → its beat → the beat's row plus the versions it points to. There is no folding, no model call and no search. It takes milliseconds and is deterministic.

```jsonc
// EntityVersion: everything the picture needs about one entity from `from_seq` onward
{ "id": "ch_elena@v7", "entity": "ch_elena", "parent": "ch_elena@v6",
  "from_seq": 4790,
  "changed":  { "outfit": "silver mask, midnight-blue gown" },
  "resolved": { "eyes": "green", "hair": "black, loose",
                "outfit": "silver mask, midnight-blue gown",
                "state": ["bandaged left hand"] },
  "sources":  { "eyes": "book", "hair": "default", "outfit": "book" },
  "expires":  { "outfit": "day_change" },
  "evidence": "c12.p002", "canon_version": 3 }

// Beat: the unit a request resolves to
{ "id": "c12.b11", "scene": "c12.s2", "first_seq": 4814, "last_seq": 4817,
  "place": "pl_ballroom@v2",
  "time": { "of_day": "night", "weather": null, "season": "winter" },
  "lighting": "candlelit, chandeliers", "mood": "tense, flirtatious",
  "cast": [
    { "version": "ch_elena@v7", "role": "focal", "pose": "turning away", "expression": "guarded" },
    { "version": "ch_kael@v4",  "role": "focal", "pose": "reaching for her wrist" },
    { "version": "ch_mara@v2",  "role": "background" } ],
  "action": "Kael stops Elena from leaving the dance floor",
  "picture_score": 3,
  "shot_hint": "medium two-shot", "flashback": false,
  "brief": "{ch_kael} catches {ch_elena}'s wrist as she turns to leave the dance floor of {pl_ballroom}, candlelit, at night.",
  "search_text": "...", "embedding": [ ... ] }
```

**What goes where** depends on how long a change lasts:
| Lasts | Examples | Stored on |
|---|---|---|
| One beat | Pose, expression, the action | The beat |
| Until the day changes or time jumps | Outfit, something held, wet or dirty clothes | The version, with an `expires` rule |
| Until the book changes it | A scar, an injury, a haircut, a newly revealed trait | The version |

- **A newly revealed trait is also a new version.** When chapter 2 reveals green eyes, `ch_elena` gets a version whose `resolved.eyes` switches from the default to the book's value. So a version is spoiler-safe by construction: it contains only what was known at `from_seq`.
- **An outfit survives a scene change within the same day.** Moving from the ballroom to the balcony keeps the gown. It expires when the book moves to another day or jumps in time ("the next morning", "two months later").
- **When an outfit expires** and the book doesn't say what replaces it, the next version gets a context default ("travel leathers, on the road"), marked `default` in `sources`. The default is written from facts up to that scene's start. Without this, a character would wear the ball gown for the next 200 pages.
- **Places and items version the same way,** e.g. the ballroom after the fire.
- **Facts and events are still stored.** Facts (above) keep the quotes that the Cast view, the "Differs from the book" note and the self-checks need. Events are the audit trail behind each version, and "This looks wrong" reports point at them.
- **Reference sheets follow lasting changes to face and body** (a scar, a haircut), because those change the resolved Look hash (§9). An outfit change doesn't need a new sheet.

**Cast roles** (added 2026-11-26). Entrances and exits are rarely stated, so each cast member on a beat gets a role, computed by the fold from who acts, speaks or is seen:
| Role | Meaning | In the picture (§10) |
|---|---|---|
| `focal` | Acts or speaks in this beat | Always, prominent |
| `present` | Seen within the last few beats of this scene (start with 6, tune it) | Yes, placed sensibly |
| `background` | Still in the scene, but not seen for longer than that | May be left out of frame |

A scene change clears the cast. An explicit exit removes someone at once.

**Picture score** (added 2026-11-26). Pass B gives each beat a score for how much there is to see. §7 uses it to choose the default moment on a page.
| Score | Meaning | Example |
|---|---|---|
| 0 | Nothing new to see | A thought continuing mid-conversation |
| 1 | A standing picture | Two people talking at a table |
| 2 | A clear visible action | She crosses the room and opens the window |
| 3 | A moment a reader would want to see | A first kiss, an entrance, a blow landing, a reveal |

**People the book hasn't named yet** (added 2026-11-26). "The stranger" or "the masked man" gets no reference sheet. They're drawn only from what the text has said about them and are otherwise kept indistinct: hooded, turned away, in shadow.
- This matches what the reader pictures, and it can't give away an identity that's revealed later.
- When a reveal merges them into a named character (§8 "Entities"), images from before the reveal stay as they are, because they show what was known at that point.
- Minor unnamed people ("the bartender") are handled the same way.

**First-person narration** (added 2026-11-26). Many romance novels are told as "I", often alternating between two narrators by chapter. The first test book does exactly this, and its chapter titles are only the narrator's name.
- Pass A sets `Chapter.narrator` to an entity, or to none for third-person chapters. It uses the chapter heading and the pronouns, and the choice is quote-checked where the book names the narrator.
- "I", "me" and "my" in that chapter resolve to the narrator's entity.
- **The camera stays outside.** The narrator is drawn in the frame like anyone else, not as an unseen viewpoint.
- A narrator rarely describes themself. Their looks mostly come from the *other* narrator's chapters, and until then from defaults.
- When chapter titles are only names, labels add the number: "Ch 7 · Ava".

**The brief** is one or two plain sentences describing what is visible in the beat, with entity IDs as slots. It's written offline from the beat's **structured record** (cast, roles, poses, action, place, time), never from the raw chapter text, so it can't carry anything from later in the chapter. **It never mentions appearance** (hair, eyes, clothing): those come from the versions and the user's Look at request time, so a brief can't contradict an edited Look. It has two uses:
- the starting point for the prompt director (§10)
- the text behind "Describe a moment" search (§7): `search_text` is the brief with the slots filled by the names revealed at that beat, plus the place and the scene label. Its embedding is computed once at ingestion.

**Size.** Structured state is small, so there's no need to compress it into vectors:
| What | Rough count per 110,000-word book | Rough size |
|---|---|---|
| Facts | ~3,000 | ~1 MB |
| Change events | ~8,000 | ~2 MB |
| Versions | 20–60 per main character; a few hundred in all | < 1 MB |
| Beats | 1,000–2,000 (about 1,100 estimated for the first test book) | ~1–2 MB |
| Beat embeddings | One per beat × 768 numbers, stored as half-precision | ~2–3 MB |

Measure these on the test books.

**Why versions and not vectors as the state:**
- A vector can't be read back into "green eyes, bandaged left hand", and the image model needs those words.
- A vector can't be cut at the reader's position. A version has `from_seq`, so one comparison keeps spoilers out.
- Similarity search is approximate. A lookup by ID is exact and repeatable, which the render cache (§10) depends on.

#### Visual beats: a paragraph is not a moment
Many paragraphs change nothing you could *see*: dialogue, inner thoughts, backstory, description of feelings. Others change the picture with every line, as in fast action. So Pass B tags each paragraph with how it changes the picture:

| Tag | Meaning | Example |
|---|---|---|
| `new_beat` | A visible change: someone enters or leaves, the place or time changes, an outfit or state changes, or a new visible action, pose or expression | "She tore off her mask." |
| `same_beat` | Nothing visible changes. Dialogue, thoughts, exposition. | "'You shouldn't be here,' she said." |

- A **visual beat** is a run of paragraphs that starts with a `new_beat` paragraph and continues through the `same_beat` paragraphs after it.
- **The moment card belongs to the beat, not the paragraph.** A request at any paragraph in the beat gets the same card. The card is the beat row joined with the `resolved` state of the versions it points to (example below).
- **It's still spoiler-safe.** The card is built only from paragraphs up to the beat's first paragraph. By definition, the rest of the beat changes nothing visible, so it can't add anything later.
- The card's visual fields (pose, action, expression, lighting) are written in a **controlled vocabulary**: short, normalized phrases from fixed lists where possible, free text only when needed. That keeps cards stable and comparable (see §10 cache).
- **Expected ratio:** about one beat for every 2–4 paragraphs in dialogue-heavy romance, closer to 1:1 in action scenes. Measure this on the test book.
  - First test book, measured 2026-11-26: 3,398 paragraphs, about 10 per page, and 48% of them contain dialogue. That suggests 3–5 beats per page and about 1,100 beats in all.

```jsonc
// Moment card (the joined view) for the beat containing P = c12.p034
{ "beat": "c12.b11", "scene": "c12.s2", "chapter": "c12",
  "place": { "id": "pl_ballroom", "description": [...] },
  "time": { "of_day": "night", "weather": null, "season": "winter" },
  "lighting": "candlelit, chandeliers", "mood": "tense, flirtatious",
  "present": [
    { "entity": "ch_elena", "outfit": "silver mask, midnight-blue gown",
      "state": ["bandaged left hand"], "pose": "turning away", "expression": "guarded" },
    { "entity": "ch_kael", "outfit": "black mask, military coat", "pose": "reaching for her wrist" } ],
  "action": "Kael stops Elena from leaving the dance floor",
  "flashback": false,
  "shot_hint": "medium two-shot" }
```

### Scenes
- A scene is a continuous run of the same place, time and cast.
- Boundaries come from the EPUB's scene-break markers (§7) plus LLM-detected changes of place, time or cast.
- Each scene has a neutral label ("Chapter 12 · Part 2") and a spoiler-safe one-liner shown on the Confirm card. That one-liner is written with context only up to the scene's *start*, and only the part up to `P` is ever shown.

### Summaries and bios
- **Chapter summaries:** forward-only. The summary for chapter N is written from the summaries of chapters 1 to N−1 plus chapter N's own text. They give later passes context and help word the Confirm card.
- **Character bio snapshots:** for main and supporting characters, written at the end of each chapter. The Cast view shows the latest snapshot at or before the user's progress, plus the facts known so far.

### Defaults when the book is silent
- **After extraction, find the gaps.** For each main or supporting character, list the visual traits the book never states (hair, eyes, skin, build, face shape, typical outfit), and likewise for important places, items and creatures.
- **An LLM fills each gap with a default.** The defaults must fit the genre, the setting and the facts that *are* known (e.g. siblings resemble each other; a desert people dress for the desert). Official art is used as a reference when available.
- **Defaults never take hints from later text.** For lasting traits (hair, eyes, build), the LLM sees only facts revealed by the end of chapter 1. For a day's default outfit or a place's default description, it sees facts up to that scene's start. That prevents a silent "default" from foreshadowing a later reveal.
- **Facts override defaults.** If the book reveals the trait later, the real fact takes over from that point on.
- **Defaults are most of the picture** (added 2026-11-26). In the first test book only about 1.5% of paragraphs describe appearance and about 2.6% mention clothing (rough keyword counts). Everything else in an image is our guess, so defaults get as much extraction effort as facts:
  - **A default outfit per character per day,** fitting the place and occasion ("black-tie gala" → evening wear), written from facts up to that scene's start.
  - **A default description per recurring place:** what kind of room it is, its era and its light.
- **Late reveals are measured, not backfilled.** If the book states a trait only in chapter 15, the default stands until then and the book's value takes over from there. We never show a trait before the reader has reached it. Log the **late-reveal rate** per book: the share of main-character visual traits first stated after 10% of the book. In the first test book the leads are described within the first 6%.
- **The Look editor (§4) shows the source of each trait:** "From the book (ch. 2)", "Our guess" or "Your edit".

### Extraction pipeline (offline, forward-only)
```
for each chapter in order (one call per pass, with state carried over from earlier chapters):
     Pass A  narrator + entities + aliases + facts (each with a quote)   → verify quotes
     Pass B  per-paragraph change events + who acts/speaks + beat tag + picture score
     fold    (code, no LLM) events → entity versions, beats, cast roles
     Pass C  scene boundaries; one-liners + beat briefs, written from the structured beats only
     Pass D  chapter summary (forward-only) + bio snapshots + default outfits for the day
after the full book:
  Pass E  defaults for lasting traits never stated (using only facts revealed by the end of chapter 1)
  embed   one embedding per beat's search_text (for "Describe a moment", §7)
  Pass F  extraction self-checks → canon ready, or re-run the failing passes
```
**A chapter at a time** (revised 2026-11-26; it was a page at a time).
- **Why:** the first test book's chapters average about 2,100 words, so a whole chapter fits in one call. That is 44 calls per pass instead of about 335, and pronouns and "who is in the room" resolve much better with the whole chapter in view.
- **Long chapters** (over about 6,000 words) are split at scene breaks.
- **Carried between chapters:** the entity list with aliases, each entity's latest version, and the earlier chapter summaries.
- The model never sees text from later chapters.

**Why this is still spoiler-safe,** even though the model sees the whole chapter while extracting its first page:
1. **Every fact and event is pinned to its paragraph by the quote check.** Code sets `revealed_at` from where the quote sits, not from what the model claims.
2. **Reader-visible text is never written from the raw chapter.** Briefs, one-liners and search text are generated from the structured beats and the versions valid at that point (Pass C), in calls that don't include the chapter text.
3. **An event may only name an entity by an alias already revealed at that paragraph.** The "No time travel" check enforces it.

### Extraction self-checks
These check **our own AI output**, not the book. The book text is published and correct as-is. What can be wrong is the canon our models extracted from it: a missed reveal, a wrong merge, a hallucinated fact.
- If a check fails, the failing passes re-run automatically.
- If a fact still fails after the retries, it's **dropped automatically**, and that trait falls back to the LLM default. No human ever looks at it. Failures are logged as metrics only.
- The book is usable in the app once its canon passes.

| Check | What it catches in our extraction |
|---|---|
| **Quote grounding** | 100% of non-default facts have a quote that is found in the cited paragraph |
| **No time travel** | Every `revealed_at` ≥ its evidence paragraph; no alias is used before it's revealed |
| **Coverage** | Every paragraph belongs to exactly one scene; every scene has a place and a cast |
| **Consistency** | Conflicting trait values (eyes green, then blue) are flagged, then resolved by a second LLM pass that decides whether it's a real change (magic, a disguise) or an extraction error |
| **Entity sanity** | Duplicate characters (two entities with overlapping names and scenes), and characters with no scenes |
| **Version chain** | Every version a beat points to has `from_seq` ≤ the beat's `first_seq`; an expired outfit never carries past a day change or time jump; every version's `resolved` equals its parent plus `changed` |
| **In-scene only** | A second model re-reads a sample of events against their quotes and flags any that describe a figure of speech, a memory or something imagined. Flagged events are dropped. |
| **Narrator** | Every first-person chapter has a narrator entity, and no event in it leaves "I" unresolved |
| **Spoiler suite** | Hand-written assertions per test book: at position X, fact Y or alias Z must **not** be visible |

**In-app feedback:** a "This looks wrong" action on any image or Cast fact files a report against the specific fact or change event. Reports feed the next re-extraction.

### Versioning
- Each extraction run produces a new `canon_version` per book.
- Stored renders record which canon version they used. When a canon version changes the facts a render depends on, that render is marked stale and re-rendered on its next request.

### Flashbacks (v1 handling)
- Pass B marks paragraphs as `flashback` and gives an approximate story time (e.g. "about 10 years earlier").
- The moment card then uses the traits valid at that story time where the book states them, e.g. a younger look, or no scar yet.
- Full timeline modeling is after v1.

### Test suite (for the agentic workflow)
For each test book:
- **Gold facts:** about 30 key facts with their correct `revealed_at`.
- **Alias reveals:** checks that each alias appears only from its reveal point.
- **Spoiler assertions:** as in the self-checks table.
- **Moment card checks:** about 20 moment cards checked against expected `present`, `place` and `time`.
- **Version checks:** for 3 main characters, the expected list of versions (what changed, and where), including one outfit that must expire.
- **Fold is deterministic:** the same events always produce the same versions and beats.
- **Non-events:** about 10 sentences per book (metaphors, memories, imagined scenes) that must produce no event.
- **Narrator and roles:** the expected narrator for every chapter, and expected cast roles for about 10 beats.
- **Picture score:** about 10 pages with the expected default moment (§7).

Every change to an extraction prompt or model runs against this suite.

## 9. Section 4: Personalization (Decided 2026-11-23)

### Decisions
| Topic | Decision |
|---|---|
| How users edit | **Natural language first.** "Shorter silver hair, sharper jaw." An LLM turns it into structured traits plus leftover free text. The iOS keyboard's dictation gives voice input for free. |
| Past edits | **Every prompt the user types becomes a saved edit, shown as a checkbox in future prompts.** The user checks or unchecks past edits to mix and match them. What's checked *is* the current Look. There's no separate version history. |
| What gets a lasting Look | **Characters and creatures** (people, dragons, familiars). Places and items change only through Tweaks. *(User had no preference; chosen to keep v1 small while covering romantasy's creatures.)* |
| Reference images | **Not in v1.** Text only for both Looks and Styles. |
| Saved images after a Look change | **Kept as they were.** Each one offers "Update to new look", and there's an "Update all" option. |
| Contradicting the book | **Always allowed** (§8). A collapsed note says *"Differs from the book · tap to see"*, and it only mentions facts revealed by that point. |
| Human review | None (§8). |

### Three layers of control
| Layer | How it works | Scope | Examples |
|---|---|---|---|
| **Style** | Pick one (single choice) | Global default → per-book override → a per-image switch | "Anime", "moody oil painting, teal tones" |
| **Look** | A list of past edits; **checked ones apply to every image** | Per user, per book, per character or creature | ☑ "silver hair to her shoulders", ☑ "scar over left brow", ☐ "older, tired eyes" |
| **Tweak** | A list of past image edits; **checked ones apply to this image** | One render; the history is shared across the book | ☐ "make it night", ☐ "add rain", ☑ "wider shot" |

**Promoting a Tweak:** if a Tweak changes a character ("give her a scar"), the app asks *"Apply to all images of Elena?"* A yes moves that edit into Elena's Look list, checked.

### Edits as checkboxes
Every natural-language prompt is stored as an **edit**: the text as typed, plus what the LLM parsed from it.

```
Elena: Look                                  This image: Tweaks
☑ silver hair to her shoulders               ☐ make it night
☑ scar over left brow                        ☐ add rain
☐ black hair, braided   (unchecked)          ☑ wider shot
☐ older, tired eyes                          ☐ she's laughing
┌────────────────────────────┐               ┌────────────────────────────┐
│ Describe a change…      🎤 │               │ Change this image…      🎤 │
└────────────────────────────┘               └────────────────────────────┘
```

Rules:
- **A new prompt gets added to the list, already checked.**
- **Conflicting edits:** if a new edit sets the same trait as an older checked one (black hair, then silver hair), the older one is **automatically unchecked**. It stays in the list, so switching back is one tap. If the user checks two conflicting edits by hand, the one higher in the list (the newer) wins, and the other shows "overridden".
- **Unchecking reverts the trait** to the next source down: the book state, then the book trait, then the LLM default.
- **Defaults when starting a new image:**
  - **Look** edits keep their checked state, since they're lasting by nature.
  - **Tweaks** show up in the list **unchecked** on a new moment ("night" shouldn't carry over by surprise). They're one tap to reuse. Reopening an existing image shows the Tweaks it was rendered with.
  - *(Choice made while writing this up; easy to flip.)*
- **Manage the list:** long-press an edit to rename or delete it. Delete is the only destructive action, and **Reset** = uncheck all.
- Undo is unchecking, and every combination of checked edits can be recreated, so there are **no separate Look versions**.

### Which wins when they disagree
When two sources describe the same thing, the more specific one wins. When two are equally specific, the user beats the book.

```
checked Tweaks (this image)        newest checked wins among them
  > checked Look edits             newest checked wins among them
  > book state at this moment      (e.g. the ball gown in ch. 12, a fresh injury)
  > book trait                     (e.g. green eyes)
  > LLM default                    (the book is silent)
```
- **Outfits:** a Look's "default outfit" applies only when the book says nothing about what they're wearing at that moment. A specific scene outfit, like the masquerade gown, beats the general Look unless the user tweaks that image.
- **Pinned traits:** a checked Look edit on a trait that the book changes later (she cuts her hair in ch. 15) keeps the user's version. The conflict note explains what the book changed.
  - Unchecking that edit lets the book's version through, so "follow the book from here" is just an uncheck.

### The Look editor
**Where you open it:**
- Cast → a character → **Edit look**
- Moment → tap a character in the image → **Edit look**

**Layout:**
```
┌──────────────────────────────┐
│  [ portrait preview ]        │  ← regenerates when checks change
│                              │
│  Elena: resulting traits     │
│  hair: silver, shoulder ✏️   │  ← resolved traits; source shown
│  eyes: green         📖 ch.2 │     📖 From the book · ✨ Our guess · ✏️ Your edit
│  build: slender      ✨      │
│  ───────────────────────     │
│  Your edits                  │
│  ☑ silver hair to her shoul… │  ← past prompts as checkboxes
│  ☑ scar over left brow       │
│  ☐ black hair, braided       │
│  ───────────────────────     │
│  "Describe a change…"   🎤   │  ← a new prompt becomes a new checked edit
│  [Reset]                     │
└──────────────────────────────┘
```
- **Edit loop:** type or check/uncheck → resolved traits update → the portrait regenerates. Keep going until it looks right.
- **Spoiler-safe:** the editor only shows book facts revealed by the user's furthest progress. A trait the book reveals later still shows as ✨ "Our guess" until the user reaches it.
- **Ambiguous input** ("make her prettier"): kept as a free-text edit with no structured trait. The LLM asks a clarifying question only if the request can't be acted on at all.

### Traits
| Entity | Structured traits |
|---|---|
| **Character** | apparent age, height, build, skin tone, face shape, hair (color, length, style), eyes (color, shape), facial hair, marks (scars, tattoos, freckles), accessories, default outfit, plus free text |
| **Creature** | species or kind, size, color and pattern, distinctive features (horns, wings, eyes), plus free text |

These match the canon fact attributes (§8), so the book, the defaults and the user's edits all describe the same fields.

### Styles
- **About 8 presets in v1:** romance cover, anime, watercolor, oil painting, cinematic (photoreal), comic or ink, dark fantasy, cozy storybook. Each has preview thumbnails.
- **Custom styles:** describe one in text. It's saved to **My styles** and can be reused across books.
- Styles are **pick one**, not checkboxes, since two art styles don't combine meaningfully.
- **Default chain:** the user's global default → a per-book override → a per-image switch on the Moment screen.

### Tweaks
- On the Moment screen: the Tweak list (above) plus quick chips: 🌙 Night · 🌧 Rain · 🔍 Closer · 🖼 Wider · 😊 Expression. The chips are just built-in Tweaks.
- The LLM maps a Tweak to **moment-card overrides** (time, weather, lighting, expression, pose, camera, outfit) plus leftover free text.
- A Tweak that contradicts the moment ("night" during a daytime scene) is allowed and gets the same collapsed note.

### Consistency and caching
- **Resolved Look hash:** the checked edits for an entity are resolved into a final set of traits and free text, and that is hashed. Different checkbox combinations that end up looking the same share a hash.
- **Reference sheet per (entity, resolved Look hash, Style):**
  - Made the first time that combination is used.
  - Toggling back to an earlier combination reuses its existing sheet instantly, at no cost.
- Every scene render with that character uses the sheet. The method (reference images, LoRA, etc.) is decided in §5.
- **Default sheets:** sheets for the default Look (nothing checked) in the preset styles are shared by all users. Most users start from these, so their first image is cheaper and faster.
- **Render cache key:** see §10 Caching. It's built from the *resolved* content (traits, not which edits are checked), so equal-looking combinations share renders.

### Data model
```jsonc
// Edit: one per prompt the user typed (Look or Tweak)
{ "id": "ed_17", "user_id": "...", "book_id": "bk_001",
  "kind": "look|tweak",
  "entity": "ch_elena",                    // look edits only
  "text": "silver hair to her shoulders",  // as typed; renameable
  "parsed": { "hair_color": "silver", "hair_length": "shoulder" },
  "free_text": null, "created_at": "...", "deleted": false }

// Look: which edits are checked, per user × book × entity
{ "user_id": "...", "book_id": "bk_001", "entity": "ch_elena",
  "checked": ["ed_17", "ed_21"],
  "resolved_hash": "a91f..." }

// Style
{ "id": "st_anime", "owner": "system|user_id", "name": "Anime",
  "prompt": "...", "model_params": { ... }, "previews": [ ... ] }

// Render: what was drawn and with which inputs
{ "id": "rn_9", "user_id": "...", "position": "c12.p034", "canon_version": 3,
  "looks": { "ch_elena": { "checked": ["ed_17", "ed_21"], "hash": "a91f..." },
             "ch_kael":  { "checked": [], "hash": "default" } },
  "style": "st_anime",
  "tweaks": { "checked": ["ed_30"], "resolved": { "camera": "wide" } },
  "image_url": "...", "conflicts": [ { "entity": "ch_elena", "attr": "hair_color" } ],
  "stale": false }
```
- A render becomes `stale` when the canon (§8) or a resolved Look it used changes.
- Stale saved images keep their image and show "Update to new look".
- A render records exactly which edits were checked, so reopening it restores those checkboxes.

### Not in v1
- Reference image uploads
- Lasting Looks for places and items
- Sharing Looks or edit lists, or a community Look gallery

### Test suite (for the agentic workflow)
- **Edit parsing:** about 60 natural-language edits ("make her hair short and silver", "older, with a beard", "less muscular") with the expected parsed traits. Run on every change to the parse prompt or model.
- **Checkbox resolution:**
  - conflicting edits auto-uncheck the older one
  - "newest checked wins"
  - unchecking falls back through book state → trait → default
  - equal resolved Looks give equal hashes
- **Precedence:** cases checking that Tweak > Look > state > trait > default resolves correctly in assembled moment cards.
- **Conflict notes:** a conflict note appears only for facts revealed by the cutoff.

### What we'll measure (targets in §13)
- The share of users who edit at least one Look.
- Edits per character before the user stops (lower means the parser and the defaults are good).
- How often past edits are re-checked (a sign the checkbox history is useful).
- How often a Tweak gets promoted to a Look.

## §10 Generation pipeline: moment cards, reference sheets, VLM check, caching

### Decisions
| Topic | Decision |
|---|---|
| Latency target | **About 10–15 s from confirm to image, with live steps shown** ("Setting the scene… Drawing Elena…"). If the user goes back to reading, a **push notification** says when it's ready. |
| Hosting | **Hosted APIs first**: proprietary models and hosted open-weight models, all behind one adapter interface. Self-host the busiest paths later, when volume justifies it. |
| VLM check | **Show first, check after.** The image appears as soon as it's rendered. A VLM checks it in the background, and if it fails, a fixed version is **quietly swapped in**. |
| Characters per image | **No limit on the characters active in the moment** (revised 2026-11-26). Every `focal` and `present` character (§8 cast roles) is drawn from their reference sheet. `background` characters may be left out of frame. Above the model's reference limit, or when features blend, per-character fix-up passes run (below). |
| Consistency method | **Multi-reference image models** (reference sheets passed as input images). No per-character training, so any combination of checked edits works instantly. |
| Pre-warming | **Default reference sheets only**: main and supporting characters, times the preset styles, generated at ingestion. No pre-rendered scenes, since users can pick any paragraph. |
| Human review | None (§8). |

### The real-time path
```
[device]  OCR page ─► send text
[server]  match position (§7) ──────────────────────────────►  Confirm card
          └─ high confidence? start the steps below speculatively, before the tap
[server]  assemble moment card (§8) + resolve Looks / Tweaks / Style (§9)
          ensure reference sheets  (cache hit, or generate missing ones in parallel)
          prompt director (small fast LLM)
          render (multi-reference image model)
          ─► deliver image to the app  ··· push notification if the app is backgrounded
[async]   VLM check ─► pass: done
                    └► fail: re-render with the check's feedback ─► quietly swap in
          per-character fix-up passes when needed (see "Many characters")
          store render + cache
```

### Latency budget
| Step | Target |
|---|---|
| On-device OCR | ~0.5 s |
| Position match | < 1 s |
| User taps Confirm | (user's time: speculative start hides it) |
| Moment card + resolution | < 0.1 s |
| Reference sheets | 0 s on a cache hit; ~5–10 s per miss, all in parallel |
| Prompt director | ~1–2 s |
| Render | ~6–12 s |
| **Confirm → image** | **~10–15 s** typical; longer for big group scenes or a first-time Look |
| VLM check + any swap | After display, ~2–4 s check, ~10 s if a re-render is needed |

**Speculative start:** for a **high-confidence** match, rendering of the page's default moment (§7) begins while the Confirm card is still showing. If the user picks a different candidate or another moment on the page, that work is thrown away. Medium-confidence matches wait for the tap.

**Steps on screen:** each step reports progress to the app ("Setting the scene", "Drawing Elena", "Drawing Kael", "Adding the candlelight…"). That makes 15 s feel like progress rather than waiting.

### Reference sheets
- **Per character:** 2 images in the chosen Style, on a neutral background:
  1. a face close-up at three-quarter view
  2. a full-body shot in the default outfit
- **Per creature:** a full-body shot plus a detail close-up.
- Generated from the **resolved traits** (§9), then checked by the VLM like any image.
  - A sheet that fails the check is regenerated **before it's used in other renders**, because a bad sheet would spread its error to every image that uses it.
- In the Look editor, the portrait preview *is* the face sheet. Editing a Look and generating the sheet are the same step.
- Key: `(entity, resolved Look hash, style)` (§9). Default-Look sheets are shared by all users and pre-warmed.

### Assembling the prompt (added 2026-11-26)
Two ways to turn a moment card into a prompt are compared in the bake-off. **A is tried first.**

| | A. Assembled by code | B. Written by the director |
|---|---|---|
| How | The beat's brief (§8) plus fixed blocks filled from the versions, the user's Looks, the Style and the Tweaks | A small LLM writes the whole prompt for each request |
| Speed | No model call: saves about 1–2 s | ~1–2 s |
| Repeatable | Yes: the same inputs always give the same prompt | No |
| Flexible | Less. The director is still called when a Tweak changes the shot ("make it a wide shot") or a provider refuses. | More |

**Rules for the assembled prompt:**
- **Order by priority, and cut from the bottom when it's too long:** focal action, identity, pose and expression, outfit, place, props.
- **One block per character, with a position** (left, right, foreground, background). Mixing two characters' traits in one sentence is how hair colors get swapped.
- **Say what each reference image is for.** The full-body sheet shows a default outfit that may differ from the scene's. So: "Image 1 is Elena: face and hair only; clothing from the text." If the outfits differ, only the face sheet is sent.
- **Cast roles decide who is in frame** (§8): `focal` first, then `present`; `background` only for a wide or group shot.
- **People not yet named get no reference** and are described as indistinct (§8).

### The prompt director
- **Input:**
  - the moment card (§8), including the beat's brief as the starting description
  - each present character's resolved traits
  - the resolved Tweaks
  - the Style prompt
  - the target model's capabilities
- **Output:**
  - **Composition:** the shot type, who's in the foreground or background, positions and the focal action.
  - **The prompt**, written for the target model's quirks.
  - **Labeled references**, e.g. "Image 1 is Elena, Image 2 is Kael".
  - **Constraints to avoid**, e.g. no text, no extra people.
- If a provider refuses, the director rephrases the prompt once. If it refuses again, the router falls back to a second provider.

### Many characters (no limit)
1. All `focal` and `present` characters with sheets get references, `focal` first, up to the model's `max_refs`.
2. The composition is built for focus. The `focal` characters are prominent and the `present` ones are placed sensibly. `background` characters (§8) may be left out of frame; they are included for a wide or group shot.
3. **Fix-up passes:** if the scene has more characters than `max_refs`, or the VLM check reports blended features, region edits run for each character in turn ("make this person match Image 1"). They run asynchronously, like the VLM check, and are swapped in when done.
4. The steps on screen show the extra work ("Drawing 3 more…"). Expect group scenes to go past the 15 s target, and measure how far.

### The VLM check (after display)
| Check | Against |
|---|---|
| Identity, per character | Their reference sheet (skipped for people not yet named, who have none) |
| Key traits | Resolved traits (hair, eyes, marks, outfit) |
| Scene | The moment card's place, time, lighting and action |
| Cast count | Who should be present |
| Tweaks applied | Resolved Tweaks |
| Artifacts | Hands, faces, extra limbs, garbled text |
| Content | The platform content policy (age band from the canon included) |

- Each check gives pass or fail plus feedback text.
- **On a fail:** one re-render with that feedback added, a VLM check on the new image, and a swap if it scores better.
- **Never more than one retry.** After that, keep the best version and log it as a metric.
- **The swap:** a subtle crossfade on the Moment screen. The replaced image stays available under the image's variants.

### Caching
| Cache | Key | Shared across users? |
|---|---|---|
| Reference sheet | `(entity, resolved Look hash, style)` | Yes, for default Looks |
| Render | `render_key` (below) | Yes, whenever the resolved inputs match |

#### How `render_key` is computed
```
render_key = sha256( canonical_json({
  "card":   visual fields of the beat's moment card,
  "looks":  { entity_id: resolved_look_hash }   for every present entity, sorted by id,
  "style":  style_id + "@" + style_version,
  "tweaks": resolved tweak overrides (structured + normalized free text),
  "pipe":   director_prompt_version + image_model_id + model_version,
  "variant": 0                                    (Regenerate → 1, 2, …)
}))
```

**Canonical JSON** means:
- keys sorted
- arrays in a fixed order (`present` sorted by entity ID)
- strings normalized (lowercase, trimmed, whitespace collapsed)
- numbers rounded
- empty and null fields removed

**What goes in:** only things that change the *pixels*.
- **card:** place ID and its resolved description, time of day, weather, season, lighting, mood, and for each present entity: outfit, state, pose, expression. Plus the action, shot hint, and flashback/story time.
- **looks:** each `resolved_look_hash` is itself a hash of the resolved traits and free text (§9). It is *not* the list of checked edit IDs, so two users, or two checkbox combinations, that resolve to the same look get the same hash.
- **pipe:** changing the model or the director prompt has to miss the cache. Otherwise old-pipeline images get served as if they were new.

**What stays out:** anything that doesn't change the picture.
- the position or paragraph ID, user ID, edit IDs
- match confidence, quotes, `revealed_at`
- `canon_version`: a canon change that matters visually already changes the card's fields. One that doesn't, such as a fixed quote, shouldn't throw away renders.

#### What hit rate to expect (honestly)
The cache is a **cost saver for repeats, not the main latency strategy.** That job belongs to speculative start, pre-warmed sheets and fast models.

| Kind of hit | How likely | Why |
|---|---|---|
| The same user reopening or re-requesting | High | Reopening a Moment, toggling back to an earlier combination, going back a page |
| Several paragraphs in one beat | Medium | Dialogue and thought paragraphs share their beat's card (§8). This is where "moment-based" paragraphs are handled. In action scenes nearly every paragraph is its own beat, so this helps less there. |
| Different users, same beat, **default Looks** + the same preset Style | Medium for popular scenes | The famous scenes of a popular book get requested a lot. Long tail otherwise. |
| Different users with **personalized** Looks | Low | Resolved Looks rarely match exactly, and that's expected |

- **We don't do "close enough" matching** (reusing an image for a *similar* card). That could show the wrong pose or outfit. Exact matches only.
- **Measure it:** hit rate by kind, per book. If cross-user hits matter for cost, the lever is the controlled vocabulary in moment cards (§8). Fewer ways to phrase the same pose means more exact matches.

## §11 iOS app: screens, navigation, build order

### Screens
| Screen | Contents | States to design |
|---|---|---|
| **Library** | My books with progress; a search bar for the catalog | Empty (first run), search results, no results |
| **Book home** | Cover, progress ("Ch 12 · p. 214"), a big **Capture** button, recent Moments, the Cast strip | Fresh book, in progress |
| **Capture** | Live scanner (auto-capture), shutter fallback, "Use a screenshot", "Type instead" (page, chapter, a phrase, or a description of a moment already read) | Scanning, text detected, captured, offline, camera denied |
| **Confirm** (sheet) | Beat card for the page's default moment: "Ch 12 · The masquerade · Kael stops her leaving"; the other moments on the page as one-tap alternatives; candidates when medium confidence | High confidence, candidates, low confidence (retake or type) |
| **Moment** | The image, steps while rendering, variants (swipe), Style switcher, Tweak list (checkboxes) + text field + quick chips, a "Differs from the book" note, "This looks wrong" | Rendering steps, done, swapped (crossfade), failed ("try a tweak"), stale ("update to new look") |
| **Moments** | Timeline grouped by chapter | Empty, list |
| **Cast** | Characters and creatures known so far (spoiler-safe), portraits | Empty (early in the book), list |
| **Look editor** | Portrait preview, resolved traits with sources (📖 ✨ ✏️), the edit checkbox list, "Describe a change…" | Regenerating, conflicts auto-unchecked, reset |
| **Settings** | Default style, My styles, notifications, progress edit per book, account (later) | — |

### Navigation map
```
Library ─┬─ Book home ─┬─ Capture ─► Confirm (sheet) ─► Moment
         │             ├─ Moments ─► Moment
         │             ├─ Cast ─► Character ─► Look editor
         │             └─ Book settings (style override, edit progress)
         └─ Settings

Entry points from outside the app:
  Control Center / Lock Screen / Action button / Siri  ─► Capture (current book)
  Live Activity / notification tap                    ─► Moment
```

**Build order (vertical slices; each one runs end to end with mocks):**
1. Skeleton: XcodeGen project, DesignSystem, Core, the mock APIClient with fixtures, CLAUDE.md
2. Library + catalog search
3. Capture (scanner, screenshot picker, test-page injection) → Confirm sheet
4. Moment screen with streamed steps (mock SSE), variants, Style switcher
5. Tweaks: checkbox list, quick chips, "Differs from the book" note
6. Cast + Look editor with checkbox edits and portrait preview
7. Moments timeline + offline cache (SwiftData)
8. Notifications, Live Activity, the Capture page App Intent + Control widget
9. Swap the mocks for the real backend (§7), one service at a time

Each slice becomes a Linear issue once Linear is set up.

## §12 Backend & data: data stores, API, ingestion, build order

### Data stores
| Store | What lives there |
|---|---|
| **Postgres** | Catalog (Book, Chapter, Paragraph, PageMap), shingle index, canon (Entity, Fact, change events, EntityVersion, Beat with its `pgvector` embedding, Scene, summaries, bios), users and devices, UserBook (progress), PositionRequest, Edit, Look, Style, Render, Report, jobs, cost records |
| **Object storage (private)** | Original EPUBs, extraction artifacts per canon version |
| **Object storage + CDN (images)** | Renders and reference sheets, at **content-addressed, unguessable paths** (`/img/<render_key>.webp`), so identical renders share one file and the CDN caches it forever. Several sizes are served: thumbnail, screen and full. |

- **Matching speed:** each book's shingle index is loaded into the matcher's memory the first time it's used (a few MB per book), so `locate` stays under 1 s (§7).
- **Retention:** raw OCR text in PositionRequest is kept for 90 days to improve matching, then deleted. Renders are kept while any user has them saved.

### API surface (v1)
All under `/v1`, JSON, with bearer-token auth.

| Area | Endpoints |
|---|---|
| Account | `POST /devices` (creates the anonymous account, returns a token) · `DELETE /me` (delete my data) · `POST /push-tokens` · `POST /live-activity-tokens` |
| Catalog and library | `GET /catalog?q=` · `GET /library` · `POST /library` (add a book) · `PATCH /library/{book}` (edit progress, set style override) |
| Locate | `POST /books/{book}/locate` `{input: photo\|phrase\|page\|chapter\|describe, text, footer_hint}` → candidate beats `{beat, label, page, confidence, alternatives[]}` (the other moments on the page), plus `speculative_render_id` when confidence is high (§10) |
| Renders | `POST /renders` `{book, beat, style, tweak_edit_ids}` → `{render_id, status}` (instant if cached) · `GET /renders/{id}` · `GET /renders/{id}/events` (SSE steps) · `POST /renders/{id}/regenerate` · `POST /renders/{id}/update-look` |
| Moments | `GET /books/{book}/moments` · `PATCH /moments/{id}` (favorite, chosen variant) |
| Cast | `GET /books/{book}/cast` (filtered on the server by the user's `furthest_seq`) · `GET /books/{book}/cast/{entity}` |
| Edits and Looks | `POST /edits/parse` (natural language → parsed traits) · `GET/POST /books/{book}/edits` · `PATCH /edits/{id}` (rename) · `DELETE /edits/{id}` · `PUT /books/{book}/looks/{entity}` `{checked: [...]}` → resolved traits + portrait render |
| Styles | `GET /styles` · `POST /styles` (custom) |
| Feedback | `POST /reports` `{render_id \| fact_id, reason}` ("This looks wrong") |
| Events | `POST /events` `{name, props}`: only for the few app-side events the server can't see (§13) |

**How cutoffs are applied:**
- Render endpoints use the request's beat (§7 snap).
- Cast and the Look editor use the user's `furthest_seq`, read from the database.
- The client never sends a cutoff that the server trusts.

### Real-time flow on the server
1. **`locate`** matches the text, finds the beats on the page, picks the default by picture score (§7) and returns it with the alternatives. On high confidence it also **enqueues a speculative render job**.
2. **`POST /renders`** confirms a job, either the speculative one or a new one. If `render_key` is already in the cache, it returns `done` straight away.
3. **A render worker** claims the job (`SKIP LOCKED`). It runs §10's steps, and after each one it writes a step row and calls `NOTIFY render_<id>`.
4. **The API's SSE handler** `LISTEN`s and forwards each step to the app. If the app has gone to the background, the **push sender** updates the Live Activity, then sends the final notification.
5. **The VLM check and any fix-ups** run as a follow-up job. A swap publishes a `replaced` event (SSE + Live Activity) and updates the Render row.
6. **Speculative jobs that are never confirmed** are cancelled after 60 s, and their cost is logged as `speculative_waste`.

### Ingestion (adding a book to the catalog)
- **Command:** `bookapp ingest add path/to/book.epub` (a CLI on the backend, run by you).
- **What it runs**, as batch jobs: §7 parsing → §8 canon extraction → §10 default reference sheets → self-checks.
- **When it's done:** the book becomes visible in catalog search only once its canon passes the self-checks (§7).
- **Re-runs:** `bookapp ingest rerun <book> [--passes B,C]` creates a new `canon_version`. Renders that depended on changed facts become stale (§8).
- No admin UI in v1. Ingestion status and failures appear in a Grafana dashboard.
- **What `ingest add` checks** (added 2026-11-30):
  - A book whose parser self-check fails is not added at all: no rows, no stored file. Its report is printed instead.
  - The same file twice is refused, matched by its SHA-256.
  - A second file with an ISBN already in the catalog is also refused. One canonical EPUB per book (§7), so a different file of the same book is a replacement, which goes through the stable-ID mapping.
  - Rows are written in one transaction. The book is `processing` until its canon passes, then `ready`. `failed` is for canon failures. Before canon extraction exists, `--skip-canon` marks a book `ready`, in local and test only.
  - The original EPUB goes to the private bucket at `epubs/<sha256>.epub`. The database stores that key, never a host path.
  - Book IDs are random (`bk_` plus 10 base32 characters), so they don't reveal the catalog's size.

### Build order (backend slices, matching the iOS slices in §11)
1. Skeleton: FastAPI, Postgres, migrations, docker-compose, fake adapters, `openapi.yaml` generation, CI
2. Ingestion: EPUB parsing → paragraphs, page map, shingle index (§7), the `ingest add` CLI
3. `locate` + snap to beats, with the §7 test set
4. Canon pipeline Passes A–F (§8), the fold into versions and beats, and its test suite
   - then "Describe a moment" search (§7): beat embeddings, hybrid ranking, the description test set
5. Renders: queue, workers, SSE, the render cache, fake image adapter end to end
6. Edits/Looks: parse, resolve, reference sheets (§9)
7. Real model adapters + the bake-off (§10)
8. Push and Live Activity sender, monitoring dashboards, alerts
9. Laptop production: `docker-compose.prod.yml`, Cloudflare Tunnel, the uptime check, nightly backups with one tested restore

**After the MVP test reaches "Go":** GCP deploy with Terraform/OpenTofu (Cloud Run services + jobs, Cloud SQL, Cloud Storage + Cloud CDN, Secret Manager, Artifact Registry, VPC): staging, then production.
