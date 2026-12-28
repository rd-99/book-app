import Core
import Foundation
import Testing

@testable import APIClient

/// Saying an image looks wrong. The answer has no body, so there's no recording of one.
struct LiveReportsTests {
    private static let id = RenderID("rn_wpzgnqnahe")

    @Test(arguments: [
        (ReportReason.wrongMoment, "wrong_moment"), (.characterLooksWrong, "character_looks_wrong"),
        (.spoiler, "spoiler"), (.somethingElse, "something_else"),
    ])
    func aReportSaysWhichImageAndWhy(reason: ReportReason, sent: String) async throws {
        let server = StubServer(.reply(204, ""))
        try await server.backend().report(Self.id, because: reason)
        #expect(server.requests.map { "\($0.httpMethod ?? "") \($0.url?.path() ?? "")" } == ["POST /v1/reports"])
        #expect(server.bodies == [#"{"reason":"\#(sent)","render_id":"rn_wpzgnqnahe"}"#])
    }

    @Test func theReaderCanChooseEveryReasonTheServerCounts() {
        let sent = ReportReason.allCases.map(Components.Schemas.ReportReason.init)
        #expect(Set(sent) == Set(Components.Schemas.ReportReason.allCases))
    }

    @Test(arguments: [
        (StubServer.Answer.reply(404), ServiceError.notFound), (.reply(422), .unexpected), (.reply(503), .server),
        (.failure(.notConnectedToInternet), .offline), (.failure(.networkConnectionLost), .server),
    ])
    func aReportThatFailsSaysWhyAndIsSentOnce(answer: StubServer.Answer, error: ServiceError) async throws {
        let server = StubServer(answer)
        let backend = try server.backend()
        await #expect(throws: error) { try await backend.report(Self.id, because: .spoiler) }
        #expect(server.requests.count == 1)
    }
}
