import Core
import MockBackend
import Store
import SwiftUI

/// Book home on a mock set up for one state.
private struct BookHomePreview: View {
    var configuration = MockConfiguration.instant
    var title = "Dracula"

    private var bookID: BookID {
        MockCatalog.library.first { $0.book.title == title }?.id ?? BookID("bk_missing")
    }

    var body: some View {
        NavigationStack { BookHomeView(bookID: bookID) {} }
            .mockBackend(MockBackend(configuration: configuration))
            .store(.inMemory())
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
