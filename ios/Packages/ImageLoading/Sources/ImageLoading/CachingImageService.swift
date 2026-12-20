import Core
import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

/// Fetches images, and keeps their files on the phone and the decoded ones in memory. A render's
/// URL always has the same picture, so a file that's kept never goes out of date. The system
/// empties the memory cache when memory runs low.
public actor CachingImageService: ImageService {
    public static let shared = CachingImageService(files: .inCaches())

    private let files: ImageFiles
    private let download: @Sendable (URL) async throws -> Data
    private let memory = NSCache<NSString, CGImage>()

    /// - Parameters:
    ///   - memoryLimit: How many bytes of decoded images to keep, roughly. A render filling an
    ///     iPhone's width takes about 4 MB.
    ///   - download: Gets a file that isn't on the phone. Throws a `ServiceError`.
    public init(
        files: ImageFiles,
        memoryLimit: Int = 100_000_000,
        download: @escaping @Sendable (URL) async throws -> Data = CachingImageService.download
    ) {
        self.files = files
        self.download = download
        memory.totalCostLimit = memoryLimit
    }

    public func image(at url: URL, maxPixelSize: Int) async throws -> CGImage {
        let key = "\(maxPixelSize) \(url.absoluteString)" as NSString
        if let cached = memory.object(forKey: key) { return cached }
        let image =
            maxPixelSize <= ImageSize.thumbnail
            ? try await thumbnail(of: url, maxPixelSize: maxPixelSize)
            : try await original(at: url, maxPixelSize: maxPixelSize)
        // Whoever asked may have gone, but the work is done, so it's kept for next time.
        memory.setObject(image, forKey: key, cost: image.bytesPerRow * image.height)
        try Task.checkCancellation()
        return image
    }

    /// Decodes the image's small file, making it first if there isn't one, so that a long list
    /// never decodes full-size images.
    private func thumbnail(of url: URL, maxPixelSize: Int) async throws -> CGImage {
        let name = "thumbnail \(url.absoluteString)"
        if let kept = try await decode(files.data(named: name), maxPixelSize: maxPixelSize) { return kept }
        let image = try await original(at: url, maxPixelSize: ImageSize.thumbnail)
        guard let file = await Self.encode(image) else { return image }
        await files.save(file, named: name)
        return try await Self.decode(file, maxPixelSize: maxPixelSize)
    }

    private func original(at url: URL, maxPixelSize: Int) async throws -> CGImage {
        let name = url.absoluteString
        if let kept = try await decode(files.data(named: name), maxPixelSize: maxPixelSize) { return kept }
        let file = try await download(url)
        // Decoded before it's kept, so a file that isn't an image never is.
        let image = try await Self.decode(file, maxPixelSize: maxPixelSize)
        await files.save(file, named: name)
        return image
    }

    /// Nil for a file that isn't there or is damaged, to get it again.
    private func decode(_ kept: Data?, maxPixelSize: Int) async throws -> CGImage? {
        guard let kept else { return nil }
        let image = try? await Self.decode(kept, maxPixelSize: maxPixelSize)
        try Task.checkCancellation()
        return image
    }

    public static let download: @Sendable (URL) async throws -> Data = { url in
        do {
            let (data, response) = try await URLSession.shared.data(from: url)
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

    @concurrent private static func encode(_ image: CGImage) async -> Data? {
        let data = NSMutableData()
        let type = UTType.jpeg.identifier as CFString
        guard let destination = CGImageDestinationCreateWithData(data, type, 1, nil) else { return nil }
        let options = [kCGImageDestinationLossyCompressionQuality: 0.85] as CFDictionary
        CGImageDestinationAddImage(destination, image, options)
        return CGImageDestinationFinalize(destination) ? data as Data : nil
    }
}

/// Sizes in pixels, of an image's longer side.
public enum ImageSize {
    /// The largest image a list shows. Anything up to this size is made from a small file.
    public static let thumbnail = 768
}
