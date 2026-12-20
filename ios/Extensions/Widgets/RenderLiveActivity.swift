import ActivityKit
import Core
import DesignSystem
import SharedWithWidgets
import SwiftUI
import WidgetKit

/// An image being drawn, while the reader is back in their book: the step it's at, then the image.
/// Tapping it opens the Moment.
struct RenderLiveActivity: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: RenderActivityAttributes.self) { context in
            LockScreenView(activity: ActivityText(context))
                .widgetURL(context.attributes.link)
        } dynamicIsland: { context in
            let activity = ActivityText(context)
            return DynamicIsland {
                DynamicIslandExpandedRegion(.leading) {
                    ActivityPicture(activity: activity, height: 72)
                }
                DynamicIslandExpandedRegion(.center) {
                    VStack(alignment: .leading, spacing: Spacing.small) {
                        Text(activity.title).font(.headline)
                        ActivitySubject(activity: activity)
                        if let stage = activity.stage { StageBar(stage: stage) }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, Spacing.small)
                }
            } compactLeading: {
                ActivityPicture(activity: activity, height: 24)
            } compactTrailing: {
                CompactStatus(activity: activity)
            } minimal: {
                ActivityPicture(activity: activity, height: 24)
            }
            .widgetURL(context.attributes.link)
            .keylineTint(.brand)
        }
    }
}

/// What one Live Activity says, whichever shape it's shown in.
private struct ActivityText {
    let title: String
    let symbol: String
    let bookTitle: String?
    let placeLabel: String?
    /// Nil once it's over, or when there's been no news for too long to say.
    let stage: RenderStage?
    let picture: URL?

    init(_ context: ActivityViewContext<RenderActivityAttributes>) {
        let step = context.state.step
        bookTitle = context.attributes.bookTitle
        placeLabel = context.attributes.placeLabel
        picture = context.state.picture.flatMap(RenderPictures.url)
        stage = context.isStale ? nil : step.stage
        (title, symbol) =
            switch step {
            case .ready: ("Your image is ready", "checkmark")
            case .failed: ("It couldn't be drawn", "exclamationmark.triangle")
            case _ where stage == nil: ("Open to see your image", "arrow.up.forward.app")
            default: (step.stage?.title ?? "", "paintbrush.pointed.fill")
            }
    }
}

private struct LockScreenView: View {
    let activity: ActivityText

    var body: some View {
        HStack(spacing: Spacing.large) {
            ActivityPicture(activity: activity, height: 88)
            VStack(alignment: .leading, spacing: Spacing.small) {
                Text(activity.title).font(.headline)
                ActivitySubject(activity: activity)
                if let stage = activity.stage { StageBar(stage: stage) }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(Spacing.large)
        // The system cuts a Live Activity off at 160 points, so the largest text can't fit.
        .dynamicTypeSize(...DynamicTypeSize.accessibility1)
        .accessibilityElement(children: .combine)
    }
}

/// The book, and the place in it.
private struct ActivitySubject: View {
    let activity: ActivityText

    var body: some View {
        VStack(alignment: .leading, spacing: Spacing.xxSmall) {
            if let bookTitle = activity.bookTitle { Text(bookTitle).font(.bookPosition) }
            if let placeLabel = activity.placeLabel { Text(placeLabel).font(.caption).foregroundStyle(.secondary) }
        }
        .lineLimit(1)
    }
}

/// The image once there is one, and until then a symbol in its place.
private struct ActivityPicture: View {
    let activity: ActivityText
    let height: CGFloat

    @Environment(\.displayScale) private var displayScale

    var body: some View {
        if let picture {
            Image(uiImage: picture)
                .resizable()
                .scaledToFill()
                .frame(width: height * 3 / 4, height: height)
                .clipShape(.rect(cornerRadius: height > 40 ? Radius.small : Radius.cover))
                .accessibilityLabel("The image")
        } else {
            Image(systemName: activity.symbol)
                .font(height > 40 ? .title2 : .body)
                .foregroundStyle(.brand)
                .frame(width: height * 3 / 4, height: height)
                .accessibilityHidden(true)
        }
    }

    /// Scaled to where it's shown: the system leaves out one with many more pixels than the compact
    /// Dynamic Island has.
    private var picture: UIImage? {
        guard let file = activity.picture, let image = UIImage(contentsOfFile: file.path(percentEncoded: false))
        else { return nil }
        return image.preparingThumbnail(
            of: CGSize(width: height * 3 / 4 * displayScale, height: height * displayScale))
    }
}

/// How far along it is: one part for each stage, filled up to the one it's at.
private struct StageBar: View {
    let stage: RenderStage

    var body: some View {
        HStack(spacing: Spacing.xSmall) {
            ForEach(RenderStage.allCases, id: \.self) { part in
                Capsule()
                    .fill(part.number <= stage.number ? AnyShapeStyle(.brand) : AnyShapeStyle(.fill.secondary))
                    .frame(height: Spacing.xSmall)
            }
        }
        .accessibilityElement()
        .accessibilityLabel("Step \(stage.number) of \(RenderStage.allCases.count)")
    }
}

private struct CompactStatus: View {
    let activity: ActivityText

    var body: some View {
        if let stage = activity.stage {
            Text("\(stage.number)/\(RenderStage.allCases.count)")
                .font(.subheadline)
                .monospacedDigit()
                .accessibilityLabel("\(activity.title), step \(stage.number) of \(RenderStage.allCases.count)")
        } else {
            Image(systemName: activity.symbol)
                .foregroundStyle(.brand)
                .accessibilityLabel(activity.title)
        }
    }
}

extension RenderStage {
    fileprivate var number: Int { (Self.allCases.firstIndex(of: self) ?? 0) + 1 }
}

extension RenderActivityAttributes {
    fileprivate static let preview = RenderActivityAttributes(
        RenderSubject(
            renderID: RenderID("rnd_preview"), link: .capture, bookTitle: "Dracula",
            placeLabel: "V. Letters, Lucy and Mina · p. 19"))
}

#Preview("Lock Screen", as: .content, using: RenderActivityAttributes.preview) {
    RenderLiveActivity()
} contentStates: {
    RenderActivityAttributes.ContentState(step: .waiting)
    RenderActivityAttributes.ContentState(step: .drawing)
    RenderActivityAttributes.ContentState(step: .ready)
    RenderActivityAttributes.ContentState(step: .failed)
    RenderActivityAttributes.ContentState(step: .lostTouch)
}

#Preview("Expanded", as: .dynamicIsland(.expanded), using: RenderActivityAttributes.preview) {
    RenderLiveActivity()
} contentStates: {
    RenderActivityAttributes.ContentState(step: .drawing)
    RenderActivityAttributes.ContentState(step: .ready)
}
