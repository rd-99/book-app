# Product Direction (working title: book-app)

> Status: **All 8 v1 sections decided (2026-11-24).** Sections below were refined one at a time.
> Each section is marked `Draft`, `In discussion`, or `Decided`.
>
> **Simple path first (2026-12-07).** The first version skips the story canon (§8) and everything built on it: Looks, the Cast view, snapping to beats, "Describe a moment", reference sheets and the VLM check. Each image is drawn from the book's text up to the reader's position, through one prompt. The full designs are kept word for word in [DEFERRED.md](DEFERRED.md). Where this document still mentions canon, beats, moment cards, Looks or Cast in passing, those parts are skipped for now.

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

**Generation strategy: the simple path** (revised 2026-12-07)

For now there is **no offline understanding of the book**: no canon and no Looks, so `Canon≤cutoff` and `Look` are left out of the function above. Each image is drawn straight from the book's text:

- **Offline, once per book:** parse the EPUB into chapters, paragraphs and the page map (§7). Nothing else.
- **Real time, per request:**
  1. Resolve the position. The cutoff is the bottom of the page.
  2. Code takes the text up to the cutoff (§8 "Simple path").
  3. One LLM call, the **prompt writer**, turns that text into an image prompt.
  4. The image model draws it in the user's Style, with any Tweaks.
- **Spoiler-safe by code:** the model is only ever given text up to the cutoff, so it can't draw anything the reader hasn't reached.
- **Cache:** identical requests are served from the cache (§10).

> **Skipped for now:** the offline canon, moment cards, per-user reference sheets and Looks. Their full design is in [DEFERRED.md](DEFERRED.md) §3.

## 4. v1 sections (to go deep one at a time)

| # | Section | Key questions | Status |
|---|---|---|---|
| 1 | **Core experience** | Who's the first user? What's the "wow" moment? What does the main loop look like on screen? | **Decided** (see §6) |
| 2 | **Books & progress** | Ingestion format, progress entry (chapter picker, page photo, %), edition differences | **Decided** (see §7) |
| 3 | **Story canon** | Scenes, characters and locations; facts tagged with where they're revealed; forward-only summaries | **Decided**, then skipped for now (2026-12-07): §8 describes the simple path, [DEFERRED.md](DEFERRED.md) §8 the full design |
| 4 | **Personalization** | Look editor (structured fields vs free text), style presets, variants, per-book vs global, "reset to book" | **Decided**; Looks skipped for now (2026-12-07): §9 keeps Styles and Tweaks |
| 5 | **Generation pipeline** | Models (open vs proprietary), consistency method, VLM judge, caching, latency, cost per user | **Decided** (see §10) |
| 6 | **iOS app** | Screens, navigation, SwiftUI architecture, offline behavior, the agentic dev workflow | **Decided** (see §11) |
| 7 | **Backend & data** | APIs, storage, accounts, licensing boundary (text never leaves the server) | **Decided** (see §12) |
| 8 | **MVP test & metrics** | First book, TestFlight cohort, what counts as success | **Decided** (see §13) |

**Simple path (2026-12-07):** §3 Story canon and the Look half of §4 Personalization are skipped for now (see [DEFERRED.md](DEFERRED.md)). Their sections below describe the simple versions.

**Deferred (not in v1):** monetization, marketing and logo, Linear integration, social sharing, video or animation, on-device generation. (User-uploaded books moved into v1 on 2026-12-10: see §7 "Where books come from".)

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
- **Input → page → the best moment on it** (revised 2026-11-26). A photo resolves to the paragraphs on that page, and the spoiler cutoff is the bottom of the page. Simple path (2026-12-07): the prompt writer picks the most visual moment near the cutoff (§8 "Simple path"). Choosing among the beats on the page is skipped for now ([DEFERRED.md](DEFERRED.md) §7 "Snap to boundaries").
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
| **Library** | My books and progress; add a book by searching the public-domain shelf, or import your own EPUB (§7 "Where books come from") |
| **Capture** (home for the current book) | Camera first, plus "type instead" (page, chapter, phrase or a description). One tap from launching the app. |
| **Confirm** | The resolved moment, or a choice of candidates |
| **Moment** | The image; restyle, tweak a character, regenerate, favorite |
| **Moments** | A timeline of this book's saved moments, grouped by chapter |
| **Cast** | Characters up to the user's progress: portrait, facts known so far, and the entry point to editing their Look. *Skipped for now: it needs the canon ([DEFERRED.md](DEFERRED.md)).* |
| **Settings** | Default style, edition, account (later) |

### First run
Pick a book (search the public-domain shelf, or import your own EPUB) → pick a default style (shown with 4–6 previews) → first capture → first image. Target: **under 60 seconds from install to the first image.**

### What we'll measure (targets in §13)
- Time from opening the app to the image.
- How often the resolved moment is right on the first try (no candidate picking).
- Images per reading session.
- How many users come back for a second book session.

### Risks this section creates
| Risk | Where it gets solved |
|---|---|
| **Latency**: real-time images must feel fast | §5 pipeline: one prompt-writer call, then render (simple path, §8); cache identical requests; show progress while rendering |
| **Wrong moment**: bad OCR or editions differing | §2: fuzzy matching, a confidence threshold, the confirm step |
| **Consistency**: the same character looks different from one moment to the next | §4 and §5: per-user character reference sheets. *Skipped for now (2026-12-07): the simple path accepts this risk and measures it (§8, §13).* |
| **Cost per image**: users can generate as much as they like | §5: caching; possibly soft limits later (monetization is deferred) |

## 7. Section 2: Books & progress (Decided 2026-11-23)

### Decisions
| Topic | Decision |
|---|---|
| Source format | **EPUB** (prefer EPUB3, which can carry a print `page-list`) |
| Where books come from | **Two sources** (decided 2026-12-10): a **public-domain shelf** of well-known books that we add, and **bring your own book (BYOB)**: the reader imports an EPUB file they have. See "Where books come from" below. |
| Choosing a book | **Search the shelf, or import a file.** Title or author search covers the public-domain shelf plus the reader's own imports, never anyone else's. |
| Cutoff for a page photo | **Bottom of the page.** We assume the user has read what they photographed. Accepted trade-off: it can reveal a few lines they haven't reached yet. |
| Series | **Not in v1.** Standalones or book 1 of a series only. Canon and progress are per book. |
| Editions | **One canonical EPUB per shelf book.** An imported book is its own edition: the reader's file is the text we match against. Page numbers work only if the EPUB has a `page-list`, and the UI shows which print edition they match (e.g. "Pages match the 2023 hardcover"). Without one, page entry is hidden. |
| Cutoff when re-reading | The image shows the story **as of the requested moment**, even if the user has read further. A character who gets a scar in chapter 20 has no scar in chapter 5. |
| When a book is processed | **When it's added**: to the shelf (decided 2026-11-24), or on import (2026-12-10). Simple path (2026-12-07): only ingestion (§7) runs then, and a book can be used once it's parsed. Canon extraction is skipped for now ([DEFERRED.md](DEFERRED.md) §8). |
| Where matching runs | **Server.** The book text never ships to the device (licensing boundary), even for an imported book. The device sends the file once and afterwards only what it read off the page. |

### Where books come from (decided 2026-12-10)
**1. The public-domain shelf.** Famous books that are out of copyright, added by us with `bookapp ingest add` (§12 "Ingestion"). Clean EPUBs come from Standard Ebooks or Project Gutenberg. Every reader sees the shelf in search, and its books are shared: one copy of the text, one shingle index, and renders cached across readers (§10).
- **A shelf book is `public`, and we record where its file came from** (added 2026-12-21): the site ("Project Gutenberg") and the address of the exact file downloaded. It's for our own records: no API returns it.

**2. Bring your own book (BYOB).** The reader imports an EPUB from the Files app, and the app uploads it once (§12 `POST /books`).
- **Private to the reader.** An imported book is `private`: owned by whoever imported it, with no recorded source. It never shows up in anyone else's search or library, and no other reader's request can locate or render in it. It's added to the importer's library automatically.
- **The same parsing and checks as the shelf** (§7 "Ingestion pipeline", §12 "Ingestion"). It's usable once parsed, which takes seconds. If the self-check fails, the reader gets a plain reason ("We couldn't find chapters in this file"), and nothing is kept.
- **Files we can't read are refused:** not an EPUB, over the size limit, or encrypted (DRM). The app says why.
- **Importing the same file twice** returns the book already imported. A file that is the same as a shelf book (same SHA-256) adds the shelf book to the library instead of making a copy.
- **Deleting:** the reader can remove an imported book. That deletes the file, its rows, its PositionRequests and the renders made from it (images and cost records included). Shelf books can't be deleted this way. `DELETE /me` does the same for all their imports.
- **Its renders are only that reader's**, because the render cache is keyed by book (§10).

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
- **Chapters come from TOC entries, not files.** Each entry starts a chapter at its anchor, so one file can hold several chapters. A file with no TOC entry continues the chapter before it. With no TOC, the book's top-level headings start chapters, or text with a chapter title's class (`class="chapter"`) when there are no such headings.
- **Where the story starts and ends** (changed 2026-12-17). When in doubt, text is kept: an extra letter does little harm, a missing chapter a lot.
  - It starts at the first chapter-like section, or at a section before it that has at least 150 words and isn't labelled as matter ("Before"). Front matter is dropped.
  - It ends at a back-matter section (acknowledgements, "about the author", "also by"), at a teaser title ("Sneak peek", "Excerpt"), or where chapter numbering restarts at 1 without a new part or an epilogue (a teaser of another book). But only if at most 15% of the story's words, and no epilogue, come after that point. Otherwise it's a second novel in the file, unnumbered parts, or a chapter called "Notes on a Scandal", and the story goes on.
  - Letters, cantos and acts are numbered apart from chapters, so "Letter 4" then "Chapter 1" is not a restart.
  - Sections tagged as matter with `epub:type`/`role` or an OPF landmark are dropped wherever they are. Every exclusion is listed in the self-check report with its reason.
- **A blank line ends a paragraph.** Two or more `<br>` in a row split a block, so verse written as one `<p>` per canto becomes its verse paragraphs.
- **IDs:** `c{chapter}.p{nnn}`, both 1-based; `seq` is global and starts at 1, so `furthest_seq = 0` means nothing read yet. The same file always gives the same IDs.
- **Pages:** a print page maps to the paragraph it starts in, so the page before ends one paragraph earlier (it never includes a paragraph the page only starts). `page_source` comes from the EPUB's `dc:source` or `pageBreakSource`, or "Print edition" when the EPUB has a page list but doesn't say which.
- **Damaged files:** package XML with unescaped `&` or HTML entities is repaired, sloppy XHTML is read as HTML, and text that isn't UTF-8 is read in its declared encoding or Windows-1252, so quotes and accents still match the reader's page.
- **Self-check failures** (the book must not be ingested): no chapters found, under 1,000 words of story, over 20% of the book's words left out without a label that says they're matter, more words left out than kept, or no paragraph structure (median paragraph over 250 words). Losing over 5% without such a label is a warning. OCR scans with one block per page fail here; use a clean EPUB of the same book instead.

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
| **Described in words** (added 2026-11-25) | Skipped for now: it searches the beats, which come from the canon. See [DEFERRED.md](DEFERRED.md) §7 "Describe a moment". | — |

Notes:
- **Kindle screenshots:** also read the footer ("Location 2345" or "42%") and use it as a hint to rank candidates.
- **Two-page spreads:** OCR may read both pages, and the cutoff is the bottom of the right-hand page. This is consistent with the bottom-of-page rule.

**How the matcher works** (added 2026-12-10, `pipeline/matcher.py`):
- **The index covers the book as one stream of words**, so 5-word shingles run across paragraph breaks. Short dialogue paragraphs ("Stop." / "Make me.") would otherwise have no shingle at all. It's stored per book as 64-bit hashes with word positions (about 1 MB for a 90,000-word novel, no book text) and loaded into memory on first use. A book with no stored index is indexed in memory when it's first matched.
- **Alignment is word by word.** A word counts as matched when it's equal to the book's word or one or two letters off (typos, OCR slips). Running headers and page numbers in the OCR text are just unmatched words; nothing is stripped.
- **The score is the share of the input's words that matched.** High needs 0.8, medium 0.5 (`BOOKAPP_MATCH_*`, starting values).
- **A photo needs 8 matched words; a typed phrase needs 4 of its 5 or more.** The caller says which it is.
- **A short typed phrase with a typo has no intact shingle**, so inputs of up to 30 words that the index can't place are fuzzy-searched across the whole book.
- **Several places that match about equally well** (within 85% of the best) are medium, up to 3 candidates. A page that merely contains a refrain still resolves to one place, because the rest of the page matches only there.
- **The Kindle footer only orders those candidates**, and only when it separates them by more than 10% of the book: Kindle's percentage counts front and back matter that ingestion drops. It never raises confidence. A bare "Location 2345" is a rough estimate.
- **Low returns no candidates.**

**Page and chapter input** (added 2026-12-10, `pipeline/locate.py`):
- **A page ends one paragraph before the next page starts.** The page map has no order of its own, so pages are ordered by the paragraph they start in, then by page number: two pages can start in the same long paragraph, and the first of them then adds nothing finished. The last page in the list ends with the chapter it starts in.
- **A page number is high confidence** (an exact lookup, one card). A page the list doesn't have, or any page number on a book without a page list, is refused (422).
- **Chapter + Start / Middle / End:** Start is the chapter's first paragraph, Middle its midpoint paragraph (rounded back), End its last. Always medium, so it's always confirmed.

#### The moment on the page (simple path, revised 2026-12-07)
Snapping to beats is skipped for now, because beats come from the canon. The full design is in [DEFERRED.md](DEFERRED.md) §7 "Snap to boundaries".

```
OCR text ─► fuzzy match ─► matched paragraphs on the page (first to last)
         ─► cutoff and progress = the last matched paragraph (bottom of page)
         ─► the prompt writer picks the most visual moment near the cutoff (§8 "Simple path")
```

- **The Confirm card** shows the chapter and page, e.g. "Ch 12 · The Masquerade · p. 214". With no page list it shows the chapter and how far into it. There's no one-line description of the moment, because those came from the canon.
  - *As built (2026-12-10):* the label is the chapter's TOC title as written, then the page: "12. The Masquerade · p. 214", or "12. The Masquerade · 40% in" (by paragraphs) with no page list. A chapter with no TOC title is "Chapter 12", counted from the book's first chapter. We don't prefix "Ch 12" to a title, because that count includes prologues and can disagree with the printed number.
  - For matched text, the page shown is the one holding the paragraph before the cutoff: the cutoff paragraph often runs over onto the next page.
- **Medium-confidence candidates** are distinct positions, each labeled the same way.
- **Coarse inputs** (chapter + Start/Middle/End, or a page number) cut off at that point and never round forward into unread text.
- `furthest_seq` records the last paragraph of the matched page.

**Confidence → UX** (the thresholds are tuned against the test set):
- **High:** one confirm card, e.g. "Ch 12 · p. 214 · Elena and Kael at the masquerade."
- **Medium:** 2–3 candidate cards to choose from.
- **Low:** "That doesn't look like *&lt;title&gt;*." Offer a retake or manual entry.

**Privacy:** the photo never leaves the phone. Only the recognized text is sent, and the image is discarded after OCR.

#### Describe a moment (added 2026-11-25)
Skipped for now: it searches beat embeddings, and beats come from the canon. The full design is in [DEFERRED.md](DEFERRED.md) §7 "Describe a moment". A reader can still type a phrase from the page.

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
- about 20 typed descriptions of moments ("the scene where…"), each labeled with the expected beat *(skipped for now, with Describe a moment)*

Each input is labeled with its expected `seq`.

Targets:
- **≥ 95%** of clear photos resolve correctly on the first try.
- **< 1 s** from server match to response.
- **≥ 80%** of descriptions have the right scene in the top 3 (a starting target, tuned on the test books). *(skipped for now)*
- **≥ 80%** of test pages get the expected default moment (about 10 labeled pages per book). *(skipped for now: needs beats)*
- **0** description results past the given `furthest_seq`, in every test. *(skipped for now)*

Every matching change runs against this suite. That makes it a natural, checkable task for the agentic workflow.

### Open (for later sections)
- Supporting several editions per book (several page-lists, or aligning different ebook texts): after v1.
- Series canon and progress: after v1.

## 8. Section 3: Story context, the simple path (Decided 2026-12-07)

> **Skipped for now:** the full story canon, which covers entities, aliases, facts, versions, beats, scenes, summaries, bios, defaults, extraction passes A–F, self-checks and canon versions. It's kept word for word in [DEFERRED.md](DEFERRED.md) §8. This section describes what replaces it.

Nothing about the story is stored. Each image request reads the book's text up to the cutoff and hands it to one LLM call, the **prompt writer**, which writes the image prompt.

### Decisions
| Topic | Decision |
|---|---|
| What the model sees | The **text window**: the cutoff's chapter from its first paragraph through the cutoff paragraph, capped at the last ~4,000 words. Plus the book's title and the chapter's title. |
| Who writes the image prompt | One LLM call per request: the prompt writer (the "director" role in §10). |
| Memory between images | **None.** Each request stands alone, and nothing is extracted or stored about characters or places. |
| Spoiler safety | **Enforced in code.** The window never contains a paragraph after the cutoff, so the model can't draw what the reader hasn't reached. |
| Human review | None, anywhere (unchanged). |

### The text window
- **Whole paragraphs, in reading order,** taken from `Paragraph.text`. It starts at the cutoff chapter's first paragraph and ends at the cutoff paragraph.
- **The cap:** if that's over ~4,000 words, the window starts at a later paragraph so it fits. It always includes the cutoff paragraph.
- **Never anything past the cutoff, and never another chapter.** Earlier chapters are left out on purpose: that keeps each call small and fast. The price is that the model may not know a character described two chapters ago.
- **First-person chapters:** the chapter title is often the narrator's name (§13). The prompt writer is told that "I" is that chapter's narrator, who is drawn in the frame like anyone else.
- The window rules have a version (`WINDOW_VERSION`). Changing them changes the render key (§10).

### The prompt writer
- **Input:**
  - the book's title and the chapter's title
  - the text window, with its end marked as the reader's position
  - the Style prompt and any Tweak (§9)
- **Output**, validated against a Pydantic schema:
  - **The moment:** which paragraph of the window it drew. It prefers the most visual moment close to the reader's position, such as an entrance, a kiss or a blow landing, over talk that continues afterwards.
  - **The image prompt:** who is visible, with what the text says about them, plus the place, time of day, lighting, the action and the shot.
  - **Constraints to avoid**, such as no text and no extra people.
- **Rules given to the model:**
  - Describe only what the window states or clearly implies.
  - Where it says nothing about looks, choose something plausible for the genre and setting.
  - Draw people the window doesn't name ("the stranger") indistinct: hooded, turned away or in shadow.
- **The prompt is a versioned file** (`pipeline/prompts/prompt_writer@v1.md`). The call goes through the model router, which uses fakes by default.
- **Licensing:** the window and the image prompt stay on the server. The prompt may echo the book's wording, so the API never returns it (§12).

### What we give up for now
- **Consistency across images.** Nothing remembers that Elena's eyes are green, so two images of her can differ. Interviews and "character looks wrong" reports (§13) show how much this matters.
- **Context from earlier chapters**, beyond what the current chapter says.
- **Looks, the Cast view, snapping to beats and "Describe a moment"**, which all need the canon.

The API takes a position either way, so the canon can come back later as an extra input to the prompt without changing the app.

### Tests
- **No text past the cutoff:** for many cutoffs across a test book, no model request contains a paragraph after the cutoff. This is checked on the requests the fake LLM receives.
- **The window:**
  - a cutoff at the chapter's first paragraph
  - the ~4,000-word cap
  - a single paragraph longer than the cap
  - never crossing into the previous chapter
- **Repeatable:** the same position always builds the same window and the same request, so recorded fake-LLM fixtures keep matching.

## 9. Section 4: Personalization, the simple path (Decided 2026-12-07)

> **Skipped for now:** Looks, edits as checkboxes, the Look editor, structured traits, the "Differs from the book" note and reference sheets per Look. A Look describes a character, and characters come from the canon (§8). The full design is kept word for word in [DEFERRED.md](DEFERRED.md) §9.

### Decisions
| Topic | Decision |
|---|---|
| Style | **Pick one** per image, from presets or a custom style described in text |
| Tweak | **Free text or a quick chip, for one image.** It goes to the prompt writer (§8) as an instruction. |
| Reference images | Not in v1. Text only. |
| Human review | None. |

### Styles
- **About 8 presets in v1:** romance cover, anime, watercolor, oil painting, cinematic (photoreal), comic or ink, dark fantasy, cozy storybook. Each has preview thumbnails: placeholder pictures for now (2026-12-21), replaced once there are real renders to choose from.
- **Custom styles:** describe one in text. It's saved to **My styles** and can be reused across books. It has a name (up to 40 characters) and a description (10 to 500), and only the reader who wrote it can see it or draw in it (2026-12-21).
- Styles are **pick one**, not checkboxes, since two art styles don't combine meaningfully.
- **Default chain:** the user's global default → a per-book override → a per-image switch on the Moment screen.

### Tweaks
- On the Moment screen there's a text field ("Change this image…") plus quick chips: 🌙 Night · 🌧 Rain · 🔍 Closer · 🖼 Wider · 😊 Expression. The chips are just built-in Tweaks.
- **A Tweak re-renders that moment** with the instruction added to the prompt writer's input. It isn't parsed into fields.
- A Tweak that contradicts the text ("night" during a daytime scene) is allowed.
- **Skipped for now:** the checkbox history of past Tweaks, and promoting a Tweak to a Look.

### Data model
```jsonc
// Style
{ "id": "st_anime", "owner": "system|user_id", "name": "Anime",
  "prompt": "...", "model_params": { ... }, "previews": [ ... ] }

// Render: what was drawn and with which inputs
{ "id": "rn_9", "user_id": "...", "book_id": "bk_001", "cutoff_seq": 4830,
  "style": "st_anime", "tweak": "make it night", "variant": 0,
  "status": "queued|running|done|failed", "image_url": "..." }
```
- On the server only, a render also records the paragraph that was drawn, the image prompt and the model versions used. The API never returns the prompt (§12).

### What we'll measure (targets in §13)
- Style switches per image.
- Tweaks per image, and which quick chips get used.

## 10. Section 5: Generation pipeline (Decided 2026-11-24)

> **Skipped for now:** moment cards, reference sheets and multi-reference consistency, assembling the prompt from a card, many-character fix-ups, the VLM check and the speculative start. The full design is kept word for word in [DEFERRED.md](DEFERRED.md) §10.

### Decisions (simple path, revised 2026-12-07)
| Topic | Decision |
|---|---|
| Latency target | **About 10–15 s from confirm to image, with live steps shown** ("Reading the page… Drawing…"). If the user goes back to reading, a **push notification** says when it's ready. |
| Hosting | **Hosted APIs first**: proprietary models and hosted open-weight models, all behind one adapter interface. Self-host the busiest paths later, when volume justifies it. |
| The prompt | **One prompt-writer call** turns the text window into an image prompt (§8). |
| Consistency | **None across images for now.** There are no reference sheets, so each image is drawn from its own prompt. |
| VLM check | Skipped for now. The image is shown as rendered. |
| Pre-warming | None. |
| Human review | None (§8). |

### The real-time path
```
[device]  OCR page ─► send text
[server]  match position (§7) ──────────────────────►  Confirm card (chapter · page)
[device]  user taps Confirm
[server]  render_key in the cache? ─► done
          text window up to the cutoff (§8)
          prompt writer (small fast LLM) ─► image prompt
          render (image model) in the chosen Style
          store image ─► deliver to the app  ··· push notification if the app is backgrounded
```

### Latency budget
| Step | Target |
|---|---|
| On-device OCR | ~0.5 s |
| Position match | < 1 s |
| User taps Confirm | (user's time) |
| Text window | < 0.1 s |
| Prompt writer | ~1–3 s (it reads up to ~4,000 words) |
| Render | ~6–12 s |
| **Confirm → image** | **~8–15 s** typical |

### Model roles
All models sit behind adapters. Names are **candidates to compare in the bake-off**, not final choices; this space changes monthly, so re-check what's current at bake-off time.

| Role | When | Model type | Candidates |
|---|---|---|---|
| Canon extraction (§8) | *Skipped for now* | Large LLM, run through batch APIs | Frontier LLMs |
| Edit and Tweak parsing (§9) | *Skipped for now: Tweaks go to the prompt writer as text* | Small, fast LLM with structured output | Fast-tier LLMs |
| Prompt writer (the director role; §8 "Simple path") | Request time | Small, fast LLM with structured output and room for a ~4,000-word window | Fast-tier LLMs |
| Scene render (reference sheets are skipped for now) | Request time | Image model; **multi-reference** with editing once sheets come back | Proprietary: Google Gemini image models, OpenAI image models, ByteDance Seedream. Hosted open-weight: FLUX family (Kontext / FLUX.2), Qwen-Image-Edit. |
| VLM check | *Skipped for now* | Vision-language model | Small or medium VLMs |
| Embeddings (§7 "Describe a moment") | *Skipped for now* | Text embedding model | Hosted embedding APIs. The fake adapter returns a deterministic vector from a hash. |

**Adapter interface** (one per provider):
```
ImageModel.render(prompt, refs[{image, label}], params) → image
ImageModel.edit(image, instruction, refs[], region?)    → image
ImageModel.capabilities → { max_refs, supports_edit, supports_region_edit,
                            typical_latency_s, cost_per_image }
```
A **router** picks the primary model for each role and falls back to a second provider on a timeout (> 30 s), an error or a refusal.

On the simple path the interface is only `render({prompt, seed}) → image bytes + model + usage`. References, `edit` and `capabilities` come back with reference sheets (DEFERRED.md §10).

**For now (2026-12-09):** real models go through **OpenRouter**, one API key for both roles. The prompt writer is a Gemini Flash model, and scenes are drawn by Nano Banana 3 (`google/gemini-nano-banana-3`), portrait 3:4 at 1K. Both are set by env vars and are not final picks: the bake-off still chooses. There's no fallback provider yet. OpenRouter's Images API takes no seed for Gemini image models, so variants differ only because the model never draws the same image twice. Each call's cost comes from OpenRouter's response (`usage.cost`) and goes into a `model_calls` row, failed calls included.

### The prompt writer
Described in §8 "Simple path". If a provider refuses, the prompt writer rephrases the prompt once. If it refuses again, the router falls back to a second provider.

### Variants and Regenerate
- **Regenerate** means the same inputs with a new seed. The new image is added as a **variant**, and the user swipes between variants.
- Saved Moments keep the variant the user last viewed.

### Caching (simple path, revised 2026-12-07)
| Cache | Key | Shared across users? |
|---|---|---|
| Render | `render_key` (below) | Yes, whenever the inputs match |

```
render_key = sha256( canonical_json({
  "book":    book_id + "@" + source_sha256,       (a re-ingested EPUB misses the cache)
  "cutoff":  cutoff_seq,
  "window":  WINDOW_VERSION,                       (§8)
  "style":   style_id + "@" + style_version,
  "tweak":   the Tweak text, normalized (lowercase, trimmed, whitespace collapsed),
  "pipe":    prompt_writer_prompt_version + llm_model_id + image_model_id + model_version,
  "variant": 0                                      (Regenerate → 1, 2, …)
}))
```

- **The position is in the key**, because there's no moment card to share between nearby positions.
- **Hits to expect:** the same user reopening or re-requesting a moment, and different users on the same page with the same preset Style and no Tweak (the famous scenes of a popular book).
- **Exact matches only.**
- **Measure** the hit rate per book.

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
**Simple path (2026-12-07):** Looks, reference sheets and prompt assembly A/B are skipped for now. So the set is 30 moments × 3 Styles, identity consistency is not scored, and the candidates are the prompt-writer LLMs and the image models.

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
| Book import (BYOB) | **`.fileImporter`** limited to EPUB (`UTType.epub`), then a `URLSession` upload task | Picks the reader's own EPUB from Files, iCloud Drive or another app's share sheet. The file is uploaded once and not kept on the phone (§7 "Where books come from"). |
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
- **Feature models** hold screen state and call services. They can be unit-tested without any UI.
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

### Screens (simple path, revised 2026-12-07)
The Cast and Look editor screens are skipped for now. The full screen list is kept in [DEFERRED.md](DEFERRED.md) §11.

| Screen | Contents | States to design |
|---|---|---|
| **Library** | My books with progress; a search bar for the public-domain shelf; **Import EPUB** (BYOB) | Empty (first run), search results, no results, importing, import failed (with the reason: not an EPUB, encrypted, too large, unreadable) |
| **Book home** | Cover, progress ("Ch 12 · p. 214"), a big **Capture** button, recent Moments | Fresh book, in progress |
| **Capture** | Live scanner (auto-capture), shutter fallback, "Use a screenshot", "Type instead" (page, chapter or a phrase) | Scanning, text detected, captured, offline, camera denied |
| **Confirm** (sheet) | The matched position: "Ch 12 · The Masquerade · p. 214"; candidates when medium confidence | High confidence, candidates, low confidence (retake or type) |
| **Moment** | The image, steps while rendering, variants (swipe), Style switcher, Tweak field + quick chips, "This looks wrong" | Rendering steps, done, failed ("try a tweak") |
| **Moments** | Timeline grouped by chapter | Empty, list |
| **Settings** | Default style, My styles, notifications, progress edit per book, account (later) | — |

### Navigation map
```
Library ─┬─ Book home ─┬─ Capture ─► Confirm (sheet) ─► Moment
         │             ├─ Moments ─► Moment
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
**New tests are only required where a bug wouldn't be visible in the app** (decided 2026-12-19): the spoiler cutoff (§8), parsing and matching (§7), and the API contract. Screens and their models are checked with Previews and Simulator screenshots. Existing tests stay and must pass. The unit and UI-flow rows below are optional for now.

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
spec slice (from this doc) → write code → build → existing tests
  → run in Simulator with mocks → screenshot → compare with spec → fix → commit
```

**Build order (simple path, revised 2026-12-07; vertical slices, each one runs end to end with mocks):**
1. Skeleton: XcodeGen project, DesignSystem, Core, the mock APIClient with fixtures, CLAUDE.md
2. Library + shelf search + EPUB import (BYOB)
3. Capture (scanner, screenshot picker, test-page injection) → Confirm sheet
4. Moment screen with streamed steps (mock SSE), variants, Style switcher
5. Tweaks: text field and quick chips
6. Moments timeline + offline cache (SwiftData)
7. Notifications, Live Activity, the Capture page App Intent + Control widget
8. Swap the mocks for the real backend (§12), one service at a time

Skipped for now: Cast + Look editor, and the "Differs from the book" note (see [DEFERRED.md](DEFERRED.md) §11).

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
| Spoiler enforcement | **On the server.** No endpoint ever returns book context past the allowed cutoff (on the simple path, no model call sees text past it either, §8). The client is never trusted to filter. |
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

### Data stores (simple path, revised 2026-12-07)
| Store | What lives there |
|---|---|
| **Postgres** | Catalog (Book, Chapter, Paragraph, PageMap), shingle index, users and devices, UserBook (progress), PositionRequest, Style, Render, Moment (one per reader and place, with the renders they asked for there), Report, Event, jobs, cost records. A Book has an `ownership` (2026-12-21): `public` for a shelf book, with the `source_site` and `source_url` its file was downloaded from, or `private` for a BYOB book, with the importing reader as its `owner` (§7). |
| **Object storage (private)** | Original EPUBs, shelf and imported alike |
| **Object storage + CDN (images)** | Renders at **content-addressed, unguessable paths** (`/img/<render_key>.webp`), so identical renders share one file and the CDN caches it forever. Several sizes are served: thumbnail, screen and full. |

- **Matching speed:** each book's shingle index is loaded into the matcher's memory the first time it's used (a few MB per book), so `locate` stays under 1 s (§7).
- **Retention:** raw OCR text in PositionRequest is kept for 90 days to improve matching, then deleted. Renders are kept while any user has them saved.
  - `bookapp maintenance purge-position-text` does the deleting (run it daily). It clears what the device sent (the text and the Kindle footer, for every input type) and keeps the row for the §13 metrics. `BOOKAPP_POSITION_TEXT_RETENTION_DAYS` sets the 90.
- **Skipped for now:** the canon tables, beat embeddings, extraction artifacts, Edit and Look (see [DEFERRED.md](DEFERRED.md) §12).

### API surface (v1, simple path)
All under `/v1`, JSON, with bearer-token auth.

*For now (2026-12-10):* no accounts and no auth. RUT-11's anonymous device tokens are skipped, because sign-in will come with OAuth, and the API is only used by its developer. Until then there's one built-in reader (`us_local`, created by a migration) and every request acts as it, so the library and progress work as specified. OAuth will swap the signed-in reader in at one dependency (`get_reader`); the tables and the API stay the same. Auth has to exist before the API is reachable from the internet (the Cloudflare Tunnel, slice 8).

| Area | Endpoints |
|---|---|
| Account | `POST /devices` (creates the anonymous account, returns a token) · `DELETE /me` (delete my data) · `POST /push-tokens` · `POST /live-activity-tokens` |
| Catalog and library | `GET /catalog?q=` (the shelf plus my imports) · `GET /books/{book}` · `GET /library` · `POST /library` (add a shelf book) · `PATCH /library/{book}` `{furthest_seq?, style?}` (edit progress, set the book's style: `{"style": {"style_id": …}}`, or `{"style": {}}` to go back to the reader's default) |
| Import (BYOB) | `POST /books` (multipart EPUB upload, field `file`) → `{book_id, status}`: `201` when parsed, `200` when it's a book already there (my earlier import, or the shelf's copy of this file), or `422` `{reason: not_epub\|too_large\|encrypted\|unreadable, detail}` · `DELETE /books/{book}` → `204` (my imports only; a shelf book is a `404`). Any route given a book the reader can't see answers `404`, the same as for a book that doesn't exist. |
| Locate | `POST /books/{book}/locate` `{input: photo\|phrase\|page\|chapter, text, footer_hint, chapter_id, point}` → `{request_id, confidence: high\|medium\|low, candidates: [{seq, label, chapter: {id, order, title}, page}]}`. `text` is the OCR text, the phrase or the page number; chapter input sends `chapter_id` and `point` (`start\|middle\|end`). Low is a 200 with no candidates. |
| Renders | `POST /renders` `{book, seq, style, tweak}` → `{render_id, status}` (instant if cached) · `GET /renders/{id}` · `GET /renders/{id}/events` (SSE steps) · `POST /renders/{id}/regenerate` |
| Moments | `GET /books/{book}/moments` → the places in the book I have finished images of, in the order of the story: `{id, book_id, seq, label, chapter, page, favorite, shown_render_id, images: [{render_id, style_id, tweak, variant, image_url, drawn_at}]}` · `PATCH /moments/{id}` `{favorite?, shown_render_id?}` (the image that stands for it; until I choose, the first). `POST /renders` and regenerate make the Moment. |
| Styles | `GET /styles` → the presets, then the reader's own: `{id, name, description, previews}`. A preset's prompt is never returned (its `description` is null) · `POST /styles` `{name, description}` (custom). Another reader's style answers `404` anywhere one is sent, and so does a render drawn in it. |
| Feedback | `POST /reports` `{render_id, reason}` ("This looks wrong") → `204`. `reason` is `wrong_moment`, `character_looks_wrong`, `spoiler` or `something_else` (§13). The same report sent again counts once. |
| Events | `POST /events` `{id, name, occurred_at, props}` → `204`: only for the few app-side events the server can't see (§13). The one `name` is `moment_opened_offline` (a Moment opened from the phone's cache with no connection), with `props` `{book_id, seq}`: the app may not know the Moment's ID yet. Any other name, prop or missing field is a `422`, and so is a `seq` that isn't in the book. Events can arrive late, so `occurred_at` is when it happened, by the phone's clock with its time zone, and the server stores when it arrived beside it. `id` is a UUID the app makes when it happens and keeps when it sends the event again, so it counts once. After a `404` (the book is gone) or a `422`, the app drops the event: sending it again can't work. |

**Skipped for now:** the Cast, Edits and Looks endpoints, `describe` input to `locate`, and `update-look` (see [DEFERRED.md](DEFERRED.md) §12).

**How cutoffs are applied:**
- A render's cutoff is its `seq`. The server accepts it only if it's a candidate that `locate` returned to this user, or at most their `furthest_seq` (re-reading an earlier moment).
  - *For now (2026-12-09):* accounts are deferred (RUT-11), so the render routes accept any position in the book. Progress exists for the built-in reader (2026-12-10), but the check waits until `POST /renders` advances it. Spoiler safety doesn't depend on it: the text window still stops at `seq`.
  - `locate` is open for the same reason, and a stored PositionRequest isn't tied to a user yet. Per-account rate limits on it wait for accounts too.
- The text window never goes past that `seq` (§8).
- The client never sends a cutoff that the server trusts on its own.
- **The image prompt and the text window are never returned** (licensing boundary).

### Real-time flow on the server
1. **`locate`** matches the text and returns the candidate positions, each with its label (§7).
2. **`POST /renders`** checks the `seq` and computes `render_key`. If it's already in the cache, it returns `done` straight away. Otherwise it enqueues a render job.
3. **A render worker** claims the job (`SKIP LOCKED`) and runs §10's steps: text window → prompt writer → render → store. After each step it writes a step row and calls `NOTIFY render_<id>`.
4. **The API's SSE handler** `LISTEN`s and forwards each step to the app. If the app has gone to the background, the **push sender** updates the Live Activity, then sends the final notification.
   - *Built 2026-12-20 (RUT-52), with a fake sender.* The worker pushes each step itself: `reading`, `drawing`, then `ready` or `failed` (`waiting` again after a rate limit). The sender is an adapter (`BOOKAPP_PUSH_SENDER`); `fake` logs each push, and the APNs one comes with the push key.
   - The server can't tell whether the app is in the background, so it pushes either way. The notification's `apns-collapse-id` is the render's ID, which the app's own notification uses too, so one replaces the other.
   - `POST /renders` and regenerate record who's waiting. That record and the Live Activity's token are deleted when the render is over, before the last push, so nobody is told twice. A failed render ends the Live Activity and sends no notification.
   - A push that fails or takes over 3 s is dropped and never fails the render. A token APNs says is gone is deleted.

Skipped for now: speculative jobs, and the VLM check and fix-up follow-up job.

### Auth and security
- **Tokens:** opaque, random tokens, stored hashed, sent as `Authorization: Bearer`. Sign in with Apple later links the identity to the existing account.
- **Rate limits per account:** `locate` and `renders` get per-minute limits to stop runaway costs or abuse. No product limits in v1 (§10).
- **Secrets:** provider API keys live only on the server host (`.env.prod` on the laptop during the MVP test, Secret Manager on GCP) and are read by workers. The app never sees them.
- **Delete my data:** `DELETE /me` removes the account, edits, Looks, PositionRequests, the user's saved Moments, and every book they imported (files, rows and renders). Shared cached images stay only if other users reference them.
- **Content checks** run inside the render pipeline (§10), not as a separate service.

### Ingestion (adding a book)
Two ways in (§7 "Where books come from", 2026-12-10), sharing one ingestion path:
- **Shelf books:** `bookapp ingest add path/to/book.epub` (a CLI on the backend, run by you), for public-domain books. The book is `public` and has no owner. `--source-site` and `--source-url` record where the file was downloaded; without them the book is still added, with a warning.
- **Imported books (BYOB):** `POST /v1/books` with the reader's EPUB. The book is `private` and owned by that reader.
  - The upload is capped by `BOOKAPP_MAX_UPLOAD_MB` (default 50) on top of the parser's own archive limits (entry size, total size, entry count).
  - Encrypted (DRM) files are refused before parsing: an EPUB whose `META-INF/encryption.xml` encrypts content documents can't be read. Obfuscated fonts and encrypted pictures don't count: the text is still readable.
  - Parsing runs inside the request for now, because it takes seconds. If big files make that slow, it moves to a worker job and the route answers `202`.
  - What the reader sees when a file is refused is one plain reason, never the parser's report.
- **What it runs (simple path, 2026-12-07):** §7 parsing only.
- **When it's done:** the book is `ready` as soon as it's parsed. A shelf book then appears in everyone's catalog search, an imported one only in its owner's.
- No admin UI in v1. Ingestion status and failures appear in a Grafana dashboard.
- **What ingestion checks** (added 2026-11-30, updated 2026-12-07 and 2026-12-10 for imports):
  - A book whose parser self-check fails is not added at all: no rows, no stored file. Its report is printed instead (`ingest add`), or the reader gets the plain reason (import).
  - The same file twice is refused on the shelf, matched by its SHA-256. For imports the SHA-256 is unique per owner: importing it again returns the existing book, and a file identical to a shelf book adds the shelf book to the reader's library instead.
  - On the shelf, a second file with an ISBN already there is also refused. One canonical EPUB per shelf book (§7), so a different file of the same book is a replacement, which goes through the stable-ID mapping. Imports skip the ISBN check: two readers can import different editions of the same book.
  - Rows are written in one transaction, and the book is `ready` once they commit. `processing` and `failed` stay in the schema for when the canon comes back.
  - The original EPUB goes to the private bucket at `epubs/<sha256>.epub`. The database stores that key, never a host path. Two readers who import the same file share that one stored file, so deleting a book removes the file only when no other book uses it.
  - Book IDs are random (`bk_` plus 10 base32 characters), so they don't reveal the catalog's size.
- **Skipped for now:** canon extraction, default reference sheets and `bookapp ingest rerun` (see [DEFERRED.md](DEFERRED.md) §12).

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

### Build order (backend slices, simple path, revised 2026-12-07)
1. Skeleton: FastAPI, Postgres, migrations, docker-compose, fake adapters, `openapi.yaml` generation, CI
2. Ingestion: EPUB parsing → paragraphs and page map, the `ingest add` CLI; a book is ready once parsed
3. Accounts, catalog and library: device tokens, catalog search, library and progress. Added 2026-12-10: EPUB import (BYOB) with book ownership (§7 "Where books come from")
4. Renders on fakes: the image-model adapter and a fake image model, the text window and prompt writer (§8), the render queue and worker, `POST /renders` and `GET /renders/{id}`, the images bucket
5. `locate` (photo, phrase, page, chapter): the shingle index, fuzzy matching and the §7 test set
6. Real model adapters (prompt writer + image model) and a small bake-off (§10)
7. SSE steps, the push and Live Activity sender, monitoring dashboards, alerts
8. Laptop production: `docker-compose.prod.yml`, Cloudflare Tunnel, the uptime check, nightly backups with one tested restore

Skipped for now: the canon pipeline, "Describe a moment" search and Edits/Looks (see [DEFERRED.md](DEFERRED.md) §12).

**After the MVP test reaches "Go":** GCP deploy with Terraform/OpenTofu (Cloud Run services + jobs, Cloud SQL, Cloud Storage + Cloud CDN, Secret Manager, Artifact Registry, VPC): staging, then production.

### Open
- Nothing blocking. Before slice 9 you need a domain on Cloudflare for the tunnel. GCP setup (organization, separate staging and prod projects, IAM, billing budget) happens after the MVP test reaches "Go".

## 13. Section 8: MVP test & metrics (Decided 2026-11-24)

> **Simple path (2026-12-07):** items that depend on skipped features are skipped with them: the canon, Looks and personalization metrics, the picture score and VLM swaps. The readiness gate uses the simple build orders: iOS slices 1–8 (§11) and backend slices 1–8 (§12). Test books only need ingestion (§7). Watch "character looks wrong" reports closely, because images have no memory between them (§8).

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
