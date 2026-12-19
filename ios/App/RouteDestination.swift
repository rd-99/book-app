import Core
import SwiftUI

/// The screen a `Route` leads to. The only place that knows every feature.
struct RouteDestination: View {
    let route: Route

    var body: some View {
        switch route {
        case .bookHome: PlaceholderScreen(title: "Book", systemImage: "book")
        case .capture: PlaceholderScreen(title: "Capture", systemImage: "camera.viewfinder")
        case .moment: PlaceholderScreen(title: "Moment", systemImage: "photo")
        case .moments: PlaceholderScreen(title: "Moments", systemImage: "photo.stack")
        case .bookSettings: PlaceholderScreen(title: "Book Settings", systemImage: "slider.horizontal.3")
        case .settings: PlaceholderScreen(title: "Settings", systemImage: "gearshape")
        }
    }
}
