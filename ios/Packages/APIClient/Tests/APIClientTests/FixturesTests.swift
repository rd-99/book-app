import Core
import Foundation
import ImageIO
import Testing
@testable import Fixtures

/// The ready-made values, which also checks the response mapping against real API responses.
struct FixturesTests {
    @Test func searchResults() {
        #expect(
            Fixtures.searchResults == [
                BookSummary(
                    id: BookID("bk_zb2n3t2erk"),
                    title: "Dracula",
                    authors: ["Bram Stoker"],
                    pageEdition: "Pages match the print edition"
                ),
                BookSummary(
                    id: BookID("bk_3tdpxqan35"),
                    title: "Frankenstein",
                    authors: ["Mary Wollstonecraft Shelley"],
                    pageEdition: nil
                ),
            ]
        )
    }

    @Test func bookDetails() {
        #expect(Fixtures.dracula.summary == Fixtures.searchResults[0])
        #expect(Fixtures.dracula.wordCount == 11_600)
        #expect(Fixtures.dracula.chapters.map(\.order) == Array(1...8))
        #expect(
            Fixtures.dracula.chapters.first
                == Chapter(id: ChapterID("c1"), order: 1, title: "I. Jonathan Harker’s Journal")
        )
    }

    @Test func aChapterCanHaveNoTitle() {
        #expect(Fixtures.prideAndPrejudice.chapters.map(\.title).firstIndex(of: nil) == 2)
        #expect(Fixtures.prideAndPrejudice.chapters[2].displayTitle == "Chapter 3")
    }

    @Test func library() {
        #expect(Fixtures.library.map(\.book.title) == ["Dracula", "Pride and Prejudice", "Frankenstein"])
        #expect(Fixtures.library.map(\.furthestSeq) == [112, 60, 0])
        #expect(
            Fixtures.library.map(\.progressLabel) == [
                "V. Letters, Lucy and Mina · p. 19", "Chapter 3 · 50% in", "Not started",
            ]
        )
        #expect(Fixtures.library.map(\.styleOverride) == [nil, StyleID("st_watercolor"), nil])
        #expect(Fixtures.library[0].addedAt < Fixtures.library[0].updatedAt)
        #expect(Fixtures.library[2].addedAt == Fixtures.library[2].updatedAt)
    }

    @Test func locateResults() {
        let place = Place(
            seq: 111,
            label: "V. Letters, Lucy and Mina · p. 19",
            chapter: Fixtures.dracula.chapters[4],
            page: "19"
        )
        #expect(Fixtures.locatedExactly == .exact(place))
        #expect(Self.choices(Fixtures.locatedChoices).map(\.seq) == [49, 146])
        #expect(Self.choices(Fixtures.locatedByChapter).map(\.page) == [nil])
        #expect(Fixtures.notLocated == .notFound)
    }

    @Test func renders() {
        #expect(Fixtures.queuedRender.status == .queued)
        #expect(Fixtures.queuedRender.bookID == Fixtures.dracula.id)
        #expect(Fixtures.queuedRender.seq == 112)
        #expect(Fixtures.queuedRender.styleID == StyleID("st_anime"))
        #expect(Fixtures.queuedRender.tweak == "make it night")
        #expect(Fixtures.runningRender.status == .running)
        #expect(Fixtures.runningRender.variant == 1)
        #expect(Fixtures.failedRender.status == .failed)
        #expect(Fixtures.failedRender.tweak == nil)
        #expect(Fixtures.doneRender.id == Fixtures.queuedRender.id)
        #expect(Fixtures.doneRender.status == .done(imageURL: Fixtures.sceneURLs[0]))
    }

    @Test(arguments: Fixtures.sceneURLs)
    func scenesAreImagesTheSizeOfARender(url: URL) throws {
        let source = try #require(CGImageSourceCreateWithURL(url as CFURL, nil))
        let image = try #require(CGImageSourceCreateImageAtIndex(source, 0, nil))
        #expect(image.width == 864)
        #expect(image.height == 1152)
    }

    private static func choices(_ result: LocateResult) -> [Place] {
        if case .choices(let places) = result { places } else { [] }
    }
}
