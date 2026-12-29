import Core
import Foundation
import ImageLoading
import Observation
import Store

/// The Moment screen's state: the images of one moment, each being drawn or done, and which one
/// is showing.
@Observable final class MomentModel {
    /// The place the images show, if this screen was opened from one.
    let place: Place?
    /// The style being shown. Nil for an existing image until the server has answered.
    private(set) var styleID: StyleID?
    /// What to ask for in another style or with a Tweak: the moment without one. Nil for an existing image until the server has answered.
    private var moment: RenderRequest?
    /// In every style, oldest first. At most one in each style is being drawn.
    private var allTakes: [MomentTake]
    /// The take the reader has swiped to in each style.
    private var selections: [StyleID?: MomentTake.ID] = [:]
    /// Goes up with each new image that appears, for the haptic.
    private(set) var imagesShown = 0
    /// Drawing anything new needs a connection.
    var isOnline = true
    /// What the reader is typing to change the image.
    var draft = ""
    /// The sheet that asks what's wrong with an image, when it's up.
    var report: ReportModel?
    let notificationOffer = NotificationOffer()
    /// Follows what's being drawn when this screen can't. Set by the screen.
    @ObservationIgnored var watcher: (any RenderWatching)?

    private var shown: Set<MomentTake.ID> = []
    /// Whether it's still to be counted as opened offline, if it was: images kept on the phone, once.
    @ObservationIgnored private var isOpeningUncounted = false
    /// Requests the server hasn't answered. The model owns them, not the screen, so going to the
    /// background doesn't drop one: asking for a variant twice would draw two.
    @ObservationIgnored private var requests: [MomentTake.ID: Task<Render, any Error>] = [:]

    /// - Parameter defaultStyle: The style of a new image.
    init(_ subject: MomentSubject, defaultStyle: StyleID) {
        switch subject {
        case .new(let bookID, let place):
            self.place = place
            let request = RenderRequest(bookID: bookID, seq: place.seq, styleID: defaultStyle)
            moment = request
            styleID = defaultStyle
            allTakes = [MomentTake(id: 0, source: .new(request), styleID: defaultStyle)]
        case .existing(let id):
            place = nil
            allTakes = [MomentTake(id: 0, source: .existing(id))]
        }
    }

    /// Images that are kept on the phone, all done.
    ///
    /// - Parameter shown: The one to open on.
    init(_ renders: [Render], at place: Place, showing shown: RenderID) {
        self.place = place
        allTakes = renders.enumerated().compactMap { index, render in
            guard case .done(let url) = render.status else { return nil }
            return MomentTake(
                id: index, source: .existing(render.id), styleID: render.styleID, tweak: render.tweak, render: render,
                phase: .done(imageURL: url))
        }
        if let render = renders.first(where: { $0.id == shown }) ?? renders.last {
            moment = RenderRequest(bookID: render.bookID, seq: render.seq, styleID: render.styleID)
            styleID = render.styleID
            selections[render.styleID] = allTakes.first { $0.render?.id == render.id }?.id
        }
        // The reader has seen them before, so none of them is news.
        self.shown = Set(allTakes.map(\.id))
        isOpeningUncounted = true
    }

    /// Nil for an existing image until the server has answered.
    var momentID: MomentID? { moment.map { MomentID(bookID: $0.bookID, seq: $0.seq) } }

    /// The takes in the style being shown.
    var takes: [MomentTake] { allTakes.filter { $0.styleID == styleID } }

    /// The take the reader has swiped to: the newest, until they swipe.
    var selection: MomentTake.ID? {
        get { selections[styleID] ?? takes.last?.id }
        set { selections[styleID] = newValue }
    }

    /// The take on screen.
    var selectedTake: MomentTake? { takes.first { $0.id == selection } }

    /// The image on screen, if it's done.
    var renderOnScreen: RenderID? { selectedTake.flatMap { $0.isDone ? $0.render?.id : nil } }

    /// The take being drawn in this style, if one is.
    var drawing: MomentTake? { takes.first(where: \.isDrawing) }

    /// Counts the Moment as opened offline, if it was. The server can't see that: nothing is asked of it.
    ///
    /// Asks for the connection itself, because just after launch `isOnline` is only assumed.
    func countIfOpenedOffline(with connectivity: any ConnectivityService, keepingIn store: any LocalStore) async {
        guard isOpeningUncounted, let momentID else { return }
        let openedAt = Date.now
        guard let isOnline = await connectivity.current() else { return }
        isOpeningUncounted = false
        guard !isOnline else { return }
        try? await store.save(AppEvent(.momentOpenedOffline(momentID), occurredAt: openedAt))
    }

    // MARK: Drawing

    /// Asks for the take being drawn if it hasn't been, then follows it until it's over. Safe to
    /// cancel and run again, as when the app goes to the background and comes back: the server
    /// carries on drawing meanwhile, and connecting replays where it is.
    ///
    /// A finished image is kept on the phone.
    func follow(with service: any RenderService, keepingIn store: any LocalStore) async {
        guard let take = drawing else { return }
        await follow(take, with: service)
        await keep(take.id, in: store)
    }

    /// Follows whatever is still being drawn, in any style, to its end. For when the reader leaves
    /// the screen meanwhile: the images are kept all the same, files included.
    func finishDrawing(
        with service: any RenderService, keepingIn store: any LocalStore, loadingWith images: any ImageService
    ) async {
        for take in allTakes where take.isDrawing {
            await follow(take, with: service)
            await keep(take.id, in: store)
            if case .done(let url)? = allTakes.first(where: { $0.id == take.id })?.phase {
                _ = try? await images.image(at: url, maxPixelSize: ImageSize.thumbnail)
            }
        }
    }

    private func keep(_ id: MomentTake.ID, in store: any LocalStore) async {
        guard let place, let take = allTakes.first(where: { $0.id == id }), let render = take.render,
            case .done(let imageURL) = take.phase
        else { return }
        try? await store.save(render.with(.done(imageURL: imageURL)), at: place)
        await rememberImageOnScreen(in: store)
    }

    /// The image the reader last looked at stands for the Moment in lists.
    func rememberImageOnScreen(in store: any LocalStore) async {
        guard let momentID, let renderOnScreen else { return }
        try? await store.apply(.shownImage(momentID, renderOnScreen))
    }

    private func follow(_ take: MomentTake, with service: any RenderService) async {
        do {
            let render = try await render(for: take, from: service)
            switch render.status {
            case .done(let imageURL): update(take.id) { $0.phase = .done(imageURL: imageURL) }
            case .failed: fail(take.id, .notDrawn)
            case .queued, .running:
                for try await event in service.events(for: render.id) { apply(event, to: take.id) }
                // A cancelled stream ends quietly; one that was cut off does too.
                try Task.checkCancellation()
                if allTakes.contains(where: { $0.id == take.id && $0.isDrawing }) { fail(take.id, .connectionLost) }
            }
        } catch {
            // Cancelled when the screen has gone, or the app is in the background.
            if !Task.isCancelled { fail(take.id, MomentFailure(error)) }
        }
    }

    private func render(for take: MomentTake, from service: any RenderService) async throws -> Render {
        if let render = take.render { return render }
        let request =
            requests[take.id]
            ?? Task { [watcher, place] in
                let render = try await take.source.ask(service)
                // Here, so that it's watched even if the reader has left by the time there's an answer.
                watcher?.watch(render, at: place)
                return render
            }
        requests[take.id] = request
        defer { requests[take.id] = nil }
        let render = try await request.value
        update(take.id) {
            $0.render = render
            $0.styleID = render.styleID
            $0.tweak = render.tweak
        }
        if moment == nil {
            moment = RenderRequest(bookID: render.bookID, seq: render.seq, styleID: render.styleID)
            styleID = render.styleID
        }
        try Task.checkCancellation()
        return render
    }

    private func apply(_ event: RenderEvent, to id: MomentTake.ID) {
        switch event {
        case .stage(let stage): update(id) { $0.phase = .drawing(stage) }
        case .completed(let imageURL): update(id) { $0.phase = .done(imageURL: imageURL) }
        case .failed: fail(id, .notDrawn)
        }
    }

    private func fail(_ id: MomentTake.ID, _ failure: MomentFailure) {
        update(id) {
            // Following one that's over would only say so again, so the next try asks for a new one.
            if failure == .notDrawn { $0.render = nil }
            $0.phase = .failed(failure)
        }
    }

    private func update(_ id: MomentTake.ID, _ change: (inout MomentTake) -> Void) {
        guard let index = allTakes.firstIndex(where: { $0.id == id }) else { return }
        change(&allTakes[index])
    }

    // MARK: What the reader does

    func tryAgain(_ id: MomentTake.ID) {
        guard drawing == nil else { return }
        update(id) {
            $0.phase = .drawing(.waiting)
            $0.attempt += 1
        }
    }

    /// There has to be an image to draw again, and one is drawn at a time.
    var canRegenerate: Bool { isOnline && drawing == nil && likeSelected.contains(where: \.isDone) }

    /// Draws the image on screen again, with its Tweak if it has one, and shows it after the ones
    /// there are. One that failed earlier is tried again instead of adding another.
    func regenerate() {
        guard canRegenerate else { return }
        if let failed = likeSelected.first(where: { !$0.isDone }) {
            selection = failed.id
            tryAgain(failed.id)
        } else if let original = likeSelected.compactMap(\.render).last {
            add(.variant(of: original.id), in: original.styleID, tweak: original.tweak)
        }
    }

    /// The takes with the same Tweak as the one on screen, or with none if it has none.
    private var likeSelected: [MomentTake] {
        guard let selectedTake else { return [] }
        return takes.filter { $0.tweak == selectedTake.tweak }
    }

    /// Whether the image can be changed: there's a moment to draw, and nothing is being drawn.
    var canChange: Bool { isOnline && moment != nil && drawing == nil }

    /// Draws the moment with a change, in the style being shown. The server has one image for each
    /// Tweak, so asking for the same one again goes back to it.
    func change(with tweak: Tweak) {
        guard canChange, let moment, let styleID else { return }
        let same = takes.filter { $0.tweak == tweak.normalized }
        if let drawn = same.last(where: \.isDone) {
            selection = drawn.id
        } else if let failed = same.last {
            selection = failed.id
            tryAgain(failed.id)
        } else {
            let request = RenderRequest(bookID: moment.bookID, seq: moment.seq, styleID: styleID, tweak: tweak)
            add(.new(request), in: styleID, tweak: tweak.normalized)
        }
    }

    /// How many characters there are too many of in the draft.
    var draftExcess: Int {
        max(0, Tweak.length(of: draft.trimmingCharacters(in: .whitespacesAndNewlines)) - Tweak.maximumLength)
    }

    var canSendDraft: Bool { canChange && Tweak(draft) != nil }

    /// Changes the image as typed. Returns whether it could.
    func sendDraft() -> Bool {
        guard canChange, let tweak = Tweak(draft) else { return false }
        draft = ""
        change(with: tweak)
        return true
    }

    /// Whether the moment can be shown in a style: it's known, and there's an image in the style or a
    /// connection to draw one.
    func canShow(_ id: StyleID) -> Bool {
        moment != nil && (isOnline || allTakes.contains { $0.styleID == id })
    }

    /// Shows the moment in another style: the takes there are, or a first one, drawn now without
    /// any Tweak, which is for one image only. One being drawn in the old style carries on, and is there on switching back.
    func switchStyle(to id: StyleID) {
        guard id != styleID, canShow(id), let moment else { return }
        styleID = id
        guard takes.isEmpty else { return }
        add(.new(RenderRequest(bookID: moment.bookID, seq: moment.seq, styleID: id)), in: id)
    }

    private func add(_ source: MomentTake.Source, in styleID: StyleID, tweak: String? = nil) {
        let take = MomentTake(id: allTakes.count, source: source, styleID: styleID, tweak: tweak)
        allTakes.append(take)
        selection = take.id
    }

    // MARK: This looks wrong

    /// There has to be an image on screen to report.
    var canReport: Bool { selectedTake?.isDone == true }

    func startReport() {
        guard let take = selectedTake, take.isDone, let render = take.render else { return }
        report = ReportModel(render.id, takeID: take.id)
    }

    func reportSent(_ sent: ReportModel) {
        update(sent.takeID) { $0.isReported = true }
        report = nil
    }

    func imageShown(_ id: MomentTake.ID) {
        if shown.insert(id).inserted { imagesShown += 1 }
    }
}

extension MomentTake.Source {
    fileprivate func ask(_ service: any RenderService) async throws -> Render {
        switch self {
        case .new(let request): try await service.create(request)
        case .existing(let id): try await service.render(id)
        case .variant(let original): try await service.regenerate(original)
        }
    }
}
