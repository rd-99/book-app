import Core
import Foundation
import Testing
@testable import APIClient

/// The cases the fixtures don't have: replies the server shouldn't send. See also FixturesTests.
struct ResponseMappingTests {
    private static func located(
        _ confidence: Components.Schemas.Confidence, places count: Int
    ) -> LocateResult {
        let candidates = (0..<count).map { index in
            Components.Schemas.CandidateOut(
                seq: index + 1, label: "Chapter 1", chapter: .init(id: "c1", order: 1, title: nil), page: nil
            )
        }
        return LocateResult(.init(requestId: "pr_1", confidence: confidence, candidates: candidates))
    }

    @Test(arguments: [
        (Components.Schemas.Confidence.high, 0), (.high, 2), (.medium, 0), (.low, 0), (.low, 1),
    ])
    func anUnclearLocateIsNotFound(confidence: Components.Schemas.Confidence, count: Int) {
        #expect(Self.located(confidence, places: count) == .notFound)
    }

    @Test func aDoneRenderKeepsItsImageURL() throws {
        let url = "https://img.example.com/renders/1.webp"
        let status = try RenderStatus(.done, imageURL: url)
        #expect(status == .done(imageURL: try #require(URL(string: url))))
    }

    @Test(arguments: [nil, "", "renders/1.webp", "file:///etc/hosts"])
    func aDoneRenderWithoutAUsableImageIsAnError(imageURL: String?) {
        #expect(throws: ServiceError.unexpected) {
            try RenderStatus(.done, imageURL: imageURL)
        }
    }
}
