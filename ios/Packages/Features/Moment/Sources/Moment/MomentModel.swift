import Core
import Foundation
import Observation

/// The Moment screen's state: the images of one moment, each being drawn or done, and which one
/// is showing.
@Observable final class MomentModel {
    /// The place the images show, if this screen was opened from one.
    let place: Place?
    /// Oldest first. At most one is being drawn.
    private(set) var takes: [MomentTake]
    /// The take the reader has swiped to.
    var selection: MomentTake.ID?
    /// Goes up with each new image that appears, for the haptic.
    private(set) var imagesShown = 0

    private var shown: Set<MomentTake.ID> = []
    /// Requests the server hasn't answered. The model owns them, not the screen, so going to the
    /// background doesn't drop one: asking for a variant twice would draw two.
    @ObservationIgnored private var requests: [MomentTake.ID: Task<Render, any Error>] = [:]

    init(_ subject: MomentSubject) {
        let source: MomentTake.Source
        switch subject {
        case .new(let bookID, let place):
            self.place = place
            source = .new(RenderRequest(bookID: bookID, seq: place.seq, styleID: Self.style))
        case .existing(let id):
            place = nil
            source = .existing(id)
        }
        takes = [MomentTake(id: 0, source: source)]
        selection = 0
    }

    /// The take being drawn, if one is.
    var drawing: MomentTake? { takes.first(where: \.isDrawing) }

    // MARK: Drawing

    /// Asks for the take being drawn if it hasn't been, then follows it until it's over. Safe to
    /// cancel and run again, as when the app goes to the background and comes back: the server
    /// carries on drawing meanwhile, and connecting replays where it is.
    func follow(with service: any RenderService) async {
        guard let take = drawing else { return }
        do {
            let render = try await render(for: take, from: service)
            switch render.status {
            case .done(let imageURL): update(take.id) { $0.phase = .done(imageURL: imageURL) }
            case .failed: fail(take.id, .notDrawn)
            case .queued, .running:
                for try await event in service.events(for: render.id) { apply(event, to: take.id) }
                // A cancelled stream ends quietly; one that was cut off does too.
                try Task.checkCancellation()
                if drawing?.id == take.id { fail(take.id, .connectionLost) }
            }
        } catch {
            // Cancelled when the screen has gone, or the app is in the background.
            if !Task.isCancelled { fail(take.id, MomentFailure(error)) }
        }
    }

    private func render(for take: MomentTake, from service: any RenderService) async throws -> Render {
        if let render = take.render { return render }
        let request = requests[take.id] ?? Task { try await take.source.ask(service) }
        requests[take.id] = request
        defer { requests[take.id] = nil }
        let render = try await request.value
        update(take.id) { $0.render = render }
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
        guard let index = takes.firstIndex(where: { $0.id == id }) else { return }
        change(&takes[index])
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
    var canRegenerate: Bool { drawing == nil && takes.contains(where: \.isDone) }

    /// Draws the same moment again and shows it, after the ones there are. One that failed earlier
    /// is tried again instead of adding another.
    func regenerate() {
        guard canRegenerate else { return }
        if let failed = takes.first(where: { !$0.isDone }) {
            selection = failed.id
            tryAgain(failed.id)
        } else if let original = takes.compactMap(\.render).first {
            let take = MomentTake(id: takes.count, source: .variant(of: original.id))
            takes.append(take)
            selection = take.id
        }
    }

    func imageShown(_ id: MomentTake.ID) {
        if shown.insert(id).inserted { imagesShown += 1 }
    }

    /// The style of every image until the reader can choose one.
    private static let style = ArtStyle.presets[0].id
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
