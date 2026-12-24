import Core
import Foundation
import Testing
@testable import APIClient
@testable import Fixtures

/// What each catalog and library call sends, and what it makes of the server's recorded answers.
struct LiveCatalogAndLibraryTests {
    private static let dante = BookID("bk_3cseerqfqb")

    private static func recorded(_ status: Int, _ file: FixtureFile) -> StubServer.Answer {
        .reply(status, String(decoding: file.json, as: UTF8.self))
    }

    /// E.g. "PATCH /v1/library/bk_1".
    private static func sent(to server: StubServer) -> [String] {
        server.requests.map { "\($0.httpMethod ?? "") \($0.url?.path() ?? "")" }
    }

    @Test func searchFindsBooks() async throws {
        let server = StubServer(Self.recorded(200, .catalogSearch))
        let query = try #require(CatalogQuery("ra"))
        #expect(try await server.backend().search(query) == Fixtures.searchResults)
        #expect(server.requests.map { $0.url?.query() } == ["q=ra"])
    }

    @Test func aRefusedSearchSaysWhy() async throws {
        let message = "String should have at least 2 characters"
        let server = StubServer(
            .reply(
                422,
                """
                {"detail":[{"type":"string_too_short","loc":["query","q"],"msg":"\(message)",
                "input":"a","ctx":{"min_length":2}}]}
                """))
        let query = try #require(CatalogQuery("ra"))
        await #expect(throws: ServiceError.invalidInput(field: .search, message: message)) {
            try await server.backend().search(query)
        }
    }

    @Test func detailsHaveTheChapters() async throws {
        let server = StubServer(Self.recorded(200, .bookDracula))
        #expect(try await server.backend().details(of: Fixtures.dracula.id) == Fixtures.dracula)
        #expect(Self.sent(to: server) == ["GET /v1/books/bk_zb2n3t2erk"])
    }

    @Test func theLibraryIsRead() async throws {
        let server = StubServer(Self.recorded(200, .library))
        #expect(try await server.backend().books() == Fixtures.library)
        #expect(Self.sent(to: server) == ["GET /v1/library"])
    }

    /// 201 for a new book, 200 for one that was there already.
    @Test(arguments: [201, 200])
    func addingGivesTheBook(status: Int) async throws {
        let server = StubServer(Self.recorded(status, .libraryAdded))
        let added = try await server.backend().add(Self.dante)
        #expect(added.id == Self.dante)
        #expect(added.progressLabel == "Not started")
        #expect(added.styleOverride == nil)
        #expect(Self.sent(to: server) == ["POST /v1/library"])
        #expect(server.bodies == [#"{"book_id":"bk_3cseerqfqb"}"#])
    }

    @Test(arguments: [40, 0])
    func progressIsSentAlone(seq: Int) async throws {
        let server = StubServer(Self.recorded(200, .libraryChanged))
        let moved = try await server.backend().setProgress(of: Self.dante, to: seq)
        #expect(moved.furthestSeq == 40)
        #expect(moved.progressLabel == "CANTO IV · 31% in")
        #expect(Self.sent(to: server) == ["PATCH /v1/library/bk_3cseerqfqb"])
        #expect(server.bodies == [#"{"furthest_seq":\#(seq)}"#])
    }

    /// No style is an empty object: leaving `style` out would change nothing.
    @Test(
        arguments: [
            (StyleID("st_watercolor"), #"{"style":{"style_id":"st_watercolor"}}"#), (nil, #"{"style":{}}"#),
        ] as [(StyleID?, String)])
    func theStyleIsSentAlone(style: StyleID?, body: String) async throws {
        let server = StubServer(Self.recorded(200, .libraryChanged))
        let changed = try await server.backend().setStyle(of: Self.dante, to: style)
        #expect(changed.styleOverride == StyleID("st_watercolor"))
        #expect(Self.sent(to: server) == ["PATCH /v1/library/bk_3cseerqfqb"])
        #expect(server.bodies == [body])
    }

    @Test func aBookThatIsGoneIsNotFound() async throws {
        let backend = try StubServer(.reply(404, #"{"detail":"book not found"}"#)).backend()
        await #expect(throws: ServiceError.notFound) { try await backend.details(of: Self.dante) }
        await #expect(throws: ServiceError.notFound) { try await backend.add(Self.dante) }
        await #expect(throws: ServiceError.notFound) { try await backend.setProgress(of: Self.dante, to: 1) }
        await #expect(throws: ServiceError.notFound) { try await backend.setStyle(of: Self.dante, to: nil) }
    }

    @Test func aPlaceThatIsntInTheBookIsRefused() async throws {
        let server = StubServer(
            .reply(
                422,
                """
                {"detail":[{"type":"value_error","loc":["body","furthest_seq"],
                "msg":"not a position in this book","input":999999}]}
                """))
        await #expect(throws: ServiceError.invalidInput(field: .position, message: "not a position in this book")) {
            try await server.backend().setProgress(of: Self.dante, to: 999_999)
        }
    }
}
