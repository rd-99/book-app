import CryptoKit
import Foundation

/// Image files kept between launches in the caches folder, where the system may delete them when
/// the phone is full. When there are too many, the ones that haven't been used for longest go first.
public actor ImageFiles {
    private let folder: URL
    private let sizeLimit: Int
    /// How many bytes the files take. Nil until they've been counted.
    private var size: Int?

    /// - Parameter sizeLimit: How many bytes to keep. A render and its thumbnail take about 1 MB.
    public init(folder: URL, sizeLimit: Int = 500_000_000) {
        self.folder = folder
        self.sizeLimit = sizeLimit
    }

    /// The app's own.
    ///
    /// - Parameter emptied: Whether to delete what was kept before.
    public static func inCaches(emptied: Bool = false) -> ImageFiles {
        let folder = URL.cachesDirectory.appending(path: "Images", directoryHint: .isDirectory)
        if emptied { try? FileManager.default.removeItem(at: folder) }
        return ImageFiles(folder: folder)
    }

    /// The file kept under this name, which counts as using it.
    func data(named name: String) -> Data? {
        var file = location(of: name)
        guard let data = try? Data(contentsOf: file) else { return nil }
        var values = URLResourceValues()
        values.contentModificationDate = .now
        try? file.setResourceValues(values)
        return data
    }

    /// Keeps a file. Failing to isn't an error: it's downloaded again next time.
    func save(_ data: Data, named name: String) {
        let file = location(of: name)
        let replaced = (try? file.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0
        let before = size ?? files().reduce(0) { $0 + $1.size }
        do {
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            try data.write(to: file, options: .atomic)
        } catch {
            return
        }
        size = before - replaced + data.count
        makeRoom()
    }

    private func makeRoom() {
        guard var total = size, total > sizeLimit else { return }
        // A little below the limit, so that the next file doesn't start this again.
        let target = sizeLimit / 10 * 9
        for file in files().sorted(by: { $0.lastUsed < $1.lastUsed }) where total > target {
            guard (try? FileManager.default.removeItem(at: file.url)) != nil else { continue }
            total -= file.size
        }
        size = total
    }

    private struct File {
        let url: URL
        let size: Int
        let lastUsed: Date
    }

    private func files() -> [File] {
        let keys: Set<URLResourceKey> = [.fileSizeKey, .contentModificationDateKey]
        let urls = try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: Array(keys))
        return (urls ?? []).compactMap { url in
            guard let values = try? url.resourceValues(forKeys: keys) else { return nil }
            return File(url: url, size: values.fileSize ?? 0, lastUsed: values.contentModificationDate ?? .distantPast)
        }
    }

    /// Names are URLs, which are too long and have the wrong characters for a file's name.
    private func location(of name: String) -> URL {
        let hash = SHA256.hash(data: Data(name.utf8)).map { String(format: "%02x", $0) }.joined()
        return folder.appending(path: hash, directoryHint: .notDirectory)
    }
}
