import Core
import Foundation
import OpenAPIRuntime

extension LiveBackend: ImportService {
    /// The largest file the server takes, unless it's set up differently.
    static let largestImport = 50 * 1024 * 1024

    /// Once the whole file has arrived the server finishes the import, even if this is cancelled or
    /// times out: the book is then in the library the next time it's loaded.
    public func importBook(from file: URL) async throws -> BookID {
        let book = try await answer { client in
            // The server only takes a part with a filename, but doesn't use it.
            let part = MultipartPart(
                payload: Operations.ImportBook.Input.Body.MultipartFormPayload.FilePayload(
                    body: try await Self.contents(of: file)),
                filename: "book.epub")
            return switch try await client.importBook(body: .multipartForm([.file(part)])) {
            case .ok(let there): try there.body.json
            case let answer: try answer.created.body.json
            }
        }
        return BookID(book.bookId)
    }

    /// Reads the file off the main actor. One that's too large is refused without reading it.
    @concurrent private static func contents(of file: URL) async throws -> HTTPBody {
        if let size = try file.resourceValues(forKeys: [.fileSizeKey]).fileSize, size > largestImport {
            throw ServiceError.importRefused(.tooLarge)
        }
        return HTTPBody(try Data(contentsOf: file))
    }
}
