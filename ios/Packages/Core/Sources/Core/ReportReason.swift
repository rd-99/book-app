/// Why an image looks wrong (PRODUCT.md §13 "Report reasons").
public enum ReportReason: CaseIterable, Hashable, Sendable {
    case wrongMoment
    case characterLooksWrong
    case spoiler
    case somethingElse
}
