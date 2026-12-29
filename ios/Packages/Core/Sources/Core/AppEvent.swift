import Foundation

/// Something only the app can see, counted to learn how it's used (PRODUCT.md §13 "Metrics"). It's
/// kept on the phone until it can be sent.
public struct AppEvent: Identifiable, Hashable, Sendable {
    /// Made when it happens and kept when it's sent again, so that it counts once.
    public let id: UUID
    public let kind: Kind
    public let occurredAt: Date

    /// IDs and positions only, never text. The server takes no others.
    public enum Kind: Hashable, Sendable {
        /// A Moment that's kept on the phone was opened without a connection.
        case momentOpenedOffline(MomentID)
    }

    public init(_ kind: Kind, id: UUID = UUID(), occurredAt: Date = .now) {
        self.id = id
        self.kind = kind
        self.occurredAt = occurredAt
    }
}
