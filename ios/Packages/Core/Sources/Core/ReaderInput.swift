import Foundation

// Text the reader types, checked before it's sent. Each `init?` returns nil for text the server
// would refuse or couldn't use, so a service can't be called with it. The limits are the API's.

/// Words from a title or an author, 2 to 200 characters.
public struct CatalogQuery: Hashable, Sendable {
    public static let minimumLength = 2
    public static let maximumLength = 200

    public let text: String

    public init?(_ text: String) {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard (Self.minimumLength...Self.maximumLength).contains(trimmed.unicodeScalars.count) else { return nil }
        self.text = trimmed
    }
}

/// A phrase typed from the page, at least 5 words.
public struct Phrase: Hashable, Sendable {
    public static let minimumWords = 5
    public static let maximumLength = 20_000

    public let text: String

    public init?(_ text: String) {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard trimmed.unicodeScalars.count <= Self.maximumLength, Self.wordCount(of: trimmed) >= Self.minimumWords
        else { return nil }
        self.text = trimmed
    }

    /// Counts words the way the server's matcher does: "don't" and "well-known" are one word
    /// each, "wait—what" is two, and punctuation on its own is none.
    public static func wordCount(of text: String) -> Int {
        // Letters, digits and apostrophes, plus a hyphen when it sits between two letters.
        text.matches(of: /(?:\p{L}[-\u{2010}\u{2011}](?=\p{L})|[\p{L}\p{N}'’‘])+/)
            .count { $0.output.contains { $0.isLetter || $0.isNumber } }
    }
}

/// A one-off instruction for one image, e.g. "make it night", at most 200 characters.
public struct Tweak: Hashable, Sendable {
    public static let maximumLength = 200

    public let text: String

    /// Nil when the text is blank (no Tweak) or too long.
    public init?(_ text: String) {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty, Self.length(of: trimmed) <= Self.maximumLength else { return nil }
        self.text = trimmed
    }

    /// As the server keeps it: lowercased, with single spaces. Two Tweaks that match here get the
    /// same image.
    public var normalized: String {
        text.lowercased().split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }

    /// The length the server counts: Unicode code points, so some emoji count as several.
    public static func length(of text: String) -> Int {
        text.unicodeScalars.count
    }
}

/// A style of the reader's own: a name, and how images in it should look.
public struct StyleDraft: Hashable, Sendable {
    public static let maximumNameLength = 40
    public static let descriptionLength = 10...500

    public let name: String
    public let description: String

    public init?(name: String, description: String) {
        let name = name.trimmingCharacters(in: .whitespacesAndNewlines)
        let description = description.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !name.isEmpty, name.unicodeScalars.count <= Self.maximumNameLength,
            Self.descriptionLength.contains(description.unicodeScalars.count)
        else { return nil }
        self.name = name
        self.description = description
    }
}
