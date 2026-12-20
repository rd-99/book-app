import Core
import Fixtures
import MockBackend
import Store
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
        .store(.inMemory())
    }
}

/// A Moment opened from the timeline, with two images kept on the phone.
private struct SavedMomentPreview: View {
    var connection = MockConnection.online
    @State private var opened: RenderID?
    private let store = SwiftDataStore.inMemory()

    var body: some View {
        NavigationStack {
            if let opened { MomentView(.existing(opened)) }
        }
        .mockBackend(MockBackend(configuration: MockConfiguration(connection: connection)))
        .store(store)
        .task {
            guard let moment = MockMoments.make(1).first else { return }
            let second = try? await MockBackend(configuration: .instant).regenerate(moment.render.id)
            try? await store.save(moment.render, at: moment.place)
            if let second { try? await store.save(second.with(moment.render.status), at: moment.place) }
            opened = moment.render.id
        }
    }
}

/// Three takes, and a first one in another style. With a Tweak, the last take has it.
private struct TakesPreview: View {
    var tweak: Tweak?
    @State private var model: MomentModel?

    private let backend = MockBackend(configuration: .instant)
    private let store = SwiftDataStore.inMemory()

    var body: some View {
        NavigationStack {
            if let model { MomentScreen(model: model) }
        }
        .mockBackend(backend)
        .store(store)
        .task {
            guard case .exact(let place) = Fixtures.locatedExactly else { return }
            let anime = ArtStyle.presets[1].id
            let model = MomentModel(.new(Fixtures.dracula.id, place), defaultStyle: ArtStyle.standard.id)
            await model.follow(with: backend, keepingIn: store)
            model.switchStyle(to: anime)
            await model.follow(with: backend, keepingIn: store)
            for _ in 0..<2 {
                model.regenerate()
                await model.follow(with: backend, keepingIn: store)
            }
            if let tweak {
                model.change(with: tweak)
                await model.follow(with: backend, keepingIn: store)
            }
            self.model = model
        }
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

#Preview("Kept on the phone") {
    SavedMomentPreview()
}

#Preview("Kept on the phone, dark") {
    SavedMomentPreview().preferredColorScheme(.dark)
}

#Preview("Kept on the phone, no connection") {
    SavedMomentPreview(connection: .offline)
}

#Preview("Three takes") {
    TakesPreview()
}

#Preview("Three takes, dark") {
    TakesPreview().preferredColorScheme(.dark)
}

#Preview("Three takes, AX5") {
    TakesPreview().dynamicTypeSize(.accessibility5)
}

#Preview("With a tweak") {
    TakesPreview(tweak: QuickTweak.night.tweak)
}

#Preview("With a tweak, dark") {
    TakesPreview(tweak: QuickTweak.night.tweak).preferredColorScheme(.dark)
}

#Preview("With a tweak, AX5") {
    TakesPreview(tweak: QuickTweak.night.tweak).dynamicTypeSize(.accessibility5)
}
