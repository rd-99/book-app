import Core
import Foundation
import Testing
@testable import APIClient

/// Checks the JSON that's sent, since that's what the server reads.
struct RequestMappingTests {
    private static func json(_ request: some Encodable) throws -> String {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys]
        return String(decoding: try encoder.encode(request), as: UTF8.self)
    }

    @Test(arguments: [
        (
            LocateQuery.photo(text: "The mas-\nquerade", footer: "42%"),
            #"{"footer_hint":"42%","input":"photo","text":"The mas-\nquerade"}"#
        ),
        (.photo(text: "The masquerade", footer: nil), #"{"input":"photo","text":"The masquerade"}"#),
        (.page("xii"), #"{"input":"page","text":"xii"}"#),
        (.chapter(ChapterID("c12"), .start), #"{"chapter_id":"c12","input":"chapter","point":"start"}"#),
        (.chapter(ChapterID("c12"), .middle), #"{"chapter_id":"c12","input":"chapter","point":"middle"}"#),
        (.chapter(ChapterID("c12"), .end), #"{"chapter_id":"c12","input":"chapter","point":"end"}"#),
    ])
    func locate(query: LocateQuery, expected: String) throws {
        #expect(try Self.json(Components.Schemas.LocateRequest(query)) == expected)
    }

    @Test func locateByPhrase() throws {
        let phrase = try #require(Phrase("the masquerade began at midnight"))
        #expect(
            try Self.json(Components.Schemas.LocateRequest(.phrase(phrase)))
                == #"{"input":"phrase","text":"the masquerade began at midnight"}"#
        )
    }

    @Test(arguments: [
        ("make it night", #"{"book_id":"bk_1","seq":112,"style_id":"st_anime","tweak":"make it night"}"#),
        ("", #"{"book_id":"bk_1","seq":112,"style_id":"st_anime"}"#),
    ])
    func render(tweak: String, expected: String) throws {
        let request = RenderRequest(
            bookID: BookID("bk_1"), seq: 112, styleID: StyleID("st_anime"), tweak: Tweak(tweak)
        )
        #expect(try Self.json(Components.Schemas.RenderRequest(request)) == expected)
    }

    @Test func addToLibrary() throws {
        #expect(try Self.json(Components.Schemas.AddToLibraryRequest(BookID("bk_1"))) == #"{"book_id":"bk_1"}"#)
    }
}
