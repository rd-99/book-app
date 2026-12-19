import Core
import Fixtures
import Testing

@testable import MockBackend

struct LocateTests {
    @Test func textFindsOnePlace() async throws {
        let phrase = try #require(Phrase("the count bowed low and smiled"))
        #expect(try await backend().locate(.phrase(phrase), in: dracula.id) == Fixtures.locatedExactly)
    }

    @Test func aChapterGivesAChoiceToConfirm() async throws {
        let chapter = try #require(Fixtures.prideAndPrejudice.chapters.first)
        let result = try await backend().locate(.chapter(chapter.id, .middle), in: pride.id)
        #expect(result == Fixtures.locatedByChapter)
    }

    @Test(arguments: [Fixtures.locatedChoices, Fixtures.notLocated])
    func theOutcomeCanBeChosen(result: LocateResult) async throws {
        let found = try await backend { $0.locateResult = result }.locate(.page("12"), in: dracula.id)
        #expect(found == result)
    }

    @Test func aPageIsRefusedForABookWithoutPageNumbers() async {
        await #expect(throws: ServiceError.invalidInput(field: .page, message: "This book has no page numbers.")) {
            try await backend().locate(.page("12"), in: pride.id)
        }
    }
}
