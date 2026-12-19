import Capture
import DesignSystem
import SwiftUI

/// The camera, filling the screen, with what it's doing and the controls floating over it.
struct CaptureCameraView: View {
    let model: CaptureFlowModel

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            if model.cameraAccess == .allowed {
                PageScanner(camera: model.camera, isPaused: !model.isCameraOn, onText: model.scannerSaw)
            }
            if case .captured(let page?) = model.phase {
                Color.black.ignoresSafeArea()
                PageImageView(page)
                    .accessibilityElement()
                    .accessibilityLabel("The page you captured")
            }
        }
        .safeAreaInset(edge: .bottom) { controls }
        // The screen is black around the camera in light mode too.
        .environment(\.colorScheme, .dark)
    }

    private var controls: some View {
        VStack(spacing: Spacing.large) {
            CaptureStatus(model: model)
            ShutterButton(action: model.capture)
                .disabled(!model.isScanning)
        }
        .padding([.horizontal, .top], Spacing.large)
        .animation(.standard, value: model.submission?.id)
    }
}

/// What the scanner is doing, in a few words.
private struct CaptureStatus: View {
    let model: CaptureFlowModel

    var body: some View {
        if let text {
            HStack(spacing: Spacing.medium) {
                if model.submission != nil { ProgressView() }
                Text(text)
                    .font(.callout)
                    .multilineTextAlignment(.center)
                    .accessibilityAddTraits(.updatesFrequently)
                if model.submission != nil {
                    Button("Cancel", systemImage: "xmark.circle.fill", action: model.scanAgain)
                        .labelStyle(.iconOnly)
                        .foregroundStyle(.secondary)
                        .frame(minWidth: Spacing.minimumTapTarget, minHeight: Spacing.minimumTapTarget)
                        .contentShape(.rect)
                }
            }
            .padding(.horizontal, Spacing.large)
            .padding(.vertical, model.submission == nil ? Spacing.medium : Spacing.xxSmall)
            .glassEffect(in: .rect(cornerRadius: Radius.large))
            .transition(.opacity)
        }
    }

    private var text: String? {
        switch model.phase {
        case .scanning: "Point your phone at the page"
        case .textDetected: model.isWaitingForShutter ? "Press the button to capture this page" : "Hold still…"
        case .captured: model.submission == nil ? nil : "Finding your place…"
        case .failed: nil
        }
    }
}

/// For when the page won't hold still.
private struct ShutterButton: View {
    let action: () -> Void

    @ScaledMetric(relativeTo: .title) private var size: CGFloat = 56

    var body: some View {
        Button(action: action) {
            Label("Capture page", systemImage: "camera.fill")
                .labelStyle(.iconOnly)
                .font(.title2)
                .frame(width: min(size, Self.largest), height: min(size, Self.largest))
        }
        .buttonStyle(.glassProminent)
        .buttonBorderShape(.circle)
        .accessibilityShowsLargeContentViewer()
    }

    private static let largest: CGFloat = 72
}
