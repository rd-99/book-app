import Core
import Foundation
import Testing

@testable import APIClient
@testable import Fixtures

/// The reader's own styles, and the server's built-in ones that the app has a copy of.
struct LiveStylesTests {
    private static let charcoal = ArtStyle(
        id: StyleID("st_vvhsse8wy0"), name: "Charcoal", description: "Charcoal sketch on rough paper")
    private static let woodcut = ArtStyle(
        id: StyleID("st_y5phf053az"), name: "Woodcut", description: "Black and white woodcut print with thick lines")

    private static func recorded(_ status: Int, _ file: FixtureFile) -> StubServer.Answer {
        .reply(status, String(decoding: file.json, as: UTF8.self))
    }

    /// The app shows its own copy, so a style added, renamed or moved on the server has to be
    /// changed in `ArtStyle.presets` too. Record `styles.json` again when that happens.
    @Test func theAppHasTheServersBuiltInStyles() throws {
        let builtIn = try APIResponse.styles(FixtureFile.styles.json).filter(\.isBuiltIn)
        #expect(builtIn == ArtStyle.presets)
    }

    @Test func onlyTheReadersOwnAreListed() async throws {
        let server = StubServer(Self.recorded(200, .styles))
        #expect(try await server.backend().customStyles() == [Self.charcoal, Self.woodcut])
        #expect(server.requests.map { $0.url?.path() } == ["/v1/styles"])
    }

    @Test func aNewStyleComesBackWithItsID() async throws {
        let server = StubServer(Self.recorded(201, .styleCreated))
        let draft = try #require(StyleDraft(name: " Charcoal ", description: "Charcoal sketch on rough paper"))
        #expect(try await server.backend().create(draft) == Self.charcoal)
        #expect(server.requests.map(\.httpMethod) == ["POST"])
        #expect(server.bodies == [#"{"description":"Charcoal sketch on rough paper","name":"Charcoal"}"#])
    }

    /// Asking again could save it twice.
    @Test func aNewStyleIsSentOnlyOnce() async throws {
        let server = StubServer(.reply(503))
        let draft = try #require(StyleDraft(name: "Charcoal", description: "Charcoal sketch on rough paper"))
        await #expect(throws: ServiceError.server) { try await server.backend().create(draft) }
        #expect(server.requests.count == 1)
    }
}
