import Core
import MockBackend
import Testing

@testable import Library

@MainActor
struct LibraryModelTests {
    @Test func showsTheBooksInTheLibrary() async {
        let model = LibraryModel()
        await model.load(from: MockBackend(configuration: .instant))
        #expect(model.books.value?.count == 3)
    }

    @Test func showsTheReasonWhenTheLibraryFails() async {
        let model = LibraryModel()
        var configuration = MockConfiguration.instant
        configuration.failure = .init(.books, .offline)
        await model.load(from: MockBackend(configuration: configuration))
        #expect(model.books == .failed(ServiceError.offline.localizedDescription))
    }
}
