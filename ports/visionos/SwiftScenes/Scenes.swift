import SwiftUI

public struct ControlPanel: View {
    private let spaceId: String
    @Environment(\.openImmersiveSpace) private var openSpace
    @Environment(\.dismissImmersiveSpace) private var dismissSpace

    public init(spaceId: String) { self.spaceId = spaceId }

    public var body: some View {
        VStack(spacing: 24) {
            Text("空间示例").font(.largeTitle)
            HStack {
                Button("打开空间") { Task { await openSpace(id: spaceId) } }
                Button("关闭空间") { Task { await dismissSpace() } }
            }
        }
        .padding(40)
    }
}
