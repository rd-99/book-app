import SwiftUI

/// Every component and token on one screen. The app shows it in debug builds when launched with
/// `-designSystemGallery`, so it can be checked in the Simulator in light, dark and at large text.
public struct DesignSystemGallery: View {
    @State private var style = "Watercolor"
    @State private var retries = 0

    public init() {}

    public var body: some View {
        NavigationStack {
            List {
                Section("Book cover") {
                    HStack(alignment: .top, spacing: Spacing.large) {
                        ForEach(["Dracula", "Pride and Prejudice", "Frankenstein"], id: \.self) { title in
                            BookCover(title: title).frame(width: 72)
                        }
                    }
                }
                Section("Book row") {
                    BookRow(title: "Dracula", authors: ["Bram Stoker"], progress: "12. The Masquerade · p. 214")
                    BookRow(title: "Good Omens", authors: ["Terry Pratchett", "Neil Gaiman"], progress: "Not started")
                }
                Section("Style chip") {
                    ScrollView(.horizontal) {
                        HStack {
                            ForEach(["Watercolor", "Anime", "Oil painting"], id: \.self) { name in
                                StyleChip(name, isSelected: style == name) { style = name }
                            }
                        }
                    }
                    .scrollIndicators(.hidden)
                }
                Section("Render steps") {
                    RenderStepList(steps: RenderStep.samples)
                }
                Section("Load failed") {
                    LoadFailedView(message: "You're offline. Connect to the internet and try again.") {
                        retries += 1
                    }
                }
                TokenSections()
            }
            .navigationTitle("Design system")
            .safeAreaInset(edge: .bottom) {
                PrimaryActionButton.capture {}
            }
        }
        .tint(.brand)
    }
}

#Preview("Gallery") {
    DesignSystemGallery()
}

#Preview("Gallery, dark") {
    DesignSystemGallery()
        .preferredColorScheme(.dark)
}

#Preview("Gallery, AX5") {
    DesignSystemGallery()
        .dynamicTypeSize(.accessibility5)
}
