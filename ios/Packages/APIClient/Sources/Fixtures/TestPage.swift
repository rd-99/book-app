import Foundation

/// A bundled picture of a book's page.
public struct TestPage: Identifiable, Hashable, Sendable {
    public let name: String
    public let imageURL: URL

    init(name: String, file: String) {
        self.name = name
        imageURL = Bundle.module.requiredURL(file, "jpg")
    }

    public var id: URL { imageURL }
}
