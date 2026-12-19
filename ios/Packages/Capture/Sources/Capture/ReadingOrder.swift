import CoreGraphics

/// Puts text blocks in the order they're read. The server takes the last words it matches as the
/// reader's place and draws nothing after it, so the bottom of the right-hand page must come last.
enum ReadingOrder {
    /// The page's printed lines, top to bottom; for a two-page spread, the left page's and then
    /// the right page's.
    static func lines(of blocks: [TextBlock]) -> [String] {
        rows(of: blocks).map(\.text)
    }

    static func rows(of blocks: [TextBlock]) -> [Row] {
        let lean = angle(of: blocks)
        let pieces = blocks.map { Piece(text: $0.text, frame: $0.frame(turnedBackBy: lean)) }
        guard let gutter = gutter(in: pieces.map(\.frame)) else { return rows(in: pieces) }
        return rows(in: pieces.filter { $0.frame.midX < gutter }) + rows(in: pieces.filter { $0.frame.midX >= gutter })
    }

    /// One printed line. Its blocks are left to right: Vision can split a line at a wide gap.
    struct Row {
        fileprivate(set) var pieces: [Piece]

        var text: String { pieces.map(\.text).joined(separator: " ") }
        var bottom: CGFloat { pieces.map(\.frame.maxY).max() ?? 0 }
    }

    struct Piece {
        let text: String
        let frame: CGRect
    }

    // MARK: Steps

    /// How far the page leans: the middle angle of its longer lines. Without this, the short last
    /// line of a paragraph on a tilted page can sort above the line before it.
    private static func angle(of blocks: [TextBlock]) -> CGFloat {
        let longer = blocks.sorted { $0.width > $1.width }.prefix((blocks.count + 1) / 2)
        let angles = longer.map(\.angle).sorted()
        return angles.isEmpty ? 0 : angles[angles.count / 2]
    }

    /// Where a two-page spread folds, or nil for a single page. The fold is an upright strip near
    /// the middle that almost no line crosses, with lines side by side on both sides of it.
    private static func gutter(in frames: [CGRect]) -> CGFloat? {
        guard let left = frames.map(\.minX).min(), let right = frames.map(\.maxX).max(), right > left else {
            return nil
        }
        let steps = 60
        let candidates = (0...steps).map { left + (right - left) * (0.35 + 0.3 * CGFloat($0) / CGFloat(steps)) }
        let crossings = candidates.map { x in frames.count { $0.minX < x && $0.maxX > x } }
        guard let fewest = crossings.min(), fewest * 20 <= frames.count else { return nil }

        // The middle of the widest strip with the fewest crossings.
        var widest = 0..<0
        var start = 0
        for index in 0...candidates.count where index == candidates.count || crossings[index] != fewest {
            if index - start > widest.count { widest = start..<index }
            start = index + 1
        }
        let gutter = (candidates[widest.lowerBound] + candidates[widest.upperBound - 1]) / 2

        let leftPage = frames.filter { $0.midX < gutter }
        let rightPage = frames.filter { $0.midX >= gutter }
        guard leftPage.count >= 3, rightPage.count >= 3 else { return nil }
        let (a, b) = (verticalRange(of: leftPage), verticalRange(of: rightPage))
        let shared = min(a.upperBound, b.upperBound) - max(a.lowerBound, b.lowerBound)
        let shorter = min(a.upperBound - a.lowerBound, b.upperBound - b.lowerBound)
        return shared > shorter / 2 ? gutter : nil
    }

    private static func verticalRange(of frames: [CGRect]) -> ClosedRange<CGFloat> {
        let top = frames.map(\.minY).min() ?? 0
        return top...max(top, frames.map(\.maxY).max() ?? 0)
    }

    private static func rows(in pieces: [Piece]) -> [Row] {
        var rows: [Row] = []
        for piece in pieces.sorted(by: { $0.frame.midY < $1.frame.midY }) {
            if let last = rows.indices.last, rows[last].pieces.allSatisfy({ isBeside($0.frame, piece.frame) }) {
                rows[last].pieces.append(piece)
            } else {
                rows.append(Row(pieces: [piece]))
            }
        }
        for index in rows.indices {
            rows[index].pieces.sort { $0.frame.minX < $1.frame.minX }
        }
        return rows
    }

    /// Whether two blocks are parts of one printed line: level with each other and not overlapping.
    private static func isBeside(_ a: CGRect, _ b: CGRect) -> Bool {
        let shared = min(a.maxY, b.maxY) - max(a.minY, b.minY)
        let apart = max(a.minX, b.minX) - min(a.maxX, b.maxX)
        let shorter = min(a.height, b.height)
        return shared > shorter / 2 && apart > -shorter / 2
    }
}
