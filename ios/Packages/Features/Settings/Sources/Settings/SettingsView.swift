import Core
import DesignSystem
import MockBackend
import Store
import StylePicker
import SwiftData
import SwiftUI

/// The reader's choices for the whole app.
public struct SettingsView: View {
    @Environment(\.settingsStore) private var settings

    public init() {}

    public var body: some View {
        SettingsScreen(model: SettingsModel(settings))
    }
}

private struct SettingsScreen: View {
    @State private var model: SettingsModel
    @Query(sort: \CachedStyle.position) private var customStyles: [CachedStyle]
    @Environment(\.styleService) private var styleService
    @Environment(\.localStore) private var store

    init(model: SettingsModel) {
        _model = State(initialValue: model)
    }

    var body: some View {
        Form {
            Section {
                ValueRow("Default Style", value: defaultStyleName) { model.isPickingStyle = true }
            } footer: {
                Text("New images are drawn in this style, unless a book has its own. You can switch it for any image.")
            }
            Section {
                ForEach(customStyles) { CustomStyleRow(style: $0.artStyle) }
                Button("Add a Style", systemImage: "plus", action: model.addStyle)
                    .accessibilityIdentifier("add-style")
            } header: {
                Text("My Styles")
            } footer: {
                Text("Describe how you'd like images to look, and use it in any book.")
            }
            Section {
                Toggle("When an Image Is Ready", isOn: $model.wantsNotifications)
            } header: {
                Text("Notifications")
            } footer: {
                Text("Notifications aren't here yet. We'll use your choice once they are.")
            }
        }
        .navigationTitle("Settings")
        .navigationBarTitleDisplayMode(.inline)
        .task { await model.refreshStyles(from: styleService, into: store) }
        .sheet(item: $model.newStyle) { NewStyleSheet(model: $0) }
        .sheet(isPresented: $model.isPickingStyle) {
            StyleSheet("Default Style", selection: model.defaultStyleID) { model.defaultStyleID = $0 }
        }
    }

    private var defaultStyleName: String {
        ArtStyle.name(of: model.defaultStyleID, withCustom: customStyles.map(\.artStyle))
    }
}

private struct CustomStyleRow: View {
    let style: ArtStyle

    var body: some View {
        VStack(alignment: .leading, spacing: Spacing.xSmall) {
            Text(style.name)
            if let description = style.description {
                Text(description).font(.subheadline).foregroundStyle(.secondary)
            }
        }
        .accessibilityElement(children: .combine)
    }
}

/// Settings with a style of the reader's own, or none.
private struct SettingsPreview: View {
    var hasStyle = true
    private let backend = MockBackend(configuration: .instant)
    private let store = SwiftDataStore.inMemory()

    var body: some View {
        NavigationStack { SettingsView() }
            .mockBackend(backend)
            .store(store)
            .environment(\.settingsStore, MockSettingsStore())
            .task {
                guard hasStyle,
                    let draft = StyleDraft(name: "Charcoal", description: "Smudged charcoal on rough paper"),
                    let style = try? await backend.create(draft)
                else { return }
                try? await store.save(style)
            }
    }
}

#Preview("No styles yet") {
    SettingsPreview(hasStyle: false)
}

#Preview("A style") {
    SettingsPreview()
}

#Preview("A style, dark") {
    SettingsPreview().preferredColorScheme(.dark)
}

#Preview("A style, AX5") {
    SettingsPreview().dynamicTypeSize(.accessibility5)
}
