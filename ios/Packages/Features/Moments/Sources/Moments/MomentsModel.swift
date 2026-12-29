import Core
import Observation
import Store

/// The Moments screen's actions, and how it groups what the store has.
@Observable final class MomentsModel {
    /// Goes up with each favorite added or removed, for the haptic.
    private(set) var favoritesChanged = 0

    /// Takes the server's Moments into the store, which this screen shows. If that fails, what the
    /// phone has stays.
    func refresh(_ bookID: BookID, from service: any MomentService, into store: any LocalStore) async {
        try? await store.refreshMoments(of: bookID, from: service)
    }

    func toggleFavorite(_ moment: SavedMoment, in store: any LocalStore) async {
        guard (try? await store.apply(.favorite(moment.momentID, !moment.isFavorite))) != nil else { return }
        favoritesChanged += 1
    }

    /// One chapter's Moments, for each chapter that has any.
    ///
    /// - Parameter moments: In the order of the story, which puts a chapter's next to each other.
    static func chapters(of moments: [SavedMoment]) -> [MomentChapter] {
        var chapters: [MomentChapter] = []
        for moment in moments {
            if chapters.last?.id == moment.chapter.id {
                chapters[chapters.count - 1].moments.append(moment)
            } else {
                chapters.append(MomentChapter(chapter: moment.chapter, moments: [moment]))
            }
        }
        return chapters
    }
}

struct MomentChapter: Identifiable {
    let chapter: Chapter
    var moments: [SavedMoment]

    var id: ChapterID { chapter.id }
}
