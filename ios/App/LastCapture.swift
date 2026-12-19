import Core
import Foundation

/// The book the reader last captured a page of, and when. Kept on the device, to choose the first
/// screen before anything has loaded.
///
/// Launch arguments override it: `-lastCapturedBook <id> -lastCapturedAt <seconds since 1970>`.
struct LastCapture {
    let bookID: BookID
    let date: Date

    private static let bookKey = "lastCapturedBook"
    private static let dateKey = "lastCapturedAt"

    static func load(from defaults: UserDefaults = .standard) -> LastCapture? {
        guard let id = defaults.string(forKey: bookKey), !id.isEmpty else { return nil }
        let date = Date(timeIntervalSince1970: defaults.double(forKey: dateKey))
        return LastCapture(bookID: BookID(id), date: date)
    }

    func save(to defaults: UserDefaults = .standard) {
        defaults.set(bookID.rawValue, forKey: Self.bookKey)
        defaults.set(date.timeIntervalSince1970, forKey: Self.dateKey)
    }

    static func forget(in defaults: UserDefaults = .standard) {
        defaults.removeObject(forKey: bookKey)
        defaults.removeObject(forKey: dateKey)
    }

    /// The screens to open with: straight to Capture for a book used in the last 7 days, with its
    /// home and the Library behind it, or else none, which is the Library (PRODUCT.md §11
    /// "Launch behavior").
    static func launchPath(after last: LastCapture?, now: Date = .now) -> [Route] {
        guard let last, now.timeIntervalSince(last.date) <= recently else { return [] }
        return [.bookHome(last.bookID), .capture(last.bookID)]
    }

    private static let recently: TimeInterval = 7 * 24 * 60 * 60
}
