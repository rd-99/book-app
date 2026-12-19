import APIClient
import Core
import Foundation

/// Ready-made values for previews, tests and the mock backend, read from saved API responses.
public enum Fixtures {
    /// Dracula and Frankenstein, the results of a search for "ra".
    public static let searchResults = load(.catalogSearch, APIResponse.catalog)

    /// Eight titled chapters, with page numbers.
    public static let dracula = load(.bookDracula, APIResponse.bookDetails)
    /// Five chapters, the third without a title. No page numbers.
    public static let prideAndPrejudice = load(.bookPride, APIResponse.bookDetails)

    /// Dracula and Pride and Prejudice in progress, and Frankenstein not started.
    public static let library = load(.library, APIResponse.library)

    /// One place in Dracula.
    public static let locatedExactly = load(.locateHigh, APIResponse.locateResult)
    /// Two places in Dracula that match equally well.
    public static let locatedChoices = load(.locateMedium, APIResponse.locateResult)
    /// The middle of a chapter in Pride and Prejudice: a choice of one, to confirm.
    public static let locatedByChapter = load(.locateChapter, APIResponse.locateResult)
    public static let notLocated = load(.locateLow, APIResponse.locateResult)

    public static let queuedRender = load(.renderQueued, APIResponse.render)
    public static let runningRender = load(.renderRunning, APIResponse.render)
    public static let failedRender = load(.renderFailed, APIResponse.render)
    /// Its image is a bundled one, so it shows without a server.
    public static let doneRender = load(.renderDone, APIResponse.render).showing(sceneURLs[0])

    /// Three drawn scenes the size of a real render (864 × 1152), as file URLs.
    public static let sceneURLs = ["scene-castle", "scene-sea", "scene-forest"].map {
        Bundle.module.requiredURL($0, "jpg")
    }

    /// A small picture for each of `ArtStyle.presets`: the scenes above with a filter, until the
    /// API has real ones.
    public static let stylePreviews: [StyleID: URL] = Dictionary(
        uniqueKeysWithValues: ArtStyle.presets.map { style in
            let name = style.id.rawValue.trimmingPrefix("st_").replacing("_", with: "-")
            return (style.id, Bundle.module.requiredURL("style-\(name)", "jpg"))
        })

    /// Pictures of pages from Dracula, to capture where there's no camera.
    public static let testPages = [
        TestPage(name: "Paper page", file: "page-paper"),
        TestPage(name: "Kindle screenshot", file: "page-kindle"),
        TestPage(name: "Two-page spread", file: "page-spread"),
    ]

    private static func load<Value>(_ file: FixtureFile, _ read: (Data) throws -> Value) -> Value {
        do {
            return try read(file.json)
        } catch {
            fatalError("The fixture \(file.rawValue).json doesn't match the API: \(error)")
        }
    }
}

extension Render {
    fileprivate func showing(_ imageURL: URL) -> Render {
        Render(
            id: id,
            bookID: bookID,
            seq: seq,
            styleID: styleID,
            tweak: tweak,
            variant: variant,
            status: .done(imageURL: imageURL)
        )
    }
}
