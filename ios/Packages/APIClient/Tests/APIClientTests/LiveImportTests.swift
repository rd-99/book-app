import Core
import Foundation
import Testing

@testable import APIClient
@testable import Fixtures

/// Importing the reader's own EPUB: what's sent, and what each answer means.
struct LiveImportTests {
    /// Not text, so a byte changed on the way would show.
    private static let epub = Data([0x50, 0x4B, 0x03, 0x04, 0x00, 0xFF, 0x0D, 0x0A, 0x2D, 0x2D, 0xC3, 0x28])

    /// Runs `body` with a file that's there only until it ends.
    private static func withFile(
        named name: String = "Büch – 1.epub", _ body: (URL) async throws -> Void
    ) async throws {
        let folder = URL.temporaryDirectory.appending(path: UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let file = folder.appending(path: name)
        try epub.write(to: file)
        try await body(file)
    }

    private static func recorded(_ status: Int, _ file: FixtureFile) -> StubServer.Answer {
        .reply(status, String(decoding: file.json, as: UTF8.self))
    }

    /// 201 for a new book, 200 for one the reader or the shelf already has.
    @Test(arguments: [201, 200])
    func anImportGivesTheBook(status: Int) async throws {
        let server = StubServer(Self.recorded(status, .bookImported))
        try await Self.withFile { file in
            let book = try await server.backend().importBook(from: file)
            #expect(book == BookID("bk_1bzzqgwy91"))
        }
    }

    /// The server refuses a part without a filename as not an EPUB.
    @Test func theFileIsSentAsItIs() async throws {
        let server = StubServer(Self.recorded(201, .bookImported))
        try await Self.withFile { _ = try await server.backend().importBook(from: $0) }

        let request = try #require(server.requests.first)
        #expect(server.requests.count == 1)
        #expect(request.httpMethod == "POST")
        #expect(request.url?.path() == "/v1/books")
        let type = try #require(request.value(forHTTPHeaderField: "Content-Type"))
        let boundary = try #require(type.split(separator: "boundary=").last)
        #expect(type.hasPrefix("multipart/form-data;"))

        let sent = try #require(server.sent.first)
        let headersEnd = try #require(sent.firstRange(of: Data("\r\n\r\n".utf8)))
        let headers = String(decoding: sent[..<headersEnd.lowerBound], as: UTF8.self)
        #expect(headers.contains(#"name="file""#))
        #expect(headers.contains(#"filename="book.epub""#))
        let rest = sent[headersEnd.upperBound...]
        #expect(rest.starts(with: Self.epub + Data("\r\n--\(boundary)--".utf8)))
    }

    @Test(arguments: [
        ("not_epub", ImportRefusal.notEPUB), ("too_large", .tooLarge), ("encrypted", .encrypted),
        ("unreadable", .unreadable),
    ])
    func aRefusalSaysWhy(reason: String, expected: ImportRefusal) async throws {
        let server = StubServer(.reply(422, #"{"reason":"\#(reason)","detail":"Refused."}"#))
        try await Self.withFile { file in
            await #expect(throws: ServiceError.importRefused(expected)) {
                try await server.backend().importBook(from: file)
            }
        }
    }

    @Test func aRecordedRefusalSaysWhy() async throws {
        let server = StubServer(Self.recorded(422, .importRefused))
        try await Self.withFile { file in
            await #expect(throws: ServiceError.importRefused(.encrypted)) {
                try await server.backend().importBook(from: file)
            }
        }
    }

    /// One byte over the limit is refused on the phone, and exactly the limit isn't.
    @Test(arguments: [(1, 0), (0, 1)])
    func aFileThatIsTooLargeIsntSent(extraBytes: Int, requests: Int) async throws {
        let server = StubServer(.reply(422, #"{"reason":"too_large","detail":"Refused."}"#))
        try await Self.withFile { file in
            let handle = try FileHandle(forWritingTo: file)
            try handle.truncate(atOffset: UInt64(50 * 1024 * 1024 + extraBytes))
            try handle.close()
            await #expect(throws: ServiceError.importRefused(.tooLarge)) {
                try await server.backend().importBook(from: file)
            }
        }
        #expect(server.requests.count == requests)
    }

    /// Asking again is up to the reader.
    @Test(arguments: [StubServer.Answer.reply(503), .failure(.networkConnectionLost), .failure(.timedOut)])
    func anImportIsSentOnlyOnce(answer: StubServer.Answer) async throws {
        let server = StubServer(answer)
        try await Self.withFile { file in
            await #expect(throws: ServiceError.server) { try await server.backend().importBook(from: file) }
        }
        #expect(server.requests.count == 1)
    }

    @Test(.timeLimit(.minutes(1)))
    func cancellingStopsTheUpload() async throws {
        let server = StubServer(.silence)
        let backend = try server.backend()
        try await Self.withFile { file in
            let task = Task { try await backend.importBook(from: file) }
            while server.requests.isEmpty { try await Task.sleep(for: .milliseconds(5)) }
            task.cancel()
            await #expect(throws: CancellationError.self) { try await task.value }
        }
        while server.cancellations == 0 { try await Task.sleep(for: .milliseconds(5)) }
        #expect(server.requests.count == 1)
    }
}
