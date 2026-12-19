import Core
import MockBackend
import SwiftUI

/// The Library on a mock set up for one state.
private struct LibraryPreview: View {
    var configuration = MockConfiguration.instant

    var body: some View {
        NavigationStack { LibraryView() }
            .mockBackend(MockBackend(configuration: configuration))
    }
}

extension MockConfiguration {
    fileprivate static var loading: MockConfiguration { MockConfiguration(latency: .seconds(3600)) }
    fileprivate static var firstRun: MockConfiguration { MockConfiguration(latency: .zero, library: []) }
    fileprivate static var offline: MockConfiguration {
        MockConfiguration(latency: .zero, failure: .init(.books, .offline))
    }
}

#Preview("Books") {
    LibraryPreview()
}

#Preview("Books, dark") {
    LibraryPreview().preferredColorScheme(.dark)
}

#Preview("Books, AX5") {
    LibraryPreview().dynamicTypeSize(.accessibility5)
}

#Preview("Loading") {
    LibraryPreview(configuration: .loading)
}

#Preview("Loading, dark") {
    LibraryPreview(configuration: .loading).preferredColorScheme(.dark)
}

#Preview("First run") {
    LibraryPreview(configuration: .firstRun)
}

#Preview("First run, dark") {
    LibraryPreview(configuration: .firstRun).preferredColorScheme(.dark)
}

#Preview("Load failed") {
    LibraryPreview(configuration: .offline)
}

#Preview("Load failed, dark") {
    LibraryPreview(configuration: .offline).preferredColorScheme(.dark)
}
