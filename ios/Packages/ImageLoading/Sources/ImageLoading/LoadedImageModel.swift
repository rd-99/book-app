import Core
import CoreGraphics
import Foundation
import Observation

/// One image being loaded for one place on screen.
@MainActor @Observable final class LoadedImageModel {
    private(set) var image: Loadable<CGImage> = .idle
    /// Goes up when the reader tries again.
    private(set) var attempt = 0
    /// The image on screen, or the last one tried.
    private var url: URL?

    /// Loads the image. The same one again, e.g. at a new size, stays on screen while it loads.
    func load(_ request: ImageRequest, from service: any ImageService) async {
        guard request.maxPixelSize > 0 else { return }
        if url != request.url || image.value == nil { image = .loading }
        url = request.url
        do {
            let loaded = try await service.image(at: request.url, maxPixelSize: request.maxPixelSize)
            try Task.checkCancellation()
            image = .loaded(loaded)
        } catch is CancellationError {
            // The view has gone, or wants another image.
        } catch {
            if image.value == nil { image = .failed(error.localizedDescription) }
        }
    }

    func tryAgain() {
        attempt += 1
    }
}

/// What to load. The view runs a load in a task with this id, so a change cancels the one before.
struct ImageRequest: Hashable {
    let url: URL
    let maxPixelSize: Int
    let attempt: Int

    /// - Parameters:
    ///   - size: The space the image fills, in points. Its pixels are rounded up to a step of 256,
    ///     so a small change of layout doesn't decode the image again.
    ///   - limit: The most pixels to load, however large the space.
    init(url: URL, filling size: CGSize, scale: CGFloat, atMost limit: Int?, attempt: Int) {
        self.url = url
        self.attempt = attempt
        let pixels = Int((max(size.width, size.height) * scale).rounded(.up))
        maxPixelSize = min((pixels + Self.step - 1) / Self.step * Self.step, limit ?? .max)
    }

    private static let step = 256
}
