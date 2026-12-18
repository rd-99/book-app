import Foundation
import Testing

@testable import DesignSystem

/// Reads the asset catalog's colours and checks they meet WCAG's 4.5:1 for normal text.
struct ColorContrastTests {
    static let minimum = 4.5

    @Test(arguments: [Appearance.light, .dark])
    func brandIsReadableBehindAWhiteLabel(appearance: Appearance) throws {
        let brand = try ColorSet.named("Brand").color(appearance)
        #expect(contrast(brand, .white) >= Self.minimum)
    }

    @Test func brandIsReadableAsTextOnTheBackground() throws {
        let brand = try ColorSet.named("Brand")
        #expect(contrast(try brand.color(.light), .white) >= Self.minimum)
        #expect(contrast(try brand.color(.dark), .black) >= Self.minimum)
    }

    @Test(arguments: CoverPalette.names)
    func coversTakeAWhiteTitle(name: String) throws {
        let cover = try ColorSet.named("Cover\(name)")
        #expect(contrast(try cover.color(.light), .white) >= Self.minimum)
        #expect(contrast(try cover.color(.dark), .white) >= Self.minimum)
    }

    @Test func coverColoursAreStableAndSpread() {
        #expect(CoverPalette.index(for: "Dracula") == CoverPalette.index(for: "dracula"))
        let titles = (1...60).map { "Book \($0)" }
        #expect(Set(titles.map(CoverPalette.index(for:))).count == CoverPalette.names.count)
    }
}

enum Appearance { case light, dark }

struct RGB {
    var red, green, blue: Double
    static let white = RGB(red: 1, green: 1, blue: 1)
    static let black = RGB(red: 0, green: 0, blue: 0)

    var luminance: Double {
        func linear(_ c: Double) -> Double { c <= 0.04045 ? c / 12.92 : pow((c + 0.055) / 1.055, 2.4) }
        return 0.2126 * linear(red) + 0.7152 * linear(green) + 0.0722 * linear(blue)
    }
}

func contrast(_ a: RGB, _ b: RGB) -> Double {
    let (light, dark) = (max(a.luminance, b.luminance), min(a.luminance, b.luminance))
    return (light + 0.05) / (dark + 0.05)
}

/// One colour set's Contents.json, read from the source tree.
struct ColorSet: Decodable {
    struct Entry: Decodable {
        struct Appearance: Decodable { let value: String }
        struct Color: Decodable { let components: [String: String] }
        let appearances: [Appearance]?
        let color: Color
    }
    let colors: [Entry]

    static func named(_ name: String) throws -> ColorSet {
        let url = URL(filePath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
            .appending(path: "Sources/DesignSystem/Colors.xcassets/\(name).colorset/Contents.json")
        return try JSONDecoder().decode(ColorSet.self, from: Data(contentsOf: url))
    }

    func color(_ appearance: DesignSystemTests.Appearance) throws -> RGB {
        let isDark = appearance == .dark
        let entry = try #require(colors.first { ($0.appearances?.first?.value == "dark") == isDark })
        func channel(_ key: String) throws -> Double {
            let text = try #require(entry.color.components[key])
            let value = try #require(text.hasPrefix("0x") ? UInt8(text.dropFirst(2), radix: 16).map(Double.init) : nil)
            return value / 255
        }
        return RGB(red: try channel("red"), green: try channel("green"), blue: try channel("blue"))
    }
}
