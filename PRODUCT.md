# Product Direction (working title: book-app)

> Status: **All 8 v1 sections decided (2026-11-24).** Sections below were refined one at a time.
> Each section is marked `Draft`, `In discussion`, or `Decided`.

## 1. Vision

**See the story you're reading — your way, never ahead of you.**

A visual companion for books you read anywhere: Kindle, Apple Books or paper. Tell it where you are, and it shows you the characters, places and scenes so far, drawn the way *you* imagine them.

## 2. Principles (non-negotiable)

1. **Spoiler-safe by construction.** Every image uses only book context up to the user's progress. This is enforced by the data model, not by prompts.
2. **The reader owns the imagination.** The book sets the defaults, and the user has the final say on how things look. Customization is the core of the product, not an add-on.
3. **Companion, not reader.** The app never shows the book's text. It works with any edition, device or paper copy.
4. **Grounded in the text.** Visuals come from what the book actually says. Where the book is silent, the user's preferences fill the gap.
5. **Low friction.** Updating your progress takes one tap. Getting to a first image takes under a minute.

## 3. The core model

Every visual is one function:

```
Image = render( Moment, Canon≤cutoff, Look, Style, Tweak )
```

| Input | Meaning | Who controls it |
|---|---|---|
| **Moment** | What to show: a scene, a character portrait or a location | User picks; system suggests |
| **Canon≤progress** | Facts from the book revealed up to the user's progress (appearance, setting, mood) | The book, filtered by progress |
| **Look** | The user's **lasting** overrides on a character or creature (hair, face, build, default outfit, free text). Applies to every image in that book. | User |
| **Style** | How it's drawn (anime, painterly, photoreal, ink, or a custom style described in text) | User |
| **Tweak** | A **one-off** change to a single image (night, rain, she's laughing, wider shot) | User |

New feature ideas should become a parameter of this function rather than a separate subsystem. For example:
- "Night version" is a Tweak.
- "Make him look older" is a Look change.
- "Draw it as anime" is a Style.
- "Show me the ballroom" is a Moment.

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

## 4. v1 sections (to go deep one at a time)

| # | Section | Key questions | Status |
|---|---|---|---|
| 1 | **Core experience** | Who's the first user? What's the "wow" moment? What does the main loop look like on screen? | **Decided** (see §6) |
| 2 | **Books & progress** | Ingestion format, progress entry (chapter picker, page photo, %), edition differences | **Decided** (see §7) |
| 3 | **Story canon** | Scenes, characters and locations; facts tagged with where they're revealed; forward-only summaries | **Decided** (see §8) |
| 4 | **Personalization** | Look editor (structured fields vs free text), style presets, variants, per-book vs global, "reset to book" | **Decided** (see §9) |
| 5 | **Generation pipeline** | Models (open vs proprietary), consistency method, VLM judge, caching, latency, cost per user | **Decided** (see §10) |
| 6 | **iOS app** | Screens, navigation, SwiftUI architecture, offline behavior, the agentic dev workflow | **Decided** (see §11) |
| 7 | **Backend & data** | APIs, storage, accounts, licensing boundary (text never leaves the server) | **Decided** (see §12) |
| 8 | **MVP test & metrics** | First book, TestFlight cohort, what counts as success | **Decided** (see §13) |

**Deferred (not in v1):** monetization, marketing and logo, Linear integration, user-uploaded books, social sharing, video or animation, on-device generation.

## 5. Notes carried from earlier discussion

**Books & progress:** superseded by §7.

**Story canon:** superseded by §8.

**Content:** keep it to non-explicit content.

## 6. Section 1: Core experience (Decided 2026-11-23)

### First user
A **romantasy reader**: reads romance and fantasy on Kindle, Apple Books or paper, often several books a month, and is active on BookTok or Pinterest. They want two things:
- **Delight:** seeing the characters and the moment.
- **Utility:** keeping track of a large cast and world.

### When they use it
**Mid-reading, in the moment.** They hit a scene, wonder what it looks like, and want to see it *now*, then go straight back to the book. Everything is designed around how fast that interruption can be.

### The wow moment
**"Point your phone at the page and see this exact moment, in seconds."**
Customizing characters is the second wow, once the first image lands.
*(User had no preference; chosen to match the in-the-moment usage. Revisit if testing says otherwise.)*

### Who picks the moment
**The user can ask for any moment.** It is not limited to a curated set of scenes. Our job is to **reliably work out where they are and what's happening there**, then show it.

Ways to say "I'm here":
1. **Camera:** a photo of the page or a screenshot. Apple's Vision framework reads the text on the device, and we fuzzy-match it to `paragraphs.jsonl`. This is the primary path.
2. **Manual:** one of:
   - a page number (needs the edition, see below),
   - a chapter, plus optionally how far into it,
   - a short phrase typed from the page,
   - a description of a moment they've already read, in their own words (§7 "Describe a moment").

Rules for resolving the position:
- **Input → page → the best moment on it** (revised 2026-11-26). A photo resolves to the paragraphs on that page. Of the visual beats on the page, we show the most picture-worthy one, with the others one tap away (§7 "Snap to boundaries"). The spoiler cutoff is still the bottom of the page.
- **Confirm before rendering.** Show what we found, e.g. *"Chapter 12 · p. 214 · Elena and Kael at the masquerade."* The user taps to confirm, or picks from 2–3 candidates if the match is ambiguous. This catches wrong guesses before we spend time or money on an image.
- **Cutoff is the exact point, not the end of the scene.** An image of a moment mid-scene must not show what happens later in that same scene.
- **Progress follows the user.** The furthest position they've confirmed becomes their progress, which drives the Cast view. Nobody has to update progress separately.
- **Page numbers depend on the edition.** Print page numbers come from the EPUB's `page-list`, which maps to one print edition when the publisher includes it. See §7 for how v1 handles this.

### The main loop
```
reading → "what does this look like?" → open app (lands on Capture for the current book)
       → snap the page / type where you are
       → confirm the moment (chapter · page · one-line, spoiler-safe description)
       → image appears (progress shown while it renders)
       → optional: restyle / tweak a character / regenerate
       → saved automatically to the book's Moments → back to reading
```

### v1 screens
| Screen | Purpose |
|---|---|
| **Library** | My books and progress; add a book by searching the licensed catalog |
| **Capture** (home for the current book) | Camera first, plus "type instead" (page, chapter, phrase or a description). One tap from launching the app. |
| **Confirm** | The resolved moment, or a choice of candidates |
| **Moment** | The image; restyle, tweak a character, regenerate, favorite |
| **Moments** | A timeline of this book's saved moments, grouped by chapter |
| **Cast** | Characters up to the user's progress: portrait, facts known so far, and the entry point to editing their Look |
| **Settings** | Default style, edition, account (later) |

### First run
Search for and pick a book → pick a default style (shown with 4–6 previews) → first capture → first image. Target: **under 60 seconds from install to the first image.**

### What we'll measure (targets in §13)
- Time from opening the app to the image.
- How often the resolved moment is right on the first try (no candidate picking).
- Images per reading session.
- How many users come back for a second book session.

### Risks this section creates
| Risk | Where it gets solved |
|---|---|
| **Latency**: real-time images must feel fast | §5 pipeline: precompute context and moment cards offline so the real-time path is just prompt → render; cache identical requests; show progress while rendering |
| **Wrong moment**: bad OCR or editions differing | §2: fuzzy matching, a confidence threshold, the confirm step |
| **Consistency**: the same character looks different from one moment to the next | §4 and §5: per-user character reference sheets |
| **Cost per image**: users can generate as much as they like | §5: caching; possibly soft limits later (monetization is deferred) |

## 7. Section 2: Books & progress (Decided 2026-11-23)

### Decisions
| Topic | Decision |
|---|---|
| Source format | **EPUB** (prefer EPUB3, which can carry a print `page-list`) |
| Choosing a book | **Search only.** Title or author search over the licensed catalog. |
| Cutoff for a page photo | **Bottom of the page.** We assume the user has read what they photographed. Accepted trade-off: it can reveal a few lines they haven't reached yet. |
| Series | **Not in v1.** Standalones or book 1 of a series only. Canon and progress are per book. |
| Editions | **One canonical EPUB per book.** Page numbers work only if that EPUB has a `page-list`, and the UI shows which print edition they match (e.g. "Pages match the 2023 hardcover"). Without one, page entry is hidden. |
| Cutoff when re-reading | The image shows the story **as of the requested moment**, even if the user has read further. A character who gets a scar in chapter 20 has no scar in chapter 5. |
| When a book is processed | **When it's added to the catalog** (decided 2026-11-24). Ingestion (§7) and canon extraction (§8) both run then, including scene and beat boundaries and pre-warmed default reference sheets (§10). A book only appears in catalog search once its canon is ready, so no user ever waits on processing. |
| Where matching runs | **Server.** The book text never ships to the device (licensing boundary). The device only sends what it read off the page. |

### Ingestion pipeline (offline, once per book)
```
EPUB
 → unzip; read OPF manifest + spine (reading order)
 → read nav (TOC → chapter titles) + page-list (print page anchors)
 → drop front/back matter: copyright, dedication, acknowledgements,
   "about the author", and especially any teaser chapter of another book
 → XHTML → paragraphs; record scene-break hints (<hr>, "* * *", ornaments)
 → normalize text (see below); assign IDs + seq
 → page map: page label → seq
 → parser self-check (did *we* read the EPUB correctly?): chapter count, word count,
   page coverage, scene-break count
```

**Parser rules** (added 2026-11-29, from three test files: a Vellum romance, a Gutenberg verse edition and an Internet Archive scan):
- **Chapters come from TOC entries, not files.** Each entry starts a chapter at its anchor, so one file can hold several chapters. A file with no TOC entry continues the chapter before it. With no TOC, the book's top-level headings start chapters.
- **Where the story starts and ends.** It starts at the first chapter-like section; front matter before it is dropped. It ends at the first back-matter section after that (acknowledgements, "about the author", "also by"), at a teaser title ("Sneak peek", "Excerpt"), or where chapter numbering restarts at 1 without a new part or an epilogue (a teaser of another book). Sections tagged as matter with `epub:type`/`role` or an OPF landmark are dropped wherever they are. Every exclusion is listed in the self-check report with its reason.
- **A blank line ends a paragraph.** Two or more `<br>` in a row split a block, so verse written as one `<p>` per canto becomes its verse paragraphs.
- **IDs:** `c{chapter}.p{nnn}`, both 1-based; `seq` is global and starts at 1, so `furthest_seq = 0` means nothing read yet. The same file always gives the same IDs.
- **Pages:** a print page maps to the paragraph it starts in, so the page before ends one paragraph earlier (it never includes a paragraph the page only starts). `page_source` comes from the EPUB's `dc:source` or `pageBreakSource`, or "Print edition" when the EPUB has a page list but doesn't say which.
- **Self-check failures** (the book must not be ingested): no chapters found, under 1,000 words of story, or no paragraph structure (median paragraph over 250 words). OCR scans with one block per page fail here; use a clean EPUB of the same book instead.

**Text normalization.** The same normalization runs on book text, OCR text and typed text, so they compare cleanly:
- curly quotes and apostrophes → straight
- ligatures (ﬁ, ﬂ) → plain letters
- dashes unified
- hyphenation at line ends rejoined
- lowercase, with whitespace collapsed

### Data model
```jsonc
// Book
{ "id": "bk_001", "title": "...", "author": "...", "isbn": "...",
  "page_source": "2023 Hardcover" | null, "word_count": 112000 }

// Chapter
{ "id": "c12", "book_id": "bk_001", "order": 12, "title": "The Masquerade",
  "first_seq": 4790, "last_seq": 5102 }

// Paragraph: stable ID + global reading order
{ "id": "c12.p034", "chapter_id": "c12", "seq": 4817,
  "text": "...", "norm": "...", "scene_break_before": false }

// PageMap: page labels can be roman numerals ("xii")
{ "book_id": "bk_001", "page": "214", "first_seq": 4811 }

// UserBook: progress
{ "user_id": "...", "book_id": "bk_001", "furthest_seq": 4830, "updated_at": "..." }

// PositionRequest: every "I'm here", kept to improve matching
{ "input": "photo|phrase|page|chapter|describe", "raw_text": "...", "candidates": [...],
  "resolved_seq": 4830, "confidence": 0.97, "confirmed": true }
```

**In Postgres** (added 2026-11-30): Book also keeps `status`, the file's SHA-256, the EPUB's object key, the normalization version and the parser report. Chapter, Paragraph and PageMap rows are keyed by `(book_id, id)` with the parser's IDs.

**Stable IDs.** If a book is re-ingested, for example from a corrected EPUB, keep a mapping from old IDs to new ones. User history and stored renders refer to these IDs.

### Resolving a position
| Input | How it resolves | Cutoff |
|---|---|---|
| **Photo or screenshot** (primary) | Vision OCR on the device → normalized text → server: shingle index (5-word n-grams) finds candidate paragraphs → fuzzy alignment over that window | The last matched word on the page (bottom of page) |
| **Typed phrase** (at least 5 words) | Same matching; tolerates typos and missing punctuation | End of the matched phrase's paragraph |
| **Page number** | Looked up in PageMap, only when `page_source` exists | End of that page (the first seq of the next page, minus 1) |
| **Chapter + how far** | Chapter picker with real TOC titles, plus Start / Middle / End | The chosen point. Coarse, so it's always confirmed. |
| **Described in words** (added 2026-11-25) | Meaning-based search over the beats the user has already read. See "Describe a moment" below. | The start of the chosen beat. Always confirmed. |

Notes:
- **Kindle screenshots:** also read the footer ("Location 2345" or "42%") and use it as a hint to rank candidates.
- **Two-page spreads:** OCR may read both pages, and the cutoff is the bottom of the right-hand page. This is consistent with the bottom-of-page rule.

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

**Confidence → UX** (the thresholds are tuned against the test set):
- **High:** one confirm card, e.g. "Ch 12 · p. 214 · Elena and Kael at the masquerade."
- **Medium:** 2–3 candidate cards to choose from.
- **Low:** "That doesn't look like *&lt;title&gt;*." Offer a retake or manual entry.

**Privacy:** the photo never leaves the phone. Only the recognized text is sent, and the image is discarded after OCR.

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

### Progress
- `furthest_seq` moves forward automatically on each confirmed request.
- It drives the Cast view and anything else that is "known so far".
- The user can **edit it, including moving it back.** This fixes a mistaken confirmation that would otherwise leak spoilers into Cast.
- Each request depicts its own moment with cutoff = that request's `seq` (see "Cutoff when re-reading").

### Edge cases to cover
- **Repeated text:** epigraphs, refrains or common dialogue lines. These need more context; use a medium-confidence candidate list.
- **Partial or blurry photos:** ask for a retake. Fewer than about 8 matched words counts as low confidence.
- **Wrong book:** the page belongs to a different book. Low confidence, so prompt the user to switch books.
- **Dark-mode screenshots or sepia pages:** Vision handles these. Include them in the test set.
- **Front matter and teaser pages:** excluded at ingestion, so they can never match.

### Test set (this becomes the regression suite)
For each test book, collect about 50 inputs:
- clear photos
- angled or curved photos
- Kindle screenshots, light and dark
- two-page spreads
- typed phrases with typos
- page numbers
- about 20 typed descriptions of moments ("the scene where…"), each labeled with the expected beat

Each input is labeled with its expected `seq`.

Targets:
- **≥ 95%** of clear photos resolve correctly on the first try.
- **< 1 s** from server match to response.
- **≥ 80%** of descriptions have the right scene in the top 3 (a starting target, tuned on the test books).
- **≥ 80%** of test pages get the expected default moment (about 10 labeled pages per book).
- **0** description results past the given `furthest_seq`, in every test.

Every matching change runs against this suite. That makes it a natural, checkable task for the agentic workflow.

### Open (for later sections)
- Supporting several editions per book (several page-lists, or aligning different ebook texts): after v1.
- Series canon and progress: after v1.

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

## 10. Section 5: Generation pipeline (Decided 2026-11-24)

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

### Model roles
All models sit behind adapters. Names are **candidates to compare in the bake-off**, not final choices; this space changes monthly, so re-check what's current at bake-off time.

| Role | When | Model type | Candidates |
|---|---|---|---|
| Canon extraction (§8) | Offline, per book | Large LLM, run through batch APIs | Frontier LLMs |
| Edit and Tweak parsing (§9) | Request time | Small, fast LLM with structured output | Fast-tier LLMs |
| Prompt director | Request time | Small, fast LLM | Fast-tier LLMs |
| Reference sheets + scene render | Request time | **Multi-reference image model** with editing | Proprietary: Google Gemini image models, OpenAI image models, ByteDance Seedream. Hosted open-weight: FLUX family (Kontext / FLUX.2), Qwen-Image-Edit. |
| VLM check | After display | Vision-language model | Small or medium VLMs |
| Embeddings (§7 "Describe a moment") | Offline per beat; one call per description search | Text embedding model | Hosted embedding APIs. The fake adapter returns a deterministic vector from a hash. |

**Adapter interface** (one per provider):
```
ImageModel.render(prompt, refs[{image, label}], params) → image
ImageModel.edit(image, instruction, refs[], region?)    → image
ImageModel.capabilities → { max_refs, supports_edit, supports_region_edit,
                            typical_latency_s, cost_per_image }
```
A **router** picks the primary model for each role and falls back to a second provider on a timeout (> 30 s), an error or a refusal.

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

### Variants and Regenerate
- **Regenerate** means the same inputs with a new seed. The new image is added as a **variant**, and the user swipes between variants.
- Saved Moments keep the variant the user last viewed.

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

### Cost
- Every render records the cost of each step: LLM calls, sheets, render, check, retries.
- Tracked per render, per user and per book. No limits in v1, since monetization is deferred, but we watch the numbers.
- **Levers if cost becomes a problem:**
  - cache sharing
  - pre-warmed default sheets
  - speculative start only on high confidence
  - a cheaper model for retries
  - self-hosting the busiest model

### Failure handling
| Failure | What happens |
|---|---|
| Provider timeout or error | Fall back to the secondary provider |
| Refusal | The director rephrases once, then the router falls back |
| Both providers fail | "Couldn't draw this one. Try a tweak?", with the Tweak field focused |
| Rate limit | Queue the job, and the steps on screen say "Waiting for the artist…" |

### Bake-off (how we pick the models)
- **Test set:** 30 moments from the test book × 3 Looks × 3 Styles, including:
  - two-person scenes
  - group scenes with 4 or more characters
  - a creature
  - a night Tweak
- **Candidates:** every candidate image model runs on the full set.
- **Prompt assembly:** the top image models also run with both ways of assembling the prompt (A and B above), on the same moments.
- **Scoring:** each candidate is scored on:
  - identity consistency across 5 moments
  - trait adherence
  - scene accuracy
  - group scenes
  - latency
  - cost per image

  The VLM check does the scoring, and you look at a side-by-side report as the developer. That's an engineering evaluation, not review in the product.
- **Result:** a primary model and a fallback for each role. Re-run the bake-off whenever a notable new model ships.

### Eval harness (for the agentic workflow)
- A CLI along the lines of `eval run --set golden --model <adapter>` runs the bake-off set and writes an HTML report with images side by side plus scores.
- Every change to the director prompt, the reference sheet recipe or the model choice runs against it. Regressions in identity or trait scores fail the run.

### Open (for §7 backend)
- Job queue and workers; how the app receives step updates (SSE or WebSocket); push notifications via APNs.
- Image storage and CDN.

## 11. Section 6: iOS app (Decided 2026-11-24)

### Decisions
| Topic | Decision |
|---|---|
| Minimum iOS | **iOS 26+**, iPhone only, portrait, English. iPad and other languages come after v1. |
| Navigation | **Book-centric.** Library → a book's home with a big, always-visible **Capture** button. Moments and Cast live inside the book. |
| Launch behavior | If you used a book in the last 7 days, the app opens **straight to Capture for that book**. Otherwise it opens the Library. |
| Quick launch | A **"Capture page" App Intent**, exposed as a Control Center or Lock Screen control, the Action button, and Siri/Shortcuts. One press opens the scanner for the current book. |
| While away | **Live Activity** on the Lock Screen and Dynamic Island ("Drawing Elena…", then a thumbnail), plus a **notification** as fallback. |
| Accounts | **Anonymous at first run** (a device account with its token kept in the Keychain). No sign-in screen in the first-run flow. Sign in with Apple comes later (§7 backend). |
| Notification permission | Asked **after the first image** ("Want a ping when images are ready?"), never on first launch. |

### Tech stack
| Area | Choice | Why |
|---|---|---|
| Language and UI | **Swift 6 + SwiftUI** | Modern default. Strict concurrency catches threading bugs at compile time. |
| State | **Observation** (`@Observable` models) | Apple's built-in approach. No third-party architecture framework to learn. |
| Concurrency | async/await, actors | Fits networking, OCR and live updates. |
| Networking | `URLSession` + **swift-openapi-generator** | The API is defined once in an OpenAPI spec, and both the iOS client and the backend follow it. Agents edit the spec, not hand-written request code. |
| Live updates | **Server-Sent Events** over `URLSession` byte streams | Streams render steps ("Drawing Elena…"). Falls back to polling. |
| Local data | **SwiftData** | Caches the library, Moments, Cast and edits so saved content works offline. The server stays the source of truth. |
| Images | Disk cache + thumbnails from the CDN | No third-party image library in v1. |
| Live camera OCR | **VisionKit `DataScannerViewController`** | Live text detection. **Auto-captures** when the page is steady, so there's no shutter to aim for. A shutter button remains as fallback. |
| Screenshot and photo OCR | **Vision** text recognition | For Kindle screenshots chosen with `PhotosPicker` (filtered to screenshots, no full photo library permission needed). |
| Quick launch | **App Intents** + a Control widget | One intent powers the Control Center, Lock Screen, Action button and Shortcuts entry points. |
| Live Activity | **ActivityKit**, updated by push from the server | Progress steps and a final thumbnail while the user is in Kindle or reading a paper book. |
| Push | APNs | A fallback notification and the "ready" alert. |
| Dependencies | **None third-party in v1** | Less to learn, less to break, and easier for agents to reason about. |

### Architecture (kept simple on purpose)
```
SwiftUI Views  ──observe──►  @Observable feature models  ──call──►  Services (protocols)
  (screens)                   (state + user actions)                  APIClient · CaptureService
                                                                      RenderJobService · Store
                                                                      PushService · LiveActivityService
```
- **Views** are dumb: they render state and forward taps.
- **Feature models** hold screen state and call services. These are the parts you unit-test.
- **Services** are protocols, each with a **real** and a **mock** implementation, injected through the SwiftUI environment. The mock implementation is what makes everything below possible.
- No VIPER, no TCA: plain SwiftUI, with clear lines between the layers.

### Project layout (agent-friendly)
```
book-app/
  ios/
    project.yml              ← XcodeGen spec (the .xcodeproj is generated and gitignored)
    App/                     ← thin app target: entry point, environment wiring
    Extensions/
      Widgets/               ← Control widget + Live Activity UI
    Packages/
      Core/                  ← models, IDs, utilities
      APIClient/             ← generated from openapi.yaml + mock client
      DesignSystem/          ← colors, type, components (chips, checkbox edit list, step progress)
      Capture/               ← scanner, Vision OCR, debug image injection
      Features/
        Library/  BookHome/  CaptureFlow/  Moment/  Moments/  Cast/  LookEditor/  Settings/
    Fixtures/                ← sample book JSON, moment cards, page images, render images
  api/openapi.yaml           ← shared contract (§7)
  CLAUDE.md
```
- **XcodeGen** generates the Xcode project from `project.yml`. An agent never edits the `.pbxproj`, the biggest source of broken Xcode projects when AI writes iOS code.
- **Each feature is its own Swift package**, so it builds and tests in isolation, which is faster and keeps changes contained.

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

### Capture details
- **Auto-capture:** when the scanner sees a stable block of text (about 0.5 s with no movement), it captures, vibrates once and sends the text. No aiming at a shutter button.
- **Text is sent in reading order.** For two-page spreads, Vision's text blocks are sorted left column, then right, so "bottom of page" means the bottom of the right page (§7).
- **Only text leaves the phone** (§7 privacy). Frames are never stored.
- **Simulator path:** the Simulator has no camera. A debug-only **"Inject test page"** picker feeds `Fixtures/` page images through the same Vision OCR, so agents can test the full capture flow in the Simulator.

### Offline behavior
- **Works offline:** Library, saved Moments and their images, Cast, and Look edits made earlier (all from SwiftData and the disk cache).
- **Needs a connection:** capture (matching runs on the server), new renders and Look previews. Capture shows a clear "You're offline" state instead of failing quietly.
- New edits made offline are saved locally and sync when back online.

### Look and feel
- **Dark mode is a first-class mode.** People read at night, and the app must not blind someone in bed. It follows the system setting, with dark-mode designs for every screen.
- Supports Dynamic Type and VoiceOver labels on everything, including image descriptions generated from the moment card.
- Uses the iOS 26 system design language (system materials and controls) instead of custom chrome.

### Testing
| Layer | Tool | What it covers |
|---|---|---|
| Unit | **Swift Testing** | Feature models: confirm-card logic, checkbox edit behavior, step progress, offline states |
| Previews | **SwiftUI Previews** with fixtures | Every screen in every state from the table above, in light and dark mode |
| UI flow | **XCUITest** with the mock services | Main loop: launch → pick book → inject test page → confirm → steps → image → tweak → save |
| Visual check | Simulator screenshots (agent-driven) | After each change, the agent launches the app, screenshots the changed screen and compares it to the spec |

### Agentic workflow (how we build it)
**`CLAUDE.md` holds the rules every session follows:**
- **Build and test commands:**
  - `cd ios && xcodegen generate`
  - `xcodebuild -scheme BookApp -destination 'platform=iOS Simulator,name=iPhone 17' build test`
- **Never edit the generated `.xcodeproj`.** Change `project.yml` instead.
- **New features go in their own package** under `Packages/Features/`.
- **Every screen ships with Previews for all its states**, using fixtures.
- **The mock services are the default in debug builds**, so the app runs fully without a backend.
- **How to verify a change in the Simulator:** build, run, inject a test page, screenshot.

**The loop for each change:**

```
spec slice (from this doc) → write code → build → unit tests
  → run in Simulator with mocks → screenshot → compare with spec → fix → commit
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

### Not in v1
iPad, landscape, localization, widgets beyond the Capture control, Apple Watch, sharing or exporting images, and on-device generation.

## 12. Section 7: Backend & data (Decided 2026-11-24)

### Decisions
| Topic | Decision |
|---|---|
| Language | **Python everywhere**: the API, workers, ingestion and canon pipeline, and the eval harness. |
| API framework | **FastAPI.** It generates `api/openapi.yaml`, which is committed, and the iOS client is generated from it (§11). CI fails if the committed spec is out of date. |
| Hosting | **Your laptop for the MVP test, GCP after "Go"** (decided 2026-11-24). Docker Compose behind Cloudflare Tunnel; testers get the app on TestFlight. The same containers move to Cloud Run when the test passes (§13) or if uptime slips. See "Hosting: laptop for the MVP test" below. |
| Job queue | **A Postgres-backed queue** (`SELECT … FOR UPDATE SKIP LOCKED`). Render steps are streamed with `LISTEN/NOTIFY` → the API's SSE stream. No Redis in v1. |
| Monitoring | **Grafana Cloud** (OpenTelemetry traces, metrics and logs) + **Sentry** for backend errors. The iOS app uses MetricKit and Xcode Organizer in v1 (no SDK dependency, §11). |
| Accounts | Anonymous device accounts in v1 (§11); **Sign in with Apple** later, merging into the same account. |
| Spoiler enforcement | **On the server.** No endpoint ever returns canon past the allowed cutoff. The client is never trusted to filter. |
| Licensing boundary | **Book text never leaves the server.** The API returns generated labels, one-liners, fact *values* and images, never paragraphs or quotes. The "Differs from the book" note shows a value and where it's from ("Book: green eyes · ch. 2"), not a quote. |

### Architecture
```
               ┌──────────── iOS app ────────────┐
               │  REST (OpenAPI) + SSE + APNs    │
               └───────────────┬─────────────────┘
                               │ HTTPS
                      ┌────────▼────────┐
                      │   API (FastAPI) │  auth · catalog · locate · renders · edits
                      │                 │  SSE fan-out (LISTEN/NOTIFY)
                      └──┬──────────┬───┘
            enqueue jobs │          │ read/write
              ┌──────────▼───┐   ┌──▼────────────────────────┐
              │  Postgres    │◄──┤ Render workers (always on)│──► model providers
              │  - app data  │   │ sheets · director · render │    (adapters, §10)
              │  - canon     │   │ VLM check · fix-ups        │
              │  - job queue │   └──────────┬────────────────┘
              └──────▲───────┘              │ images
                     │          ┌───────────▼───────────┐
              ┌──────┴───────┐  │ Object storage + CDN  │──► iOS (image URLs)
              │ Ingestion    │  └───────────────────────┘
              │ workers      │  ← EPUB added to catalog (§7, §8): batch LLM passes
              │ (batch)      │
              └──────────────┘
      Push sender → APNs (notifications + Live Activity updates)
      OpenTelemetry → Grafana Cloud · errors → Sentry
```
- **Two worker pools:**
  - **Render workers** run real-time jobs, are always on and always take priority.
  - **Ingestion workers** run batch jobs and scale up only when a book is added.
- One Postgres database for everything in v1: app data, canon and the job queue. Split later if needed.

### Hosting: laptop for the MVP test
**Why:** about 20 testers, and image generation runs on hosted APIs (§10), so the server only matches, queues, stores and streams. One machine handles that easily. Cloud setup waits until the idea is proven.

**Setup:**
- **A production Compose project,** `docker-compose.prod.yml` (project name `bookapp-prod`), runs Postgres, the API, render workers, ingestion workers, the OpenTelemetry Collector and `cloudflared`.
  - It is fully separate from the dev stack: its own project name, volumes and ports. Dev work never touches tester data.
  - Every container uses `restart: unless-stopped`.
- **Cloudflare Tunnel** maps `api.<domain>` to the API and `img.<domain>` to images.
  - The tunnel is outbound only, so no ports are opened on the home network.
  - Cloudflare provides HTTPS, which iOS requires (App Transport Security).
  - SSE streams pass through. Keep the 15 s heartbeat so idle streams aren't cut (verify Cloudflare's idle timeout).
- **Images:** stored on local disk behind a `Storage` adapter (`local` now, `gcs` later), served at content-hashed paths with long cache headers, so Cloudflare's cache serves nearly all of them. Original EPUBs stay on disk too, protected by FileVault.
- **Secrets:** a `.env.prod` file that is never committed and is readable only by your user.
- **Push:** the push sender calls APNs directly, which works from anywhere.
- **Monitoring:** unchanged. OpenTelemetry goes to Grafana Cloud, and errors go to Sentry.
- **TestFlight builds** point at `https://api.<domain>` through a build setting.

**Keeping the laptop up.** This is the main risk: the north star counts returns, and an outage at 11 pm looks like a reader who didn't come back.
- Keep it plugged in, with sleep off on power: `sudo pmset -c sleep 0 disksleep 0`. The display can still sleep. Keep the lid open, since a closed lid sleeps without an external display.
- Docker Desktop starts at login. After a reboot, you log in and everything comes back.
- Pause automatic macOS updates for the 4 weeks, and install updates by hand at a quiet hour.
- **Uptime check:** Grafana Synthetic Monitoring (or Sentry uptime) checks `api.<domain>/readyz` every minute and alerts your phone. `/readyz` returns 503 when Postgres is unreachable; `/healthz` only says the process is up (it's the container's liveness check).
- Don't carry the laptop around during the test. In a bag it sleeps, and the server goes down.
- **Backups:** a nightly `pg_dump` plus an image sync to somewhere off the laptop (an external drive and a cloud bucket). Restore it once before the test to prove it works.
- Developing on the same machine is fine at this scale, but never run `docker compose down -v` against `bookapp-prod`.

**When to move:**
- The test reaches "Go" (§13).
- Uptime drops below 99% in any week.
- You need the laptop for something else.

An always-on Mac mini with the same setup is a valid stop before GCP.

**The move (about a day):**
1. `pg_dump`, then restore into Cloud SQL.
2. Copy the images to the bucket.
3. Deploy the same containers to Cloud Run.
4. Switch the storage adapter to `gcs`.
5. Point the `api.` and `img.` DNS records at GCP.

No app update is needed, because the app only knows the domain names.

**Rules that keep the move to a day:**
- All config comes from environment variables.
- Storage goes through the adapter.
- The database stores object keys, never host file paths.
- The queue lives in Postgres, so it moves with the database.

### Cloud setup: GCP (after the MVP test)
| Need | AWS | GCP |
|---|---|---|
| API + render workers (containers) | ECS on Fargate (+ ALB, with an idle timeout raised for SSE) | Cloud Run services (min instances ≥ 1 for workers) |
| Ingestion workers (batch) | ECS tasks / AWS Batch | Cloud Run jobs |
| Postgres | RDS for PostgreSQL | Cloud SQL for PostgreSQL |
| Object storage + CDN | S3 + CloudFront | Cloud Storage + Cloud CDN |
| Secrets | Secrets Manager | Secret Manager |
| Container registry | ECR | Artifact Registry |

**GCP is the cloud target** for after the MVP test (chosen over AWS on 2026-11-24). The AWS column is kept for reference only. Notes for the GCP build:
- **API on Cloud Run.** Set the request timeout to 15 min so SSE streams stay open, and keep the 15 s SSE heartbeat. Use instance-based billing (CPU always allocated) so open streams keep getting CPU.
- **Render workers on Cloud Run.** Workers *pull* from the Postgres queue rather than receiving requests, so Cloud Run's request-based autoscaling doesn't apply:
  - Run them with min instances ≥ 1 and CPU always allocated.
  - Scale them by queue depth, either with Cloud Run worker pools (verify availability and limits) or a small scheduled scaler that adjusts instance counts.
- **Ingestion on Cloud Run jobs,** started by `bookapp ingest`.
- **Database: Cloud SQL for PostgreSQL** on a private IP, reached through Direct VPC egress. `LISTEN/NOTIFY` works on Cloud SQL Postgres. Send only private-range traffic through the VPC, and call model providers directly over the internet, so no Cloud NAT is needed.
- **Images:**
  - **Images bucket:** a Cloud Storage bucket behind Cloud CDN, through an external Application Load Balancer with a backend bucket. Objects are public-read at content-hashed, unguessable paths, with listing disabled (matching the §12 design).
  - **Originals bucket:** EPUBs and extraction artifacts, private.
- **Monitoring:** an OpenTelemetry Collector runs as a Cloud Run sidecar container and ships traces and metrics to Grafana Cloud. Sentry receives errors directly.
- **Cost guardrail:** a Cloud Billing budget alert from day one, separate from the per-render cost tracking in §10.
- **Bonus:** Gemini image and LLM models are available through Vertex AI in the same project, which simplifies billing if they win the §10 bake-off. They're still compared fairly against the other providers.
- Everything is still plain containers + Postgres + object storage, so the app code stays portable.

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

### Auth and security
- **Tokens:** opaque, random tokens, stored hashed, sent as `Authorization: Bearer`. Sign in with Apple later links the identity to the existing account.
- **Rate limits per account:** `locate` and `renders` get per-minute limits to stop runaway costs or abuse. No product limits in v1 (§10).
- **Secrets:** provider API keys live only on the server host (`.env.prod` on the laptop during the MVP test, Secret Manager on GCP) and are read by workers. The app never sees them.
- **Delete my data:** `DELETE /me` removes the account, edits, Looks, PositionRequests and the user's saved Moments. Shared cached images stay only if other users reference them.
- **Content checks** run inside the render pipeline (§10), not as a separate service.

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

### Environments
| Env | What runs | Model adapters |
|---|---|---|
| **Local** | `docker compose up`: Postgres, local-disk storage, API, both worker pools | **Fake adapters by default:** they return fixture images and fixed LLM outputs, cost $0 and are deterministic. Real adapters are opt-in with a flag. |
| **Staging** | None during the MVP test: changes are tested locally with real adapters (opt-in flag) before deploying. Staging on GCP comes with the move. | Real adapters with low rate limits |
| **Production** | `bookapp-prod` on the laptop behind Cloudflare Tunnel during the MVP test; Cloud Run after "Go" | Real adapters, primary + fallback (§10) |

- The **fake adapters** matter as much as the iOS mock services (§11). They let agents run the full backend and its tests without spending money or waiting on model calls.

### Monitoring
**Traces:** one trace per render job, with a span per step (match, sheets, director, render, check, fix-ups). Grafana dashboards show:
- the latency budget from §10, with p50/p95 per step
- cost per render, per user and per book
- cache hit rate by kind (§10)
- speculative waste
- provider error and refusal rates, and fallback usage

**Ingestion dashboard:** time per pass, self-check failures, facts dropped, beats per paragraph ratio.

**Errors:** backend exceptions go to Sentry, tagged with job type, provider and book.

**Alerts:**
- p95 confirm-to-image above 20 s
- provider error rate above 5%
- the render queue growing for more than 2 minutes

### Repo layout
```
book-app/
  ios/                       ← §11
  backend/
    pyproject.toml
    app/                     ← FastAPI: routers, auth, SSE
    workers/                 ← render + ingestion job handlers
    pipeline/                ← EPUB parsing (§7), canon passes (§8), matching
    adapters/                ← model adapters (real + fake) and router (§10)
    eval/                    ← bake-off and regression suites (§7, §8, §9, §10)
    migrations/              ← Alembic
    tests/
  api/openapi.yaml           ← generated by FastAPI, committed
  infra/                     ← Terraform/OpenTofu
  docker-compose.yml
  docs/ios-guide.md
  PRODUCT.md
  CLAUDE.md
```

### Backend tech choices
| Area | Choice |
|---|---|
| Python | 3.13, `uv` for environments and dependencies |
| API | FastAPI + Pydantic v2; SSE via `StreamingResponse` |
| DB access | SQLAlchemy 2 (async) + Alembic migrations |
| Queue | A small in-house Postgres queue module (`SKIP LOCKED` + `LISTEN/NOTIFY`), or a maintained library if it fits |
| EPUB | Standard-library `zipfile` + `lxml` (entities, DTDs and network off; XHTML that isn't valid XML falls back to lxml's HTML parser) |
| Fuzzy matching | `rapidfuzz` |
| Description search | `pgvector` (half-precision vectors) + Postgres full-text search, merged with reciprocal rank fusion. The Postgres image must include `pgvector`, in dev and in production. |
| Tests | `pytest`, a Postgres in a container per test run, fake adapters |
| Lint and format | `ruff`, plus `mypy` or `pyright` for types |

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

### Open
- Nothing blocking. Before slice 9 you need a domain on Cloudflare for the tunnel. GCP setup (organization, separate staging and prod projects, IAM, billing budget) happens after the MVP test reaches "Go".

## 13. Section 8: MVP test & metrics (Decided 2026-11-24)

### Decisions
| Question | Decision |
|---|---|
| Test catalog | **3 romantasy titles**, each through the full ingestion and canon pipeline (§7, §8) |
| Cohort | **15–25 hand-picked romantasy readers** on TestFlight, each mid-way through or about to start a test title |
| North star | **Comes back unprompted:** the share of activated testers who request images on **3 or more different days** |
| Duration | **4 weeks**, with a short check-in each week |

### What the test has to answer
1. **Do readers come back?** Habit, not novelty. This is the north star.
2. **Does it find the right moment?** If the match is wrong, nothing else matters.
3. **Does the image feel like *their* version of the book?** This covers consistency, Looks and Styles.

### Test catalog
- **First test file** (looked at 2026-11-26): a contemporary romance, 92,000 words in 44 chapters, told in the first person by two alternating narrators. It is an EPUB 2 file with no page list, so page-number input won't work for it. It exercises narrator handling and sparse description, but no creatures or magic, so the catalog still needs romantasy titles.
- **3 popular, recent romantasy titles** with different shapes, so the pipeline gets tested on more than one kind of book:
  - one that is mostly the two leads (the common case)
  - one with a big cast and group scenes
  - one with a creature (a dragon or a familiar)
- Prefer EPUB3 files with a `page-list`, so page numbers match print editions (§7).
- **Per book:**
  - the §7 test set: about 50 labeled inputs, so about 150 in all
  - ingestion and self-check stats on the ingestion dashboard (§12)
- **Bake-off (§10):** the 30 moments from book 1, plus 10 from each of the other two.

### Cohort
- **Size:** 15–25 active testers. Recruit about 30, because some won't install or won't start reading.
- **Screener (everyone must match):**
  - reads romantasy regularly
  - has an iPhone on iOS 26 or later
  - is about to start a test title, or is less than about 30% into one
- **Reading-format mix:** aim for at least 5 readers each on paper, Kindle and Apple Books. Each format stresses capture differently (§7).
- **Where to find them:** friends and their friends, BookTok and Bookstagram, Discord book clubs, romantasy subreddits.
- **Onboarding:**
  - a TestFlight invite
  - a short welcome message: what the app does, that it shows nothing past where they are, and how to send feedback
  - no walkthrough call, because first run has to work on its own (§6: under 60 s to the first image)

### Timeline
| When | What |
|---|---|
| **Week 0: readiness gate** | Nobody is invited until every item in the checklist below passes |
| **Weeks 1–4** | The test. A 3-question check-in goes out each week. There are **no reminder pushes**, so returns are unprompted. |
| **End of week 4** | Exit survey, plus 5–8 interviews of about 20 minutes each |
| **Week 5** | Read the numbers against the decision rules below, then decide |

**Readiness gate (week 0):**
- iOS slices 1–9 (§11) and backend slices 1–9 (§12) are done, with production running on the laptop behind Cloudflare Tunnel
- the laptop is set up to stay up (§12): sleep off on power, auto-updates paused, the uptime check alerting your phone
- a backup has been restored once, to prove it works
- all 3 books are ingested, and self-check failure rates are visible on the dashboard
- §7 test set: **≥ 95%** of clear photos resolve on the first try, for each book
- §10 bake-off is done, with a primary and a fallback model for each role
- confirm → image p95 is **≤ 20 s** on production, and the alerts are live
- you've done at least 3 real reading sessions on one test book yourself (a smoke run, not a dogfood phase)
- the TestFlight build passes a crash-free smoke run on 2 physical devices

**Weekly check-in (3 questions, about 30 s):**
1. "Did you read a test book this week?" (yes / no / I finished it)
2. "One image that felt right, or one that felt wrong?" (free text, optional)
3. "Anything that got in the way?" (free text, optional)

The check-in is sent as a message with no link into the app, so it doesn't count as a prompt to come back.

### Metrics
**Where the numbers come from:** almost everything is already a row in Postgres (§12), because every request goes through the API: PositionRequest, Render, Edit, Look, Report and cost records. That means **no analytics SDK** in v1.
- A small `events` table, fed by `POST /events`, covers the few things the server can't see, such as a Moment opened offline from the cache.
- A Grafana **"MVP test" dashboard** reads Postgres through a read-only user.
- A CLI, `eval mvp-report --week N`, writes the weekly numbers as Markdown. That makes it a natural task for an agent.

**Definitions:**
- **Activated tester:** has seen at least one finished image.
- **Reading day:** a calendar day, in the tester's time zone, with at least one confirmed request.
- **Moment right on the first try:** the user confirms the first card shown without picking another *match candidate*, *and* doesn't move progress back or report "wrong moment" for that request. Picking another moment on the same page is not a matching failure; it's counted separately (below).

**North star:**
| Metric | Target |
|---|---|
| Activated testers with **3+ reading days** over the 4 weeks | **≥ 40%** |

With about 20 testers, 40% is about 8 people. Treat this number as a strong signal rather than a statistic, and read it together with the interviews.

**Supporting metrics (collected from §6, §9 and §10):**
| Area | Metric | Target |
|---|---|---|
| Activation | Invited testers who reach a first image | ≥ 80% |
| Activation | Median time from first launch to first image | ≤ 60 s |
| Matching | Moment right on the first try (in real use) | ≥ 85% (the lab target on clear photos is 95%) |
| Matching | Requests that end at "low confidence" | Watch it |
| Matching | Requests where the user picks a different moment on the page than the default | Watch it (high means the picture score needs tuning) |
| Speed | Confirm → image, p50 / p95 | ≤ 15 s / ≤ 20 s |
| Quality | Images swapped after the VLM check | Watch it (high means the first render is weak) |
| Quality | "This looks wrong" reports per 100 images, by reason | Watch it |
| Engagement | Images per reading day (median) | Watch it. No target, because retries inflate it. |
| Engagement | Testers who return after finishing a book (to a second test title or to re-read) | Watch it |
| Personalization | Testers who edit at least one Look | Watch it (expect at least half) |
| Personalization | Edits per character before the user stops | ≤ 3 is good |
| Personalization | Past edits re-checked; Tweaks promoted to Looks | Watch it |
| Cost | Cost per image and per active tester per week | Watch it. No limits (§10), but a spend alert is set on each model provider. |

**Guardrails (any breach is a bug that gets fixed during the test):**
- **Spoiler leaks: 0.** Any report with the reason "spoiler" is investigated as a top-priority bug.
- **Crash-free sessions: ≥ 99%** (MetricKit and Xcode Organizer, §11).
- **Failed renders** ("Couldn't draw this one"): **< 2%**.
- **Server uptime: ≥ 99% each week.** Below that, move to an always-on machine or GCP (§12) before carrying on.

**Report reasons:** "This looks wrong" (§8, §12) gets a reason picker so the numbers can be split:
- wrong moment
- character looks wrong
- spoiler
- something else

### Exit survey
- **"How would you feel if you could no longer use the app?"** Very disappointed / somewhat disappointed / not disappointed. This is a secondary signal. The usual benchmark is 40% or more "very disappointed".
- "When did you reach for it?" Multiple choice: mid-chapter, end of chapter, after a big scene, when I was confused about who's who.
- "What would you change first?" (free text)
- "Which book would you want next?" This feeds the post-test catalog.

### Interviews (5–8, about 20 min)
- Pick a mix: high and low returners, and each reading format.
- Walk through their Moments timeline together: "Tell me about this one."
- Ask about the moments they *didn't* capture: what stopped them?

### Decision rules (week 5)
First check that the **matching, speed and uptime targets were met.** If they weren't, the test can't judge the idea yet: fix them and run another 4 weeks.

If they were:
| North star | Decision |
|---|---|
| **≥ 40%** | **Go.** Move hosting to GCP (§12), grow the catalog, open a wider beta (a public TestFlight link), and start monetization (deferred until now). |
| **20–40%** | **Iterate.** The interviews and the supporting metrics pick the 1–2 biggest fixes. Run another 4-week round. |
| **< 20%** | **Rethink.** Execution worked but readers didn't come back, so the concept needs work. Revisit §6: the moment they use it, and the wow moment. |

### Not in this test
- Monetization, paywalls or limits
- Social sharing
- Reminder or re-engagement notifications
- Public App Store release
