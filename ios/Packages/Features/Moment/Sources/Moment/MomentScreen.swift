import Core
import DesignSystem
import ImageLoading
import MockBackend
import Store
import SwiftUI

/// The steps while an image is drawn, then the image, and more takes of it in any style.
struct MomentScreen: View {
    @Environment(\.renderService) private var renderService
    @Environment(\.localStore) private var store
    @Environment(\.imageService) private var images
    @Environment(\.renderWatcher) private var watcher
    @Environment(\.pushService) private var push
    @Environment(\.settingsStore) private var settings
    @Environment(\.connectivityService) private var connectivity
    @Environment(\.isOnline) private var isOnline
    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.dynamicTypeSize) private var typeSize
    @State private var model: MomentModel
    @FocusState private var isTweakFocused: Bool

    init(model: MomentModel) {
        _model = State(initialValue: model)
    }

    var body: some View {
        ScrollView {
            VStack(spacing: Spacing.medium) {
                TakePager(model: model) { isTweakFocused = true }
                    .id(model.styleID)
                    // Over what's below while an image is pinched larger.
                    .zIndex(1)
                if model.notificationOffer.isShown {
                    NotificationOfferCard {
                        await model.notificationOffer.accept(with: push, rememberingIn: settings)
                    } decline: {
                        model.notificationOffer.decline()
                    }
                    .padding(.horizontal, Spacing.large)
                    .transition(.opacity)
                }
                caption
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
                    .padding(.horizontal, Spacing.large)
                StyleSwitcher(selection: model.styleID, isAvailable: model.canShow, choose: model.switchStyle)
                if typeSize.isAccessibilitySize { quickTweaks(areFloating: false) }
                ReportButton(model: model)
                    .padding(.horizontal, Spacing.large)
            }
            .padding(.top, Spacing.small)
            .padding(.bottom, Spacing.large)
            .animation(.standard, value: model.notificationOffer.isShown)
        }
        .scrollDismissesKeyboard(.interactively)
        .safeAreaBar(edge: .bottom) {
            VStack(spacing: Spacing.small) {
                // The largest text would leave too little of the screen above them.
                if !typeSize.isAccessibilitySize { quickTweaks(areFloating: true) }
                TweakBar(model: model, isFocused: $isTweakFocused)
            }
        }
        // Large text showing through the field would be hard to tell from what's in it.
        .scrollEdgeEffectStyle(typeSize.isAccessibilitySize ? .hard : .automatic, for: .bottom)
        .navigationTitle("Moment")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItemGroup(placement: .primaryAction) {
                FavoriteButton(momentID: model.momentID)
                Button("Regenerate", systemImage: "arrow.clockwise", action: model.regenerate)
                    .disabled(!model.canRegenerate)
                    .accessibilityHint("Draws this image again")
            }
        }
        .onChange(of: isOnline, initial: true) { _, isOnline in model.isOnline = isOnline }
        .task { await model.countIfOpenedOffline(with: connectivity, keepingIn: store) }
        .task(id: connection) {
            model.watcher = watcher
            if connection.isOpen { await model.follow(with: renderService, keepingIn: store) }
        }
        .task(id: model.imagesShown) {
            guard model.imagesShown > 0 else { return }
            await model.notificationOffer.offer(with: push, rememberingIn: settings)
        }
        .task(id: model.renderOnScreen) { await model.rememberImageOnScreen(in: store) }
        // The first task above ends with the screen. This one isn't tied to it.
        .onDisappear {
            Task { await model.finishDrawing(with: renderService, keepingIn: store, loadingWith: images) }
        }
        .sheet(item: $model.report) { report in
            ReportView(model: report) { reportSent(report) }
        }
        .sensoryFeedback(.success, trigger: model.imagesShown)
        .onChange(of: model.takes) { old, new in announceEnd(of: old.first(where: \.isDrawing), in: new) }
    }

    private func quickTweaks(areFloating: Bool) -> some View {
        QuickTweakRow(current: model.selectedTake?.tweak, isFloating: areFloating, choose: model.change)
            .disabled(!model.canChange)
    }

    /// Where in the book it is, and the change it was drawn with.
    @ViewBuilder private var caption: some View {
        let place = model.place.map { Text($0.label).font(.bookPosition) }
        let tweak = model.selectedTake?.tweak.map { Text($0).font(.subheadline).italic() }
        switch (place, tweak) {
        case (let place?, let tweak?): Text("\(place) · \(tweak)")
        case (let only?, nil), (nil, let only?): only
        case (nil, nil): EmptyView()
        }
    }

    private func reportSent(_ report: ReportModel) {
        model.reportSent(report)
        AccessibilityNotification.Announcement("Thanks for telling us").post()
    }

    /// Open while the app is on screen. Closing it only stops listening, not the drawing.
    private var connection: Connection {
        Connection(isOpen: scenePhase != .background, take: model.drawing?.id, attempt: model.drawing?.attempt)
    }

    private struct Connection: Hashable {
        let isOpen: Bool
        let take: MomentTake.ID?
        let attempt: Int?
    }

    /// Tells VoiceOver how a drawing ended. The steps can be read in the list, so they aren't
    /// announced.
    private func announceEnd(of drawing: MomentTake?, in takes: [MomentTake]) {
        guard let drawing, let take = takes.first(where: { $0.id == drawing.id }) else { return }
        switch take.phase {
        case .drawing: break
        case .done: AccessibilityNotification.Announcement("Your image is ready").post()
        case .failed(let failure): AccessibilityNotification.Announcement(failure.title).post()
        }
    }
}
