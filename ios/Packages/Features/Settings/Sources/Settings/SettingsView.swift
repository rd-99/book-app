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
    @Environment(\.pushService) private var push
    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.openURL) private var openURL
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
                Toggle("When an Image Is Ready", isOn: isNotifying)
                    .disabled(model.pushPermission == .denied)
                if model.pushPermission == .denied {
                    Button("Open iPhone Settings") {
                        if let url = URL(string: UIApplication.openNotificationSettingsURLString) { openURL(url) }
                    }
                }
            } header: {
                Text("Notifications")
            } footer: {
                Text(
                    model.pushPermission == .denied
                        ? "Notifications are off for Book App. You can allow them in the iPhone's Settings."
                        : "We'll tell you if you've left the app while one is being drawn.")
            }
        }
        .navigationTitle("Settings")
        .navigationBarTitleDisplayMode(.inline)
        .task(id: scenePhase) { await model.refreshPermission(from: push) }
        .task { await model.refreshStyles(from: styleService, into: store) }
        .sheet(item: $model.newStyle) { NewStyleSheet(model: $0) }
        .sheet(isPresented: $model.isPickingStyle) {
            StyleSheet("Default Style", selection: model.defaultStyleID) { model.defaultStyleID = $0 }
        }
    }

    private var isNotifying: Binding<Bool> {
        Binding {
            model.isNotifying
        } set: { isOn in
            Task { await model.setNotifying(isOn, with: push) }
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
    var push = MockPushService()
    private let backend = MockBackend(configuration: .instant)
    private let store = SwiftDataStore.inMemory()

    var body: some View {
        NavigationStack { SettingsView() }
            .mockBackend(backend)
            .store(store)
            .environment(\.settingsStore, MockSettingsStore())
            .environment(\.pushService, push)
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

#Preview("Notifications off in iPhone Settings") {
    SettingsPreview(push: MockPushService(.denied))
}

#Preview("Notifications off in iPhone Settings, dark") {
    SettingsPreview(push: MockPushService(.denied)).preferredColorScheme(.dark)
}

#Preview("A style, AX5") {
    SettingsPreview().dynamicTypeSize(.accessibility5)
}
