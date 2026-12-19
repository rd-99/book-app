import SwiftUI

/// A book's cover, drawn from its title: the API has no cover images. The same title always gets
/// the same colour. Give it a width; it keeps a printed book's 2:3 shape. Redacted as a placeholder,
/// it's a plain grey shape.
public struct BookCover: View {
    let title: String
    let initial: String

    /// Narrower than this, the title can't fit without breaking words, so the cover shows its
    /// first letter instead.
    static let smallestWidthForTitle: CGFloat = 60

    @Environment(\.redactionReasons) private var redactionReasons
    @State private var width: CGFloat = 0

    public init(title: String) {
        self.title = title
        initial = title.first.map { String($0).uppercased() } ?? ""
    }

    public var body: some View {
        RoundedRectangle(cornerRadius: Radius.cover)
            .fill(isPlaceholder ? AnyShapeStyle(.quaternary) : AnyShapeStyle(CoverPalette.color(for: title)))
            .aspectRatio(2 / 3, contentMode: .fit)
            .overlay(alignment: .leading) {
                // The spine's fold.
                Rectangle().fill(.black.opacity(0.18)).frame(width: Spacing.xSmall)
            }
            .overlay {
                if !isPlaceholder { printedTitle }
            }
            .clipShape(.rect(cornerRadius: Radius.cover))
            .onGeometryChange(for: CGFloat.self) {
                $0.size.width
            } action: {
                width = $0
            }
            .accessibilityElement(children: .ignore)
            .accessibilityLabel("Cover of \(title)")
    }

    private var isPlaceholder: Bool { redactionReasons.contains(.placeholder) }

    private var printedTitle: some View {
        Text(width < Self.smallestWidthForTitle ? initial : title)
            .font(width < Self.smallestWidthForTitle ? .bookTitle : .coverTitle)
            .foregroundStyle(.white)
            .multilineTextAlignment(.center)
            .lineLimit(4)
            .minimumScaleFactor(0.4)
            .padding(Spacing.xSmall)
            // The title is part of the picture, sized to the cover, not to the reader's text.
            .dynamicTypeSize(...DynamicTypeSize.large)
    }
}

#Preview("Covers") {
    HStack(spacing: Spacing.large) {
        BookCover(title: "Dracula").frame(width: 60)
        BookCover(title: "Pride and Prejudice").frame(width: 60)
        BookCover(title: "Frankenstein; or, The Modern Prometheus").frame(width: 120)
    }
    .padding()
}

#Preview("Covers, dark") {
    HStack(spacing: Spacing.large) {
        BookCover(title: "Dracula").frame(width: 60)
        BookCover(title: "Pride and Prejudice").frame(width: 60)
    }
    .padding()
    .preferredColorScheme(.dark)
}
