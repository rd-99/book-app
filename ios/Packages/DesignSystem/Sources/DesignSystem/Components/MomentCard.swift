import SwiftUI

/// A Moment in a list: its picture, where in the book it is, and a heart on a favorite. VoiceOver
/// reads it as one element.
public struct MomentCard<Picture: View>: View {
    let caption: String
    let accessibilityText: String
    let isFavorite: Bool
    let picture: Picture

    /// - Parameters:
    ///   - caption: Where it is, under the picture.
    ///   - description: What VoiceOver says, when the caption is short for something.
    public init(
        _ caption: String, description: String, isFavorite: Bool, @ViewBuilder picture: () -> Picture
    ) {
        self.caption = caption
        self.isFavorite = isFavorite
        self.picture = picture()
        accessibilityText = isFavorite ? "\(description), favorite" : description
    }

    public var body: some View {
        VStack(alignment: .leading, spacing: Spacing.small) {
            picture
                // Renders are portrait, 3:4 (PRODUCT.md §10).
                .aspectRatio(3 / 4, contentMode: .fit)
                .clipShape(.rect(cornerRadius: Radius.medium))
                .overlay(alignment: .topTrailing) {
                    if isFavorite {
                        Image(systemName: "heart.fill")
                            .foregroundStyle(.white)
                            // So it can be seen on a light picture.
                            .shadow(color: .black.opacity(0.6), radius: Spacing.xSmall)
                            .padding(Spacing.small)
                            .transition(.opacity)
                    }
                }
            Text(caption)
                .font(.bookPosition)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.leading)
        }
        .animation(.snappy, value: isFavorite)
        .contentShape(.rect)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(accessibilityText)
        .accessibilityAddTraits(.isImage)
    }
}

#Preview("Cards") {
    HStack(alignment: .top) {
        MomentCard("p. 19", description: "Chapter 5, page 19", isFavorite: true) { Color.brand }
        MomentCard("50% in", description: "Chapter 3, 50% in", isFavorite: false) { Color.brand }
    }
    .padding()
}

#Preview("Cards, dark, AX5") {
    MomentCard("p. 19", description: "Chapter 5, page 19", isFavorite: true) { Color.brand }
        .padding()
        .preferredColorScheme(.dark)
        .dynamicTypeSize(.accessibility5)
}
