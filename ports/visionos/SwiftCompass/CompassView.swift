import Foundation
import SwiftUI

public struct CompassView: View {
    private let initial: Double
    @State private var heading: Double

    public init(heading: Double) {
        initial = heading
        _heading = State(initialValue: heading)
    }

    public var body: some View {
        VStack(spacing: 22) {
            Text("方向预览").font(.title2.weight(.medium))
            ZStack {
                Circle().fill(.black.opacity(0.2))
                ForEach(0..<72, id: \.self) { i in
                    Capsule()
                        .fill(.white.opacity(i.isMultiple(of: 9) ? 0.9 : 0.34))
                        .frame(width: 2, height: i.isMultiple(of: 9) ? 15 : 6)
                        .offset(y: -118)
                        .rotationEffect(.degrees(Double(i) * 5))
                }
                ForEach(0..<4, id: \.self) { i in
                    Text(["N", "E", "S", "W"][i])
                        .font(.headline)
                        .foregroundStyle(i == 0 ? Color.mint : .white)
                        .rotationEffect(.degrees(Double(-i) * 90))
                        .offset(y: -93)
                        .rotationEffect(.degrees(Double(i) * 90))
                }
                Image(systemName: "location.north.fill")
                    .font(.system(size: 92))
                    .foregroundStyle(.mint)
                    .rotationEffect(.degrees(heading))
                    .accessibilityHidden(true)
            }
            .frame(width: 270, height: 270)
            Text("\(Int(heading.rounded()) % 360)°")
                .font(.system(size: 42, weight: .medium, design: .rounded))
                .monospacedDigit()
            HStack(spacing: 20) {
                Slider(value: $heading, in: 0...360, step: 1) { Text("方向角") }
                    .tint(.mint)
                Button("复位") { withAnimation { heading = initial } }
            }
            .frame(maxWidth: 430)
        }
        .padding(32)
        .onAppear { NSLog("SwiftCompass ready (%.1f degrees)", initial) }
    }
}
