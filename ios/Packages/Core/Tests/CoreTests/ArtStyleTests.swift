import Testing
@testable import Core

struct ArtStyleTests {
    /// The ids seeded by the backend's styles migration, in its order.
    @Test func presetsAreTheSeededStyles() {
        #expect(
            ArtStyle.presets.map(\.id.rawValue) == [
                "st_romance_cover", "st_anime", "st_watercolor", "st_oil_painting",
                "st_cinematic", "st_comic_ink", "st_dark_fantasy", "st_cozy_storybook",
            ]
        )
    }
}
