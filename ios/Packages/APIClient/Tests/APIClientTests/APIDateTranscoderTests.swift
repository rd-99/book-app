import Foundation
import Testing
@testable import APIClient

struct APIDateTranscoderTests {
    /// 2026-12-10T08:12:45Z
    private static let wholeSecond = 1_796_890_365.0

    @Test(arguments: [
        ("2026-12-10T08:12:45.123456Z", 0.123456),
        ("2026-12-10T08:12:45.120000Z", 0.12),
        ("2026-12-10T08:12:45Z", 0),
        ("2026-12-10T13:42:45.000005+05:30", 0.000005),
    ])
    func decodesTheServersTimestamps(text: String, fraction: Double) throws {
        let date = try APIDateTranscoder().decode(text)
        #expect(abs(date.timeIntervalSince1970 - (Self.wholeSecond + fraction)) < 0.000_001)
    }

    @Test(arguments: ["", "yesterday", "2026-12-10"])
    func refusesAnythingElse(text: String) {
        #expect(throws: CocoaError.self) {
            try APIDateTranscoder().decode(text)
        }
    }

    @Test func decodesWhatItEncodes() throws {
        let date = Date(timeIntervalSince1970: Self.wholeSecond + 0.5)
        let text = try APIDateTranscoder().encode(date)
        #expect(try APIDateTranscoder().decode(text) == date)
    }
}
