/// Every screen that can be pushed (PRODUCT.md §11 "Navigation map"). The Library is the root, so
/// it isn't here. Sheets, such as Confirm, aren't routes either: the screen under them shows them.
///
/// A feature links to a screen with `NavigationLink(value: Route.bookHome(id))` and doesn't need
/// to know which package draws it. The app's `RootView` does.
public enum Route: Hashable, Sendable {
    case bookHome(BookID)
    case capture(BookID)
    /// A new image of the moment at `seq`, the last paragraph the reader has confirmed reading.
    case newMoment(BookID, seq: Int)
    case moment(RenderID)
    case moments(BookID)
    case bookSettings(BookID)
    case settings
}
