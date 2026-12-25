public struct ArtStyle: Identifiable, Hashable, Sendable {
    public let id: StyleID
    public let name: String
    /// What the reader wrote, for a style of their own. Nil for a built-in one.
    public let description: String?

    public init(id: StyleID, name: String, description: String? = nil) {
        self.id = id
        self.name = name
        self.description = description
    }
}

extension ArtStyle {
    /// What's used until the reader picks one.
    public static let standard = presets[0]

    /// The name to show for a style, or "Unknown" for one that's gone.
    ///
    /// - Parameter custom: The reader's own styles.
    public static func name(of id: StyleID, withCustom custom: [ArtStyle]) -> String {
        (presets + custom).first { $0.id == id }?.name ?? "Unknown"
    }

    /// The server's built-in styles, in its order. Written out here so they show, with their bundled
    /// pictures, before the server has answered. A test compares them with its list.
    public static let presets: [ArtStyle] = [
        ArtStyle(id: StyleID("st_romance_cover"), name: "Romance cover"),
        ArtStyle(id: StyleID("st_anime"), name: "Anime"),
        ArtStyle(id: StyleID("st_watercolor"), name: "Watercolor"),
        ArtStyle(id: StyleID("st_oil_painting"), name: "Oil painting"),
        ArtStyle(id: StyleID("st_cinematic"), name: "Cinematic"),
        ArtStyle(id: StyleID("st_comic_ink"), name: "Comic / ink"),
        ArtStyle(id: StyleID("st_dark_fantasy"), name: "Dark fantasy"),
        ArtStyle(id: StyleID("st_cozy_storybook"), name: "Cozy storybook"),
    ]
}
