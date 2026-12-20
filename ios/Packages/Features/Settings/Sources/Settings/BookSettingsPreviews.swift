import Core
import MockBackend
import Store
import SwiftUI

/// Book settings, or one of its sheets, for a book with a few Moments.
private struct BookSettingsPreview: View {
    var style: StyleID?
    var showsProgress = false
    @State private var store: SwiftDataStore?

    var body: some View {
        NavigationStack {
            if let store, let book = MockCatalog.library.first(where: { $0.id == MockMoments.bookID }) {
                if showsProgress {
                    ProgressSheet(model: ProgressModel(bookID: book.id), book: book).store(store)
                } else {
                    BookSettingsView(bookID: book.id).store(store)
                }
            }
        }
        .mockBackend(MockBackend(configuration: .instant))
        .environment(\.settingsStore, MockSettingsStore())
        .task {
            let store = SwiftDataStore.inMemory()
            let backend = MockBackend(configuration: .instant)
            if let book = try? await backend.setStyle(of: MockMoments.bookID, to: style) {
                _ = try? await store.save(book)
            }
            for moment in MockMoments.make(3) { try? await store.save(moment.render, at: moment.place) }
            self.store = store
        }
    }
}

#Preview("Default style") {
    BookSettingsPreview()
}

#Preview("Its own style") {
    BookSettingsPreview(style: ArtStyle.presets[1].id)
}

#Preview("Its own style, dark") {
    BookSettingsPreview(style: ArtStyle.presets[1].id).preferredColorScheme(.dark)
}

#Preview("Its own style, AX5") {
    BookSettingsPreview(style: ArtStyle.presets[1].id).dynamicTypeSize(.accessibility5)
}

#Preview("Progress") {
    BookSettingsPreview(showsProgress: true)
}

#Preview("Progress, dark") {
    BookSettingsPreview(showsProgress: true).preferredColorScheme(.dark)
}
