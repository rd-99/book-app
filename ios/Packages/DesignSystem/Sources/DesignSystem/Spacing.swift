import CoreGraphics

/// The gaps between things, smallest to largest. Use these instead of numbers in views.
nonisolated public enum Spacing {
    public static let xxSmall: CGFloat = 2
    public static let xSmall: CGFloat = 4
    public static let small: CGFloat = 8
    public static let medium: CGFloat = 12
    public static let large: CGFloat = 16
    public static let xLarge: CGFloat = 24
    public static let xxLarge: CGFloat = 32

    /// Every tap target is at least this tall and wide (Apple's Human Interface Guidelines).
    public static let minimumTapTarget: CGFloat = 44

    /// The scale in order, for previews and tests.
    public static let scale: [CGFloat] = [xxSmall, xSmall, small, medium, large, xLarge, xxLarge]
}

/// Corner radii, smallest to largest.
nonisolated public enum Radius {
    /// A book cover's corners: a little rounded, like a printed book.
    public static let cover: CGFloat = 4
    public static let small: CGFloat = 8
    public static let medium: CGFloat = 12
    public static let large: CGFloat = 20
}
