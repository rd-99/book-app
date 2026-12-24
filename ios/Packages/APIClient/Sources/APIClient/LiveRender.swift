import Core

extension LiveBackend: RenderService {
    public func create(_ request: RenderRequest) async throws -> Render {
        try Render(
            try await answer {
                switch try await $0.createRender(body: .json(.init(request))) {
                case .ok(let drawnBefore): try drawnBefore.body.json
                case let answer: try answer.accepted.body.json
                }
            })
    }

    public func render(_ id: RenderID) async throws -> Render {
        try Render(try await answer { try await $0.getRender(path: .init(renderId: id.rawValue)).ok.body.json })
    }

    public func regenerate(_ id: RenderID) async throws -> Render {
        try Render(
            try await answer {
                switch try await $0.regenerateRender(path: .init(renderId: id.rawValue)) {
                case .ok(let drawnBefore): try drawnBefore.body.json
                case let answer: try answer.accepted.body.json
                }
            })
    }

    /// Asks again and again how it's going, until the server streams the steps itself (RUT-49).
    public func events(for id: RenderID) -> AsyncThrowingStream<RenderEvent, any Error> {
        AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    try await follow(id) { continuation.yield($0) }
                    continuation.finish()
                } catch {
                    continuation.finish(throwing: error)
                }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }

    /// Sends an event each time the answer changes, up to the one that says it's over.
    private func follow(_ id: RenderID, send: @Sendable (RenderEvent) -> Void) async throws {
        var last: RenderStatus?
        var waits = pollDelays.makeIterator()
        var wait = Duration.zero
        while true {
            let status = try await render(id).status
            if status != last { send(RenderEvent(status)) }
            if status.isFinal { return }
            last = status
            wait = waits.next() ?? wait
            try await Task.sleep(for: wait)
        }
    }

    /// How long to wait before asking again; the last one repeats. Quick at first, because a
    /// render that was asked for earlier may be nearly done. A new one takes around ten seconds.
    static let pollDelays: [Duration] = [
        .milliseconds(500), .milliseconds(750), .seconds(1), .milliseconds(1500), .seconds(2),
    ]
}

extension RenderEvent {
    /// The server doesn't say which part of the work is running. Drawing is most of it, so that's
    /// what is shown, and `reading` is passed over.
    fileprivate init(_ status: RenderStatus) {
        switch status {
        case .queued: self = .stage(.waiting)
        case .running: self = .stage(.drawing)
        case .done(let imageURL): self = .completed(imageURL: imageURL)
        case .failed: self = .failed
        }
    }
}
