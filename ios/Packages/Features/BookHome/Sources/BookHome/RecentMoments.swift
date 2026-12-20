import Core
import DesignSystem
import ImageLoading
import Store
import SwiftData
import SwiftUI

/// The reader's latest images from this book, newest first, and the way to all of them.
struct RecentMoments: View {
    let bookID: BookID
    let isStarted: Bool

    @Query private var moments: [SavedMoment]
    @Environment(\.dynamicTypeSize) private var typeSize
    @ScaledMetric private var cardWidth: CGFloat = 130

    init(bookID: BookID, isStarted: Bool) {
        self.bookID = bookID
        self.isStarted = isStarted
        let id = bookID.rawValue
        var latest = FetchDescriptor<SavedMoment>(
            predicate: #Predicate { $0.bookID == id }, sortBy: [SortDescriptor(\.lastDrawnAt, order: .reverse)])
        latest.fetchLimit = 8
        _moments = Query(latest)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: Spacing.medium) {
            heading {
                Text("Recent Moments")
                    .font(.headline)
                    .accessibilityAddTraits(.isHeader)
                    .frame(maxWidth: .infinity, alignment: .leading)
                if !moments.isEmpty {
                    NavigationLink("See All", value: Route.moments(bookID))
                        .accessibilityLabel("See all Moments")
                        .accessibilityIdentifier("see-all-moments")
                }
            }
            if moments.isEmpty { explanation } else { cards }
        }
    }

    /// Side by side, or one above the other at the largest text sizes.
    private var heading: AnyLayout {
        typeSize.isAccessibilitySize
            ? AnyLayout(VStackLayout(alignment: .leading, spacing: Spacing.small))
            : AnyLayout(HStackLayout(alignment: .firstTextBaseline))
    }

    private var cards: some View {
        ScrollView(.horizontal) {
            LazyHStack(alignment: .top, spacing: Spacing.medium) {
                ForEach(moments) { moment in
                    NavigationLink(value: Route.moment(moment.shownRender)) {
                        MomentCard(moment.label, description: moment.label, isFavorite: moment.isFavorite) {
                            LoadedImage(url: moment.shownImageURL, description: moment.label, isThumbnail: true)
                        }
                        .frame(width: min(cardWidth, Self.largestCardWidth))
                    }
                    .buttonStyle(.plain)
                    .accessibilityIdentifier("recent-\(moment.seq)")
                }
            }
        }
        .scrollIndicators(.hidden)
        // The row runs to the edges of the screen, past the page's margins.
        .scrollClipDisabled()
    }

    private var explanation: some View {
        Text(
            isStarted
                ? "No Moments yet. Capture a page to see what it looks like."
                : "Start reading, then capture a page to see what it looks like."
        )
        .font(.subheadline)
        .foregroundStyle(.secondary)
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(Spacing.large)
        .background(.fill.quaternary, in: .rect(cornerRadius: Radius.medium))
    }

    private static let largestCardWidth: CGFloat = 240
}
