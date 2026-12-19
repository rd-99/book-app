import Core
import CoreGraphics
import Foundation
import ImageIO

/// Fetches images and keeps the decoded ones in memory. The system empties the cache when memory
/// runs low.
public actor CachingImageService: ImageService {
    public static let shared = CachingImageService()

    private let session: URLSession
    private let cache = NSCache<NSString, CGImage>()

    /// - Parameter memoryLimit: How many bytes of decoded images to keep, roughly. A render filling
    ///   an iPhone's width takes about 4 MB.
    public init(session: URLSession = .shared, memoryLimit: Int = 100_000_000) {
        self.session = session
        cache.totalCostLimit = memoryLimit
    }

    public func image(at url: URL, maxPixelSize: Int) async throws -> CGImage {
        let key = "\(maxPixelSize) \(url.absoluteString)" as NSString
        if let cached = cache.object(forKey: key) { return cached }
        let image = try await Self.decode(fetch(url), maxPixelSize: maxPixelSize)
        // Whoever asked has gone, but the work is done, so it's kept for next time.
        cache.setObject(image, forKey: key, cost: image.bytesPerRow * image.height)
        try Task.checkCancellation()
        return image
    }

    private func fetch(_ url: URL) async throws -> Data {
        do {
            let (data, response) = try await session.data(from: url)
            switch (response as? HTTPURLResponse)?.statusCode {
            case nil, 200: return data  // A file has no status.
            case 404: throw ServiceError.notFound
            default: throw ServiceError.server
            }
        } catch let error as URLError {
            switch error.code {
            case .cancelled: throw CancellationError()
            case .notConnectedToInternet, .networkConnectionLost, .dataNotAllowed: throw ServiceError.offline
            case .fileDoesNotExist: throw ServiceError.notFound
            default: throw ServiceError.server
            }
        }
    }

    /// Decodes straight to the size needed, which takes far less memory than decoding it all first.
    @concurrent private static func decode(_ file: Data, maxPixelSize: Int) async throws -> CGImage {
        try Task.checkCancellation()
        let options =
            [
                kCGImageSourceCreateThumbnailFromImageAlways: true,
                kCGImageSourceCreateThumbnailWithTransform: true,
                // Decoded here rather than when it's first drawn, which would be on the main thread.
                kCGImageSourceShouldCacheImmediately: true,
                kCGImageSourceThumbnailMaxPixelSize: maxPixelSize,
            ] as CFDictionary
        let withoutCache = [kCGImageSourceShouldCache: false] as CFDictionary
        guard let source = CGImageSourceCreateWithData(file as CFData, withoutCache),
            let image = CGImageSourceCreateThumbnailAtIndex(source, 0, options)
        else { throw ServiceError.unexpected }
        return image
    }
}
