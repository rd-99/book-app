import Core

/// The Tweaks offered as chips (PRODUCT.md §9 "Tweaks").
enum QuickTweak: CaseIterable, Hashable {
    case night, rain, closer, wider, expression

    var title: String {
        switch self {
        case .night: "Night"
        case .rain: "Rain"
        case .closer: "Closer"
        case .wider: "Wider"
        case .expression: "Expression"
        }
    }

    var systemImage: String {
        switch self {
        case .night: "moon.stars"
        case .rain: "cloud.rain"
        case .closer: "plus.magnifyingglass"
        case .wider: "arrow.up.left.and.arrow.down.right"
        case .expression: "face.smiling"
        }
    }

    /// What the artist is told.
    var tweak: Tweak? {
        switch self {
        case .night: Tweak("make it night")
        case .rain: Tweak("make it rain")
        case .closer: Tweak("show it from closer")
        case .wider: Tweak("show a wider view")
        case .expression: Tweak("focus on the character's expression")
        }
    }
}
