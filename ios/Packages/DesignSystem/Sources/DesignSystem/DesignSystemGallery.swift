import SwiftUI

/// Every token and component on one screen. The app shows it in debug builds when launched with
/// `-designSystemGallery`, so it can be checked in the Simulator in light, dark and at large text.
public struct DesignSystemGallery: View {
    public init() {}

    public var body: some View {
        NavigationStack {
            TokenGallery()
                .navigationTitle("Design system")
        }
        .tint(.brand)
    }
}
