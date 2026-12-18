import Testing
@testable import Core

struct CatalogQueryTests {
    @Test func keepsTheTrimmedText() {
        #expect(CatalogQuery("  dracula \n")?.text == "dracula")
    }

    @Test(arguments: ["", "  ", "d", " d "])
    func refusesFewerThanTwoCharacters(text: String) {
        #expect(CatalogQuery(text) == nil)
    }

    @Test func acceptsExactlyTwoCharacters() {
        #expect(CatalogQuery("it")?.text == "it")
    }

    @Test func acceptsUpToTheMaximumLength() {
        #expect(CatalogQuery(String(repeating: "a", count: 200)) != nil)
        #expect(CatalogQuery(String(repeating: "a", count: 201)) == nil)
    }
}

struct PhraseTests {
    /// The counts are what the server's `pipeline.normalize.tokens` returns for the same text.
    @Test(arguments: [
        ("the masquerade began at midnight", 5),
        ("the masquerade began at", 4),
        ("Don’t you dare look back", 5),
        ("l'été était très long ici", 5),
        ("a well-known man walked in", 5),
        ("well\u{2011}known man walked in", 4),
        ("wait—what did you say", 5),
        ("wait -- what did you say", 5),
        ("he said - no, never again", 5),
        ("stop...go back right now", 5),
        ("one  two\nthree\tfour five", 5),
        ("3.5 miles to the sea", 6),
        ("rock-'n'-roll all night long", 6),
        ("a four-in-hand and a 1914-18 coat", 7),
        ("— ! … ?", 0),
        ("", 0),
    ])
    func countsWordsLikeTheServer(text: String, count: Int) {
        #expect(Phrase.wordCount(of: text) == count)
    }

    @Test func acceptsFiveWordsAndTrims() {
        #expect(Phrase(" the masquerade began at midnight. ")?.text == "the masquerade began at midnight.")
    }

    @Test func refusesFourWords() {
        #expect(Phrase("the masquerade began at") == nil)
    }

    @Test func acceptsUpToTheMaximumLength() {
        #expect(Phrase(String(repeating: "abc ", count: 5_000)) != nil)
        #expect(Phrase(String(repeating: "abcd ", count: 5_000)) == nil)
    }
}

struct TweakTests {
    @Test func keepsTheTrimmedText() {
        #expect(Tweak(" make it night ")?.text == "make it night")
    }

    @Test(arguments: ["", " \n "])
    func blankIsNoTweak(text: String) {
        #expect(Tweak(text) == nil)
    }

    @Test func acceptsUpToTheMaximumLength() {
        #expect(Tweak(String(repeating: "a", count: 200)) != nil)
        #expect(Tweak(String(repeating: "a", count: 201)) == nil)
    }

    @Test func spacesAroundTheTextDoNotCountTowardsTheMaximum() {
        #expect(Tweak(" " + String(repeating: "a", count: 200) + " ") != nil)
    }

    @Test func countsCodePointsLikeTheServer() {
        // One family emoji on screen, five code points to the server.
        #expect(Tweak.length(of: "👨‍👩‍👧") == 5)
        #expect(Tweak(String(repeating: "👨‍👩‍👧", count: 40)) != nil)
        #expect(Tweak(String(repeating: "👨‍👩‍👧", count: 41)) == nil)
    }
}
