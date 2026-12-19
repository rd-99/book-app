import Core
import DesignSystem
import MockBackend
import SwiftUI

/// The sheet that asks a new reader which style they'd like, with a picture of each. The first one
/// starts out selected, and closing the sheet keeps whichever is.
public struct StylePickerView: View {
    @Environment(\.dismiss) private var dismiss
    @Environment(\.dynamicTypeSize) private var typeSize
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
                    LazyVGrid(columns: columns, spacing: Spacing.large) {
                        ForEach(ArtStyle.presets) { style in
                            StyleCard(style: style, isSelected: style.id == selection) { selection = style.id }
                        }
                    }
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
        .sensoryFeedback(.selection, trigger: selection)
        // However the sheet closes, so it's only ever offered once.
        .onDisappear { settings.setDefaultStyle(selection) }
    }

    /// One column at the largest text sizes, or the names would break mid-word.
    private var columns: [GridItem] {
        Array(
            repeating: GridItem(.flexible(), spacing: Spacing.large, alignment: .top),
            count: typeSize.isAccessibilitySize ? 1 : 2)
    }
}

#Preview("Pick a style") {
    StylePickerView().environment(\.settingsStore, MockSettingsStore())
}

#Preview("Pick a style, dark") {
    StylePickerView().environment(\.settingsStore, MockSettingsStore()).preferredColorScheme(.dark)
}

#Preview("Pick a style, AX5") {
    StylePickerView().environment(\.settingsStore, MockSettingsStore()).dynamicTypeSize(.accessibility5)
}
