import Core
import DesignSystem
import MockBackend
import StylePicker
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

    init(model: SettingsModel) {
        _model = State(initialValue: model)
    }

    var body: some View {
        Form {
            Section {
                ValueRow("Default Style", value: model.defaultStyleName) { model.isPickingStyle = true }
            } footer: {
                Text("New images are drawn in this style, unless a book has its own. You can switch it for any image.")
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
        .sheet(isPresented: $model.isPickingStyle) {
            StyleSheet("Default Style", selection: model.defaultStyleID) { model.defaultStyleID = $0 }
        }
    }
}

#Preview("Settings") {
    NavigationStack { SettingsView() }.environment(\.settingsStore, MockSettingsStore())
}

#Preview("Settings, dark") {
    NavigationStack { SettingsView() }.environment(\.settingsStore, MockSettingsStore())
        .preferredColorScheme(.dark)
}

#Preview("Settings, AX5") {
    NavigationStack { SettingsView() }.environment(\.settingsStore, MockSettingsStore())
        .dynamicTypeSize(.accessibility5)
}
