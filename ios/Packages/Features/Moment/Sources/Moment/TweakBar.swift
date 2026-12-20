import Core
import DesignSystem
import SwiftUI

/// The field for changing the image in the reader's own words. It floats at the bottom of the
/// screen, and above the keyboard.
struct TweakBar: View {
    @Bindable var model: MomentModel
    @FocusState.Binding var isFocused: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: Spacing.xSmall) {
            if model.draftExcess > 0 {
                Text("^[\(model.draftExcess) character](inflect: true) too long")
                    .font(.footnote)
                    .foregroundStyle(.red)
            }
            HStack(spacing: Spacing.small) {
                TextField(prompt, text: $model.draft)
                    .submitLabel(.send)
                    .focused($isFocused)
                    .onSubmit(send)
                    .disabled(!model.canChange)
                    .frame(minHeight: Spacing.minimumTapTarget)
                Button("Change Image", systemImage: "arrow.up.circle.fill", action: send)
                    .labelStyle(.iconOnly)
                    .font(.title)
                    .buttonStyle(.borderless)
                    .disabled(!model.canSendDraft)
                    .frame(minWidth: Spacing.minimumTapTarget, minHeight: Spacing.minimumTapTarget)
            }
        }
        .padding(.leading, Spacing.large)
        .padding(.trailing, Spacing.xSmall)
        .padding(.vertical, Spacing.xSmall)
        .glassEffect(.regular.interactive(), in: .rect(cornerRadius: Radius.large))
        .padding(.horizontal, Spacing.large)
        .padding(.bottom, Spacing.xSmall)
    }

    private var prompt: LocalizedStringKey {
        model.isOnline ? "Change this image…" : "Connect to change this image"
    }

    private func send() {
        if model.sendDraft() {
            isFocused = false
        } else if !model.draft.isEmpty {
            // Return gives up the focus, but there's still something to fix.
            isFocused = true
        }
    }
}
