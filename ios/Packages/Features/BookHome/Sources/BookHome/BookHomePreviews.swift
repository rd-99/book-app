import Core
import MockBackend
import Store
import SwiftUI

/// Book home on a mock set up for one state.
private struct BookHomePreview: View {
    var configuration = MockConfiguration.instant
    var title = "Dracula"
    var momentCount = 0
    @State private var store = SwiftDataStore.inMemory()

    private var bookID: BookID {
        MockCatalog.library.first { $0.book.title == title }?.id ?? BookID("bk_missing")
    }

    var body: some View {
        NavigationStack { BookHomeView(bookID: bookID) {} }
            .mockBackend(MockBackend(configuration: configuration))
            .store(store)
            .task {
                for moment in MockMoments.make(momentCount) { try? await store.save(moment.render, at: moment.place) }
            }
    }
}

extension MockConfiguration {
    fileprivate static var loading: MockConfiguration { MockConfiguration(latency: .seconds(3600)) }
    fileprivate static var offline: MockConfiguration {
        MockConfiguration(latency: .zero, failure: .init(.details, .offline))
    }
}

#Preview("In progress") {
    BookHomePreview()
}

#Preview("In progress, dark") {
    BookHomePreview().preferredColorScheme(.dark)
}

#Preview("In progress, AX5") {
    BookHomePreview().dynamicTypeSize(.accessibility5)
}

#Preview("With Moments") {
    BookHomePreview(momentCount: 5)
}

#Preview("With Moments, dark") {
    BookHomePreview(momentCount: 5).preferredColorScheme(.dark)
}

#Preview("With Moments, AX5") {
    BookHomePreview(momentCount: 5).dynamicTypeSize(.accessibility5)
}

#Preview("Fresh book") {
    BookHomePreview(title: "Frankenstein")
}

#Preview("Fresh book, dark") {
    BookHomePreview(title: "Frankenstein").preferredColorScheme(.dark)
}

#Preview("Loading") {
    BookHomePreview(configuration: .loading)
}

#Preview("Loading, dark") {
    BookHomePreview(configuration: .loading).preferredColorScheme(.dark)
}

#Preview("Load failed") {
    BookHomePreview(configuration: .offline)
}

#Preview("Load failed, dark") {
    BookHomePreview(configuration: .offline).preferredColorScheme(.dark)
}
