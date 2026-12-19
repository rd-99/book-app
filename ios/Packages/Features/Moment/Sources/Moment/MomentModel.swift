import Core
import Foundation
import Observation

/// The Moment screen's state: an image being drawn, then the image.
@Observable final class MomentModel {
    let subject: MomentSubject
    private(set) var phase: Phase = .drawing(.waiting)
    /// Goes up when the reader tries again. The view runs `follow` in a task with it.
    private(set) var attempt = 0
    /// The image being followed. Nil until the server has answered, and when it's to be asked again.
    private var render: Render?
    /// The moment to ask for, and to ask for again if it couldn't be drawn.
    private var request: RenderRequest?

    enum Phase: Equatable {
        /// The stage it's at. `waiting` from the start, before the server has answered.
        case drawing(RenderStage)
        case done(imageURL: URL)
        case failed(MomentFailure)
    }

    init(_ subject: MomentSubject) {
        self.subject = subject
    }

    /// The place the image shows, if this screen was opened from one.
    var place: Place? {
        if case .new(_, let place) = subject { place } else { nil }
    }

    /// Asks for the image if it hasn't been, then follows it until it's over. Safe to cancel and
    /// run again, as when the app goes to the background and comes back: the server carries on
    /// drawing meanwhile, and connecting replays where it is.
    func follow(with service: any RenderService) async {
        guard case .drawing = phase else { return }
        do {
            let render = try await currentRender(from: service)
            switch render.status {
            case .done(let imageURL): phase = .done(imageURL: imageURL)
            case .failed: fail(.notDrawn)
            case .queued, .running:
                for try await event in service.events(for: render.id) { apply(event) }
                // A cancelled stream ends quietly; one that was cut off does too.
                try Task.checkCancellation()
                if case .drawing = phase { fail(.connectionLost) }
            }
        } catch is CancellationError {
            // The screen has gone, or the app is in the background.
        } catch {
            fail(MomentFailure(error))
        }
    }

    func tryAgain() {
        phase = .drawing(.waiting)
        attempt += 1
    }

    private func currentRender(from service: any RenderService) async throws -> Render {
        if let render { return render }
        let current: Render =
            switch (request, subject) {
            case (let request?, _): try await service.create(request)
            case (nil, .new(let bookID, let place)):
                try await service.create(RenderRequest(bookID: bookID, seq: place.seq, styleID: Self.style))
            case (nil, .existing(let id)): try await service.render(id)
            }
        try Task.checkCancellation()
        request = RenderRequest(
            bookID: current.bookID, seq: current.seq, styleID: current.styleID, tweak: current.tweak.flatMap(Tweak.init)
        )
        render = current
        return current
    }

    private func apply(_ event: RenderEvent) {
        switch event {
        case .stage(let stage): phase = .drawing(stage)
        case .completed(let imageURL): phase = .done(imageURL: imageURL)
        case .failed: fail(.notDrawn)
        }
    }

    private func fail(_ failure: MomentFailure) {
        // Following one that's over would only say so again, so the next try asks for a new one.
        if failure == .notDrawn { render = nil }
        phase = .failed(failure)
    }

    /// The style of every image until the reader can choose one.
    private static let style = ArtStyle.presets[0].id
}
