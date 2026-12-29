# book-app

An iOS companion app that shows readers images of the moment they're at in a book they read elsewhere (Kindle, Apple Books, paper). Images use only book context up to the reader's position.

**PRODUCT.md is the spec and the source of truth.** Read the relevant section before changing anything:
- §6 core experience · §7 books & progress · §8 story context (simple path) · §9 personalization
- §10 generation pipeline · §11 iOS app · §12 backend & data · §13 MVP test & metrics

**We're building the simple path first** (2026-12-07). There's no story canon: each image comes from the book's text up to the reader's position, through one prompt (§8). The skipped designs (canon, Looks, Cast, beats, Describe a moment, reference sheets, the VLM check) are kept word for word in `DEFERRED.md`. Don't build anything from `DEFERRED.md` unless asked. Linear issues for those features stay in Backlog.

`docs/ios-guide.md` explains the iOS choices (written for a React developer).

## Principles that apply everywhere
- **Spoiler-safe on the server.** No endpoint ever returns canon past the allowed cutoff. Never trust the client to filter.
- **Book text never leaves the server.** The API returns labels, fact values and images, never paragraphs or quotes.
- **No human review anywhere in the product.** Quality comes from automated self-checks; failures fall back automatically.
- **Mocks and fakes by default.** The iOS app runs fully on mock services, and the backend runs fully on fake model adapters ($0, deterministic). Real providers are opt-in.
- **Build in vertical slices** in the order listed in §11 and §12. Each slice runs end to end before the next one starts.

## Repo layout
```
ios/            SwiftUI app (XcodeGen project + local Swift packages)
backend/        Python 3.13 / uv: FastAPI API, workers, pipeline, adapters, eval
api/openapi.yaml  generated from FastAPI, committed; the iOS client is generated from it
docker-compose.yml  local dev stack
docs/           guides
```

## Commands
**iOS** (Xcode 26.5, XcodeGen 2.48):
```bash
cd ios && ./scripts/check.sh          # the full check: lint, generate, clean build, every test; our warnings fail it
cd ios && ./scripts/check.sh --fast   # lint and package tests on the Mac only (seconds, no Simulator)
cd ios && ./scripts/generate-api.sh   # regenerate the Swift client after api/openapi.yaml changes (needs uv)
cd ios && xcodegen generate
xcodebuild -scheme BookApp -destination 'platform=iOS Simulator,name=iPhone 17' build test
cd ios/Packages/Core && swift test          # one package on its own
```
- Adding a package: list it under `packages:` in `ios/project.yml` and add `- package: Name` to the BookApp target's dependencies. If it has tests, also add `- package: Name/NameTests` to the scheme's test targets.
- `App/Info.plist`, `Extensions/Widgets/Info.plist` and both `.entitlements` files are generated too: change them under `info:` and `entitlements:` in `project.yml`.
- Links from outside the app (`DeepLink`): `xcrun simctl openurl booted 'bookapp://capture'`, or `'bookapp://moment?book=<id>&seq=<n>&render=<id>'`. Test them from a terminated app as well as a running one.
- A push from the server: `xcrun simctl push booted app.bookapp <file>`, with `{"aps":{"alert":{"title":"Your image is ready"}},"link":"bookapp://moment?…"}` in the file.
- When an asset catalog is added to the app, it must contain an `AppIcon` set or the build fails.
- The app runs on `MockBackend` (debug and, until slice 8, release). Launch arguments: `-mockInstant` (no delays), `-mockFirstRun` (empty library, no style picked yet), `-emptyCache` (forgets the books, Moments and images kept on the phone, which otherwise last between launches), `-mockSlow` (30 s per call, for loading states), `-mockStageTime <seconds>` (how long each render stage takes, e.g. 6 to look at a Live Activity), `-mockOffline <call>` (e.g. `books`: that call always fails), `-mockOffline all` (no connection at all), `-mockOfflineFor <seconds>` (none for that long, then it's back), `-mockOnline` (a connection whatever the Mac has; otherwise the app goes by the real one), `-mockImportRefused <reason>` (e.g. `encrypted`), `-mockLocate <exact|choices|notFound>` (what every page lookup finds), `-mockRenderFails <waiting|reading|drawing>` (every render fails at that stage), `-mockMoments <count>` (adds made-up Moments to Dracula, e.g. 300 for a long timeline), `-mockCameraDenied`, `-lastCapturedBook <id> -lastCapturedAt <Unix time>` (what the launch rule reads; an empty id opens the Library). The Simulator has no camera: debug builds have an "Inject test page" menu on the Capture screen. Previews and tests configure their own with `MockConfiguration` and inject it with `.mockBackend(_:)`.
- `-useLiveServices` (debug builds) uses the real server at `API_BASE_URL` (`ios/project.yml`, `http://localhost:8000`) for the services that are live: the catalog (search, book details), the library (books, progress, each book's style), the reader's own styles, importing an EPUB, finding a place (photo, phrase, page number, chapter), drawing images (new ones, Regenerate, Tweaks, and how far one is, by polling), Moments (a book's timeline, favorites, and the image that stands for each), reporting that an image looks wrong, and the one event only the app sees (a Moment opened offline). `-mockLocate`, `-mockStageTime`, `-mockRenderFails` and `-mockImportRefused` do nothing then. Opening a book replaces its Moments on the phone with the server's, so ones made on the mock or on another server go. Only push tokens stay on the mock. The server's fake models draw the same picture every time. `-apiBaseURL http://<your-mac>.local:8000` names another server, e.g. from an iPhone on the same network. iOS blocks plain HTTP to an IP address, so use the `.local` name (`scutil --get LocalHostName`). An iPhone also needs the server to give out image addresses it can reach: `BOOKAPP_IMAGE_BASE_URL=http://<your-mac>.local:8000/img docker compose up -d`. Whether the server answers is logged: `xcrun simctl spawn booted log stream --level info --predicate 'subsystem == "app.bookapp" && category == "server"'`.
- A live service is an extension of `LiveBackend` (`APIClient`) that only maps: call the generated client inside `answer { }`, which turns every failure into a `ServiceError`.
- `-designSystemGallery` (debug builds) opens every DesignSystem token and component on one screen, for Simulator screenshots in light, dark and AX5.

**Backend** (run from `backend/`; uv 0.12, Python 3.13):
```bash
uv sync
uv run ruff check . && uv run ruff format --check .
uv run pytest                                  # needs Postgres: docker compose up -d db
uv run python -m app.export_openapi           # regenerate api/openapi.yaml (--check to verify)
uv run uvicorn app.main:create_app --factory --reload
uv run bookapp ingest add ../Book.epub   # add a book to the local catalog (ready once parsed)
uv run bookapp worker                    # draw queued renders (Compose runs one as `worker`)
uv run bookapp render <book_id> <seq> --style anime   # draw one moment now; image in .data/renders/
uv run bookapp styles publish-previews   # store the preset styles' pictures (Compose does it after migrating)
uv run bookapp maintenance purge-position-text   # delete locate text older than 90 days (§12)
BOOKAPP_MODEL_ADAPTERS=real uv run bookapp render ...  # real models via OpenRouter (needs BOOKAPP_OPENROUTER_API_KEY)
```
- pytest drops and recreates `bookapp_test` on that Postgres each run (`BOOKAPP_TEST_DATABASE_URL` overrides it; the name must end in `_test`). Use the `db_session` fixture: each test's work is rolled back.
- Migrations: `uv run alembic upgrade head`, `uv run alembic revision --autogenerate -m "..."`. Compose runs `upgrade head` in a one-off `migrate` service before the API starts.
- CI (`.github/workflows/backend.yml`) runs exactly these checks plus `alembic check` (models match migrations) and a Docker image build, on every PR. Checks `backend` and `backend-image` are required on `main`.
- Dev stack from the repo root: `docker compose up --build`, then `curl localhost:8000/healthz` (liveness) and `curl localhost:8000/readyz` (Postgres reachable). The Compose project is `bookapp-dev`.
- Settings are env vars with the `BOOKAPP_` prefix (see `backend/.env.example`).
- operationIds come from handler names in camelCase (`get_health` → `getHealth`), so renaming a handler changes the API.
- Product routes go under `/v1`; `/healthz` stays unversioned.

## The loop for every change
spec slice (PRODUCT.md) → write code (with tests where "Tests" below requires them) → build → run the existing tests → run it (Simulator with mocks / local API with fakes) → screenshot or curl → compare with the spec → fix.
Don't report a change as done until it has been built, the existing tests pass, and you've run it.

## Tests (changed 2026-12-19)
New tests are required only where a bug wouldn't be visible in the app:
- **The spoiler cutoff:** nothing past the reader's position reaches a model request or a response.
- **Book parsing and position matching** (`backend/pipeline`).
- **The API contract:** the generated client is up to date, and every fixture decodes and maps to domain types.

Everything else, including iOS screens and their models, ships without new tests: run it and look at it instead. Don't add tests outside these areas unless asked.

The tests we already have stay and must pass. If a change makes one wrong, update it. Don't delete, skip or weaken a test to get a change through.

## iOS rules (non-negotiable)

**Platform:** iOS 26.0+, iPhone only, portrait. Swift 6 language mode. SwiftUI. No third-party dependencies.
iOS 27-only APIs must be wrapped in `if #available(iOS 27, *)` with an iOS 26 fallback.

**Project**
- NEVER edit `*.xcodeproj` / `project.pbxproj`. Change `ios/project.yml`, then run `cd ios && xcodegen generate`.
- New features go in their own package under `ios/Packages/Features/<Name>/`. A test target is optional (see "Tests").
- NEVER edit `ios/Packages/APIClient/Sources/APIClient/Generated/`. Change the API, then run `ios/scripts/generate-api.sh` and commit the result.
- Anything used across packages must be `public`. Keep everything else internal.

**Architecture**
- Views are dumb: render state, forward actions. No networking, SwiftData writes, or Vision calls in views.
- One `@MainActor @Observable final class <Screen>Model` per screen. Cheap, side-effect-free `init`; start work from `.task`.
- Services are `Sendable` protocols with Live and Mock implementations, injected via `@Entry` environment values. Debug builds use mocks by default.
- Map generated OpenAPI types to domain types in `APIClient`. Features never import generated types.
- Model screen state as enums (`.loading`, `.loaded(T)`, `.failed(String)`), not multiple booleans.

**Modern APIs only**
- Use `@Observable` (never `ObservableObject`/`@Published`/`@StateObject`/`@ObservedObject`), `@State`, `@Bindable`, `@Environment`.
- Use `NavigationStack(path:)` + `navigationDestination(for:)` with the `Route` enum. Never `NavigationView`.
- Use `.task` / `.task(id:)` for async work (never `onAppear { Task {} }`) and `.onChange(of:) { old, new in }` (two parameters).
- When you do write a test, use Swift Testing (`@Test`, `#expect`). Use XCUITest only for UI flows.
- Use SwiftData `@Query` for cached lists, and `ContentUnavailableView` for empty/error states.
- Never use `DispatchQueue`, Combine for new code, `AnyView`, or `GeometryReader` for layout without a written reason.

**Concurrency**
- UI modules default to MainActor isolation. `Core`/`APIClient` are nonisolated with `Sendable` value types.
- CPU-heavy work (OCR, image decode, hashing, large JSON) goes in `@concurrent` functions or actors.
- NEVER silence diagnostics with `@unchecked Sendable`, `nonisolated(unsafe)`, `@preconcurrency`, `MainActor.assumeIsolated`, or by lowering strict concurrency. Fix the isolation. If you think an exception is justified, stop and ask.
- Handle cancellation: `catch is CancellationError` is silent. `AsyncThrowingStream` sets `onTermination` to cancel its task.

**UI quality**
- Use system controls and Liquid Glass styles (`.glassProminent`, `.glass`). Glass only on floating controls, never on content. No custom backgrounds behind toolbars or sheets.
- Use text styles only (no fixed sizes), SF Symbols, semantic or asset-catalog colors (no hex in views), and the `DesignSystem` spacing tokens.
- Every interactive element has an accessibility label. Images have descriptions. Layouts work at AX5 and in dark mode.
- Animations use springs and respect `accessibilityReduceMotion`. Use haptics via `.sensoryFeedback` only for meaningful events.
- Use stable `Identifiable` IDs in `ForEach`. Never indices, never `UUID()` in `body`.
- No formatters, sorting, or image decoding inside `body`.

**Definition of done for any UI change**
1. `xcodegen generate` (if the spec changed), then `xcodebuild -scheme BookApp -destination 'platform=iOS Simulator,name=iPhone 17' build test` passes with zero new warnings.
2. `#Preview`s exist for every state in the PRODUCT.md §11 screen table, in light and dark.
3. Run in the Simulator with mocks, screenshot the changed screen (also at AX5), and compare it to the spec.
4. `./scripts/check.sh` passes (it lints only our code; a plain recursive lint also reads Apple's packages in `ios/build/`).
5. If you're unsure an API exists or what it's called, check Apple's documentation. Don't guess.

## Backend rules
- All config comes from environment variables (the MVP runs on a laptop and later moves to Cloud Run unchanged; §12).
- Storage goes through the `Storage` adapter; the database stores object keys, never host paths.
- All text comparison (book, OCR, typed) goes through `pipeline.normalize`. Clients send OCR text with its line breaks intact, or line-end hyphens can't be rejoined. Changing the rules means bumping `NORMALIZATION_VERSION`.
- Real EPUBs for local-only tests sit at the repo root (gitignored, never committed); `tests/test_epub_books.py` skips any that are missing. Synthetic test EPUBs are built in memory by `tests/epub_builder.py`.
- Model calls go through the adapters. Never call a provider SDK from routes or workers directly.
- Changing an API route or schema means regenerating `api/openapi.yaml` in the same change; CI fails if it's stale. Then run `ios/scripts/generate-api.sh` too: an iOS test fails until the Swift client matches.
- Every migration goes through Alembic. Never edit an applied migration.
- Never run `docker compose down -v` against the production project (`bookapp-prod`).

## Git
- Commit only when asked. Never commit `.env*` files or secrets.
