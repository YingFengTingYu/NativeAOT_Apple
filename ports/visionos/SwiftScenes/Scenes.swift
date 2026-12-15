import Foundation
import RealityKit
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

public struct Gallery: View {
    public init() {}

    public var body: some View {
        RealityView { content in
            let sphere = ModelEntity(mesh: .generateSphere(radius: 0.12),
                                     materials: [SimpleMaterial(color: .systemMint, isMetallic: false)])
            sphere.position = [-0.5, 1.4, -1.4]
            content.add(sphere)
            NSLog("RealityView content PASS")
        }
    }
}
