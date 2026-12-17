import SwiftUI
import Foundation
import Accessibility

private struct VSBCategoryChart: AXChartDescriptorRepresentable {
    let metadata: [String]
    let categories: [String]
    let points: [Double]
    let bounds: ClosedRange<Double>
    let continuous: Bool
    func makeChartDescriptor() -> AXChartDescriptor {
        let horizontal = AXCategoricalDataAxisDescriptor(title: metadata[2], categoryOrder: categories)
        let vertical = AXNumericDataAxisDescriptor(title: metadata[3], range: bounds, gridlinePositions: []) {
            $0.formatted()
        }
        let data = zip(categories, points).map { AXDataPoint(x: $0.0, y: $0.1) }
        let series = AXDataSeriesDescriptor(name: metadata[4], isContinuous: continuous, dataPoints: data)
        return AXChartDescriptor(title: metadata[0], summary: metadata[1], xAxis: horizontal, yAxis: vertical, series: [series])
    }
    func updateChartDescriptor(_ descriptor: AXChartDescriptor) {
        let next = makeChartDescriptor()
        descriptor.title = next.title
        descriptor.summary = next.summary
        descriptor.xAxis = next.xAxis
        descriptor.yAxis = next.yAxis
        descriptor.series = next.series
    }
}

public func vsbnewcategorychart(_ labels: UnsafeMutableRawPointer, _ categories: UnsafeMutableRawPointer,
                                _ values: UnsafePointer<Double>, _ low: Double, _ high: Double,
                                _ continuous: UInt8) -> UnsafeMutableRawPointer {
    let names = vsbBorrow(categories, [String].self).value
    let points = Array(UnsafeBufferPointer(start: values, count: names.count))
    return vsbRetain(VSBCategoryChart(metadata: vsbBorrow(labels, [String].self).value,
                                      categories: names, points: points, bounds: low...high, continuous: continuous != 0))
}

@MainActor public func vsbmakechart(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, VSBCategoryChart.self).value.makeChartDescriptor())
}

@MainActor public func vsbupdatechart(_ raw: UnsafeMutableRawPointer, _ destination: UnsafeMutableRawPointer) {
    let descriptor = vsbBorrow(destination, AXChartDescriptor.self).value
    vsbBorrow(raw, VSBCategoryChart.self).value.updateChartDescriptor(descriptor)
}

@MainActor public func vsbchartlabels(_ raw: UnsafeMutableRawPointer, _ categories: UInt8) -> UnsafeMutableRawPointer {
    let descriptor = vsbBorrow(raw, AXChartDescriptor.self).value
    let axis = descriptor.xAxis as! AXCategoricalDataAxisDescriptor
    if categories != 0 { return vsbRetain(axis.categoryOrder) }
    return vsbRetain([descriptor.title ?? "", descriptor.summary ?? "", axis.title,
                      descriptor.yAxis?.title ?? "", descriptor.series.first?.name ?? ""])
}

@MainActor public func vsbchartvalues(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let descriptor = vsbBorrow(raw, AXChartDescriptor.self).value
    // AXDataPointValue.number is public and NS_REFINED_FOR_SWIFT in AXAudiograph.h.
    let values = descriptor.series[0].dataPoints.map { $0.yValue!.__number }
    return vsbCopyValues(values, MemoryLayout<Double>.stride) { $1.storeBytes(of: $0, as: Double.self) }
}

private struct VSBSceneTask {
    let task: SwiftUI.BackgroundTask<Void, Void>
    let action: VSBViewTask
}

public func vsbnewscenetask(_ data: UnsafeRawPointer?, _ size: Int, _ url: UInt8,
                             _ callback: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let name = vsbString(data, size)
    let task: SwiftUI.BackgroundTask<Void, Void> = url == 0 ? .appRefresh(name) : .urlSession(name)
    return vsbRetain(VSBSceneTask(task: task, action: vsbBorrow(callback, VSBViewTask.self).value))
}

@MainActor public func vsbrunscenetask(_ raw: UnsafeMutableRawPointer, _ source: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let action = vsbBorrow(raw, VSBSceneTask.self).value.action
    let view = vsbBorrow(source, AnyView.self).value
    return vsbRetain(AnyView(view.task { await action.run() }))
}

// wrapper:vsbscenebackground
@MainActor public func vsbscenebackground(_ raw: UnsafeMutableRawPointer, _ task: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let configuration = vsbBorrow(raw, VSBSceneConfiguration.self).value
    let registration = vsbBorrow(task, VSBSceneTask.self).value
    return vsbRetain(configuration.appending { scene in
        scene.backgroundTask(registration.task) { [action = registration.action] in await action.run() }
    })
}

// wrapper:vsbaccessibilitychart
@MainActor public func vsbaccessibilitychart(_ raw: UnsafeMutableRawPointer, _ chart: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(raw, AnyView.self).value
    let model = vsbBorrow(chart, VSBCategoryChart.self).value
    return vsbRetain(AnyView(view.accessibilityChartDescriptor(model)))
}
