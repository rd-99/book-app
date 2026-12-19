import BookHome
import CaptureFlow
import Core
import SwiftUI

/// The screen a `Route` leads to. The only place that knows every feature.
struct RouteDestination: View {
    let route: Route
    /// Pushes another screen from this one.
    let open: (Route) -> Void

    var body: some View {
        switch route {
        case .bookHome(let bookID): BookHomeView(bookID: bookID) { open(.capture(bookID)) }
        case .capture(let bookID): CaptureFlowView(bookID: bookID) { open(.newMoment(bookID, seq: $0.seq)) }
        case .newMoment, .moment: PlaceholderScreen(title: "Moment", systemImage: "photo")
        case .moments: PlaceholderScreen(title: "Moments", systemImage: "photo.stack")
        case .bookSettings: PlaceholderScreen(title: "Book Settings", systemImage: "slider.horizontal.3")
        case .settings: PlaceholderScreen(title: "Settings", systemImage: "gearshape")
        }
    }
}
