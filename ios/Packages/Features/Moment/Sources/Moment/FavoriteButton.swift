import Core
import Store
import SwiftData
import SwiftUI

/// Makes the Moment a favorite, or not any more. There's nothing to mark until it has an image.
struct FavoriteButton: View {
    @Query private var moments: [SavedMoment]
    @Environment(\.localStore) private var store

    /// - Parameter momentID: Nil until it's known.
    init(momentID: MomentID?) {
        let id = momentID?.rawValue ?? ""
        _moments = Query(filter: #Predicate { $0.id == id })
    }

    var body: some View {
        let isFavorite = moments.first?.isFavorite ?? false
        Button(
            isFavorite ? "Remove from Favorites" : "Add to Favorites", systemImage: isFavorite ? "heart.fill" : "heart"
        ) {
            guard let moment = moments.first else { return }
            Task { try? await store.apply(.favorite(moment.momentID, !moment.isFavorite)) }
        }
        .contentTransition(.symbolEffect(.replace))
        .disabled(moments.isEmpty)
        .sensoryFeedback(.selection, trigger: isFavorite)
        .accessibilityIdentifier("favorite")
    }
}
