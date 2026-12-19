import Capture
import Fixtures
import Foundation
import Testing

/// Real recognition on the test pages, so this also proves Vision works where the tests run.
struct VisionCaptureServiceTests {
    @Test(
        arguments: zip(
            Fixtures.testPages, [("paper", nil), ("kindle", "Location 912 of 6145 15%"), ("spread", nil)]))
    func aTestPageIsRead(page: TestPage, expected: (file: String, footer: String?)) async throws {
        let image = try await PageImage.decode(Data(contentsOf: page.imageURL))
        let read = try await VisionCaptureService().readPage(in: image)

        let url = try #require(Bundle.module.url(forResource: expected.file, withExtension: "txt"))
        let printed = try String(contentsOf: url, encoding: .utf8)
        #expect(read.footer == expected.footer)
        #expect(lines(of: read.text) == lines(of: printed))
    }

    /// The text's lines without punctuation, which the server doesn't match on. Hyphens stay: they
    /// mark the words it has to rejoin.
    private func lines(of text: String) -> [String] {
        text.split(separator: "\n").map { $0.filter { $0.isLetter || $0.isNumber || $0 == "-" || $0 == " " } }
    }

    @Test func aDamagedImageIsRefused() async {
        await #expect(throws: CaptureError.notAnImage) {
            try await PageImage.decode(Data("not an image".utf8))
        }
    }
}
