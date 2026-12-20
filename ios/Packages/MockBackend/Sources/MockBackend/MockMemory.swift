import Core

/// What the mock had when the app last ran, as far as the app remembers.
public struct MockMemory: Sendable {
    /// Empty to start with the configuration's library.
    public var library: [LibraryBook]
    /// How many images there are already, so that the next one shows a different scene.
    public var imagesDrawn: Int

    public init(library: [LibraryBook] = [], imagesDrawn: Int = 0) {
        self.library = library
        self.imagesDrawn = imagesDrawn
    }
}
