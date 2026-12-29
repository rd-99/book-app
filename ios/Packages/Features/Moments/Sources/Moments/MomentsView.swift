import Core
import DesignSystem
import ImageLoading
import MockBackend
import Store
import SwiftData
import SwiftUI

/// A book's Moments by chapter, in the order of the story. Put it in a `NavigationStack` that has a
/// destination for `Route`.
public struct MomentsView: View {
    @Query private var moments: [SavedMoment]
    @Environment(\.localStore) private var store
    @Environment(\.momentService) private var momentService
    @Environment(\.isOnline) private var isOnline
    @Environment(\.dynamicTypeSize) private var typeSize
    @State private var model = MomentsModel()

    private let bookID: BookID

    public init(bookID: BookID) {
        self.bookID = bookID
        let id = bookID.rawValue
        _moments = Query(filter: #Predicate { $0.bookID == id }, sort: \.seq)
    }

    public var body: some View {
        ScrollView {
            LazyVGrid(columns: columns, alignment: .leading, spacing: Spacing.large) {
                ForEach(MomentsModel.chapters(of: moments)) { chapter in
                    Section {
                        ForEach(chapter.moments) { moment in
                            MomentCell(moment: moment) {
                                Task { await model.toggleFavorite(moment, in: store) }
                            }
                        }
                    } header: {
                        Text(chapter.chapter.displayTitle)
                            .font(.bookTitle)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .padding(.top, Spacing.small)
                            .accessibilityAddTraits(.isHeader)
                    }
                }
            }
            .padding(.horizontal, Spacing.large)
            .padding(.bottom, Spacing.large)
        }
        .overlay {
            if moments.isEmpty {
                ContentUnavailableView(
                    "No Moments Yet", systemImage: "photo.stack",
                    description: Text("Capture a page to see what it looks like. Your images are kept here."))
            }
        }
        .navigationTitle("Moments")
        .navigationBarTitleDisplayMode(.inline)
        .sensoryFeedback(.selection, trigger: model.favoritesChanged)
        .task(id: isOnline) { if isOnline { await model.refresh(bookID, from: momentService, into: store) } }
    }

    /// One column at the largest text sizes, where a caption needs the width.
    private var columns: [GridItem] {
        Array(
            repeating: GridItem(.flexible(), spacing: Spacing.large, alignment: .top),
            count: typeSize.isAccessibilitySize ? 1 : 2)
    }
}

/// One Moment, which opens with all its images. Holding it down offers to make it a favorite.
private struct MomentCell: View {
    let moment: SavedMoment
    let toggleFavorite: () -> Void

    var body: some View {
        NavigationLink(value: Route.moment(moment.shownRender)) {
            MomentCard(moment.positionInChapter, description: moment.label, isFavorite: moment.isFavorite) {
                LoadedImage(url: moment.shownImageURL, description: moment.label, isThumbnail: true)
            }
        }
        .buttonStyle(.plain)
        .contextMenu {
            Button(
                moment.isFavorite ? "Remove from Favorites" : "Add to Favorites",
                systemImage: moment.isFavorite ? "heart.slash" : "heart",
                action: toggleFavorite)
        }
        .accessibilityIdentifier("moment-\(moment.seq)")
    }
}
