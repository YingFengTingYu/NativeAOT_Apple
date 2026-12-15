import SwiftUI

// The symbol graph identifies the View conformance. The opaque Body stays in Swift.
public struct ProbeView: View {
    public let name: String

    public init(name: String) { self.name = name }

    public var body: some View {
        HStack {
            Image(systemName: "globe")
            Text(verbatim: name).bold()
        }
        .padding()
    }
}
