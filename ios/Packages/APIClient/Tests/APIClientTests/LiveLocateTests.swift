import Core
import Foundation
import Testing
@testable import APIClient
@testable import Fixtures

/// What a lookup sends for each way of saying where you are, and what it makes of the answers.
struct LiveLocateTests {
    private static let photo = LocateQuery.photo(text: "with Jonath-\nan's studies", footer: "42%")
    private static let chapter = LocateQuery.chapter(ChapterID("c5"), .middle)

    private static func phrase() throws -> LocateQuery {
        .phrase(try #require(Phrase("I have been working very hard")))
    }

    private static func recorded(_ file: FixtureFile) -> StubServer {
        StubServer(.reply(200, String(decoding: file.json, as: UTF8.self)))
    }

    /// The 422 the server sends for one refused field.
    private static func refusing(_ field: String, _ message: String) -> StubServer {
        StubServer(
            .reply(
                422,
                #"{"detail":[{"type":"value_error","loc":["body","\#(field)"],"msg":"\#(message)","input":"x"}]}"#))
    }

    @Test func eachInputIsSentToTheBook() async throws {
        let server = Self.recorded(.locateHigh)
        let backend = try server.backend()
        for query in [Self.photo, try Self.phrase(), .page("xii"), Self.chapter] {
            _ = try await backend.locate(query, in: Fixtures.dracula.id)
        }
        #expect(
            server.requests.map { "\($0.httpMethod ?? "") \($0.url?.path() ?? "")" }
                == Array(repeating: "POST /v1/books/bk_zb2n3t2erk/locate", count: 4))
        #expect(
            server.bodies == [
                #"{"footer_hint":"42%","input":"photo","text":"with Jonath-\nan's studies"}"#,
                #"{"input":"phrase","text":"I have been working very hard"}"#,
                #"{"input":"page","text":"xii"}"#,
                #"{"chapter_id":"c5","input":"chapter","point":"middle"}"#,
            ])
    }

    @Test(arguments: [
        (FixtureFile.locateHigh, Fixtures.locatedExactly), (.locateMedium, Fixtures.locatedChoices),
        (.locateChapter, Fixtures.locatedByChapter), (.locateLow, .notFound),
    ])
    func theServersConfidenceDecidesWhatToShow(file: FixtureFile, result: LocateResult) async throws {
        let backend = try Self.recorded(file).backend()
        #expect(try await backend.locate(Self.photo, in: Fixtures.dracula.id) == result)
    }

    /// The server blames `text` for a page that isn't there, and `input` when no page could be.
    @Test(arguments: [
        ("text", LocateQuery.page("999"), InputField.page, "not a page in this book"),
        ("input", .page("12"), .page, "this book has no page numbers"),
        ("chapter_id", Self.chapter, .chapter, "not a chapter in this book"),
        ("text", Self.photo, .photo, "String should have at most 20000 characters"),
    ])
    func aRefusalIsShownNextToWhatWasGiven(
        refused: String, query: LocateQuery, field: InputField, message: String
    ) async throws {
        let backend = try Self.refusing(refused, message).backend()
        await #expect(throws: ServiceError.invalidInput(field: field, message: message)) {
            try await backend.locate(query, in: Fixtures.dracula.id)
        }
    }

    @Test func aRefusedPhraseIsShownNextToIt() async throws {
        let backend = try Self.refusing("text", "too long").backend()
        let phrase = try Self.phrase()
        await #expect(throws: ServiceError.invalidInput(field: .phrase, message: "too long")) {
            try await backend.locate(phrase, in: Fixtures.dracula.id)
        }
    }

    @Test func aBookThatIsGoneIsNotFound() async throws {
        let backend = try StubServer(.reply(404, #"{"detail":"book not found"}"#)).backend()
        await #expect(throws: ServiceError.notFound) {
            try await backend.locate(Self.photo, in: Fixtures.dracula.id)
        }
    }
}
