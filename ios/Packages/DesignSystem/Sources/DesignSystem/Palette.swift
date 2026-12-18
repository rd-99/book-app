import SwiftUI

extension ShapeStyle where Self == Color {
    /// The app's colour, for tints, selected states and prominent buttons. Readable as text on the
    /// background and behind a white label, in light and dark.
    public static var brand: Color { Color("Brand", bundle: .module) }
}

/// The colours a drawn cover can have. Each takes a white title, in light and dark.
public enum CoverPalette {
    nonisolated static let names = ["Plum", "Forest", "Ink", "Rust", "Teal", "Mustard"]

    public static var colors: [Color] { names.map { Color("Cover\($0)", bundle: .module) } }

    /// The same colour for the same title, on every launch and every device.
    public static func color(for title: String) -> Color {
        Color("Cover\(names[index(for: title)])", bundle: .module)
    }

    /// A stable hash (FNV-1a), since Swift's `hashValue` changes from launch to launch.
    nonisolated static func index(for title: String) -> Int {
        var hash: UInt64 = 0xcbf2_9ce4_8422_2325
        for byte in title.lowercased().utf8 {
            hash = (hash ^ UInt64(byte)) &* 0x100_0000_01b3
        }
        return Int(hash % UInt64(names.count))
    }
}
