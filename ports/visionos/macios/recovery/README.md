# visionOS 开发备份

正式移植源码使用上一级的 source.json 和 visionos.patch。这里是 2026-12-16 的增量备份，未接入构建，也没有对 dotnet/macios 发布分支或软件包。

## 恢复 macios 提交历史

在含有 dotnet/macios 基线 `34b3b25d471c22f2a62c36ec0971b021d0a0e000` 的本地克隆中运行下列命令。将 BUNDLE 设为本目录中 macios-48f3bd0.bundle 的绝对路径。命令会恢复 141 个提交到独立的本地分支，不会切换当前分支。

```sh
git bundle verify "$BUNDLE"
git fetch "$BUNDLE" refs/heads/codex/visionos:refs/heads/codex/recovered-visionos-48f3bd0
git rev-parse refs/heads/codex/recovered-visionos-48f3bd0
```

预期提交为 `48f3bd0dad801c5c1a4bec8c98a481768cedde16`。bundle 的 SHA-256 为 `4f5de6b768748be677814dfb0d9aea1103d5865f77aab1f19aa3600ab47813e6`。

## 继续实验

`swift-readers-experimental.patch` 是基于 NativeAOT_Apple 的 `9e8c94b6e505bc6369808bf779532d258e92edee` 的独立试验。它包含 Swift Mirror 和 GeometryReader 的生成器改动。模拟器 Swift 代码已编译，尚未验证 C#、真机目标、回调生命周期或接入覆盖率。需要继续时，在该基线的独立开发分支上先运行 `git apply --check`，再应用补丁。

## 本次验证范围

27.2.29 的宿主清单通过 3456 项，尚余 425 项。双目标发布、模拟器窗口和场景、Swift 重载检查、源码恢复、10 个示例的双目标发布及 WindEngine 本地回归通过。恢复供电后，已使用同一份离线包完成安装、卸载、缺失工作负载诊断、恢复以及模拟器示例和独立 Swift ABI 复测。20 个发布结果引用了相同的平台 DLL，两个目标的运行时和 Swift 桥均与打包输入一致。
