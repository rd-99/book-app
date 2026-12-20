import Core
import DesignSystem
import MockBackend
import Store
import StylePicker
import SwiftData
import SwiftUI

/// The reader's choices for one book: its own style, and where they are in it.
public struct BookSettingsView: View {
    @Query private var books: [CachedBook]
    @Query private var customStyles: [CachedStyle]
    @State private var model: BookSettingsModel

    @Environment(\.libraryService) private var library
    @Environment(\.localStore) private var store
    @Environment(\.settingsStore) private var settings

    public init(bookID: BookID) {
        let id = bookID.rawValue
        _books = Query(filter: #Predicate { $0.id == id })
        _model = State(initialValue: BookSettingsModel(bookID: bookID))
    }

    public var body: some View {
        Group {
            if let book = books.first?.libraryBook {
                form(for: book)
            } else {
                ContentUnavailableView(
                    "This Book Isn't in Your Library", systemImage: "book.closed",
                    description: Text("Go back and open it again."))
            }
        }
        .navigationTitle("Book Settings")
        .navigationBarTitleDisplayMode(.inline)
    }

    private func form(for book: LibraryBook) -> some View {
        let styleID = model.styleOverride(of: book)
        return Form {
            Section {
                ValueRow("Your Place", value: book.progressLabel, change: model.editProgress)
                    .accessibilityIdentifier("edit-progress")
            } header: {
                Text(book.book.title)
            }
            Section {
                Toggle("Use My Default Style", isOn: usesDefault(styleID))
                if let styleID {
                    ValueRow("Style", value: name(of: styleID)) { model.isPickingStyle = true }
                        .accessibilityIdentifier("book-style")
                }
            } header: {
                Text("Style")
            } footer: {
                VStack(alignment: .leading, spacing: Spacing.small) {
                    if let problem = model.problem {
                        Label("The style wasn't saved. \(problem)", systemImage: "exclamationmark.circle.fill")
                            .foregroundStyle(.red)
                    }
                    Text(
                        styleID == nil
                            ? "Your default is \(name(of: settings.styleID(for: nil)))."
                            : "New images from this book are drawn in its own style.")
                }
            }
        }
        .animation(.default, value: styleID == nil)
        .sheet(isPresented: $model.isPickingStyle) {
            StyleSheet("Style for This Book", selection: settings.styleID(for: styleID), select: setStyle)
        }
        .sheet(item: $model.progress) { progress in
            ProgressSheet(model: progress, book: book)
        }
    }

    private func name(of styleID: StyleID) -> String {
        ArtStyle.name(of: styleID, withCustom: customStyles.map(\.artStyle))
    }

    /// Turning it off starts from the default, so nothing changes until another style is picked.
    private func usesDefault(_ styleID: StyleID?) -> Binding<Bool> {
        Binding {
            styleID == nil
        } set: { usesDefault in
            setStyle(usesDefault ? nil : settings.styleID(for: nil))
        }
    }

    private func setStyle(_ id: StyleID?) {
        Task { await model.setStyle(id, in: library, cachedIn: store) }
    }
}
