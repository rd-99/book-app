/// Something the reader changed. It's kept on the phone first, so it shows at once and works
/// without a connection, and sent to the server after.
public enum ReaderEdit: Hashable, Sendable {
    /// The last paragraph read, forward or back; 0 for not started. The label is what to show until
    /// the server writes its own.
    case progress(BookID, seq: Int, label: String)
    /// The style a book's new images are drawn in, or nil for the reader's default.
    case style(BookID, StyleID?)
    case favorite(MomentID, Bool)
    /// Which of a Moment's images stands for it: the one they last looked at.
    case shownImage(MomentID, RenderID)
}
