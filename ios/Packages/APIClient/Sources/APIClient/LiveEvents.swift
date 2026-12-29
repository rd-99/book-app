import Core

extension LiveBackend: EventService {
    public func send(_ event: AppEvent) async throws {
        _ = try await answer { try await $0.createEvent(body: .json(.init(event))).noContent }
    }
}
