import Foundation

/// Where the API is. HTTPS anywhere, or plain HTTP to a Mac on the same network by name.
public struct ServerAddress: Hashable, Sendable {
    public let url: URL

    /// Nil for an address the app shouldn't or can't use. iOS itself refuses plain HTTP to
    /// anything but `localhost` and `.local` names (App Transport Security), an IP address
    /// included, so those are turned down here, where it's clear why.
    ///
    /// - Parameter allowsLocalHTTP: False in Release, which only ever uses HTTPS.
    public init?(_ address: String, allowsLocalHTTP: Bool) {
        guard let url = URL(string: address), let host = url.host()?.lowercased(), !host.isEmpty else { return nil }
        switch url.scheme?.lowercased() {
        case "https": break
        case "http" where allowsLocalHTTP && (host == "localhost" || host.hasSuffix(".local")): break
        default: return nil
        }
        self.url = url
    }
}
