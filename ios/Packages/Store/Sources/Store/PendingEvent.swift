import Core
import Foundation
import SwiftData

/// Something only the app saw that the server doesn't have yet. Unlike a `PendingEdit`, each one
/// counts, so none takes the place of another.
@Model public final class PendingEvent {
    @Attribute(.unique) public private(set) var id: UUID
    var kind: String
    /// The Moment.
    var subject: String
    var occurredAt: Date

    init(_ event: AppEvent) {
        id = event.id
        occurredAt = event.occurredAt
        switch event.kind {
        case .momentOpenedOffline(let momentID):
            kind = Kind.momentOpenedOffline.rawValue
            subject = momentID.rawValue
        }
    }

    /// Nil for a row this version can't read.
    var event: AppEvent? {
        switch Kind(rawValue: kind) {
        case .momentOpenedOffline:
            MomentID(rawValue: subject).map { AppEvent(.momentOpenedOffline($0), id: id, occurredAt: occurredAt) }
        case nil: nil
        }
    }

    enum Kind: String {
        case momentOpenedOffline
    }
}
