import Core
import Fixtures
import Foundation

/// Made-up Moments spread over Dracula's chapters, for previews and `-mockMoments`.
public enum MockMoments {
    public static let bookID = Fixtures.dracula.id

    /// How many `-mockMoments` asks for, e.g. 300 to see a long timeline scroll.
    public static func count(in launchArguments: [String]) -> Int? {
        guard let index = launchArguments.firstIndex(of: "-mockMoments"), index + 1 < launchArguments.count
        else { return nil }
        return Int(launchArguments[index + 1])
    }

    public static func make(_ count: Int) -> [(render: Render, place: Place)] {
        let chapters = Fixtures.dracula.chapters
        return (0..<count).map { index in
            let chapter = chapters[index * chapters.count / count]
            let page = "\(index * 3 + 1)"
            let place = Place(
                seq: index * 10 + 1, label: "\(chapter.displayTitle) · p. \(page)", chapter: chapter, page: page)
            let request = RenderRequest(bookID: bookID, seq: place.seq, styleID: ArtStyle.standard.id)
            // The fragment makes each URL different, so each is loaded and kept on its own.
            let scene = Fixtures.sceneURLs[index % Fixtures.sceneURLs.count]
            let url = URL(string: "\(scene.absoluteString)#\(index)") ?? scene
            return (MockRenderKey(request).render(.done(imageURL: url)), place)
        }
    }
}
