import Core
import Foundation

/// Reads saved API responses into Core's types, the same way the live client's are read. Package
/// access: it's here so the Fixtures target can use the mapping without seeing generated types.
package enum APIResponse {
    package static func catalog(_ json: Data) throws -> [BookSummary] {
        try decode(Components.Schemas.CatalogOut.self, from: json).books.map(BookSummary.init)
    }

    package static func bookDetails(_ json: Data) throws -> BookDetails {
        BookDetails(try decode(Components.Schemas.BookOut.self, from: json))
    }

    package static func library(_ json: Data) throws -> [LibraryBook] {
        try decode(Components.Schemas.LibraryOut.self, from: json).books.map(LibraryBook.init)
    }

    /// The built-in styles, then the reader's own.
    package static func styles(_ json: Data) throws -> [ArtStyle] {
        try decode(Components.Schemas.StylesOut.self, from: json).styles.map(ArtStyle.init)
    }

    package static func locateResult(_ json: Data) throws -> LocateResult {
        LocateResult(try decode(Components.Schemas.LocateOut.self, from: json))
    }

    package static func render(_ json: Data) throws -> Render {
        try Render(try decode(Components.Schemas.RenderOut.self, from: json))
    }

    package static func moments(_ json: Data) throws -> [ServerMoment] {
        try decode(Components.Schemas.MomentsOut.self, from: json).moments.map(ServerMoment.init)
    }

    static func decode<Response: Decodable>(_ type: Response.Type, from json: Data) throws -> Response {
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .custom { decoder in
            try APIDateTranscoder().decode(decoder.singleValueContainer().decode(String.self))
        }
        return try decoder.decode(type, from: json)
    }
}
