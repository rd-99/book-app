import CoreGraphics

/// How much text the live scanner sees and where, to tell when the page has stopped moving. The
/// words themselves are read from a photo, once it has.
public struct ScannedText: Equatable, Sendable {
    public let wordCount: Int
    /// Around all of the text, in the scanner view's points.
    public let frame: CGRect

    public init(wordCount: Int, frame: CGRect) {
        self.wordCount = wordCount
        self.frame = frame
    }

    init(blocks: [TextBlock]) {
        let words = blocks.map { $0.text.split(whereSeparator: \.isWhitespace).count }.reduce(0, +)
        let frames = blocks.map { $0.frame(turnedBackBy: 0) }
        self.init(wordCount: words, frame: frames.dropFirst().reduce(frames.first ?? .zero) { $0.union($1) })
    }

    /// Fewer words than this isn't a page. The server needs 8 that match, and not all of them will.
    private static let fewestWords = 12
    /// How far an edge can drift, in points: a hand is never quite still.
    private static let drift: CGFloat = 24

    public var isPage: Bool { wordCount >= Self.fewestWords }

    /// Whether this is the same page in the same place, allowing for a little shake and for words
    /// the scanner sees in one frame and not the next.
    public func isSteady(since earlier: ScannedText) -> Bool {
        let edges = [
            frame.minX - earlier.frame.minX, frame.maxX - earlier.frame.maxX,
            frame.minY - earlier.frame.minY, frame.maxY - earlier.frame.maxY,
        ]
        let newWords = abs(wordCount - earlier.wordCount)
        return edges.allSatisfy { abs($0) <= Self.drift } && newWords * 5 <= max(wordCount, earlier.wordCount)
    }
}
