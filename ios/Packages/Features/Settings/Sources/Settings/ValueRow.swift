import SwiftUI

/// A form row that says what's chosen, and opens a way to change it.
struct ValueRow: View {
    let title: String
    let value: String
    let change: () -> Void

    init(_ title: String, value: String, change: @escaping () -> Void) {
        self.title = title
        self.value = value
        self.change = change
    }

    var body: some View {
        Button(action: change) {
            HStack {
                LabeledContent {
                    Text(value).foregroundStyle(.secondary)
                } label: {
                    Text(title)
                }
                // The whole width even when the value goes under the title, to keep the arrow at the end.
                .frame(maxWidth: .infinity, alignment: .leading)
                Image(systemName: "chevron.forward")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(.tertiary)
            }
            .contentShape(.rect)
        }
        .foregroundStyle(Color.primary)
        .accessibilityLabel(title)
        .accessibilityValue(value)
        .accessibilityHint("Opens the choices")
    }
}
