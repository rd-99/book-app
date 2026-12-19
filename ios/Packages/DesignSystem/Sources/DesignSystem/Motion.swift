import SwiftUI

/// How things move. Each is a spring, or a short fade when the reader has turned on Reduce Motion.
nonisolated public enum Motion: CaseIterable, Sendable {
    /// Most changes: a row appearing, a step finishing.
    case standard
    /// Small, quick feedback: a chip being selected.
    case snappy
    /// Larger moves that shouldn't draw attention: a sheet's content settling.
    case gentle

    /// The animation to use, given the reader's Reduce Motion setting.
    public func animation(reduceMotion: Bool) -> Animation {
        guard !reduceMotion else { return Self.reducedAnimation }
        return switch self {
        case .standard: .smooth(duration: 0.35)
        case .snappy: .snappy(duration: 0.25)
        case .gentle: .smooth(duration: 0.5, extraBounce: 0.05)
        }
    }

    /// A transition that becomes a plain fade under Reduce Motion.
    public static func transition(_ transition: AnyTransition, reduceMotion: Bool) -> AnyTransition {
        reduceMotion ? .opacity : transition
    }

    static let reducedAnimation = Animation.easeInOut(duration: 0.2)
}

extension View {
    /// Animates changes to `value` with `motion`, as a fade under Reduce Motion.
    public func animation(_ motion: Motion, value: some Equatable) -> some View {
        modifier(MotionModifier(motion: motion, value: value))
    }
}

private struct MotionModifier<Value: Equatable>: ViewModifier {
    let motion: Motion
    let value: Value
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    func body(content: Content) -> some View {
        content.animation(motion.animation(reduceMotion: reduceMotion), value: value)
    }
}
