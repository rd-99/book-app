import Core
import DesignSystem
import Fixtures
import ImageLoading
import SwiftUI

/// A style to pick: a picture drawn in it, and its name. The selected one has a ring and a
/// checkmark, so it doesn't rely on colour alone.
struct StyleCard: View {
    let style: ArtStyle
    let isSelected: Bool
    let select: () -> Void

    var body: some View {
        Button(action: select) {
            VStack(spacing: Spacing.small) {
                picture
                    .aspectRatio(3 / 4, contentMode: .fit)
                    .clipShape(.rect(cornerRadius: Radius.medium))
                    .overlay {
                        if isSelected {
                            RoundedRectangle(cornerRadius: Radius.medium)
                                .strokeBorder(.tint, lineWidth: Spacing.xSmall)
                        }
                    }
                    .overlay(alignment: .topTrailing) {
                        if isSelected {
                            Image(systemName: "checkmark.circle.fill")
                                .font(.title2)
                                .symbolRenderingMode(.palette)
                                .foregroundStyle(.white, .tint)
                                .padding(Spacing.medium)
                        }
                    }
                    .accessibilityHidden(true)
                Text(style.name)
                    .font(.headline)
                    .foregroundStyle(Color.primary)
                    .multilineTextAlignment(.center)
            }
        }
        .buttonStyle(.plain)
        .animation(.snappy, value: isSelected)
        .accessibilityLabel(style.name)
        .accessibilityValue(style.description ?? "")
        .accessibilityAddTraits(isSelected ? .isSelected : [])
    }

    @ViewBuilder private var picture: some View {
        if let preview = Fixtures.stylePreviews[style.id] {
            LoadedImage(url: preview, description: style.name)
        } else {
            // Nothing has been drawn to show for one of the reader's own.
            Rectangle().fill(.fill.quaternary)
                .overlay {
                    Image(systemName: "paintbrush.pointed").font(.largeTitle).foregroundStyle(.secondary)
                }
        }
    }
}
