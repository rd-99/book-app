import SwiftUI
import Testing

@testable import DesignSystem

@MainActor
struct ComponentTests {
    @Test func aBookRowReadsAsOneSentence() {
        let row = BookRow(title: "Good Omens", authors: ["Terry Pratchett", "Neil Gaiman"], progress: "Not started")
        #expect(row.accessibilityText == "Good Omens, by Terry Pratchett and Neil Gaiman. Not started")
    }

    @Test func aBookRowWithoutAuthorsSkipsThem() {
        let row = BookRow(title: "Beowulf", authors: [], progress: "Not started")
        #expect(row.accessibilityText == "Beowulf. Not started")
    }

    @Test func everyStepStateIsSpokenAfterItsTitle() {
        let spoken = RenderStep.samples.map(\.stateDescription)
        #expect(spoken == ["Done", "In progress", "Not started yet"])
    }

    @Test func theFloatingButtonStopsGrowingBeforeAccessibilitySizes() {
        #expect(!PrimaryActionButton.largestTextSize.isAccessibilitySize)
    }

    @Test func componentsBuild() {
        _ = BookCover(title: "Dracula").body
        _ = StyleChip("Anime", isSelected: true) {}.body
        _ = RenderStepList(steps: RenderStep.samples).body
        _ = PrimaryActionButton.capture {}.body
        _ = LoadFailedView(message: "Offline") {}.body
        _ = DesignSystemGallery().body
    }
}
