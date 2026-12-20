/// Something the reader changed. It's kept on the phone first, so it shows at once.
public enum ReaderEdit: Hashable, Sendable {
    case favorite(MomentID, Bool)
    /// Which of a Moment's images stands for it: the one they last looked at.
    case shownImage(MomentID, RenderID)
}
