import Foundation
import Testing

@testable import APIClient
@testable import Fixtures

/// Every fixture decodes as the API type it stands for, and has no field that type doesn't know.
struct FixtureContractTests {
    @Test(arguments: FixtureFile.allCases)
    func fieldsMatchTheAPI(file: FixtureFile) throws {
        let fixture = try JSONSerialization.jsonObject(with: file.json)
        // A misspelled field that's null would decode as nil and go unnoticed, so fill the nulls:
        // then a field the API type doesn't know is missing after the round trip.
        let filled = try JSONSerialization.data(withJSONObject: Self.fillingNulls(in: fixture))
        let roundTripped = try JSONSerialization.jsonObject(with: Self.roundTrip(filled, as: file))
        #expect(Self.fieldPaths(in: fixture) == Self.fieldPaths(in: roundTripped))
    }

    private static func roundTrip(_ json: Data, as file: FixtureFile) throws -> Data {
        switch file {
        case .catalogSearch:
            try roundTrip(json, Components.Schemas.CatalogOut.self)
        case .bookDracula, .bookPride:
            try roundTrip(json, Components.Schemas.BookOut.self)
        case .library:
            try roundTrip(json, Components.Schemas.LibraryOut.self)
        case .libraryAdded, .libraryChanged:
            try roundTrip(json, Components.Schemas.LibraryBookOut.self)
        case .styles:
            try roundTrip(json, Components.Schemas.StylesOut.self)
        case .styleCreated:
            try roundTrip(json, Components.Schemas.StyleOut.self)
        case .bookImported:
            try roundTrip(json, Components.Schemas.ImportedBookOut.self)
        case .importRefused:
            try roundTrip(json, Components.Schemas.ImportRefusedOut.self)
        case .locateHigh, .locateMedium, .locateLow, .locateChapter:
            try roundTrip(json, Components.Schemas.LocateOut.self)
        case .renderQueued, .renderRunning, .renderDone, .renderFailed:
            try roundTrip(json, Components.Schemas.RenderOut.self)
        case .moments:
            try roundTrip(json, Components.Schemas.MomentsOut.self)
        case .momentChanged:
            try roundTrip(json, Components.Schemas.MomentOut.self)
        }
    }

    private static func roundTrip<Response: Codable>(_ json: Data, _ type: Response.Type) throws -> Data {
        try JSONEncoder().encode(APIResponse.decode(type, from: json))
    }

    /// Every nullable field in the API's responses is a string.
    private static func fillingNulls(in value: Any) -> Any {
        switch value {
        case let object as [String: Any]: object.mapValues(fillingNulls)
        case let array as [Any]: array.map(fillingNulls)
        case is NSNull: "filled"
        default: value
        }
    }

    /// E.g. "books[0].book.title".
    private static func fieldPaths(in value: Any, at path: String = "") -> Set<String> {
        switch value {
        case let object as [String: Any]:
            object.reduce(into: []) { paths, field in
                let fieldPath = "\(path).\(field.key)"
                paths.insert(fieldPath)
                paths.formUnion(fieldPaths(in: field.value, at: fieldPath))
            }
        case let array as [Any]:
            array.enumerated().reduce(into: []) { paths, item in
                paths.formUnion(fieldPaths(in: item.element, at: "\(path)[\(item.offset)]"))
            }
        default: []
        }
    }
}
