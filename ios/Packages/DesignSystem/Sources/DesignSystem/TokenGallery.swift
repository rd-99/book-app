import SwiftUI

/// Every token, as sections of a list, for previews and the app's debug gallery.
struct TokenSections: View {
    @State private var expanded = false

    var body: some View {
        Group {
            Section("Spacing") {
                ForEach(Spacing.scale, id: \.self) { value in
                    HStack {
                        Text("\(Int(value)) pt").monospacedDigit()
                        Rectangle().fill(.brand).frame(width: value * 4, height: Spacing.small)
                    }
                }
                Text("Minimum tap target: \(Int(Spacing.minimumTapTarget)) pt")
            }
            Section("Radius") {
                HStack(spacing: Spacing.large) {
                    ForEach([Radius.cover, Radius.small, Radius.medium, Radius.large], id: \.self) { radius in
                        RoundedRectangle(cornerRadius: radius)
                            .fill(.brand)
                            .frame(width: Spacing.minimumTapTarget, height: Spacing.minimumTapTarget)
                            .accessibilityLabel("Radius \(Int(radius)) points")
                    }
                }
            }
            Section("Motion") {
                Button(expanded ? "Collapse" : "Expand") { expanded.toggle() }
                RoundedRectangle(cornerRadius: Radius.small)
                    .fill(.brand)
                    .frame(width: expanded ? 200 : Spacing.minimumTapTarget, height: Spacing.small)
                    .animation(.standard, value: expanded)
                    .accessibilityHidden(true)
            }
            Section("Type") {
                Text("Dracula").font(.bookTitleLarge)
                Text("Pride and Prejudice").font(.bookTitle)
                Text("12. The Masquerade · p. 214").font(.bookPosition)
                Text("FRANKENSTEIN").font(.coverTitle)
            }
            Section("Colour") {
                Text("Brand as text").foregroundStyle(.brand)
                Text("White on brand")
                    .foregroundStyle(.white)
                    .padding(.horizontal, Spacing.medium)
                    .padding(.vertical, Spacing.small)
                    .background(.brand, in: .capsule)
                HStack(spacing: Spacing.small) {
                    ForEach(CoverPalette.names, id: \.self) { name in
                        RoundedRectangle(cornerRadius: Radius.cover)
                            .fill(Color("Cover\(name)", bundle: .module))
                            .frame(height: Spacing.minimumTapTarget)
                            .overlay { Text("Aa").font(.coverTitle).foregroundStyle(.white) }
                            .accessibilityLabel("Cover colour \(name)")
                    }
                }
            }
        }
    }
}

#Preview("Tokens") {
    List { TokenSections() }
}

#Preview("Tokens, dark") {
    List { TokenSections() }
        .preferredColorScheme(.dark)
}
