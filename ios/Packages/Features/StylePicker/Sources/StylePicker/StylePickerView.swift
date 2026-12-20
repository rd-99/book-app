import Core
import DesignSystem
import MockBackend
import Store
import SwiftUI

/// The sheet that asks a new reader which style they'd like, with a picture of each. The first one
/// starts out selected, and closing the sheet keeps whichever is.
public struct StylePickerView: View {
    @Environment(\.dismiss) private var dismiss
    @Environment(\.settingsStore) private var settings
    @State private var selection = ArtStyle.standard.id

    public init() {}

    public var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: Spacing.large) {
                    Text("Your images will be drawn in this style. You can switch it for any image.")
                        .foregroundStyle(.secondary)
                        .multilineTextAlignment(.center)
                    StyleGrid(selection: selection) { selection = $0 }
                }
                .padding(Spacing.large)
            }
            .safeAreaInset(edge: .bottom) {
                PrimaryActionButton("Use This Style", systemImage: "paintpalette") { dismiss() }
                    .padding(.bottom, Spacing.small)
            }
            .navigationTitle("Pick a Style")
            .navigationBarTitleDisplayMode(.inline)
        }
        // However the sheet closes, so it's only ever offered once.
        .onDisappear { settings.setDefaultStyle(selection) }
    }
}

#Preview("Pick a style") {
    StylePickerView().environment(\.settingsStore, MockSettingsStore()).store(.inMemory())
}

#Preview("Pick a style, dark") {
    StylePickerView().environment(\.settingsStore, MockSettingsStore()).store(.inMemory()).preferredColorScheme(.dark)
}

#Preview("Pick a style, AX5") {
    StylePickerView().environment(\.settingsStore, MockSettingsStore()).store(.inMemory()).dynamicTypeSize(
        .accessibility5)
}
