import Foundation
import OpenAPIRuntime

/// Reads the server's timestamps. They have microseconds ("2026-12-10T08:12:45.123456Z"), except
/// when those happen to be zero ("2026-12-10T08:12:45Z"). The runtime's own transcoders each
/// accept only one of the two.
struct APIDateTranscoder: DateTranscoder {
    private static let fractional = Date.ISO8601FormatStyle(includingFractionalSeconds: true)
    private static let whole = Date.ISO8601FormatStyle()

    func encode(_ date: Date) throws -> String {
        date.formatted(Self.fractional)
    }

    func decode(_ string: String) throws -> Date {
        do {
            return try Self.fractional.parse(string)
        } catch {
            return try Self.whole.parse(string)
        }
    }
}

extension DateTranscoder where Self == APIDateTranscoder {
    static var api: Self { APIDateTranscoder() }
}
