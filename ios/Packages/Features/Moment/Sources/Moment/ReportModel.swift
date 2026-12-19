import Core
import Foundation
import Observation

/// The report sheet: sending why an image looks wrong.
@Observable final class ReportModel: Identifiable {
    let id = UUID()
    /// The image it's about.
    let takeID: MomentTake.ID
    private let renderID: RenderID

    /// The report being sent now. The view runs `send` in a task with its id.
    private(set) var submission: Submission?
    /// Why the last one couldn't be sent.
    private(set) var problem: String?

    struct Submission: Identifiable {
        let id = UUID()
        let reason: ReportReason
    }

    init(_ renderID: RenderID, takeID: MomentTake.ID) {
        self.renderID = renderID
        self.takeID = takeID
    }

    func choose(_ reason: ReportReason) {
        guard submission == nil else { return }
        problem = nil
        submission = Submission(reason: reason)
    }

    /// Sends the chosen reason, if there is one. Returns whether it arrived.
    func send(to service: any ReportService) async -> Bool {
        guard let submission else { return false }
        defer { if self.submission?.id == submission.id { self.submission = nil } }
        do {
            try await service.report(renderID, because: submission.reason)
            return !Task.isCancelled
        } catch is CancellationError {
            return false
        } catch {
            problem = error.localizedDescription
            return false
        }
    }
}
