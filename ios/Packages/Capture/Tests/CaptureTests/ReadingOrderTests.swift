import CoreGraphics
import Testing

@testable import Capture

/// The last line sent decides the reader's place, so a wrong order could show them what they
/// haven't read yet (PRODUCT.md §7).
struct ReadingOrderTests {
    /// Printed lines in a column, 30 points apart.
    private func column(_ lines: [String], x: CGFloat = 0, width: CGFloat = 400, y: CGFloat = 0) -> [TextBlock] {
        lines.enumerated().map { index, line in
            let isShort = line.count < 12
            let frame = CGRect(x: x, y: y + CGFloat(index) * 30, width: isShort ? width / 4 : width, height: 20)
            return TextBlock(text: line, frame: frame)
        }
    }

    private let left = ["the left page begins", "and it carries on", "to the bottom of it"]
    private let right = ["the right page begins", "and it carries on too", "the end."]

    @Test func linesGoTopToBottomWithTheirBreaksAndHyphens() {
        let lines = ["I have been prac-", "tising very hard", "lately."]
        #expect(PageText(blocks: column(lines).reversed()).text == "I have been prac-\ntising very hard\nlately.")
    }

    @Test func aSpreadReadsTheLeftPageThenTheRight() {
        // Interleaved, as Vision returns lines that are level with each other.
        let blocks = zip(column(left), column(right, x: 460)).flatMap { [$0, $1] }
        #expect(ReadingOrder.lines(of: blocks) == left + right)
    }

    @Test func aSpreadsRightPageComesLastEvenWhenItEndsHigher() {
        let blocks = column(left + ["and three lines more", "than the other page", "really."]) + column(right, x: 460)
        #expect(ReadingOrder.lines(of: blocks).suffix(3) == right[...])
    }

    @Test(arguments: [-8.0, -3, 3, 8])
    func aTiltedPageKeepsItsOrder(degrees: Double) {
        let lines = [
            "a full line of the page", "short.", "another full line of it", "“No.”", "“But why not, though?”", "end.",
        ]
        let turn = CGAffineTransform(rotationAngle: degrees * .pi / 180)
        let tilted = column(lines, width: 900).map {
            TextBlock(
                text: $0.text, topLeft: $0.topLeft.applying(turn), topRight: $0.topRight.applying(turn),
                bottomRight: $0.bottomRight.applying(turn), bottomLeft: $0.bottomLeft.applying(turn))
        }
        #expect(ReadingOrder.lines(of: tilted.reversed()) == lines)
    }

    @Test func aLineSplitAtAWideGapIsOneLine() {
        let split = [
            TextBlock(text: "apart", frame: CGRect(x: 300, y: 2, width: 100, height: 20)),
            TextBlock(text: "words far", frame: CGRect(x: 0, y: 0, width: 150, height: 20)),
        ]
        let blocks = split + column(["a full line below them", "and another full line"], y: 30)
        #expect(ReadingOrder.lines(of: blocks).first == "words far apart")
    }

    @Test func shortDialogueOnOnePageIsNotASpread() {
        let lines = ["“Stop.”", "“Make me.”", "“Please.”", "a full line of the page", "“No.”"]
        #expect(ReadingOrder.lines(of: column(lines)) == lines)
    }

    @Test func noTextIsNoLines() {
        #expect(ReadingOrder.lines(of: []).isEmpty)
    }

    @Test(arguments: [
        "Location 2345", "Loc 2,345 of 6,000", "Page 87 of 320", "42%", "Location 912 of 6145 15%",
        "8 mins left in chapter 42%",
    ])
    func aKindleFooterIsSplitOut(footer: String) {
        let page = PageText(blocks: column(left + [footer]))
        #expect(page.text == left.joined(separator: "\n"))
        #expect(page.footer == footer)
    }

    @Test(arguments: ["64", "Only 42% of them came back", "on page 87 of the book"])
    func otherLastLinesStayInTheText(line: String) {
        let page = PageText(blocks: column(left + [line]))
        #expect(page.text.hasSuffix(line))
        #expect(page.footer == nil)
    }
}
