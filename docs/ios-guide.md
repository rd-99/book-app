# iOS Guide for a React Engineer

> **Who this is for:** an experienced React engineer building this app (see `PRODUCT.md` §6 and §11) with Claude Code. It gives you a mental model and opinions, not a tutorial.
> **Target:** iOS 26.0+, iPhone only, Swift 6 language mode, SwiftUI, no third-party dependencies.
> **Toolchain status (checked 2026-11-24):** this Mac has **Xcode 26.5** (iOS 26.5 SDK, Swift 6.3). Xcode 27 / iOS 27 shipped after WWDC26. Use any iOS 26 API freely. Wrap anything iOS 27-only in `if #available(iOS 27, *)`. The section on upgrading to Xcode 27 lists the two source-breaking SwiftUI changes.
> Items marked **(verify)** could not be confirmed against primary sources while this was written.

---

## TL;DR: 15 rules for top-notch iOS quality

1. **Three layers, always:** Views (dumb) → `@Observable` feature models (state + actions) → service protocols with real and mock implementations, injected through the environment.
2. **Modern APIs only:** `@Observable`, `NavigationStack`, `.task`, two-parameter `onChange`, SwiftData, Swift Testing. Never `ObservableObject`, `NavigationView` or `XCTestCase` for new unit tests.
3. **Fix concurrency errors by design. Never silence them** with `@unchecked Sendable` or `nonisolated(unsafe)`.
4. **UI code runs on the main actor; heavy work leaves it.** Use `@concurrent` for CPU work (OCR, decoding, hashing). Keep main-thread work under ~5 ms per frame.
5. **The system comes first.** Use standard controls, navigation bars, sheets and Liquid Glass, and no custom chrome. Liquid Glass is for controls that float *over* content, never for the content itself.
6. **Use text styles only** (`.body`, `.headline`, and so on), never fixed point sizes. Test every screen at the largest accessibility size.
7. **Design every state:** empty, loading, partial, error, offline and denied. Each one gets a Preview in light and dark mode.
8. **Never show a bare spinner for more than a second.** Stream steps, flip checkboxes optimistically, and show skeletons that match the final layout.
9. **Animate state changes, not decoration.** Use springs (`.smooth`, `.snappy`), one hero motion per screen, and honor Reduce Motion.
10. **Haptics mark meaningful events only:** capture succeeded, image landed, toggle flipped. Use `sensoryFeedback`, not UIKit generators.
11. **Make every element understandable to VoiceOver.** Images get descriptions taken from the moment card. Run `performAccessibilityAudit()` in UI tests.
12. **Keep identity stable.** Use `Identifiable` models, never array indices as IDs, and lazy containers for long lists.
13. **Images:** download → downsample to display size off the main thread → cache the decoded result → display.
14. **Profile Release builds on a real device** with the SwiftUI instrument, Time Profiler and Hangs. Budgets are in §6.
15. **The agent never edits `.pbxproj`.** Change `project.yml` and run `xcodegen generate`. Every change must build, pass the existing tests and render its Previews before it's committed.

---

## 1. Mental model map: React → SwiftUI

The biggest shift: **a SwiftUI `View` is not a component instance. It's a cheap value describing UI.** SwiftUI creates these structs constantly and throws them away. The *identity* and *state* live in SwiftUI's own graph, not in your struct. This is like React elements, not fibers. Once that clicks, the rest follows.

| React | SwiftUI | Notes |
|---|---|---|
| Function component | `struct X: View { var body: some View }` | `body` is your render function. Keep it pure and cheap. |
| Props | `let` stored properties (the memberwise `init`) | Immutable inputs. |
| `useState` | `@State private var` | Owned by the view's identity, not the struct. Always `private`. |
| Lifting state + `onChange` prop | `@Binding` (`$value`) | Two-way reference to state someone else owns. |
| Context | `@Environment` | Typed keys (`@Entry`) or an `@Observable` type. |
| Zustand/Redux store | `@Observable` class | Fine-grained: views re-render only for the properties they *read*. |
| `useEffect(fn, [dep])` | `.task(id: dep) { }` | Async, and cancelled automatically on change or disappear. |
| `useEffect` reacting to a value | `.onChange(of: v) { old, new in }` | Synchronous. The two-parameter form is current. |
| Mount effect | `.task { }` (async) / `.onAppear` (sync) | Both can run more than once. Make them idempotent. |
| TanStack Query | SwiftData `@Query` + `.task` refresh + an actor cache | See §1.7. |
| React Router | `NavigationStack(path:)` + `enum Route: Hashable` | Typed, programmatic, restorable. |
| CSS flexbox | `HStack` / `VStack` / `ZStack`, `Spacer`, `.frame` | Parent proposes a size, child picks its own, parent places it. |
| Container queries | `ViewThatFits`, `AnyLayout`, `containerRelativeFrame` | |
| `className`, themes | `ViewModifier`, `ButtonStyle`, environment (`.tint`, `.font`) | Modifiers inherit down the tree like CSS. |
| `key` | `Identifiable` / `ForEach(id:)` / `.id()` | Identity drives state lifetime and transitions. |
| `React.memo` | Built in: SwiftUI compares view inputs and Observation tracks reads | Usually you fix the *data flow*, not add memo. |

### 1.1 Components and props

```tsx
// React
function StepRow({ step }: { step: StepState }) {
  return <div className={step.status === "pending" ? "muted" : ""}>{step.message}</div>;
}
```

```swift
// SwiftUI
struct StepRow: View {
    let step: StepState   // a "prop"

    var body: some View {
        Label {
            Text(step.message)
                .foregroundStyle(step.status == .pending ? .secondary : .primary)
        } icon: {
            Image(systemName: symbol)
                .symbolEffect(.pulse, isActive: step.status == .active)
                .contentTransition(.symbolEffect(.replace))
        }
    }

    private var symbol: String {
        switch step.status {
        case .pending: "circle"
        case .active: "circle.dotted"
        case .done: "checkmark.circle.fill"
        }
    }
}
```

**Do:** pass the *smallest* value a child needs (`StepState`, not the whole `MomentModel`). This is the single biggest performance lever in SwiftUI (§6).

### 1.2 `useState` → `@State`, lifting state → `@Binding`

```swift
struct DescribeChangeField: View {
    @Binding var text: String          // like value + onChange props
    var body: some View {
        TextField("Describe a change…", text: $text)
    }
}

struct LookEditorFooter: View {
    @State private var draft = ""      // owned here
    var body: some View {
        DescribeChangeField(text: $draft)   // $ = pass a binding
    }
}
```

For an `@Observable` model you didn't create, use `@Bindable` to get bindings to its properties:

```swift
struct DescribeChangeField: View {
    @Bindable var model: LookEditorModel
    var body: some View { TextField("Describe a change…", text: $model.draft) }
}
```

**Do:** use `@State` for *view-local* UI state (is the sheet open, draft text, focus). **Don't** use it for server data. That belongs in a model or SwiftData.

### 1.3 Context → `@Environment`; stores → `@Observable`

```swift
// A store, like Zustand. Observation tracks per-property reads.
@MainActor @Observable
final class AppSession {
    var currentBookID: String?
}

// Provide it (like <Provider>)
@main
struct BookApp: App {
    @State private var session = AppSession()
    var body: some Scene {
        WindowGroup { RootView().environment(session) }
    }
}

// Consume it (like useContext)
struct BookHomeView: View {
    @Environment(AppSession.self) private var session
    var body: some View { Text(session.currentBookID ?? "No book") }
}
```

For **services** (dependency injection), use a typed environment key with a default value:

```swift
extension EnvironmentValues {
    @Entry var renderJobService: any RenderJobService = MockRenderJobService()
}
// read:   @Environment(\.renderJobService) private var service
// inject: .environment(\.renderJobService, LiveRenderJobService(client: client))
```

**Do:** put services and slow-changing app state in the environment. **Don't** put fast-changing values there (scroll offsets, timers, progress). Every view that reads *any* environment value gets checked when the environment changes (WWDC25 "Optimize SwiftUI performance with Instruments").

### 1.4 `useEffect` → `.task`, `.onChange`, `.onAppear`

```swift
.task(id: bookID) {              // useEffect(() => {...}, [bookID]) with async built in
    await model.load(bookID)     // cancelled automatically when bookID changes or the view disappears
}
.onChange(of: model.phase) { oldPhase, newPhase in   // reacting to a value; old + new
    if case .done = newPhase { announceDone() }
}
```

**How cancellation works:** `.task` starts a Swift `Task` tied to the view's lifetime. When the view disappears or `id` changes, SwiftUI *cancels* it. Cancellation is **cooperative**. `Task.sleep`, `URLSession` and `for await` loops throw `CancellationError` (or `URLError(.cancelled)`), and your own loops should check `Task.isCancelled` or call `try Task.checkCancellation()`. There is no cleanup function to return: cleanup is "handle cancellation" (`defer`, `catch is CancellationError`, `continuation.onTermination`).

**The debounce trick** (replaces `useDebounce`):

```swift
.searchable(text: $model.query, prompt: "Title or author")
.task(id: model.query) { await model.search(using: catalog) }   // each keystroke cancels the previous task

// in the model
func search(using service: any CatalogService) async {
    let q = query.trimmingCharacters(in: .whitespaces)
    guard q.count >= 2 else { state = .idle; return }
    do {
        try await Task.sleep(for: .milliseconds(300))   // throws if a newer keystroke cancelled us
        state = .loading
        let books = try await service.search(q)
        state = books.isEmpty ? .empty : .results(books)
    } catch is CancellationError {
        // superseded, so do nothing
    } catch {
        state = .failed("Search isn't available right now.")
    }
}
```

**Gotchas:** `.task` and `.onAppear` re-run when you navigate back to a screen, and lazy lists *prefetch* bodies without calling `onAppear` (WWDC26 "Dive into lazy stacks and scrolling with SwiftUI"). Treat them as "make sure this is loaded", not "run once".

### 1.5 TanStack Query → what to do instead

There's no TanStack Query in SwiftUI, and you don't need one. Split the job:

| TanStack Query feature | Here |
|---|---|
| Cache that components subscribe to | **SwiftData + `@Query`** for anything that belongs offline (Library, Moments, Cast, Look edits) |
| Fetch on mount, cancel on unmount | `.task(id:)` |
| Stale-while-revalidate | Render from SwiftData immediately; `.task` refreshes and writes back; `@Query` updates the UI |
| Refetch on window focus | `.onChange(of: scenePhase)` → refresh when `.active` |
| Pull to refresh | `.refreshable { await sync.refresh() }` |
| Request dedupe + TTL | A small `actor` cache (below) |
| Invalidation | Write to SwiftData; every `@Query` reading it updates |
| Transient queries (search) | A model with a `State` enum (above) |

**Local data with `@Query`:**

```swift
@Model final class SavedMoment {
    @Attribute(.unique) var id: String
    var bookID: String
    var chapter: Int
    var title: String
    var createdAt: Date
    init(id: String, bookID: String, chapter: Int, title: String, createdAt: Date = .now) {
        self.id = id; self.bookID = bookID; self.chapter = chapter
        self.title = title; self.createdAt = createdAt
    }
}

struct MomentsList: View {
    @Query private var moments: [SavedMoment]

    init(bookID: String) {
        _moments = Query(filter: #Predicate<SavedMoment> { $0.bookID == bookID },
                         sort: \SavedMoment.createdAt, order: .reverse)
    }

    var body: some View {
        List(moments) { Text($0.title) }
            .overlay {
                if moments.isEmpty {
                    ContentUnavailableView("No moments yet", systemImage: "photo.on.rectangle",
                                           description: Text("Capture a page to see your first one."))
                }
            }
    }
}
```

**The in-memory dedupe/TTL cache** (for things like catalog lookups that don't belong in SwiftData):

```swift
actor ResponseCache<Key: Hashable & Sendable, Value: Sendable> {
    private var entries: [Key: (value: Value, storedAt: ContinuousClock.Instant)] = [:]
    private var inFlight: [Key: Task<Value, any Error>] = [:]
    private let maxAge: Duration

    init(maxAge: Duration) { self.maxAge = maxAge }

    func value(for key: Key, fetch: @escaping @Sendable () async throws -> Value) async throws -> Value {
        if let hit = entries[key], hit.storedAt.duration(to: .now) < maxAge { return hit.value }
        if let running = inFlight[key] { return try await running.value }   // dedupe
        let task = Task { try await fetch() }
        inFlight[key] = task
        defer { inFlight[key] = nil }
        let value = try await task.value
        entries[key] = (value, .now)
        return value
    }

    func invalidate(_ key: Key) { entries[key] = nil }
}
```

**Do:** keep SwiftData as a *cache* of server truth (PRODUCT.md §11). **Don't** build a generic "query client" abstraction. Two small patterns cover this app.

### 1.6 React Router → `NavigationStack` with a typed path

```swift
enum Route: Hashable, Codable {
    case book(String)
    case moment(String)
    case cast(bookID: String)
    case lookEditor(characterID: String)
}

@MainActor @Observable
final class Router {
    var path: [Route] = []

    func open(_ url: URL) {                         // deep links from the Live Activity or a notification
        guard url.scheme == "bookapp", url.host() == "moment" else { return }
        path = [.moment(url.lastPathComponent)]
    }
}

struct RootView: View {
    @State private var router = Router()

    var body: some View {
        NavigationStack(path: $router.path) {
            LibraryView()
                .navigationDestination(for: Route.self) { route in
                    switch route {
                    case .book(let id): BookHomeView(bookID: id)
                    case .moment(let id): MomentView(jobID: id)
                    case .cast(let bookID): CastView(bookID: bookID)
                    case .lookEditor(let id): LookEditorView(characterID: id)
                    }
                }
        }
        .environment(router)
        .onOpenURL { router.open($0) }
    }
}
```

- Push: `router.path.append(.moment(id))` or `NavigationLink(value: Route.moment(id))`.
- Modals are **not** routes. Use `.sheet(item:)` driven by an optional in the model (the Confirm sheet).
- **Don't** use `NavigationView` (deprecated) or `NavigationLink(destination:)` for data-driven navigation.

### 1.7 CSS/flexbox → SwiftUI layout

Layout is a negotiation: **the parent proposes a size, the child chooses its own size, and the parent positions the child.** Text never stretches unless you tell it to.

| CSS | SwiftUI |
|---|---|
| `display:flex; flex-direction:row; gap:8px` | `HStack(spacing: 8)` |
| `align-items` | `HStack(alignment: .firstTextBaseline)` / `VStack(alignment: .leading)` |
| `flex: 1` / `width: 100%` | `.frame(maxWidth: .infinity)` or a `Spacer()` |
| `position: absolute` overlays | `ZStack`, `.overlay { }`, `.background { }` |
| CSS grid | `Grid` (static), `LazyVGrid` (scrolling, many items) |
| Container/media queries | `ViewThatFits`, `AnyLayout`, `@Environment(\.dynamicTypeSize)` |
| Custom layout algorithm | The `Layout` protocol (custom layouts, no `GeometryReader`) |
| `padding`, `margin` | `.padding()` only; there is no margin |
| `env(safe-area-inset-bottom)` | Automatic. Use `.safeAreaInset(edge:)` / `.safeAreaBar(edge:)` (iOS 26) to add bars |

**Modifier order matters.** Each modifier wraps the view in a new view:

```swift
Text("Capture").padding().background(.tint)   // background includes the padding
Text("Capture").background(.tint).padding()   // background hugs the text; padding is outside
```

**Adaptive layout at large text sizes** (the Look editor's trait rows):

```swift
struct TraitRow: View {
    let name: String, value: String
    @Environment(\.dynamicTypeSize) private var typeSize

    var body: some View {
        let layout = typeSize.isAccessibilitySize
            ? AnyLayout(VStackLayout(alignment: .leading))
            : AnyLayout(HStackLayout())
        layout {                       // AnyLayout keeps identity, so the switch can animate
            Text(name).foregroundStyle(.secondary)
            Spacer(minLength: 8)
            Text(value)
        }
    }
}
```

**Do:** reach for stacks, `Spacer`, `.frame(maxWidth:)`, `ViewThatFits` and `containerRelativeFrame` first. **Don't** reach for `GeometryReader` to "measure and set". It breaks the negotiation and causes extra layout passes. If you need to react to a size, use `onGeometryChange(for:of:action:)`. If you need a custom arrangement, write a `Layout`.

### 1.8 Classes and themes → modifiers, styles, tokens

CSS classes become **`ViewModifier`s** and **styles**. Theme variables become **design tokens** plus environment values. All of this lives in the `DesignSystem` package.

```swift
public enum Spacing {
    public static let xs: CGFloat = 4, s: CGFloat = 8, m: CGFloat = 12, l: CGFloat = 16, xl: CGFloat = 24
}

struct CardModifier: ViewModifier {           // like a .card class
    func body(content: Content) -> some View {
        content
            .padding(Spacing.l)
            .background(.background.secondary, in: .rect(cornerRadius: 20))
    }
}
extension View { func card() -> some View { modifier(CardModifier()) } }
```

The Look editor's checkbox list as a **`ToggleStyle`**. A custom style keeps real toggle semantics for VoiceOver. On iOS there is no built-in checkbox style (`.checkbox` is macOS only):

```swift
public struct ChecklistToggleStyle: ToggleStyle {
    public func makeBody(configuration: Configuration) -> some View {
        Button { configuration.isOn.toggle() } label: {
            HStack(alignment: .firstTextBaseline, spacing: 12) {
                Image(systemName: configuration.isOn ? "checkmark.circle.fill" : "circle")
                    .foregroundStyle(configuration.isOn ? Color.accentColor : Color.secondary)
                    .contentTransition(.symbolEffect(.replace))
                configuration.label.frame(maxWidth: .infinity, alignment: .leading)
            }
            .contentShape(.rect)                    // whole row is tappable
        }
        .buttonStyle(.plain)
        .sensoryFeedback(.selection, trigger: configuration.isOn)
        .accessibilityRepresentation {              // VoiceOver sees a real switch
            Toggle(isOn: configuration.$isOn) { configuration.label }
        }
    }
}
extension ToggleStyle where Self == ChecklistToggleStyle {
    static var checklist: ChecklistToggleStyle { .init() }
}
// usage: Toggle(edit.text, isOn: …).toggleStyle(.checklist)
```

**Colors:** define them in the package's asset catalog with light and dark variants, and prefer semantic system colors (`.primary`, `.secondary`, `.background`, `.tint`). **Don't** hard-code hex colors in views. **Buttons:** start with system styles (`.glassProminent`, `.glass`, `.borderedProminent`, `.bordered`) and write a custom `ButtonStyle` only for a deliberate brand moment.

### 1.9 `key` → identity

SwiftUI has two kinds of identity:
- **Explicit:** `ForEach(items)` with `Identifiable`, or `.id(x)`. Changing `.id(x)` destroys and recreates the view (resetting `@State` and running transitions), like changing a React `key`.
- **Structural:** a view's position in the `body` tree. `if/else` branches are *different* views.

```swift
// Different identities: state resets and a transition runs on every flip
if isDone { MomentImage(url) } else { StepList(steps) }   // ✅ correct here: they really are different things

// Same identity, different state: use a modifier, not a branch
Text(step.message).foregroundStyle(isActive ? .primary : .secondary)   // ✅
```

**Don't** use `ForEach(items.indices, id: \.self)` for mutable data, `id: \.self` on non-unique values, or `UUID()` created inside `body` (a new identity every render).

### 1.10 `React.memo` → how SwiftUI decides to re-run `body`

1. When a parent's `body` runs, SwiftUI compares each child's **new struct value** with the old one. If the inputs are equal, the child's `body` is skipped.
2. With **Observation**, a view's `body` re-runs only when a property it **read during the last `body` call** changes. Properties it didn't read don't trigger it.
3. `@State`, `@Binding` and `@Environment` changes invalidate the views that read them.

So the React instincts become: **pass small values down, read model properties as low in the tree as possible, and split big views into subviews.** `EquatableView`/`.equatable()` exists but is rarely the right fix. `Self._printChanges()` inside `body` (debug only) logs *why* a body ran.

---

## 2. Swift crash course for a TypeScript developer

### Optionals vs `null`/`undefined`

```swift
var portraitURL: URL?                         // URL | undefined
if let portraitURL { show(portraitURL) }      // narrowing
guard let url = portraitURL else { return }   // early return, url non-optional after
let title = book?.title ?? "Untitled"         // ?. and ?? work like TS
portraitURL!                                  // force unwrap: crashes if nil. Avoid outside tests.
```

### Structs vs classes (value semantics)

- **`struct`** = value type. Copying copies, and mutation is local. Use it for models, view state and DTOs. This is the default.
- **`class`** = reference type with identity and shared mutation. Use it for `@Observable` models, SwiftData `@Model`s and things with lifecycles. Mark it `final` unless you need subclassing.
- `let` on a struct means fully immutable. `let` on a class means the *reference* is fixed but its properties can change.
- Mutating methods on structs need `mutating`. In practice you mutate through `var` properties.

This is why SwiftUI works: views and data are values, so "did it change?" is cheap and safe.

### Enums with associated values vs discriminated unions

```swift
// TS: type RenderEvent = { kind: "step"; step: StepKind; message: string } | { kind: "completed"; url: string } | ...
enum RenderEvent: Sendable, Equatable {
    case step(StepKind, message: String)
    case completed(imageURL: URL)
    case failed(reason: String)
}

switch event {                                  // exhaustive: the compiler errors if you miss a case
case let .step(kind, message): mark(kind, message)
case .completed(let url): show(url)
case .failed(let reason): fail(reason)
}
if case .done = phase { … }                     // single-case match
```

**Do:** model screen state as an enum (`.rendering`, `.done(URL)`, `.failed(String)`) instead of several booleans. Impossible states become unrepresentable, just like discriminated unions in TS.

### Protocols vs interfaces

```swift
public protocol RenderJobService: Sendable {
    func events(for jobID: String) -> AsyncThrowingStream<RenderEvent, any Error>
}
```

- Structs, classes, enums and actors can all conform. Extensions can add default implementations.
- **`some P`** = "one specific concrete type" (static dispatch, fast). Use it for return types and parameters.
- **`any P`** = an existential box holding "any conforming type" (dynamic). Use it where you need heterogeneity, like an injected service.
- Prefer generics (`func f<T: P>(_ x: T)`) or `some P` in hot paths. WWDC26 "Profile, fix, and verify" showed existential overhead showing up in Time Profiler.

### Generics, errors and `Result`

```swift
enum CaptureError: Error { case cameraDenied, noTextFound }

func resolve(_ text: String) throws(CaptureError) -> Int {    // typed throws (Swift 6)
    guard !text.isEmpty else { throw .noTextFound }
    return 1
}

do {
    let seq = try resolve(ocrText)
} catch .noTextFound {
    showRetake()
} catch {
    showGeneric()
}

let maybe = try? resolve(ocrText)     // Int? (error swallowed). Use deliberately.
```

- Errors are values that are *thrown*, and every call site must write `try`, so you always see what can fail.
- Use untyped `throws` by default and typed throws for small closed domains (like `CaptureError`).
- `Result<Success, Failure>` exists but is rarely needed now that `async throws` exists. Use it only to *store* an outcome.

### Closures, extensions, access control

```swift
let enabled = edits.filter { $0.isEnabled }.map(\.id)     // trailing closure, $0, key-path as function
button.onTap { [weak self] in self?.save() }              // capture lists: rarely needed in SwiftUI code
extension Edit { var isUserAuthored: Bool { source == .user } }   // add API to any type, even ones you don't own
```

Access levels, from widest to narrowest: `open` > `public` (visible outside the package) > **`package`** (visible to other modules in the same package) > `internal` (default, same module) > `fileprivate` > `private`. With features as separate packages, anything another package uses must be `public`. Keep everything else internal.

### Swift 6 strict concurrency

Swift 6 checks **data races at compile time.** The model:

- **Isolation domains:** the **main actor** (the UI thread), **actors you define** (each one serializes access to its own state), and **nonisolated** code.
- **`Sendable`:** a type that is safe to pass between isolation domains. Structs and enums of `Sendable` members qualify, as do `final` classes with only `let` `Sendable` properties, and actors.
- **`Task { }`** inherits the current actor. `Task.detached` doesn't, and you'll rarely need it. **`@concurrent`** (Swift 6.2+) marks an async function that always runs off the caller's actor, on the global concurrent pool.
- **Cancellation** is cooperative (see §1.4). `async let` and task groups give structured child tasks that are cancelled together.

**Project decision (set it once, then forget it):** enable Swift 6.2's "approachable concurrency" settings.

| Module | Default isolation | Why |
|---|---|---|
| App target, `DesignSystem`, `Features/*`, `Capture` | **`MainActor`** | UI code is sequential, and this removes most false-positive errors |
| `Core`, `APIClient` | **nonisolated** (default) | Pure value types and networking. Generated OpenAPI code and `Codable` types must work off the main actor |

```yaml
# ios/project.yml (XcodeGen)
settings:
  base:
    SWIFT_VERSION: "6.0"
    SWIFT_DEFAULT_ACTOR_ISOLATION: MainActor
    SWIFT_APPROACHABLE_CONCURRENCY: YES
```

```swift
// Packages/Features/Moment/Package.swift
// swift-tools-version: 6.2
import PackageDescription

let package = Package(
    name: "Moment",
    platforms: [.iOS(.v26)],
    products: [.library(name: "Moment", targets: ["Moment"])],
    dependencies: [
        .package(path: "../../Core"), .package(path: "../../DesignSystem"),
    ],
    targets: [
        .target(
            name: "Moment",
            dependencies: [.product(name: "Core", package: "Core"),
                           .product(name: "DesignSystem", package: "DesignSystem")],
            swiftSettings: [
                .defaultIsolation(MainActor.self),
                .enableUpcomingFeature("NonisolatedNonsendingByDefault"),
                .enableUpcomingFeature("InferIsolatedConformances"),
            ]
        ),
        .testTarget(name: "MomentTests", dependencies: ["Moment"]),
    ]
)
```

`SWIFT_APPROACHABLE_CONCURRENCY` turns on several upcoming features, including `NonisolatedNonsendingByDefault` (a nonisolated async function runs on its caller's actor unless it's marked `@concurrent`) and `InferIsolatedConformances`. In packages you enable them by name, as above.

**The errors you'll hit and the *proper* fixes.** These are real diagnostics from the local Swift 6.3 compiler:

| Error | What it means | Proper fix |
|---|---|---|
| `main actor-isolated property 'x' can not be mutated from a nonisolated context` | Background code touched UI state | Do the work in a `@concurrent` function that *returns* a value, then assign it on the main actor: `steps = await compute()` |
| `call to main actor-isolated global function 'f()' in a synchronous nonisolated context` | A nonisolated sync function called a main-actor function | Make the caller `@MainActor` (or `async` and `await` it). Don't wrap it in `DispatchQueue.main.async` |
| `sending 'd' risks causing data races` | You passed a non-Sendable value to another actor and kept using it | Make the type a `Sendable` struct, or stop using it after sending, or create it on the receiving side |
| `stored property 'payload' of 'Sendable'-conforming struct 'Event' has non-Sendable type 'Draft'` | A "Sendable" type holds a mutable class | Make `Draft` a struct, or a `final class` with `let` Sendable properties |
| `non-Sendable type 'Draft' of property 'draft' cannot exit main actor-isolated context` | You captured main-actor state in `Task.detached` or `@concurrent` code | Copy out the Sendable values you need *before* hopping: `let text = draft.text` |
| `static property 'shared' is not concurrency-safe because it is nonisolated global shared mutable state` | A `static var` singleton | Use `static let` with a Sendable type, put it on `@MainActor`, or make it an actor. Better still, inject it through the environment |
| `main actor-isolated conformance of 'S' to 'Decodable' cannot be used in nonisolated context` | In a MainActor-default module, `Codable` conformances became main-actor-only, then you decoded off the main thread | Mark the value type `nonisolated struct S: Codable, Sendable` or move it to `Core` (nonisolated module) |

**Never** use these to make errors go away:
- `@unchecked Sendable`, except for a class that actually protects its state with a lock (use `Mutex` from `Synchronization`), with a comment explaining why.
- `nonisolated(unsafe)`
- `@preconcurrency import` of your own modules
- `MainActor.assumeIsolated`
- Lowering `SWIFT_STRICT_CONCURRENCY`

Each one turns a compile-time error into a runtime crash or a silent race.

---

## 3. Architecture for this app

```
View (struct)            @Observable feature model (@MainActor)       Service protocol (Sendable)
- renders state    ──▶   - screen state as enums/structs        ──▶   - LiveX (URLSession / OpenAPI / Vision)
- forwards taps          - user actions as methods                     - MockX (fixtures, delays, failures)
- .task / .onChange      - async functions, owns cancellation          injected via @Environment
```

**Rules:**
- Views never call `URLSession`, SwiftData writes or Vision directly.
- Models never import SwiftUI view types. They're testable with Swift Testing and no UI.
- Each service has a protocol in `Core` (or its own package), a live implementation and a mock. **Debug builds default to mocks** (PRODUCT.md §11). Domain types (`RenderEvent`) are separate from generated OpenAPI types and are mapped at the service boundary, so a spec change doesn't ripple through the UI.
- One model per screen. Share app-wide state (`AppSession`, `Router`) through the environment.

### End to end: the Moment screen consuming an SSE stream of steps

**1. Domain types (`Core`, nonisolated module):**

```swift
public enum StepKind: String, CaseIterable, Sendable, Codable {
    case findingMoment, buildingPrompt, drawing, checking
    public var defaultMessage: String {
        switch self {
        case .findingMoment: "Finding the moment"
        case .buildingPrompt: "Gathering the cast"
        case .drawing: "Drawing"
        case .checking: "Checking details"
        }
    }
}

public enum RenderEvent: Sendable, Equatable {
    case step(StepKind, message: String)
    case completed(imageURL: URL)
    case failed(reason: String)
}

public protocol RenderJobService: Sendable {
    /// Connecting replays the job's current state, so reconnecting is always safe.
    func events(for jobID: String) -> AsyncThrowingStream<RenderEvent, any Error>
}
```

> **Server contract decision:** on connect, the SSE endpoint first sends the job's current state, then live events. The client can then drop and reopen the stream freely (backgrounding, network change) without `Last-Event-ID` bookkeeping. Agree this in `api/openapi.yaml` (§7 backend).

**2. Live implementation (`APIClient`).** swift-openapi-runtime decodes SSE natively. `HTTPBody` is an `AsyncSequence` of byte chunks, and `asDecodedServerSentEventsWithJSONData(of:)` turns it into typed events (confirmed in the runtime source):

```swift
import OpenAPIRuntime

public struct LiveRenderJobService: RenderJobService {
    let client: Client                                   // generated by swift-openapi-generator

    public func events(for jobID: String) -> AsyncThrowingStream<RenderEvent, any Error> {
        AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    let response = try await client.streamRenderEvents(path: .init(jobId: jobID))
                    // The accessor name comes from the content type and the generator's naming strategy (verify)
                    let body = try response.ok.body.textEventStream
                    for try await event in body.asDecodedServerSentEventsWithJSONData(
                        of: Components.Schemas.RenderEvent.self
                    ) {
                        guard let payload = event.data else { continue }
                        continuation.yield(RenderEvent(payload))   // map generated → domain type
                    }
                    continuation.finish()
                } catch {
                    continuation.finish(throwing: error)
                }
            }
            continuation.onTermination = { _ in task.cancel() }   // view cancelled → close the connection
        }
    }
}
```

(`streamRenderEvents`, `jobId` and `Components.Schemas.RenderEvent` are whatever your `openapi.yaml` names them. They're illustrative here.)

**3. Mock implementation (fixtures, controllable timing and failure):**

```swift
public struct MockRenderJobService: RenderJobService {
    public static let fixtureImageURL = URL(filePath: "/fixtures/masquerade.jpg")
    public var stepDelay: Duration
    public var failAt: StepKind?

    public init(stepDelay: Duration = .milliseconds(900), failAt: StepKind? = nil) {
        self.stepDelay = stepDelay; self.failAt = failAt
    }

    public func events(for jobID: String) -> AsyncThrowingStream<RenderEvent, any Error> {
        AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    for kind in StepKind.allCases {
                        try await Task.sleep(for: stepDelay)
                        if kind == failAt {
                            continuation.yield(.failed(reason: "The drawing model timed out."))
                            continuation.finish(); return
                        }
                        continuation.yield(.step(kind, message: kind.defaultMessage))
                    }
                    continuation.yield(.completed(imageURL: Self.fixtureImageURL))
                    continuation.finish()
                } catch {
                    continuation.finish(throwing: error)       // includes CancellationError
                }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }
}

extension EnvironmentValues {
    @Entry public var renderJobService: any RenderJobService = MockRenderJobService()
}
```

**4. Feature model (`Features/Moment`):**

```swift
struct StepState: Identifiable, Equatable {
    enum Status { case pending, active, done }
    let kind: StepKind
    var message: String
    var status: Status
    var id: StepKind { kind }
}

@MainActor @Observable
final class MomentModel {
    enum Phase: Equatable { case rendering, done(URL), failed(String) }

    private(set) var steps: [StepState] = StepKind.allCases.map {
        StepState(kind: $0, message: $0.defaultMessage, status: .pending)
    }
    private(set) var phase: Phase = .rendering

    func run(jobID: String, service: any RenderJobService) async {
        do {
            for try await event in service.events(for: jobID) { apply(event) }
        } catch is CancellationError {
            // View went away or app backgrounded; the server keeps rendering.
        } catch {
            phase = .failed("Lost connection. We'll keep drawing; pull to refresh.")
        }
    }

    private func apply(_ event: RenderEvent) {
        switch event {
        case let .step(kind, message):
            for i in steps.indices {
                if steps[i].kind == kind { steps[i].status = .active; steps[i].message = message }
                else if steps[i].status == .active { steps[i].status = .done }
            }
        case let .completed(url):
            for i in steps.indices { steps[i].status = .done }
            phase = .done(url)
        case let .failed(reason):
            phase = .failed(reason)
        }
    }
}
```

The model has a cheap, side-effect-free `init` and no injected dependencies. The service is passed into `run`. This keeps `@State private var model = MomentModel()` safe and makes tests trivial.

**5. View:**

```swift
struct MomentView: View {
    let jobID: String
    @Environment(\.renderJobService) private var service
    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var model = MomentModel()

    var body: some View {
        VStack(spacing: 24) {
            switch model.phase {
            case .rendering:
                VStack(alignment: .leading, spacing: 12) {
                    ForEach(model.steps) { StepRow(step: $0) }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding()
            case .done(let url):
                MomentImage(url: url)
                    .transition(reduceMotion ? .opacity : .scale(scale: 0.96).combined(with: .opacity))
            case .failed(let reason):
                ContentUnavailableView {
                    Label("Couldn't draw this one", systemImage: "exclamationmark.triangle")
                } description: { Text(reason) } actions: {
                    Button("Try a tweak") { /* … */ }.buttonStyle(.glassProminent)
                }
            }
        }
        .animation(reduceMotion ? nil : .smooth, value: model.phase)
        .sensoryFeedback(.success, trigger: model.phase) { _, new in
            if case .done = new { true } else { false }
        }
        // Reconnect whenever we become active; disconnect when backgrounded.
        .task(id: scenePhase) {
            guard scenePhase == .active else { return }
            await model.run(jobID: jobID, service: service)
        }
        .navigationTitle("The masquerade")
        .navigationBarTitleDisplayMode(.inline)
    }
}
```

**6. Previews (every state, from mocks):**

```swift
#Preview("Rendering") {
    NavigationStack { MomentView(jobID: "preview") }
        .environment(\.renderJobService, MockRenderJobService(stepDelay: .seconds(1)))
}
#Preview("Failed at drawing") {
    NavigationStack { MomentView(jobID: "preview") }
        .environment(\.renderJobService, MockRenderJobService(stepDelay: .milliseconds(300), failAt: .drawing))
}
```

**7. Tests (Swift Testing):**

```swift
import Testing
@testable import Moment

@MainActor
struct MomentModelTests {
    @Test func stepsFinishThenImageAppears() async {
        let model = MomentModel()
        await model.run(jobID: "j1", service: MockRenderJobService(stepDelay: .zero))
        #expect(model.steps.allSatisfy { $0.status == .done })
        #expect(model.phase == .done(MockRenderJobService.fixtureImageURL))
    }

    @Test(arguments: StepKind.allCases)
    func failureAtAnyStepShowsError(_ step: StepKind) async {
        let model = MomentModel()
        await model.run(jobID: "j1", service: MockRenderJobService(stepDelay: .zero, failAt: step))
        guard case .failed = model.phase else { Issue.record("Expected failure, got \(model.phase)"); return }
    }
}
```

**8. App wiring (mocks by default in Debug):**

```swift
@main
struct BookApp: App {
    private let services = AppServices.make()
    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(\.renderJobService, services.render)
                .environment(\.lookService, services.look)
        }
    }
}

struct AppServices {
    let render: any RenderJobService
    let look: any LookService
    static func make() -> AppServices {
        #if DEBUG
        if !ProcessInfo.processInfo.arguments.contains("-useLiveServices") {
            return AppServices(render: MockRenderJobService(), look: MockLookService())
        }
        #endif
        return .live()   // builds the OpenAPI Client + Live services
    }
}
```

---

## 4. The UI quality bar

### HIG essentials and the iOS 26 design language (Liquid Glass)

- **Content first, controls float.** In iOS 26, tab bars, toolbars and partial-height sheets are Liquid Glass layers over your content. Standard controls (buttons, toggles, sliders, menus, segmented pickers) adopt the new look automatically (WWDC25 "Build a SwiftUI app with the new design").
- **Use glass for the navigation/control layer only:** the Capture screen's floating buttons over the camera, the Moment screen's toolbar over the image. **Never** use glass for list rows, cards or text blocks.
- **Remove custom backgrounds** behind toolbars and sheets (`presentationBackground`, darkening layers). They fight the system's scroll-edge effect and glass.
- **Tint means meaning:** tint glass and buttons only for the primary action (Capture), not for decoration. Toolbar icons render monochrome by default.
- **Group nearby glass** in a `GlassEffectContainer`. Glass can't sample other glass, and the container lets shapes blend and morph (`glassEffectID(_:in:)`).

Verified iOS 26 SwiftUI APIs you'll actually use:

| API | Use in this app |
|---|---|
| `.buttonStyle(.glassProminent)` / `.glass` | Capture (prominent), secondary floating controls |
| `.glassEffect(_:in:)`, `Glass.regular/.clear/.tint(_:)/.interactive()` | A custom floating control (shutter) |
| `GlassEffectContainer(spacing:)`, `.glassEffectID(_:in:)` | Capture controls that expand ("Type instead" options) |
| `ToolbarSpacer(.fixed)` | Separating groups in the Moment toolbar |
| `.scrollEdgeEffectStyle(_:for:)` | Tuning the blur under bars in dense lists |
| `.backgroundExtensionEffect()` | Extending a hero image under the bars |
| `.safeAreaBar(edge:)` | A bottom bar (the Capture button on Book home) that plays well with the edge effect |
| `.tabBarMinimizeBehavior(.onScrollDown)` | Only if a `TabView` is ever used (v1 is a stack, PRODUCT.md §11) |
| `ConcentricRectangle()` | Shapes whose corners match their container |

```swift
struct CaptureControls: View {
    @Namespace private var glass
    var body: some View {
        GlassEffectContainer(spacing: 20) {
            HStack(spacing: 20) {
                Button("Use a screenshot", systemImage: "photo") { }
                    .labelStyle(.iconOnly).buttonStyle(.glass).controlSize(.large)
                    .glassEffectID("screenshot", in: glass)
                Button("Type instead", systemImage: "keyboard") { }
                    .labelStyle(.iconOnly).buttonStyle(.glass).controlSize(.large)
                    .glassEffectID("type", in: glass)
            }
        }
    }
}
```

*iOS 27 note:* per WWDC26 "What's new in SwiftUI", iOS 27 refreshes Liquid Glass and makes **iPhone apps resizable**. Don't assume fixed screen sizes, even though v1 is portrait-only. Test with Xcode 27's Previews resize handles once you upgrade (verify how this interacts with the portrait-only decision).

### Typography, SF Symbols, spacing

- **Text styles only:** `.largeTitle`, `.title`…`.body`, `.callout`, `.footnote`, `.caption`. They scale with Dynamic Type. For a custom font, use `Font.custom(_:size:relativeTo:)`.
- **Hierarchy through weight and color, not size:** `.font(.headline)`, `.foregroundStyle(.secondary)`. Two or three styles per screen.
- **Numbers that change:** `.monospacedDigit()` + `.contentTransition(.numericText(value:))` ("Ch 12 · p. 214").
- **SF Symbols for all icons.** They match the text weight and scale, and support `.symbolEffect` and `.contentTransition(.symbolEffect(.replace))`. Use the SF Symbols app to check availability.
- **Scale non-text dimensions with `@ScaledMetric(relativeTo: .body)`** (icon frames, avatar sizes).
- **A spacing scale (4/8/12/16/24/32)** in `DesignSystem`. Default `.padding()` is fine for most containers. 44×44 pt is the minimum tap target.

### Dark mode

Dark mode is first-class (people read in bed). Use semantic colors and asset-catalog colors with dark variants. **Every screen gets a dark Preview.** Moment images are the content, so frame them with neutral backgrounds rather than tinted ones. Check images and the step list at night brightness.

### Haptics

```swift
.sensoryFeedback(.success, trigger: model.phase) { _, new in if case .done = new { true } else { false } }
.sensoryFeedback(.selection, trigger: isOn)         // checkbox flips
.sensoryFeedback(.impact(weight: .light), trigger: captureCount)   // auto-capture fired
```

One haptic per meaningful event. Never haptic on scroll or on every step.

### Animation and transitions, tastefully

| Tool | Use it for |
|---|---|
| `withAnimation(.smooth) { … }` / `.animation(_:value:)` | State changes (steps advancing, image swapping in) |
| `.transition(.opacity)` / `.scale.combined(with:)` | Views entering/leaving (`if`/`switch` branches) |
| `matchedGeometryEffect` | A selection indicator moving between chips (Style switcher) |
| `.matchedTransitionSource(id:in:)` + `.navigationTransition(.zoom(sourceID:in:))` | Moments grid → Moment detail zoom (iOS 18+) |
| `.contentTransition(.numericText())`, `.symbolEffect(.replace)` | Changing numbers and icons in place |
| `phaseAnimator` | A looping "drawing" pulse while rendering |
| `keyframeAnimator` | One celebratory beat when the first image lands |

**Taste rules:**
- Use springs (`.smooth`, `.snappy`, `.bouncy`), not linear curves.
- Respond to touch within one frame.
- Keep UI transitions short. Under ~350 ms is a good default (this is an opinion).
- Use one hero motion per screen.
- Never animate layout during scrolling.
- With Reduce Motion on, swap movement and scale for opacity. Read `@Environment(\.accessibilityReduceMotion)`.

### Sheets, detents, and states

- **Confirm** is a sheet: `.sheet(item: $model.confirmation) { … .presentationDetents([.medium, .large]).presentationDragIndicator(.visible) }`. Partial heights get glass automatically in iOS 26, so don't add a background.
- **Empty/error/offline/denied:** use `ContentUnavailableView` with a title, an SF Symbol, one sentence and one action ("Open Settings", "Type instead").
- **Loading:**
  - Use a **skeleton** for layouts you know (Cast grid, Moments list): render the real view with placeholder data plus `.redacted(reason: .placeholder)`.
  - Use **streamed steps** for the 10–15 s render.
  - Use a `ProgressView` only for waits under a second or two.
- **Stale** ("update to new look") is a non-blocking banner, not an alert. Alerts are for destructive confirmations only.

### Accessibility

- **VoiceOver:**
  - Every icon-only button needs a text label. Use `Button("Type instead", systemImage:)` + `.labelStyle(.iconOnly)` and the label comes for free.
  - The Moment image gets `.accessibilityLabel(Text(moment.altText))` from the moment card.
  - Combine rows with `.accessibilityElement(children: .combine)`.
  - Add `.accessibilityAddTraits(.isHeader)` on section headers.
  - Add `.accessibilityAction(named: "Regenerate") { … }` for gesture-only actions such as swiping between variants.
- **Announce progress** without stealing focus: `AccessibilityNotification.Announcement("Drawing Elena").post()` on key step changes. Don't announce every step.
- **Dynamic Type at the largest sizes:**
  - Test at AX5 (`xcrun simctl ui booted content_size accessibility-extra-extra-extra-large`).
  - Switch `HStack`→`VStack` with `AnyLayout` (§1.7). Let text wrap, and never set `.lineLimit(1)` on content.
  - Clamp with `.dynamicTypeSize(...)` only for tiny chrome such as Live Activity layouts.
- **Contrast:** semantic colors handle it. Check custom colors against 4.5:1 and with Increase Contrast (`@Environment(\.colorSchemeContrast)`, `simctl ui booted increase_contrast enabled`).
- **Automate it:** `try app.performAccessibilityAudit()` in an XCUITest catches missing labels, small hit areas, contrast and clipped text.

WWDC26 has a session made for this app: **"Enhance the accessibility of your reading app."**

---

## 5. The UX quality bar

### Perceived speed

- **The render takes 10–15 s, so it must feel alive:**
  - Show the step list instantly after confirm (target under 300 ms), with real server steps ("Drawing Elena…").
  - Then crossfade the image in with a success haptic.
- **Optimistic UI for edits:** flip the checkbox immediately, coalesce rapid taps, regenerate the portrait, and roll back with a message on failure:

```swift
func setEdit(_ id: Edit.ID, enabled: Bool, service: any LookService) {
    guard let index = edits.firstIndex(where: { $0.id == id }) else { return }
    edits[index].isEnabled = enabled                    // 1. optimistic
    previewTask?.cancel()                               // 2. newest tap wins
    let enabledIDs = edits.filter(\.isEnabled).map(\.id)
    previewTask = Task {
        do {
            try await Task.sleep(for: .milliseconds(350))   // 3. coalesce bursts
            isRegenerating = true
            defer { isRegenerating = false }
            portraitURL = try await service.previewPortrait(characterID: characterID, enabledEdits: enabledIDs)
        } catch is CancellationError {
        } catch {
            if let i = edits.firstIndex(where: { $0.id == id }) { edits[i].isEnabled = !enabled }  // 4. roll back
            errorMessage = "Couldn't update the portrait. Your edit was undone."
        }
    }
}
```

- **Never block the main thread.** OCR, image decoding, hashing, JSON over ~100 KB and file writes all go through `@concurrent` functions or actors. Anything over 100 ms in response to a tap is a hang (§6).
- **Launch to Capture instantly:** show the scanner chrome before the camera is ready, and never wait on the network before first frame.

### Gestures and the system back swipe

- **Never break the edge swipe-back.** Don't hide the back button with a custom one (`navigationBarBackButtonHidden` loses the gesture), and don't put horizontal drag gestures at the screen's leading edge.
- **Variants (swipe between images):** use a horizontal `ScrollView` with `.scrollTargetBehavior(.paging)` and `.scrollPosition(id:)`, not a hand-rolled `DragGesture`.
- **Sheets dismiss by swiping down.** Use `.interactiveDismissDisabled(true)` only when there's unsaved input, and offer a confirmation.

### Keyboard and focus

The "Type instead" form:

```swift
enum Field: Hashable { case page, phrase }
@FocusState private var focus: Field?

Form {
    TextField("Page number", text: $page)
        .keyboardType(.numberPad)
        .focused($focus, equals: .page)
    TextField("A short phrase from the page", text: $phrase)
        .focused($focus, equals: .phrase)
        .submitLabel(.search)
        .onSubmit { model.resolve() }
}
.scrollDismissesKeyboard(.interactively)
.defaultFocus($focus, .page)
.toolbar {
    ToolbarItemGroup(placement: .keyboard) {   // number pads have no return key
        Spacer()
        Button("Next") { focus = .phrase }
    }
}
```

SwiftUI scrolls focused fields above the keyboard for you, so don't add manual keyboard-height padding.

### Permissions, restoration, deep links, interruptions

- **Camera:**
  - Ask when the user first opens Capture (that's the intent moment). Write a specific `NSCameraUsageDescription`: "Point at a page so we can find where you are. Only the text leaves your phone."
  - If denied, show a `ContentUnavailableView` with "Open Settings" (`UIApplication.openSettingsURLString`) and "Type instead".
  - Check `DataScannerViewController.isSupported` (A12+) and `.isAvailable`. The Simulator has no camera, so the "Inject test page" path covers it (PRODUCT.md §11).
- **Screenshots:** `PhotosPicker` with `matching: .screenshots` needs no photo-library permission.
- **Notifications:** ask after the first image, as decided. Never ask on launch.
- **State restoration:** store the `Router.path` (it's `Codable`) in `@SceneStorage`, and restore it in `.task`. Add the "last used book within 7 days → Capture" launch rule on top.
- **Deep links:**
  - Use a custom scheme (`bookapp://moment/<id>`) via `.widgetURL` in the Live Activity and `.onOpenURL` in the app.
  - Universal links need Associated Domains, which needs the paid program (§7). Use them later for shared links.
- **Backgrounded mid-render:**
  - The `.task(id: scenePhase)` pattern in §3 tears down the SSE stream when the app leaves `.active` and reconnects on return. The server replays state, so nothing is lost.
  - While away, the push-updated Live Activity carries progress.
  - Don't try to keep the socket alive in the background. iOS suspends the app.
  - `BGContinuedProcessingTask` (iOS 26) exists for user-started work that continues on-device. It's not needed here because the server does the work.

---

## 6. Performance

### How invalidation works with Observation

- A `body` depends on exactly the `@Observable` properties it **read** last time, plus its `@State`/`@Binding`/`@Environment` inputs.
- Reading `model.steps` in a parent and passing `step` values to rows means one step change re-runs the parent's `body`. Rows whose `StepState` didn't change are then skipped.
- **Broad reads are the classic bug.** In the WWDC25 demo, each list item called `isFavorite(item)`, which read a whole array, so every row re-rendered on any change. The fix was a per-item `@Observable` (or reading a per-item value) plus `@ObservationIgnored` on the backing dictionary.
- **Keep `body` cheap:**
  - No formatters created in `body`. Cache them, or use `Text(date, format: .dateTime)`.
  - No sorting or filtering of large arrays in `body`. Precompute it in the model, or use `@Query` predicates.
  - No image decoding in `body`.
- Debug with `let _ = Self._printChanges()` in `body` and the SwiftUI instrument's **Cause & Effect graph**.

### Lazy containers and identity

- `List` for standard rows (Moments timeline, Library): it comes with swipe actions, selection and accessibility. Use `ScrollView` + `LazyVStack`/`LazyVGrid` for custom layouts (Cast portrait grid).
- From WWDC26 "Dive into lazy stacks and scrolling":
  - Each `ForEach` element should resolve to **one** view. Avoid `if` and optional unwrapping in leaf bodies, and filter at the data level instead (`@Query` predicate).
  - Lazy stacks **estimate** off-screen sizes. Don't depend on absolute content offsets; use `onScrollTargetVisibilityChange` and fixed heights where possible.
  - Rows are prefetched: start loading in the row model's `init` (cheap) or `.task`, not `onAppear`.
  - Off-screen rows lose their `@State`. Keep durable state in models.
- Stable IDs from the server, never indices, never `UUID()` in `body`.

### Images: decode, downsample, cache

A 2048×3072 render decoded at full size is ~25 MB in memory. On screen it needs ~1170×1755 px. **Download → downsample to display pixels off the main thread → cache decoded → display:**

```swift
nonisolated func downsample(_ data: Data, maxPixelSize: CGFloat) -> CGImage? {
    let sourceOptions = [kCGImageSourceShouldCache: false] as CFDictionary
    guard let source = CGImageSourceCreateWithData(data as CFData, sourceOptions) else { return nil }
    let options = [
        kCGImageSourceCreateThumbnailFromImageAlways: true,
        kCGImageSourceCreateThumbnailWithTransform: true,
        kCGImageSourceShouldCacheImmediately: true,          // decode now, on this (background) thread
        kCGImageSourceThumbnailMaxPixelSize: maxPixelSize,
    ] as CFDictionary
    return CGImageSourceCreateThumbnailAtIndex(source, 0, options)
}

actor ImagePipeline {
    private let memory = NSCache<NSURL, UIImage>()            // evicts under memory pressure
    func image(for url: URL, maxPixelSize: CGFloat) async throws -> UIImage {
        if let cached = memory.object(forKey: url as NSURL) { return cached }
        let (data, _) = try await URLSession.shared.data(from: url)   // swap in the disk cache here
        try Task.checkCancellation()
        guard let cg = downsample(data, maxPixelSize: maxPixelSize) else { throw URLError(.cannotDecodeContentData) }
        let image = UIImage(cgImage: cg)
        memory.setObject(image, forKey: url as NSURL)
        return image
    }
}
```

- In a MainActor-default module, free functions are main-actor by default. Mark pure helpers `nonisolated` like this one.
- Compute `maxPixelSize` from the view's point size × `@Environment(\.displayScale)`.
- Keep a **disk cache** of original bytes (`Caches/` directory) and the CDN thumbnails for grids. Never load full renders into grids.
- **Don't** use `AsyncImage` for Moment images on iOS 26: no downsampling, no decoded cache. WWDC26 says `AsyncImage` gains HTTP caching in the 2027 releases (verify availability before relying on it).

### Main thread vs background

| Main actor | Off main (`@concurrent` / actors) |
|---|---|
| Updating model properties, view state | Vision OCR (`RecognizeTextRequest().perform(on:)`), text normalization |
| Starting tasks, handling taps | Image decode/downsample, hashing, big JSON |
| SwiftData `mainContext` for small UI reads/writes | Bulk SwiftData imports (`@ModelActor`) and file I/O |

```swift
@concurrent
func recognizeText(in imageData: Data) async throws -> [String] { … }   // always runs off the main actor
let lines = try await recognizeText(in: data)                          // called from a @MainActor model
```

### Launch time and app size

- Keep `App.init` trivial: build the service graph lazily, open the SwiftData container, and do **no** network or disk scans before first frame. Defer MetricKit registration and cache cleanup to a low-priority task after launch.
- Apple's long-standing target is **first frame within 400 ms** (WWDC19 "Optimizing App Launch"). In Xcode 27, Organizer's **Metric Goals** compare you against similar apps.
- **App size:** no dependencies already helps. Make sure `Fixtures/` and mock images don't ship in Release (check the App Thinning Size Report from an export). Use asset catalogs and SF Symbols instead of PNG icons.

### Instruments

Always **Product → Profile (⌘I) a Release build on a real device.** Debug builds and the Simulator give misleading numbers.

| Tool | Use it when |
|---|---|
| **SwiftUI** template (SwiftUI instrument + Time Profiler + Hangs + Hitches) | Janky scroll/animation, or "why did this re-render?". Lanes: *Update Groups*, *Long View Body Updates*, *Long Representable Updates*, *Other Long Updates*. Use the **Cause & Effect graph** for "what invalidated this view?" (Xcode 26+) |
| **Time Profiler** | CPU-heavy code. Xcode 27 adds **Top Functions** and **Run Comparisons** (baseline vs fix) |
| **Hangs** | Main thread unresponsive. Check whether it's busy (CPU) or blocked (I/O, locks) |
| **Swift Concurrency** template | Tasks waiting on the main actor, actor contention. Instruments 27 adds a *Swift executors* instrument |
| **System Trace** | The main thread is idle but stuck (blocking file writes, IPC) |
| **Allocations / Leaks**, Xcode **Memory Graph** | Memory growing across renders; retain cycles in closures |

Wrap key flows in signposts so you can filter runs and compare them:

```swift
let signposter = OSSignposter(subsystem: "app.bookapp", category: .pointsOfInterest)
let state = signposter.beginInterval("Confirm→FirstStep")
// … later
signposter.endInterval("Confirm→FirstStep", state)
```

### Real-world: MetricKit and Organizer

- Subscribe with `MXMetricManager.shared.add(subscriber)`. You'll receive daily `MXMetricPayload`s (launch, hang rate, memory, hitches) and `MXDiagnosticPayload`s (hang and crash diagnostics with call stacks). Log them to your backend; that's your v1 crash reporter, with no third-party SDK.
- **Xcode Organizer** (TestFlight + App Store users) shows crashes, hangs, launch, memory and disk writes. Xcode 27 adds Metric Goals and a broader Hitches metric.

### Budgets

| Metric | Budget | Source |
|---|---|---|
| Frame time | 8.3 ms at 120 Hz (ProMotion), 16.7 ms at 60 Hz. Aim for **<5 ms of main-thread work per frame** | Apple, "Improving app responsiveness" |
| Tap → visible response | **<100 ms** | Apple, same doc |
| Hang | Apple tools flag **>250 ms**. Treat **>100 ms** on a discrete interaction as a bug | Apple, "Understanding hangs in your app" |
| Hitch ratio | **<5 ms/s** good. **≥10 ms/s** needs immediate action | WWDC20 "Eliminate animation hitches with XCTest" |
| Cold launch to first frame | **≤400 ms** | WWDC19 "Optimizing App Launch" |
| Launch → scanner live | <1 s (our target) | Product |
| Confirm → step list visible | <300 ms (our target) | Product |
| Memory on Moment screen | No growth across 20 consecutive renders (our target; check with Allocations) | Product |

---

## 7. Tooling and workflow

### Xcode for a VS Code person

| Concept | What it is |
|---|---|
| **Project** (`.xcodeproj`) | Generated by XcodeGen from `ios/project.yml`. Never hand-edited, and gitignored |
| **Target** | A thing that builds: the app, the Widgets extension, test bundles |
| **Scheme** | What ⌘R/⌘U/⌘I do: which target, build config, launch arguments (e.g. `-useLiveServices`), env vars |
| **Run destination** | A simulator or device (top toolbar) |
| **Build configuration** | Debug (mocks, assertions) vs Release (optimized, what you profile) |
| **Swift package** | Each feature under `Packages/`. It has its own scheme and tests, and builds in isolation |

**Keys:**
- ⌘B build, ⌘R run, ⌘U test, ⌘I profile.
- ⌘⇧O open quickly. ⌃⌘J jump to definition. ⌘⇧J reveal in navigator.
- ⌥⌘↩ toggles the Preview canvas.

**Previews** render the real view code live. With mocks they're your Storybook (below).

**Debugger:**
- Breakpoints, plus an **exception breakpoint** and a **Swift error breakpoint** (Breakpoint navigator → +).
- In the console, `po value` prints an object and `v` prints locals cheaply.
- **Debug View Hierarchy** (the debug bar's stacked-rectangles button) gives a 3D explode of the UI. Use it to find who's clipping or overlapping.
- **Memory Graph** (in the same bar) finds retain cycles.
- **Environment Overrides** (debug bar) flips Dynamic Type, dark mode and contrast while running.

Xcode 27 moves simulator controls into the **Device Hub**, whose Inspector changes these accessibility settings.

### CLI (what the agent runs)

```bash
brew install xcodegen                     # not installed on this Mac yet
cd ios && xcodegen generate
xcrun simctl list devices available       # this Mac has: iPhone 17, 17 Pro, 17 Pro Max, 17e, Air
xcodebuild -scheme BookApp -destination 'platform=iOS Simulator,name=iPhone 17' build test
xcodebuild test -scheme BookApp -destination '…' -only-testing:MomentTests

# One package in isolation (run inside the package directory)
cd Packages/Features/Moment && xcodebuild test -scheme Moment -destination 'platform=iOS Simulator,name=iPhone 17'

# Simulator control
xcrun simctl boot "iPhone 17"
xcrun simctl ui booted appearance dark
xcrun simctl ui booted content_size accessibility-extra-extra-extra-large
xcrun simctl openurl booted bookapp://moment/abc123
xcrun simctl push booted <bundle-id> Fixtures/push/render-ready.apns
xcrun simctl io booted screenshot /tmp/moment.png

# Formatting: swift-format ships in the toolchain (Swift 6+)
swift format --in-place <file>
ios/scripts/check.sh --fast               # lints only our code, then tests the packages on the Mac
```

Use `swift test` only for packages that don't import UIKit/SwiftUI (`Core`). Everything else tests on a simulator destination through `xcodebuild`.

### Testing

New tests are only required for the spoiler cutoff, parsing and matching, and the API contract (`CLAUDE.md` "Tests"). Screens are checked with Previews and Simulator screenshots. This table is for when you do write a test.

| Layer | Tool | Rules |
|---|---|---|
| Unit (models, mapping, edit logic) | **Swift Testing** (`@Test`, `#expect`, `#require`, `@Test(arguments:)`, `@Suite`) | Test models with mocks, with no UI. Use `.zero` delays. Run in parallel by default |
| UI flows | **XCUITest** | Launch with `-uiTesting` → mocks, no animations, fixture data. Query by `accessibilityIdentifier`. End each flow with `try app.performAccessibilityAudit()` |
| Visual | **Previews** with fixtures, plus simulator screenshots | Every screen × every state × light/dark × AX size |

**Previews as a design system:** share a `PreviewModifier` so every preview gets mocks:

```swift
struct MockServices: PreviewModifier {
    func body(content: Content, context: Void) -> some View {
        content.environment(\.renderJobService, MockRenderJobService(stepDelay: .milliseconds(500)))
    }
}

#Preview("Describe a change", traits: .modifier(MockServices())) {
    @Previewable @State var draft = ""
    TextField("Describe a change…", text: $draft)
}
```

Keep a `DesignSystemGallery` preview file in `DesignSystem` showing every token, button style, chip, the checklist and the step progress in light and dark.

### Signing and TestFlight

| You want to… | Account needed |
|---|---|
| Run on the Simulator | None |
| Run on your own iPhone | A free Apple Account (Personal Team). Profiles expire after 7 days, max 3 devices |
| App Groups (sharing data with the widget/Live Activity extension) | Free works |
| **Push notifications** (APNs, server-updated Live Activities) | **Paid Apple Developer Program** |
| **Associated Domains** (universal links) | **Paid** |
| **TestFlight**, App Store Connect, App Store | **Paid** ($99/year) |

**When to pay:** before build-order slice 8 (notifications + push-updated Live Activity), or before the first TestFlight cohort, whichever comes first. Slices 1–7 need no account. Use automatic signing and set `DEVELOPMENT_TEAM` in `project.yml`. Never commit certificates or `.p8` keys.

---

## 8. Working with AI agents on iOS

### Mistakes agents commonly make

| Mistake | Why it's wrong | Correct |
|---|---|---|
| `ObservableObject` + `@Published` + `@StateObject`/`@ObservedObject` | Pre-iOS 17 pattern, coarse invalidation | `@Observable` + `@State` / `@Environment` / `@Bindable` |
| `NavigationView`, `NavigationLink(destination:isActive:)` | Deprecated | `NavigationStack(path:)` + `navigationDestination(for:)` |
| `.onChange(of: x) { newValue in }` | Deprecated one-parameter form | `.onChange(of: x) { old, new in }` |
| `.onAppear { Task { … } }` | Never cancelled | `.task { }` / `.task(id:)` |
| `DispatchQueue.main.async`, `DispatchQueue.global()` | Bypasses Swift concurrency checking | `@MainActor`, `@concurrent`, actors |
| UIKit (`UIViewController`, `UIHostingController`) where SwiftUI is fine | More code, less consistency | SwiftUI. `UIViewControllerRepresentable` only for `DataScannerViewController` |
| Editing `project.pbxproj` | Breaks the project; it's generated | Edit `project.yml`, run `xcodegen generate` |
| `@unchecked Sendable`, `nonisolated(unsafe)`, `@preconcurrency`, `MainActor.assumeIsolated` to silence errors | Hides real races | Fix isolation (§2 table) |
| Inventing APIs or modifiers that don't exist | Build fails or wrong behavior | Check Apple docs. Build after each change |
| `XCTestCase` for new unit tests | Older framework | Swift Testing |
| `AnyView` everywhere, `GeometryReader` for layout | Kills diffing; fights layout | `@ViewBuilder`, `AnyLayout`, stacks, `Layout` |
| Fixed font sizes, hex colors | Breaks Dynamic Type and dark mode | Text styles, semantic and asset colors |
| No Previews, no accessibility labels, only the happy path | Fails the quality bar | Previews for all states. Labels on everything |
| Adding a Swift package dependency | v1 rule is no third-party deps | Write the 50 lines yourself |

### Give the agent Apple's own context

- **Xcode 26.3+ ships an MCP server** that exposes building, previews and docs to external agents. Community guides register it with `claude mcp add --transport stdio xcode -- xcrun mcpbridge` (verify). Enable it in Xcode → Settings → Intelligence (verify).
- **Xcode 27** ships agent skills ("SwiftUI Specialist", "What's New In SwiftUI") that can be exported with `xcrun agent skills export` (WWDC26). An `--output-dir ~/.claude/skills` flag would make them available to Claude Code (verify the flag).

### Ready-to-paste "iOS rules" block for `CLAUDE.md`

```markdown
## iOS rules (non-negotiable)

**Platform:** iOS 26.0+, iPhone only, portrait. Swift 6 language mode. SwiftUI. No third-party dependencies.
iOS 27-only APIs must be wrapped in `if #available(iOS 27, *)` with an iOS 26 fallback.

**Project**
- NEVER edit `*.xcodeproj` / `project.pbxproj`. Change `ios/project.yml`, then run `cd ios && xcodegen generate`.
- New features go in their own package under `ios/Packages/Features/<Name>/`. A test target is optional (see "Tests").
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
```

---

## 9. Common React-developer pitfalls in SwiftUI

1. **Too much logic in `body`.** `body` runs often. Move derivations into the model or into small computed properties of *small* subviews. If a `body` scrolls off your screen, split it.
2. **`@State` for model data.** Server data in `@State` gets lost on identity changes and isn't testable. It belongs in an `@Observable` model or SwiftData. `@State` is for UI-local state (and for *holding* a model the view owns).
3. **Recreating objects in `init`.** View `init`s run on every parent render.
   - With Xcode 26, `@State private var model = MomentModel()` evaluates `MomentModel()` each time (SwiftUI keeps the first instance and discards the rest), so model `init`s must be cheap with no side effects.
   - Never create services, formatters or `URLSession`s in view `init`s.
4. **Fighting the layout system.** No fixed frames for "pixel perfect" layouts. Use stacks, `Spacer`, alignment and `.frame(maxWidth: .infinity)`. Fixed sizes break Dynamic Type and iOS 27 resizing.
5. **`GeometryReader` everywhere.** It greedily takes all space and makes children depend on layout. Prefer `containerRelativeFrame`, `ViewThatFits`, `onGeometryChange` or a `Layout`.
6. **Thinking `.onAppear` = mount.** It fires again when navigating back, and lazy lists prefetch without it. Make loads idempotent.
7. **Expecting `useEffect` cleanup.** Cleanup is cancellation. Long-running loops must check for it.
8. **One giant shared store.** A single `@Observable` with everything works, but read narrowly. Per-screen models are clearer and faster.
9. **`AnyView` to "simplify" types.** It erases identity and diffing. Use `@ViewBuilder` functions, `Group`, or `some View` properties.
10. **Index-based `ForEach`.** It causes wrong-row animations and state bleeding. Use `Identifiable`.
11. **Custom navigation chrome.** Custom back buttons and top bars break the swipe-back gesture, glass and accessibility. Customize with `.toolbar`.
12. **Reinventing controls.** A `HStack` + `onTapGesture` "button" loses highlight states, VoiceOver traits and keyboard support. Use `Button` with a style.
13. **Debouncing with timers.** Use `.task(id:)` + `Task.sleep` (§1.4).
14. **Building user-facing strings by concatenation.** v1 is English, but `Text("…")` literals are already localizable keys. Use interpolation inside `Text("Ch \(chapter) · p. \(page)")` so localization works later.

---

## 10. Upgrading to Xcode 27 (when you do)

Per TN3211, SwiftUI built with Xcode 27 changes two things:

- **`@State` is a macro.** Objects in `@State` are created once per view lifetime (lazily), and this is back-deployed to older OS versions. Some patterns no longer compile:
  - Assigning to `@State` in `init` *before* other stored properties are initialized.
  - Combining another property wrapper with `@State`.
  - Relying on the synthesized private memberwise init.
  - Also, a `@State` with an inline default value **ignores** a value assigned in `init`. Omit the default when `init` supplies it.
- **Result builders are unified under `@ContentBuilder`.** This speeds up type-checking a lot, but a few overload-dependent patterns break. Fix them using the technote's diagnostic reference.

Also new in the 2027 releases, all behind `#available(iOS 27, *)` for this app:
- Item-binding `alert(_:item:)` and `confirmationDialog(_:item:)`
- `swipeActionsContainer()`
- `reorderable()`
- `toolbarMinimizeBehavior(_:for:)`

---

## 11. A short, curated learning path

**Week 1: the language and the model**
1. *The Swift Programming Language* (docs.swift.org): read "The Basics", "Optionals", "Structures and Classes", "Enumerations", "Protocols", "Concurrency".
2. Apple's **SwiftUI Tutorials** (developer.apple.com/tutorials/swiftui). Do the first two chapters.
3. WWDC24 **"SwiftUI essentials"**, WWDC21 **"Demystify SwiftUI"** (identity, lifetime, dependencies; still the best mental-model talk), WWDC23 **"Discover Observation in SwiftUI"**.

**Week 2: concurrency and data**
4. WWDC21 **"Meet async/await in Swift"**, WWDC22 **"Eliminate data races using Swift Concurrency"**, WWDC24 **"Migrate your app to Swift 6"**.
5. WWDC25 **"Embracing Swift concurrency"** and **"Explore concurrency in SwiftUI"**. These cover the approachable-concurrency model used here.
6. The **Swift 6 migration guide** at swift.org/migration (the best reference for each diagnostic).
7. WWDC23 **"Meet SwiftData"**. WWDC26 **"What's new in SwiftData"**.

**Week 3: design and quality**
8. Apple **Human Interface Guidelines** (developer.apple.com/design/human-interface-guidelines): Foundations → Accessibility, Typography, Color, Motion; Patterns → Loading, Modality.
9. WWDC25 **"Meet Liquid Glass"**, **"Get to know the new design system"**, **"Build a SwiftUI app with the new design"**, **"What's new in SF Symbols 7"**.
10. WWDC23 **"Explore SwiftUI animation"**, WWDC24 **"Enhance your UI animations and transitions"**.
11. WWDC26 **"Enhance the accessibility of your reading app"** and **"Principles of great design"**.

**Week 4: performance and tools**
12. WWDC23 **"Demystify SwiftUI performance"**, WWDC25 **"Optimize SwiftUI performance with Instruments"**, WWDC26 **"Dive into lazy stacks and scrolling with SwiftUI"**.
13. WWDC23 **"Analyze hangs with Instruments"**, WWDC26 **"Profile, fix, and verify: Improve app responsiveness with Instruments"**, WWDC24 **"Explore Swift performance"**.
14. WWDC24 **"Meet Swift Testing"**. WWDC26 **"Migrate to Swift Testing"**.
15. Once relevant: WWDC26 **"Live Activities essentials"**, **"Build a responsive camera app that launches quickly"**, **"What's new in Xcode 27"**, **"Xcode, agents, and you"**, **"What's new in SwiftUI"**, **"What's new in Swift"**.

**Community (trusted, current):**
- **Hacking with Swift** (Paul Hudson): fast answers and the free *100 Days of SwiftUI*.
- **objc.io's *Thinking in SwiftUI***: the best deep explanation of layout and identity.
- **SwiftLee** (Antoine van der Lee): practical Swift concurrency articles.
- The **Swift Forums** (forums.swift.org): the source of truth for language behavior.
