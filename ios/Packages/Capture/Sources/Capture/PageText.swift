import Core

/// The text read off a picture of a page, ready to send.
public struct PageText: Hashable, Sendable {
    /// The printed lines in reading order. The line breaks matter: the server needs them to rejoin
    /// words hyphenated at a line end.
    public let text: String
    /// A Kindle screenshot's footer, e.g. "Location 2345 of 6000 15%".
    public let footer: String?

    public init(text: String, footer: String? = nil) {
        self.text = text
        self.footer = footer
    }

    /// Orders the blocks and splits off the footer, if the bottom line is one.
    public init(blocks: [TextBlock]) {
        var rows = ReadingOrder.rows(of: blocks)
        let bottom = rows.indices.max { rows[$0].bottom < rows[$1].bottom }
        if let bottom, KindleFooter.matches(rows[bottom].text) {
            footer = rows.remove(at: bottom).text
        } else {
            footer = nil
        }
        text = rows.map(\.text).joined(separator: "\n")
    }

    public var query: LocateQuery { .photo(text: text, footer: footer) }
}

enum KindleFooter {
    /// Whether the line is nothing but a Kindle footer: a location, a page or a percentage, and
    /// perhaps the time left. A bare number isn't one: that's a printed page number.
    static func matches(_ line: String) -> Bool {
        let position = /(?:loc(?:ation|\.)?|page)\s*[\d,]+(?:\s*(?:of|\/)\s*[\d,]+)?|\d{1,3}(?:\.\d+)?\s*%/
            .ignoresCase()
        let timeLeft = /(?:\d+\s*(?:h|hrs?|hours?|m|mins?|minutes?)\s*)+left\s+in\s+(?:chapter|book)/.ignoresCase()
        guard line.contains(position) else { return false }
        let rest = line.replacing(timeLeft, with: "").replacing(position, with: "")
        return !rest.contains { $0.isLetter || $0.isNumber }
    }
}
