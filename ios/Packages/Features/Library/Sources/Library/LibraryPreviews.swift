import Core
import MockBackend
import Store
import SwiftUI

/// The Library on a mock set up for one state.
private struct LibraryPreview: View {
    var configuration = MockConfiguration.instant
    var searchText = ""
    var importing: String?

    private var model: LibraryModel {
        let model = LibraryModel()
        model.searchText = searchText
        if let importing {
            let backend = MockBackend(configuration: configuration)
            model.startImport(
                of: URL(filePath: importing), with: backend, into: backend, cachedIn: SwiftDataStore.inMemory())
        }
        return model
    }

    var body: some View {
        NavigationStack { LibraryView(model: model) }
            .mockBackend(MockBackend(configuration: configuration))
            .store(.inMemory())
    }
}

extension MockConfiguration {
    fileprivate static var loading: MockConfiguration { MockConfiguration(latency: .seconds(3600)) }
    fileprivate static var firstRun: MockConfiguration { MockConfiguration(latency: .zero, library: []) }
    fileprivate static var offline: MockConfiguration {
        MockConfiguration(latency: .zero, failure: .init(.books, .offline))
    }
    fileprivate static var searchOffline: MockConfiguration {
        MockConfiguration(latency: .zero, failure: .init(.search, .offline))
    }
}

#Preview("Books") {
    LibraryPreview()
}

#Preview("Books, dark") {
    LibraryPreview().preferredColorScheme(.dark)
}

#Preview("Books, AX5") {
    LibraryPreview().dynamicTypeSize(.accessibility5)
}

#Preview("Loading") {
    LibraryPreview(configuration: .loading)
}

#Preview("Loading, dark") {
    LibraryPreview(configuration: .loading).preferredColorScheme(.dark)
}

#Preview("First run") {
    LibraryPreview(configuration: .firstRun)
}

#Preview("First run, dark") {
    LibraryPreview(configuration: .firstRun).preferredColorScheme(.dark)
}

#Preview("Load failed") {
    LibraryPreview(configuration: .offline)
}

#Preview("Load failed, dark") {
    LibraryPreview(configuration: .offline).preferredColorScheme(.dark)
}

// Dracula is in the library, so it opens; Frankenstein isn't here, so it can be added.
extension MockConfiguration {
    fileprivate static var onlyDracula: MockConfiguration {
        MockConfiguration(latency: .zero, library: MockCatalog.library.filter { $0.book.title == "Dracula" })
    }
}

#Preview("Search results") {
    LibraryPreview(configuration: .onlyDracula, searchText: "ra")
}

#Preview("Search results, dark") {
    LibraryPreview(configuration: .onlyDracula, searchText: "ra").preferredColorScheme(.dark)
}

#Preview("Search results, AX5") {
    LibraryPreview(configuration: .onlyDracula, searchText: "ra").dynamicTypeSize(.accessibility5)
}

#Preview("No results") {
    LibraryPreview(searchText: "zzz")
}

#Preview("No results, dark") {
    LibraryPreview(searchText: "zzz").preferredColorScheme(.dark)
}

#Preview("Searching") {
    LibraryPreview(configuration: .loading, searchText: "ra")
}

#Preview("Searching, dark") {
    LibraryPreview(configuration: .loading, searchText: "ra").preferredColorScheme(.dark)
}

#Preview("Search failed") {
    LibraryPreview(configuration: .searchOffline, searchText: "ra")
}

#Preview("Search failed, dark") {
    LibraryPreview(configuration: .searchOffline, searchText: "ra").preferredColorScheme(.dark)
}

#Preview("Importing") {
    LibraryPreview(configuration: .loading, importing: "/Emma.epub")
}

#Preview("Importing, dark") {
    LibraryPreview(configuration: .loading, importing: "/Emma.epub").preferredColorScheme(.dark)
}

extension MockConfiguration {
    fileprivate static func refusing(_ reason: ImportRefusal) -> MockConfiguration {
        MockConfiguration(latency: .zero, failure: .init(.importBook, .importRefused(reason)))
    }
}

#Preview("Import failed: not an EPUB") {
    LibraryPreview(configuration: .refusing(.notEPUB), importing: "/Emma.epub")
}

#Preview("Import failed: encrypted") {
    LibraryPreview(configuration: .refusing(.encrypted), importing: "/Emma.epub")
}

#Preview("Import failed: too large") {
    LibraryPreview(configuration: .refusing(.tooLarge), importing: "/Emma.epub")
}

#Preview("Import failed: unreadable") {
    LibraryPreview(configuration: .refusing(.unreadable), importing: "/Emma.epub")
}

#Preview("Import failed, dark") {
    LibraryPreview(configuration: .refusing(.encrypted), importing: "/Emma.epub").preferredColorScheme(.dark)
}
