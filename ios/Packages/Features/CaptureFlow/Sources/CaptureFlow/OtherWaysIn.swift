import DesignSystem
import SwiftUI

/// The ways to say where you are without the camera, at the bottom of every Capture state.
///
/// Its text stops growing at the largest standard size, or it would cover the page. Long-pressing
/// shows it in the large content viewer.
struct OtherWaysIn: View {
    let useScreenshot: () -> Void
    let typeInstead: () -> Void

    var body: some View {
        ViewThatFits(in: .horizontal) {
            HStack(spacing: Spacing.medium) { buttons }
            VStack(spacing: Spacing.small) { buttons }
        }
        .buttonStyle(.glass)
        .dynamicTypeSize(...DynamicTypeSize.xxxLarge)
        .padding(Spacing.large)
    }

    @ViewBuilder private var buttons: some View {
        Button(action: useScreenshot) { label("Use a screenshot", systemImage: "photo.on.rectangle") }
            .accessibilityShowsLargeContentViewer()
        Button(action: typeInstead) { label("Type instead", systemImage: "keyboard") }
            .accessibilityShowsLargeContentViewer()
    }

    private func label(_ title: LocalizedStringKey, systemImage: String) -> some View {
        Label(title, systemImage: systemImage)
            .font(.callout)
            .lineLimit(1)
            .frame(minHeight: Spacing.xxLarge)
    }
}

#Preview("Other ways in") {
    OtherWaysIn {
    } typeInstead: {
    }
}

#Preview("Other ways in, dark, AX5") {
    OtherWaysIn {
    } typeInstead: {
    }
    .preferredColorScheme(.dark).dynamicTypeSize(.accessibility5)
}
