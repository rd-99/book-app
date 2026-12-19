#if os(iOS)
    import SwiftUI
    import VisionKit

    /// The live camera, looking for text. Shows the camera's test page, if any, on a device with no
    /// scanner, such as the Simulator. Ask for camera access before showing it.
    public struct PageScanner: View {
        let camera: PageCamera
        let isPaused: Bool
        let onText: (ScannedText) -> Void

        /// - Parameter onText: Called whenever the text in view changes or moves.
        public init(camera: PageCamera, isPaused: Bool, onText: @escaping (ScannedText) -> Void) {
            self.camera = camera
            self.isPaused = isPaused
            self.onText = onText
        }

        public var body: some View {
            if DataScannerViewController.isSupported {
                LiveScanner(camera: camera, isPaused: isPaused, onText: onText)
                    .ignoresSafeArea()
            } else if let testPage = camera.testPage {
                PageImageView(testPage)
                    .accessibilityLabel("Test page")
            }
        }
    }

    /// A picture of a page, the right way up and as large as fits.
    public struct PageImageView: View {
        let page: PageImage

        public init(_ page: PageImage) {
            self.page = page
        }

        public var body: some View {
            Image(decorative: page.image, scale: 1, orientation: .init(page.orientation))
                .resizable()
                .scaledToFit()
        }
    }

    private struct LiveScanner: UIViewControllerRepresentable {
        let camera: PageCamera
        let isPaused: Bool
        let onText: (ScannedText) -> Void

        func makeUIViewController(context: Context) -> DataScannerViewController {
            let scanner = DataScannerViewController(
                recognizedDataTypes: [.text()],
                qualityLevel: .balanced,
                recognizesMultipleItems: true,
                isHighFrameRateTrackingEnabled: false,
                isGuidanceEnabled: false,
                isHighlightingEnabled: true
            )
            scanner.delegate = context.coordinator
            camera.scanner = scanner
            return scanner
        }

        func updateUIViewController(_ scanner: DataScannerViewController, context: Context) {
            context.coordinator.onText = onText
            if isPaused {
                scanner.stopScanning()
            } else if !scanner.isScanning {
                // Fails while the camera is in use elsewhere, e.g. on a call. The shutter then says
                // so, and the other ways in still work.
                try? scanner.startScanning()
            }
        }

        static func dismantleUIViewController(_ scanner: DataScannerViewController, coordinator: Coordinator) {
            scanner.stopScanning()
        }

        func makeCoordinator() -> Coordinator { Coordinator(onText: onText) }

        final class Coordinator: DataScannerViewControllerDelegate {
            var onText: (ScannedText) -> Void

            init(onText: @escaping (ScannedText) -> Void) {
                self.onText = onText
            }

            func dataScanner(_: DataScannerViewController, didAdd _: [RecognizedItem], allItems: [RecognizedItem]) {
                report(allItems)
            }

            func dataScanner(_: DataScannerViewController, didUpdate _: [RecognizedItem], allItems: [RecognizedItem]) {
                report(allItems)
            }

            func dataScanner(_: DataScannerViewController, didRemove _: [RecognizedItem], allItems: [RecognizedItem]) {
                report(allItems)
            }

            private func report(_ items: [RecognizedItem]) {
                onText(ScannedText(blocks: items.compactMap(TextBlock.init)))
            }
        }
    }

    extension TextBlock {
        fileprivate init?(_ item: RecognizedItem) {
            guard case .text(let text) = item else { return nil }
            self.init(
                text: text.transcript,
                topLeft: text.bounds.topLeft,
                topRight: text.bounds.topRight,
                bottomRight: text.bounds.bottomRight,
                bottomLeft: text.bounds.bottomLeft
            )
        }
    }

    extension Image.Orientation {
        fileprivate init(_ orientation: CGImagePropertyOrientation) {
            self =
                switch orientation {
                case .up: .up
                case .upMirrored: .upMirrored
                case .down: .down
                case .downMirrored: .downMirrored
                case .left: .left
                case .leftMirrored: .leftMirrored
                case .right: .right
                case .rightMirrored: .rightMirrored
                }
        }
    }
#endif
