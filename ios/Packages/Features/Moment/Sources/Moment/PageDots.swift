import DesignSystem
import SwiftUI

/// Which page of a few is showing. VoiceOver reads it as one control that turns the page.
struct PageDots: View {
    let count: Int
    /// From 0.
    let current: Int
    let turn: (Int) -> Void

    @ScaledMetric(relativeTo: .caption) private var size: CGFloat = 8

    var body: some View {
        HStack(spacing: size) {
            ForEach(0..<count, id: \.self) { page in
                Circle()
                    .fill(page == current ? AnyShapeStyle(.primary) : AnyShapeStyle(.tertiary))
                    .frame(width: size, height: size)
            }
        }
        .animation(.snappy, value: current)
        .accessibilityElement()
        .accessibilityLabel("Image")
        .accessibilityValue("\(current + 1) of \(count)")
        .accessibilityAdjustableAction { direction in
            switch direction {
            case .increment: if current + 1 < count { turn(current + 1) }
            case .decrement: if current > 0 { turn(current - 1) }
            @unknown default: break
            }
        }
    }
}
