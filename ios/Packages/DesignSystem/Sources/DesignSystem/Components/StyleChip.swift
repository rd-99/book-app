import SwiftUI

/// An art style to pick, e.g. "Watercolor". The selected one is filled and has a checkmark, so
/// it doesn't rely on colour alone. Its label stays on one line, so put chips in a horizontal
/// `ScrollView` rather than a fixed row: at large text sizes they won't all fit.
public struct StyleChip: View {
    let title: String
    let isSelected: Bool
    let action: () -> Void

    public init(_ title: String, isSelected: Bool, action: @escaping () -> Void) {
        self.title = title
        self.isSelected = isSelected
        self.action = action
    }

    public var body: some View {
        Group {
            if isSelected {
                button.buttonStyle(.borderedProminent)
            } else {
                button.buttonStyle(.bordered)
            }
        }
        .buttonBorderShape(.capsule)
        .controlSize(.large)
        .animation(.snappy, value: isSelected)
        .accessibilityAddTraits(isSelected ? .isSelected : [])
    }

    private var button: some View {
        Button(action: action) {
            HStack(spacing: Spacing.xSmall) {
                if isSelected {
                    Image(systemName: "checkmark").accessibilityHidden(true)
                }
                Text(title)
                    .lineLimit(1)
                    .fixedSize()
            }
            // With the button's own padding, a little over the smallest tap target.
            .frame(minHeight: Spacing.xLarge)
        }
    }
}

#Preview("Chips") {
    HStack {
        StyleChip("Watercolor", isSelected: true) {}
        StyleChip("Anime", isSelected: false) {}
    }
    .padding()
}

#Preview("Chips, dark") {
    HStack {
        StyleChip("Watercolor", isSelected: true) {}
        StyleChip("Anime", isSelected: false) {}
    }
    .padding()
    .preferredColorScheme(.dark)
}
