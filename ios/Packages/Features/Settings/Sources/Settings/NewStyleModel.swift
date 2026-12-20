import Core
import Foundation
import Observation
import Store

/// The form for a style of the reader's own.
@Observable final class NewStyleModel: Identifiable {
    let id = UUID()
    var name = "" { didSet { if name != oldValue { problem = nil } } }
    var description = "" { didSet { if description != oldValue { problem = nil } } }

    /// Being saved now. The view runs `save` in a task with its id, so closing the form stops it.
    private(set) var submission: Submission?
    /// Why it wasn't saved.
    private(set) var problem: String?

    struct Submission: Identifiable {
        let id = UUID()
        let draft: StyleDraft
    }

    /// The style, once there's enough to save.
    var draft: StyleDraft? { StyleDraft(name: name, description: description) }

    /// What's missing or too long, if the reader has started on it.
    var advice: String? {
        let name = Self.length(of: name)
        let description = Self.length(of: description)
        let limits = StyleDraft.descriptionLength
        if name > StyleDraft.maximumNameLength {
            return "The name is \(name - StyleDraft.maximumNameLength) too long."
        }
        if description > limits.upperBound { return "The description is \(description - limits.upperBound) too long." }
        if description > 0, description < limits.lowerBound { return "Say a little more about how it looks." }
        return nil
    }

    private static func length(of text: String) -> Int {
        text.trimmingCharacters(in: .whitespacesAndNewlines).unicodeScalars.count
    }

    func submit() {
        guard submission == nil, let draft else { return }
        problem = nil
        submission = Submission(draft: draft)
    }

    /// Saves the style, if it was sent. Returns whether it did.
    func save(to service: any StyleService, cachedIn store: any LocalStore) async -> Bool {
        guard let submission else { return false }
        defer { if self.submission?.id == submission.id { self.submission = nil } }
        do {
            try await store.save(try await service.create(submission.draft))
            return !Task.isCancelled
        } catch is CancellationError {
            return false
        } catch {
            problem = error.localizedDescription
            return false
        }
    }
}
