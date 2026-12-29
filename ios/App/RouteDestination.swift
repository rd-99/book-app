import BookHome
import CaptureFlow
import Core
import Moment
import Moments
import Settings
import SwiftUI

/// The screen a `Route` leads to. The only place that knows every feature.
struct RouteDestination: View {
    let route: Route
    /// How often Capture was opened from outside the app. Each time starts it afresh.
    let capturesOpened: Int
    /// Pushes another screen from this one.
    let open: (Route) -> Void

    /// A link can put another book or image where one already is. Without an id of its own, the
    /// screen would keep showing the first.
    var body: some View {
        switch route {
        case .bookHome(let bookID): BookHomeView(bookID: bookID) { open(.capture(bookID)) }.id(bookID)
        case .capture(let bookID):
            CaptureFlowView(bookID: bookID) { open(.newMoment(bookID, $0)) }.id(capturesOpened)
        case .newMoment(let bookID, let place): MomentView(.new(bookID, place))
        case .moment(let renderID): MomentView(.existing(renderID)).id(renderID)
        case .moments(let bookID): MomentsView(bookID: bookID)
        case .bookSettings(let bookID): BookSettingsView(bookID: bookID)
        case .settings: SettingsView()
        }
    }
}
