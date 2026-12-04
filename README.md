# ZanMind

基于 Zan 原生语言与 `Zan.Gui` 开发的商业级思维导图桌面应用，完整兼容 `.xmind`（及 `.xmin`）文件读写。

## 分层架构

- `packages/Zan.MindMap/` — 无头核心包（零 GUI 依赖，服务端/CLI/桌面通用）：强类型文档模型、XMind Zen (`content.json`) 与 XMind 8 (`content.xml`) 双向编解码器（保留未知字段与 `resources/` 附件）、Undo/Redo 命令栈、6 结构布局引擎（思维导图/右侧逻辑图/左侧逻辑图/组织架构图/时间轴/鱼骨图）、SVG/Markdown/OPML 导出器。
- `packages/Zan.Gui.MindMap/` — 可复用商业思维导图 GUI 控件包：`MindCanvas`（抗锯齿贝塞尔曲线、平移缩放、小地图、原地 IME 编辑、快捷键、拖拽重组、PNG 导出）、`MindInspector`、`MindOutlineView`。
- `src/` — `ZanMind` 桌面工作台应用外壳（复用了 `Zan.Gui.Workplace` 的 `FilePicker` 跨平台文件管理器）。

## 构建与验证

```powershell
# 运行核心引擎单元测试（含 ARC 泄漏检查）
powershell -ExecutionPolicy Bypass -File scripts/test_core.ps1

# 编译桌面应用
powershell -ExecutionPolicy Bypass -File scripts/build_app.ps1
```
