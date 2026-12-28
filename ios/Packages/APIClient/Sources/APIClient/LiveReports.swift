import Core

extension LiveBackend: ReportService {
    public func report(_ id: RenderID, because reason: ReportReason) async throws {
        _ = try await answer { try await $0.createReport(body: .json(.init(id, because: reason))).noContent }
    }
}
