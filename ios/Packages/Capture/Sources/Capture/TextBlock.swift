import CoreGraphics

/// A piece of text found in a picture, usually one printed line, and where it is. The corners are
/// in pixels or points with y going down, so a page held at an angle keeps its real angle.
public struct TextBlock: Equatable, Sendable {
    public let text: String
    public let topLeft: CGPoint
    public let topRight: CGPoint
    public let bottomRight: CGPoint
    public let bottomLeft: CGPoint

    public init(text: String, topLeft: CGPoint, topRight: CGPoint, bottomRight: CGPoint, bottomLeft: CGPoint) {
        self.text = text
        self.topLeft = topLeft
        self.topRight = topRight
        self.bottomRight = bottomRight
        self.bottomLeft = bottomLeft
    }

    /// Upright text in a rectangle.
    public init(text: String, frame: CGRect) {
        self.init(
            text: text,
            topLeft: CGPoint(x: frame.minX, y: frame.minY),
            topRight: CGPoint(x: frame.maxX, y: frame.minY),
            bottomRight: CGPoint(x: frame.maxX, y: frame.maxY),
            bottomLeft: CGPoint(x: frame.minX, y: frame.maxY)
        )
    }

    var width: CGFloat { hypot(topRight.x - topLeft.x, topRight.y - topLeft.y) }

    /// How far the text leans from level, in radians.
    var angle: CGFloat { atan2(topRight.y - topLeft.y, topRight.x - topLeft.x) }

    /// The upright rectangle around the text once the picture is turned back by `angle`.
    func frame(turnedBackBy angle: CGFloat) -> CGRect {
        let turn = CGAffineTransform(rotationAngle: -angle)
        let corners = [topLeft, topRight, bottomRight, bottomLeft].map { $0.applying(turn) }
        let (xs, ys) = (corners.map(\.x), corners.map(\.y))
        let (minX, minY) = (xs.min() ?? 0, ys.min() ?? 0)
        return CGRect(x: minX, y: minY, width: (xs.max() ?? 0) - minX, height: (ys.max() ?? 0) - minY)
    }
}
