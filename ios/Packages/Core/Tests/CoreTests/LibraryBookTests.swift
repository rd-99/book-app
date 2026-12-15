import Foundation
import Testing
@testable import Core

struct LibraryBookTests {
    @Test(arguments: [(0, false), (1, true), (4830, true)])
    func isStartedOnceAParagraphIsRead(furthestSeq: Int, expected: Bool) {
        let entry = LibraryBook(
            book: BookSummary(id: BookID("bk_1"), title: "Dracula", authors: ["Bram Stoker"], pageEdition: nil),
            furthestSeq: furthestSeq,
            progressLabel: "",
            addedAt: Date(timeIntervalSince1970: 0),
            updatedAt: Date(timeIntervalSince1970: 0)
        )
        #expect(entry.isStarted == expected)
    }
}
