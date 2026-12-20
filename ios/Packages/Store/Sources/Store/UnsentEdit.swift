import Core
import Foundation

/// A change of the reader's to send to the server.
public struct UnsentEdit: Hashable, Sendable {
    public let edit: ReaderEdit
    /// Which change it is, if the same thing is changed again.
    public let revision: UUID
}
