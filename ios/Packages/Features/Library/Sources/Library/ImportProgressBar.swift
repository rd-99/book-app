import DesignSystem
import SwiftUI

/// Floats over the Library while a file is uploaded and read.
struct ImportProgressBar: View {
    let fileName: String
    let cancel: () -> Void

    var body: some View {
        HStack(spacing: Spacing.medium) {
            ProgressView()
                .accessibilityHidden(true)
            Text("Importing \(fileName)")
                .font(.subheadline)
                .lineLimit(2)
                .truncationMode(.middle)
                .frame(maxWidth: .infinity, alignment: .leading)
            Button("Cancel", role: .cancel, action: cancel)
                .font(.subheadline.weight(.semibold))
                .frame(minHeight: Spacing.minimumTapTarget)
                .accessibilityLabel("Cancel import")
        }
        .padding(.horizontal, Spacing.large)
        .padding(.vertical, Spacing.xSmall)
        .glassEffect(in: .rect(cornerRadius: Radius.large))
        .padding(.horizontal, Spacing.large)
        .padding(.bottom, Spacing.small)
        // Any larger and the bar would cover the books it floats over.
        .dynamicTypeSize(...DynamicTypeSize.accessibility1)
    }
}

#Preview("Import bar") {
    ImportProgressBar(fileName: "Emma.epub") {}
}

#Preview("Import bar, dark, AX5") {
    ImportProgressBar(fileName: "The Strange Case of Dr Jekyll and Mr Hyde.epub") {}
        .preferredColorScheme(.dark)
        .dynamicTypeSize(.accessibility5)
}
