import Core

/// What the mock had when the app last ran, as far as the app remembers.
public struct MockMemory: Sendable {
    /// Empty to start with the configuration's library.
    public var library: [LibraryBook]
    /// The reader's own styles, oldest first.
    public var styles: [ArtStyle]
    /// How many images there are already, so that the next one shows a different scene.
    public var imagesDrawn: Int
    /// The reader's Moments in every book.
    public var moments: [ServerMoment]

    public init(
        library: [LibraryBook] = [], styles: [ArtStyle] = [], imagesDrawn: Int = 0, moments: [ServerMoment] = []
    ) {
        self.library = library
        self.styles = styles
        self.imagesDrawn = imagesDrawn
        self.moments = moments
    }
}
