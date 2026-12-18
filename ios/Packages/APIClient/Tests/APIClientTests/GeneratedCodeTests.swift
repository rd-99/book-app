import CryptoKit
import Foundation
import Testing
@testable import APIClient

struct GeneratedCodeTests {
    /// Reads the inputs from the checkout, which works on the Mac and in the Simulator.
    @Test func isUpToDateWithItsInputs() throws {
        // ios/Packages/APIClient/Tests/APIClientTests/<this file>, so the repo root is 6 levels up.
        var root = URL(filePath: #filePath)
        for _ in 1...6 { root.deleteLastPathComponent() }
        // The same files, in the same order, as generate-api.sh.
        let inputs = [
            "api/openapi.yaml",
            "ios/scripts/openapi_for_swift.py",
            "ios/scripts/openapi-generator-config.yaml",
            "ios/Tools/OpenAPIGenerator/Package.resolved",
        ]
        var sha = SHA256()
        for input in inputs {
            sha.update(data: try Data(contentsOf: root.appending(path: input)))
        }
        let hash = sha.finalize().map { String(format: "%02x", $0) }.joined()
        #expect(hash == inputsHash, "The generated code is out of date: run ios/scripts/generate-api.sh")
    }

    /// The generator leaves nullable fields out unless openapi_for_swift.py rewrites them.
    @Test(arguments: [("\"Pages match the 2023 Hardcover\"", "Pages match the 2023 Hardcover"), ("null", nil)])
    func nullableFieldsAreDecoded(json: String, expected: String?) async throws {
        let client = Client.answering(
            #"{"books": [{"id": "bk_1", "title": "Dracula", "authors": ["Bram Stoker"], "pages": \#(json)}]}"#
        )
        let catalog = try await client.searchCatalog(query: .init(q: "dracula")).ok.body.json
        let book = try #require(catalog.books.first)
        #expect(book.pages == expected)
    }

    @Test func timestampsAreDecodedThroughTheClient() async throws {
        let client = Client.answering(
            """
            {"books": [{
              "book": {"id": "bk_1", "title": "Dracula", "authors": ["Bram Stoker"], "pages": null},
              "furthest_seq": 0, "progress_label": "Not started",
              "added_at": "2026-12-10T08:12:45Z", "updated_at": "2026-12-10T08:12:45.500000Z"
            }]}
            """
        )
        let library = try await client.listLibrary().ok.body.json
        let entry = try #require(library.books.first)
        #expect(entry.updatedAt.timeIntervalSince(entry.addedAt) == 0.5)
    }
}
