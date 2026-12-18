import Testing
@testable import Core

struct BookTests {
    @Test(arguments: [("Pages match the 2023 Hardcover", true), (nil, false)])
    func hasPageNumbersOnlyWithAnEdition(edition: String?, expected: Bool) {
        let book = BookSummary(id: BookID("bk_1"), title: "Dracula", authors: ["Bram Stoker"], pageEdition: edition)
        #expect(book.hasPageNumbers == expected)
    }

    @Test(arguments: [("12. The Masquerade", "12. The Masquerade"), (nil, "Chapter 13")])
    func chapterWithoutATitleShowsItsOrder(title: String?, expected: String) {
        #expect(Chapter(id: ChapterID("c13"), order: 13, title: title).displayTitle == expected)
    }
}
