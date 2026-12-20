public struct ArtStyle: Identifiable, Hashable, Sendable {
    public let id: StyleID
    public let name: String

    public init(id: StyleID, name: String) {
        self.id = id
        self.name = name
    }
}

extension ArtStyle {
    /// What's used until the reader picks one.
    public static let standard = presets[0]

    /// The name to show for a style, or "Unknown" for one that's gone.
    public static func name(of id: StyleID) -> String {
        presets.first { $0.id == id }?.name ?? "Unknown"
    }

    /// The server's built-in styles, in its order. Written out here until the API can list them.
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
