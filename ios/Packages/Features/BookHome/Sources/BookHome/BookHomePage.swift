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
                RecentMoments(bookID: content.book.id, isStarted: content.isStarted)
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
