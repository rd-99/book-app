import SwiftUI

/// The screen's main action, floating over the content: the Capture button on Book home.
///
/// Its text stops growing at the largest standard size, or at accessibility sizes it would be
/// two lines tall and cover the content. Long-pressing shows it in the large content viewer.
public struct PrimaryActionButton: View {
    let title: String
    let systemImage: String
    let action: () -> Void

    public init(_ title: String, systemImage: String, action: @escaping () -> Void) {
        self.title = title
        self.systemImage = systemImage
        self.action = action
    }

    /// The Capture button: opens the scanner for the current book.
    public static func capture(action: @escaping () -> Void) -> PrimaryActionButton {
        PrimaryActionButton("Capture page", systemImage: "camera.viewfinder", action: action)
    }

    public var body: some View {
        Button(action: action) {
            Label(title, systemImage: systemImage)
                .font(.headline)
                .lineLimit(1)
                .frame(minHeight: Spacing.minimumTapTarget)
                .padding(.horizontal, Spacing.small)
        }
        .buttonStyle(.glassProminent)
        .controlSize(.large)
        .dynamicTypeSize(...Self.largestTextSize)
        .accessibilityShowsLargeContentViewer()
    }

    static let largestTextSize = DynamicTypeSize.xxxLarge
}

#Preview("Capture") {
    List(1..<20) { Text("Row \($0)") }
        .safeAreaInset(edge: .bottom) { PrimaryActionButton.capture {} }
}

#Preview("Capture, dark, AX5") {
    List(1..<20) { Text("Row \($0)") }
        .safeAreaInset(edge: .bottom) { PrimaryActionButton.capture {} }
        .preferredColorScheme(.dark)
        .dynamicTypeSize(.accessibility5)
}
