import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

/// Small pictures in the folder the app shares with its extension, which can't download any itself.
public enum RenderPictures {
    /// Of the longer side. The system won't show a Live Activity with a picture larger than itself.
    public static let maxPixelSize = 288

    private static let folder = FileManager.default
        .containerURL(forSecurityApplicationGroupIdentifier: "group.app.bookapp")?
        .appending(path: "RenderPictures", directoryHint: .isDirectory)

    /// Returns the name to find it by, or nil if it couldn't be saved.
    @concurrent public static func save(_ image: CGImage) async -> String? {
        guard let folder else { return nil }
        let data = NSMutableData()
        guard let file = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil)
        else { return nil }
        CGImageDestinationAddImage(file, image, [kCGImageDestinationLossyCompressionQuality: 0.8] as CFDictionary)
        guard CGImageDestinationFinalize(file) else { return nil }
        let name = "\(UUID().uuidString).jpg"
        do {
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            try (data as Data).write(to: folder.appending(path: name), options: .atomic)
            return name
        } catch {
            return nil
        }
    }

    public static func url(of name: String) -> URL? {
        folder?.appending(path: name)
    }

    @concurrent public static func removeAll(except kept: Set<String>) async {
        guard let folder, let names = try? FileManager.default.contentsOfDirectory(atPath: folder.path()) else {
            return
        }
        for name in names where !kept.contains(name) {
            try? FileManager.default.removeItem(at: folder.appending(path: name))
        }
    }
}
