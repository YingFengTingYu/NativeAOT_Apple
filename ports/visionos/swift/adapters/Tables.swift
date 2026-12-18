// NSObject-backed descriptors require an Objective-C key path. Optional
// scalars are represented by a nullable intermediate object, since e.g.
// Int8? by itself cannot be exposed to the Objective-C runtime.
private final class VSBTableRow: NSObject, Identifiable {
    let id: Int
    private let cell: Any?
    init(_ id: Int, _ cell: Any?) {
        self.id = id
        self.cell = cell
    }

    @objc dynamic var present: VSBTableRow? { cell == nil ? nil : self }
    // The row factory validates and boxes one concrete type per column.
    @objc dynamic var cellString: String { cell as! String }
    // ACCESSORS
}

private struct VSBTableSeed: Decodable {
    let id: Int
    let value: String?
}

private func vsbTableRows<T>(_ raw: UnsafeRawPointer, _ length: Int, nullable: Bool,
                             decode: (String) -> T?) -> [VSBTableRow]? {
    let data = Data(bytes: raw, count: length)
    guard let seeds = try? JSONDecoder().decode([VSBTableSeed].self, from: data) else { return nil }
    var rows = [VSBTableRow]()
    rows.reserveCapacity(seeds.count)
    for seed in seeds {
        if let value = seed.value {
            guard let cell = decode(value) else { return nil }
            rows.append(VSBTableRow(seed.id, cell))
        } else if nullable {
            rows.append(VSBTableRow(seed.id, nil))
        } else { return nil }
    }
    return rows
}

private typealias VSBTableOrder = Foundation.SortDescriptor<VSBTableRow>
private typealias VSBColumn = SwiftUI.TableColumn<VSBTableRow, VSBTableOrder, SwiftUI.AnyView, SwiftUI.Text>

private struct VSBTypedTable: SwiftUI.View {
    let rows: [VSBTableRow]
    let column: VSBColumn
    @State private var order: [VSBTableOrder]

    init(_ rows: [VSBTableRow], _ column: VSBColumn, _ initial: VSBTableOrder) {
        self.rows = rows
        self.column = column
        _order = State(initialValue: [initial])
    }

    var body: some SwiftUI.View {
        SwiftUI.Table(rows.sorted(using: order), sortOrder: $order) { column }
    }
}

private struct VSBOrderedTable<Sort: SortComparator, Cell: View>: View where Sort.Compared == VSBTableRow {
    let rows: [VSBTableRow]
    let column: TableColumn<VSBTableRow, Sort, Cell, Text>
    @State var order: [Sort]
    var body: some View { Table(rows.sorted(using: order), sortOrder: $order) { column } }
}
