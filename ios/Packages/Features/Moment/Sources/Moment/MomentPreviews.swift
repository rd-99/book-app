import Core
import Fixtures
import MockBackend
import SwiftUI

/// The Moment screen on a mock set up for one state.
private struct MomentPreview: View {
    var configuration = MockConfiguration.instant

    var body: some View {
        NavigationStack {
            if case .exact(let place) = Fixtures.locatedExactly {
                MomentView(.new(Fixtures.dracula.id, place))
            }
        }
        .mockBackend(MockBackend(configuration: configuration))
    }
}

extension MockConfiguration {
    /// Stays at the first step.
    fileprivate static var drawing: MockConfiguration {
        MockConfiguration(latency: .zero, stageTime: .seconds(3600))
    }
    fileprivate static var failing: MockConfiguration {
        MockConfiguration(latency: .zero, renderOutcome: .failed(at: .drawing), stageTime: .zero)
    }
    fileprivate static var offline: MockConfiguration {
        MockConfiguration(latency: .zero, failure: .init(.createRender, .offline))
    }
}

#Preview("From the first step to the image") {
    MomentPreview(configuration: MockConfiguration())
}

#Preview("Drawing") {
    MomentPreview(configuration: .drawing)
}

#Preview("Drawing, dark") {
    MomentPreview(configuration: .drawing).preferredColorScheme(.dark)
}

#Preview("Drawing, AX5") {
    MomentPreview(configuration: .drawing).dynamicTypeSize(.accessibility5)
}

#Preview("Done") {
    MomentPreview()
}

#Preview("Done, dark") {
    MomentPreview().preferredColorScheme(.dark)
}

#Preview("Done, AX5") {
    MomentPreview().dynamicTypeSize(.accessibility5)
}

#Preview("Failed") {
    MomentPreview(configuration: .failing)
}

#Preview("Failed, dark") {
    MomentPreview(configuration: .failing).preferredColorScheme(.dark)
}

#Preview("Failed, AX5") {
    MomentPreview(configuration: .failing).dynamicTypeSize(.accessibility5)
}

#Preview("Offline") {
    MomentPreview(configuration: .offline)
}

#Preview("Offline, dark") {
    MomentPreview(configuration: .offline).preferredColorScheme(.dark)
}
