import Core
import Foundation
import Testing

@testable import APIClient
@testable import Fixtures

/// Reading a book's Moments and changing one: what each call sends, and what it makes of the
/// server's recorded answers.
struct LiveMomentsTests {
    private static let book = BookID("bk_14j9sbcze1")
    private static let id = ServerMomentID("mo_va992pqmyy")

    private static func recorded(_ file: FixtureFile) -> StubServer.Answer {
        .reply(200, String(decoding: file.json, as: UTF8.self))
    }

    private static func sent(to server: StubServer) -> [String] {
        server.requests.map { "\($0.httpMethod ?? "") \($0.url?.path() ?? "")" }
    }

    @Test func theMomentsHaveTheirPlaces() async throws {
        let server = StubServer(Self.recorded(.moments))
        let moments = try await server.backend().moments(of: Self.book)
        #expect(Self.sent(to: server) == ["GET /v1/books/bk_14j9sbcze1/moments"])
        #expect(moments.map(\.id) == [ServerMomentID("mo_82hmze9z9w"), Self.id])
        #expect(moments.map(\.momentID) == [12, 48].map { MomentID(bookID: Self.book, seq: $0) })
        #expect(moments.map(\.isFavorite) == [false, true])
        #expect(
            moments.last?.place
                == Place(
                    seq: 48, label: "V. Letters, Lucy and Mina · p. 10",
                    chapter: Chapter(id: ChapterID("c3"), order: 3, title: "V. Letters, Lucy and Mina"), page: "10"))
    }

    @Test func theImagesAreFinishedRendersOldestFirst() async throws {
        let moments = try await StubServer(Self.recorded(.moments)).backend().moments(of: Self.book)
        let moment = try #require(moments.last)
        #expect(moment.images.map(\.render.tweak) == [nil, "make it night", nil])
        #expect(moment.images.map(\.render.variant) == [0, 0, 1])
        #expect(moment.images.map(\.drawnAt) == moment.images.map(\.drawnAt).sorted())
        #expect(moment.images.allSatisfy { $0.render.status == .done(imageURL: $0.url) })
        #expect(moment.images.allSatisfy { $0.render.bookID == Self.book && $0.render.seq == 48 })
        #expect(moment.shownRenderID == moment.images[1].render.id)
    }

    @Test func aBookWithoutMomentsHasNone() async throws {
        let server = StubServer(.reply(200, #"{"moments":[]}"#))
        #expect(try await server.backend().moments(of: Self.book).isEmpty)
    }

    /// Each change is sent alone, so it can't undo the other.
    @Test(arguments: [true, false])
    func aFavoriteIsSentAlone(isFavorite: Bool) async throws {
        let server = StubServer(Self.recorded(.momentChanged))
        try await server.backend().setFavorite(Self.id, to: isFavorite)
        #expect(Self.sent(to: server) == ["PATCH /v1/moments/mo_va992pqmyy"])
        #expect(server.bodies == [#"{"favorite":\#(isFavorite)}"#])
    }

    @Test func theShownImageIsSentAlone() async throws {
        let server = StubServer(Self.recorded(.momentChanged))
        try await server.backend().setShownImage(of: Self.id, to: RenderID("rn_nr1934mpne"))
        #expect(Self.sent(to: server) == ["PATCH /v1/moments/mo_va992pqmyy"])
        #expect(server.bodies == [#"{"shown_render_id":"rn_nr1934mpne"}"#])
    }

    @Test(arguments: [
        (StubServer.Answer.reply(404), ServiceError.notFound), (.reply(503), .server),
        (.failure(.notConnectedToInternet), .offline),
    ])
    func aFailureSaysWhy(answer: StubServer.Answer, error: ServiceError) async throws {
        let backend = try StubServer(answer).backend()
        await #expect(throws: error) { try await backend.moments(of: Self.book) }
        await #expect(throws: error) { try await backend.setFavorite(Self.id, to: true) }
        await #expect(throws: error) { try await backend.setShownImage(of: Self.id, to: RenderID("rn_1")) }
    }

    @Test func anImageWithoutAnAddressIsUnexpected() async throws {
        let json = String(decoding: FixtureFile.moments.json, as: UTF8.self)
            .replacing("http://localhost:8000/", with: "ftp://localhost/")
        let backend = try StubServer(.reply(200, json)).backend()
        await #expect(throws: ServiceError.unexpected) { try await backend.moments(of: Self.book) }
    }
}
