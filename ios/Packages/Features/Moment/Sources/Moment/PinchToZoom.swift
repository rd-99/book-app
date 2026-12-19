import DesignSystem
import SwiftUI

extension View {
    /// Lets the reader pinch to look closer. It springs back when they let go.
    func pinchToZoom(isEnabled: Bool) -> some View {
        modifier(PinchToZoom(isEnabled: isEnabled))
    }
}

private struct PinchToZoom: ViewModifier {
    let isEnabled: Bool

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @GestureState private var pinch = Pinch()

    private struct Pinch: Equatable {
        var scale: CGFloat = 1
        /// The point between the fingers when they touched, which stays where it is.
        var anchor = UnitPoint.center
    }

    func body(content: Content) -> some View {
        content
            .scaleEffect(pinch.scale, anchor: pinch.anchor)
            .gesture(
                MagnifyGesture().updating($pinch) { value, pinch, _ in
                    pinch = Pinch(
                        scale: min(max(value.magnification, 1), Self.largestScale), anchor: value.startAnchor)
                },
                isEnabled: isEnabled
            )
            // Follows the fingers exactly, and animates only the way back.
            .animation(pinch.scale == 1 ? Motion.standard.animation(reduceMotion: reduceMotion) : nil, value: pinch)
    }

    private static let largestScale: CGFloat = 4
}
