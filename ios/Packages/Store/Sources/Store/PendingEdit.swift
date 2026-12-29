import Core
import Foundation
import SwiftData

/// A change of the reader's that the server doesn't have yet. There's one for each thing that can
/// be changed, so a later change takes the place of an earlier one and only the last is sent.
@Model public final class PendingEdit {
    /// What was changed, e.g. "style bk_1".
    @Attribute(.unique) var key: String
    var kind: String
    /// The book or the Moment.
    var subject: String
    var value: String?
    var label: String?
    /// New with each change, to tell whether it changed again while it was being sent.
    public internal(set) var revision: UUID
    var madeAt: Date

    init(_ edit: ReaderEdit) {
        let fields = Fields(edit)
        key = fields.key
        kind = fields.kind.rawValue
        subject = fields.subject
        value = fields.value
        label = fields.label
        revision = UUID()
        madeAt = .now
    }

    func replace(with edit: ReaderEdit) {
        let fields = Fields(edit)
        value = fields.value
        label = fields.label
        revision = UUID()
        madeAt = .now
    }

    /// Nil for a row this version can't read.
    var edit: ReaderEdit? {
        switch Kind(rawValue: kind) {
        case .progress: value.flatMap(Int.init).map { .progress(BookID(subject), seq: $0, label: label ?? "") }
        case .style: .style(BookID(subject), value.map { StyleID($0) })
        case .favorite: MomentID(rawValue: subject).map { .favorite($0, value == "true") }
        case .shownImage:
            if let id = MomentID(rawValue: subject), let value { .shownImage(id, RenderID(value)) } else { nil }
        case nil: nil
        }
    }

    enum Kind: String {
        case progress, style, favorite, shownImage

        func key(for subject: String) -> String { "\(rawValue) \(subject)" }
    }

    /// An edit as it's stored.
    struct Fields {
        let kind: Kind
        let subject: String
        let value: String?
        var label: String?

        init(_ edit: ReaderEdit) {
            switch edit {
            case .progress(let bookID, let seq, let label):
                (kind, subject, value, self.label) = (.progress, bookID.rawValue, "\(seq)", label)
            case .style(let bookID, let styleID):
                (kind, subject, value) = (.style, bookID.rawValue, styleID?.rawValue)
            case .favorite(let momentID, let isFavorite):
                (kind, subject, value) = (.favorite, momentID.rawValue, "\(isFavorite)")
            case .shownImage(let momentID, let renderID):
                (kind, subject, value) = (.shownImage, momentID.rawValue, renderID.rawValue)
            }
        }

        var key: String { kind.key(for: subject) }
    }
}
