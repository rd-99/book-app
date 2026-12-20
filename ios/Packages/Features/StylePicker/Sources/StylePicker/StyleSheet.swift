import Core
import DesignSystem
import Store
import SwiftUI

/// The sheet for changing a style that's already been picked. Tapping one picks it at once.
public struct StyleSheet: View {
    private let title: String
    private let selection: StyleID
    private let select: (StyleID) -> Void

    @Environment(\.dismiss) private var dismiss

    public init(_ title: String, selection: StyleID, select: @escaping (StyleID) -> Void) {
        self.title = title
        self.selection = selection
        self.select = select
    }

    public var body: some View {
        NavigationStack {
            ScrollView {
                StyleGrid(selection: selection, select: select).padding(Spacing.large)
            }
            .navigationTitle(title)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done", systemImage: "checkmark") { dismiss() }
                }
            }
        }
    }
}

#Preview("Style sheet") {
    @Previewable @State var selection = ArtStyle.standard.id
    StyleSheet("Default Style", selection: selection) { selection = $0 }.store(.inMemory())
}

#Preview("Style sheet, dark") {
    @Previewable @State var selection = ArtStyle.standard.id
    StyleSheet("Default Style", selection: selection) { selection = $0 }.store(.inMemory()).preferredColorScheme(.dark)
}
