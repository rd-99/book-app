import Core
import MockBackend
import Testing

@testable import BookApp

@MainActor
struct RootViewTests {
    @Test func showsHowManyBooksTheLibraryHas() async {
        let model = RootModel()
        await model.load(from: MockBackend(configuration: .instant))
        #expect(model.library.value?.count == 3)
        #expect(model.status == "Skeleton · 3 books in the library")
    }

    @Test func showsTheReasonWhenTheLibraryFails() async {
        let model = RootModel()
        var configuration = MockConfiguration.instant
        configuration.failure = .init(.books, .offline)
        await model.load(from: MockBackend(configuration: configuration))
        #expect(model.status == ServiceError.offline.localizedDescription)
    }
}
