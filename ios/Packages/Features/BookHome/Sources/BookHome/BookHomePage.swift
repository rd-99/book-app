import Core
import DesignSystem
import SwiftUI

/// The book, the reader's place and their recent Moments, under a floating Capture button.
struct BookHomePage: View {
    let content: BookHomeContent
    let capture: () -> Void

    @Environment(\.redactionReasons) private var redactionReasons

    var body: some View {
        ScrollView {
            VStack(spacing: Spacing.xxLarge) {
                BookHeader(content: content)
                RecentMoments(isStarted: content.isStarted)
            }
            .padding(.horizontal, Spacing.large)
            .padding(.bottom, Spacing.large)
            // While loading, VoiceOver says so instead of reading the stand-in text.
            .accessibilityElement(children: isPlaceholder ? .ignore : .contain)
            .accessibilityLabel(isPlaceholder ? "Loading the book" : "")
        }
        // An inset, so the page scrolls clear of the button at every text size.
        .safeAreaInset(edge: .bottom) {
            PrimaryActionButton.capture(action: capture)
                .accessibilityIdentifier("capture-page")
                .unredacted()
                .padding(.bottom, Spacing.small)
        }
    }

    private var isPlaceholder: Bool { redactionReasons.contains(.placeholder) }
}

/// The cover, title, authors and the reader's place.
private struct BookHeader: View {
    let content: BookHomeContent

    @ScaledMetric(relativeTo: .largeTitle) private var coverWidth: CGFloat = 150

    var body: some View {
        VStack(spacing: Spacing.small) {
            BookCover(title: content.book.title)
                .frame(width: min(coverWidth, Self.largestCoverWidth))
                .shadow(color: .black.opacity(0.2), radius: Spacing.small, y: Spacing.xSmall)
                .padding(.bottom, Spacing.small)
                // The title is right below it.
                .accessibilityHidden(true)
            Text(content.book.title)
                .font(.bookTitleLarge)
                .accessibilityAddTraits(.isHeader)
            if !content.book.authors.isEmpty {
                Text(content.book.authors, format: .list(type: .and))
                    .foregroundStyle(.secondary)
            }
            Label(content.progress, systemImage: content.isStarted ? "bookmark.fill" : "bookmark")
                .font(.bookPosition)
                .padding(.top, Spacing.xSmall)
        }
        .multilineTextAlignment(.center)
        .frame(maxWidth: .infinity)
    }

    private static let largestCoverWidth: CGFloat = 200
}

/// The reader's latest images from this book. Always empty until Moments are kept (build slice 6).
private struct RecentMoments: View {
    let isStarted: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: Spacing.medium) {
            Text("Recent Moments")
                .font(.headline)
                .accessibilityAddTraits(.isHeader)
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
    }
}
