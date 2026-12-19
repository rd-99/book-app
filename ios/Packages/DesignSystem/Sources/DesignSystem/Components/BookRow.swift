import SwiftUI

/// One book in a list: its cover, title, authors and where the reader is. VoiceOver reads it as
/// one element.
public struct BookRow: View {
    let title: String
    let authors: String
    let progress: String
    let accessibilityText: String

    @Environment(\.dynamicTypeSize) private var dynamicTypeSize
    @ScaledMetric(relativeTo: .headline) private var coverWidth: CGFloat = 44

    /// - Parameter progress: Where the reader is, as the server wrote it, e.g. "12. The
    ///   Masquerade · p. 214" or "Not started".
    public init(title: String, authors: [String], progress: String) {
        self.title = title
        self.authors = authors.formatted(.list(type: .and))
        self.progress = progress
        accessibilityText = Self.accessibilityText(title: title, authors: self.authors, progress: progress)
    }

    public var body: some View {
        // At accessibility sizes the text wraps over many lines, so the cover sits by the title.
        HStack(alignment: dynamicTypeSize.isAccessibilitySize ? .top : .center, spacing: Spacing.medium) {
            BookCover(title: title)
                .frame(width: min(coverWidth, Self.largestCoverWidth))
            VStack(alignment: .leading, spacing: Spacing.xxSmall) {
                Text(title).font(.bookTitle)
                if !authors.isEmpty {
                    Text(authors).font(.subheadline).foregroundStyle(.secondary)
                }
                Text(progress).font(.bookPosition).foregroundStyle(.secondary)
            }
            Spacer(minLength: 0)
        }
        .padding(.vertical, Spacing.xSmall)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(accessibilityText)
    }

    static let largestCoverWidth: CGFloat = 88

    static func accessibilityText(title: String, authors: String, progress: String) -> String {
        authors.isEmpty ? "\(title). \(progress)" : "\(title), by \(authors). \(progress)"
    }
}

#Preview("Rows") {
    List {
        BookRow(title: "Dracula", authors: ["Bram Stoker"], progress: "12. The Masquerade · p. 214")
        BookRow(title: "Good Omens", authors: ["Terry Pratchett", "Neil Gaiman"], progress: "Not started")
    }
}

#Preview("Rows, dark") {
    List {
        BookRow(title: "Dracula", authors: ["Bram Stoker"], progress: "12. The Masquerade · p. 214")
    }
    .preferredColorScheme(.dark)
}

#Preview("Rows, AX5") {
    List {
        BookRow(title: "Pride and Prejudice", authors: ["Jane Austen"], progress: "3. Chapter 3")
    }
    .dynamicTypeSize(.accessibility5)
}
