import Core
import MockBackend
import SwiftUI

/// The Moment screen. A new image is drawn in the reader's default style.
public struct MomentView: View {
    private let subject: MomentSubject

    @Environment(\.settingsStore) private var settings

    public init(_ subject: MomentSubject) {
        self.subject = subject
    }

    public var body: some View {
        MomentScreen(
            model: MomentModel(subject, defaultStyle: settings.defaultStyleID ?? ArtStyle.standard.id))
    }
}
