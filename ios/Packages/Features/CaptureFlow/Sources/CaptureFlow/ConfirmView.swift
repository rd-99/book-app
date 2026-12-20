import Core
import DesignSystem
import Fixtures
import MockBackend
import Store
import SwiftUI

/// The sheet that checks we found the right place before anything is drawn. Every label is the
/// server's.
struct ConfirmView: View {
    let model: ConfirmModel
    /// The reader confirmed this place, and it's saved.
    let confirmed: (Place) -> Void
    let scanAgain: () -> Void
    let typeInstead: () -> Void

    @Environment(\.libraryService) private var library
    @Environment(\.localStore) private var store
    @Environment(\.dynamicTypeSize) private var typeSize

    var body: some View {
        NavigationStack {
            ScrollView {
                content
                    .frame(maxWidth: .infinity)
                    .padding(Spacing.large)
            }
            .scrollBounceBehavior(.basedOnSize)
            .navigationTitle(title)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Close", systemImage: "xmark", action: scanAgain)
                }
            }
        }
        // Half the screen shows too little of the largest text.
        .presentationDetents(typeSize.isAccessibilitySize ? [.large] : [.medium, .large])
        .task(id: model.confirmation?.id) {
            if let place = await model.save(to: library, cachedIn: store) { confirmed(place) }
        }
        .onChange(of: model.problem) { _, problem in
            if let problem { AccessibilityNotification.Announcement(problem).post() }
        }
    }

    private var title: LocalizedStringKey {
        switch model.places.count {
        case 0: "No Match"
        case 1: "Is This Your Place?"
        default: "Which Is Your Place?"
        }
    }

    @ViewBuilder private var content: some View {
        if model.places.isEmpty {
            NoMatch(bookTitle: model.bookTitle, scanAgain: scanAgain, typeInstead: typeInstead)
        } else {
            VStack(spacing: Spacing.xLarge) {
                if model.places.count == 1 {
                    OnePlace(place: model.places[0], isSaving: model.confirmation != nil) {
                        model.confirm(model.places[0])
                    }
                } else {
                    PlaceChoices(places: model.places, saving: model.confirmation?.place, choose: model.confirm)
                }
                if let problem = model.problem {
                    Label("Your place wasn't saved. \(problem)", systemImage: "exclamationmark.circle.fill")
                        .font(.footnote)
                        .foregroundStyle(.red)
                }
                ViewThatFits(in: .horizontal) {
                    HStack(spacing: Spacing.xLarge) { otherWays }
                    VStack(spacing: Spacing.small) { otherWays }
                }
                .disabled(model.confirmation != nil)
            }
        }
    }

    @ViewBuilder private var otherWays: some View {
        Button("Scan again", action: scanAgain)
            .frame(minHeight: Spacing.minimumTapTarget)
        Button("Type instead", action: typeInstead)
            .frame(minHeight: Spacing.minimumTapTarget)
    }
}

/// The one place found.
private struct OnePlace: View {
    let place: Place
    let isSaving: Bool
    let confirm: () -> Void

    var body: some View {
        VStack(spacing: Spacing.xLarge) {
            Image(systemName: "book.pages")
                .font(.largeTitle)
                .foregroundStyle(.tint)
                .accessibilityHidden(true)
            Text(place.label)
                .font(.placeFound)
                .multilineTextAlignment(.center)
            Button(action: confirm) {
                Text("Confirm")
                    .font(.headline)
                    .opacity(isSaving ? 0 : 1)
                    .overlay { if isSaving { ProgressView() } }
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .controlSize(.large)
            .disabled(isSaving)
            .accessibilityLabel(isSaving ? "Saving your place" : "Confirm")
            .accessibilityIdentifier("confirm-place")
        }
        .padding(.top, Spacing.large)
    }
}

/// A few places that match about as well. Choosing one confirms it.
private struct PlaceChoices: View {
    let places: [Place]
    let saving: Place?
    let choose: (Place) -> Void

    var body: some View {
        VStack(spacing: Spacing.medium) {
            Text("This matches more than one place. Choose where you are.")
                .font(.subheadline)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.center)
            ForEach(places) { place in
                Button {
                    choose(place)
                } label: {
                    HStack(spacing: Spacing.medium) {
                        Text(place.label)
                            .font(.placeChoice)
                            .foregroundStyle(Color.primary)
                            .multilineTextAlignment(.leading)
                            .frame(maxWidth: .infinity, alignment: .leading)
                        if saving == place {
                            ProgressView()
                        } else {
                            Image(systemName: "chevron.forward")
                                .font(.footnote.bold())
                                .foregroundStyle(.secondary)
                                .accessibilityHidden(true)
                        }
                    }
                    .frame(minHeight: Spacing.xxLarge)
                }
                .buttonStyle(.bordered)
                .buttonBorderShape(.roundedRectangle(radius: Radius.medium))
                .accessibilityLabel(saving == place ? "Saving your place, \(place.label)" : place.label)
            }
            .disabled(saving != nil)
        }
    }
}

/// The page isn't in this book, or couldn't be read well enough.
private struct NoMatch: View {
    let bookTitle: String?
    let scanAgain: () -> Void
    let typeInstead: () -> Void

    var body: some View {
        ContentUnavailableView {
            Label {
                if let bookTitle {
                    Text("That doesn't look like \(Text(bookTitle).italic()).")
                } else {
                    Text("That doesn't look like this book.")
                }
            } icon: {
                Image(systemName: "questionmark.text.page")
            }
        } description: {
            Text("Try the page again, or type where you are.")
        } actions: {
            Button("Scan again", action: scanAgain)
                .buttonStyle(.borderedProminent)
            Button("Type instead", action: typeInstead)
                .frame(minHeight: Spacing.minimumTapTarget)
        }
    }
}

extension Font {
    /// The place found, the sheet's one piece of content.
    fileprivate static let placeFound = Font.system(.title2, design: .serif, weight: .semibold)
    fileprivate static let placeChoice = Font.system(.body, design: .serif)
}

/// The sheet over an empty screen.
private struct ConfirmPreview: View {
    let result: LocateResult
    var configuration = MockConfiguration.instant

    var body: some View {
        Color.clear.sheet(isPresented: .constant(true)) {
            ConfirmView(model: ConfirmModel(result, in: Fixtures.dracula.id, titled: "Dracula")) { _ in
            } scanAgain: {
            } typeInstead: {
            }
        }
        .mockBackend(MockBackend(configuration: configuration))
    }
}

#Preview("One place") {
    ConfirmPreview(result: Fixtures.locatedExactly)
}

#Preview("One place, dark") {
    ConfirmPreview(result: Fixtures.locatedExactly).preferredColorScheme(.dark)
}

#Preview("One place, AX5") {
    ConfirmPreview(result: Fixtures.locatedExactly).dynamicTypeSize(.accessibility5)
}

#Preview("Choices") {
    ConfirmPreview(result: Fixtures.locatedChoices)
}

#Preview("Choices, dark") {
    ConfirmPreview(result: Fixtures.locatedChoices).preferredColorScheme(.dark)
}

#Preview("No match") {
    ConfirmPreview(result: .notFound)
}

#Preview("No match, dark") {
    ConfirmPreview(result: .notFound).preferredColorScheme(.dark)
}

#Preview("Saving fails on Confirm") {
    ConfirmPreview(
        result: Fixtures.locatedChoices,
        configuration: MockConfiguration(latency: .zero, failure: .init(.setProgress, .offline)))
}
