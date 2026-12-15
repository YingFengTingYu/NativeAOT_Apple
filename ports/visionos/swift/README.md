# visionOS 公开 API 绑定进度

验收范围是应用宿主及其依赖。应用与场景生命周期、窗口、沉浸式空间、SwiftUI 视图托管、RealityKit 场景和 ARKit 会话是重点。为了让遗漏可见，Swift 报告按框架列出全部公开成员，包含宿主以外的 API。不能将全框架数字直接当作宿主覆盖率。未支持的签名保留在缺口清单中。

从仓库根目录执行以下命令。版本来自共享构建配置和当前 Xcode。

```sh
python3 ports/visionos/sdk/install.py
python3 ports/visionos/bindings/coverage.py
python3 ports/visionos/swift/coverage.py
```

- Objective-C 报告位于 `artifacts/obj/apple/visionos-api/coverage.json`，统计最低部署版本可用的方法和属性。手工实现不自动计入。
- Swift 报告位于 `artifacts/obj/apple/visionos-swift/<rid>/coverage.json`。按 Swift 精确标识符去重，包含基础模块、跨模块扩展和覆盖模块中的方法、属性、构造器、枚举值、运算符和下标。暂不计入类型声明、别名、宏和编译器合成成员。已弃用和不可用项单独统计。新系统引入的 API 仍计入待办。
- `notGenerated` 逐项给出声明和原因。只有双目标编译出的绑定才进入 `bound`。使用 `--require-complete` 可以要求所有被统计的 Swift 成员零缺口。普通检查也会阻止已有映射丢失或改名。验证通过后用 `--record` 更新基线并检查差异。
- 每批变更要验证生成结果、真机和模拟器链接及签名，并在可用的模拟器上执行行为测试。需要传感器、授权或硬件的路径单独标记。发布前运行离线工作负载和 WindEngine 回归。
