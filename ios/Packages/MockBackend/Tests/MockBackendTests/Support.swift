import Core
import Fixtures
import Foundation
import MockBackend

let dracula = Fixtures.dracula.summary
let pride = Fixtures.prideAndPrejudice.summary
let frankenstein = Fixtures.library.first { $0.book.title == "Frankenstein" }!.book
let unknownBook = BookID("bk_missing")
let anime = StyleID("st_anime")

func backend(_ change: (inout MockConfiguration) -> Void = { _ in }) -> MockBackend {
    var configuration = MockConfiguration.instant
    change(&configuration)
    return MockBackend(configuration: configuration)
}

func query(_ text: String) -> CatalogQuery { CatalogQuery(text)! }

/// Polls until the render's status is final, as a screen would.
func finish(_ render: Render, on backend: MockBackend) async throws -> Render {
    var render = render
    for _ in 0..<10 where !render.status.isFinal {
        render = try await backend.render(render.id)
    }
    return render
}
