import Core
import Foundation
import ImageLoading
import SharedWithWidgets
import Store
import UIKit

/// Follows every image being drawn to its end, whatever screen the reader is on and for as long as
/// iOS lets the app run after they leave it. The image is kept on the phone, a Live Activity shows
/// how far it is, and a reader who's away is told when it's ready.
///
/// iOS gives an app about half a minute. After that only the server can tell the reader (RUT-89).
@MainActor public final class RenderWatcher: RenderWatching {
    private let renders: any RenderService
    private let store: any LocalStore
    private let images: any ImageService
    private let settings: any SettingsStore
    private let push: any PushService
    private let activities: any LiveActivityService
    private var watched: Set<RenderID> = []

    public init(
        renders: any RenderService, store: any LocalStore, images: any ImageService, settings: any SettingsStore,
        push: any PushService, activities: any LiveActivityService
    ) {
        self.renders = renders
        self.store = store
        self.images = images
        self.settings = settings
        self.push = push
        self.activities = activities
    }

    public func watch(_ render: Render, at place: Place?) {
        guard !render.status.isFinal, watched.insert(render.id).inserted else { return }
        let time = BackgroundTime()
        Task {
            await follow(render, at: place)
            time.end()
        }
    }

    /// Clears away what's over, now that the reader can see for themselves.
    public func readerIsBack() async {
        await activities.keepOnly(watched)
    }

    /// Not the same as in the background: under the Lock Screen, the app is only inactive.
    private var isReaderAway: Bool { UIApplication.shared.applicationState != .active }

    private func follow(_ render: Render, at place: Place?) async {
        let book = try? await store.books().first { $0.id == render.bookID }?.book.title
        let subject = RenderSubject(
            renderID: render.id, link: .moment(render.id, in: render.bookID, seq: render.seq), bookTitle: book,
            placeLabel: place?.label)
        await activities.start(subject)
        let end = await end(of: render, at: place)
        watched.remove(render.id)
        guard isReaderAway else { return await activities.keepOnly(watched) }
        await activities.update(render.id, to: end)
        if case .ready = end, settings.wantsNotifications { await push.notifyReady(subject) }
        // Ending takes it out of the Dynamic Island, so the picture stays there a little first.
        try? await Task.sleep(for: Self.timeInIsland)
        await activities.finish(render.id)
    }

    /// Follows the drawing until it's over, and keeps the image if there is one.
    private func end(of render: Render, at place: Place?) async -> RenderProgress {
        do {
            for try await event in renders.events(for: render.id) {
                switch event {
                case .stage(let stage): await activities.update(render.id, to: .drawing(stage))
                case .failed: return .failed
                case .completed(let url):
                    if let place { try? await store.save(render.with(.done(imageURL: url)), at: place) }
                    return .ready(try? await images.image(at: url, maxPixelSize: RenderPictures.maxPixelSize))
                }
            }
        } catch {
            // The server may well carry on, so this isn't a failure to draw.
        }
        return .lostTouch
    }

    private static let timeInIsland = Duration.seconds(8)
}

/// Asks iOS to keep the app running for a while after the reader leaves it.
private final class BackgroundTime {
    private var id = UIBackgroundTaskIdentifier.invalid

    init() {
        id = UIApplication.shared.beginBackgroundTask(withName: "Drawing") { [weak self] in self?.end() }
    }

    /// Safe to call twice. iOS closes an app that doesn't give the time back.
    func end() {
        guard id != .invalid else { return }
        UIApplication.shared.endBackgroundTask(id)
        id = .invalid
    }
}
