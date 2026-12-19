import SwiftUI

// The serif styles for what comes from the book: titles and positions. Everything else uses the
// system's text styles directly. Built on text styles, so they follow Dynamic Type.
extension Font {
    /// A book's title as a screen's heading, e.g. on Book home.
    public static let bookTitleLarge = Font.system(.largeTitle, design: .serif, weight: .bold)
    /// A book's title in a row or a card.
    public static let bookTitle = Font.system(.headline, design: .serif)
    /// Where the reader is, e.g. "12. The Masquerade · p. 214".
    public static let bookPosition = Font.system(.subheadline, design: .serif)
    /// The title printed on a drawn cover.
    public static let coverTitle = Font.system(.caption, design: .serif, weight: .semibold)
}
