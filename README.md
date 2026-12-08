# ZanMind

基于 Zan 和 `Zan.Gui` 的商业思维导图桌面应用。支持读写 XMind ZEN 归档（`.xmind`、`.xmin`），读取 XMind 8（`content.xml`）后以 ZEN 格式保存，并支持 FreeMind（`.mm`）、Markdown（`.md`）与 OPML 2.0（`.opml`）大纲双向互通。

## 分层架构

- `packages/Zan.MindMap/` — 无头核心包（零 GUI 依赖，服务端/CLI/桌面通用）：强类型文档模型、`MindI18n` 多语言引擎（简体中文 / 繁體中文 / English / Español）、商业模板库（6 套场景模板）、`MindAnalytics` 分析引擎（任务自动 Rollup、数值属性公式汇总、聚光灯筛选、看板分组与 `xmind:#` 内部双链）、XMind ZEN (`content.json`) 与 XMind 8 (`content.xml`) 编解码器、Undo/Redo 命令栈、6 结构布局引擎、SVG / 交互式 HTML / Mermaid / CSV / Markdown / OPML / FreeMind 编解码器。
- `packages/Zan.Gui.MindMap/` — 可复用思维导图 GUI 控件包：`MindCanvas`（抗锯齿贝塞尔曲线、内嵌图片渲染缓存、真斜体与字号/删除线/连线样式、自由主题与标注气泡、外链直开与备注弹窗、联系线/外框/概要画布直接点选与编辑、Shift+拖拽框选、格式刷、分支专注、小地图、原地 IME 编辑）、`MindInspector`、`MindOutlineView`、高清 PNG 与单页/多页海报分页 PDF 导出器。
- `src/` — `ZanMind` 桌面工作台应用外壳：持久化偏好设置与最近文件列表、四语即时切换、命令面板（`Ctrl+K`）、聚光灯筛选（`Ctrl+Shift+F`）、实时任务看板、本地历史快照、禅模式（`F11`）+ 番茄专注计时、全局查找替换（`Ctrl+F`）、多行备注编辑器、可视化演说模式（`F5`）、6 模式 AI 导图工作台、统一导出中心与崩溃恢复草稿。

## 多语言与偏好设置

点击工具栏「设置」（`Ctrl+,`）或底部工作表栏的语言按钮可即时切换 **简体中文 / 繁體中文 / English / Español** 与浅色/深色工作台皮肤，无需重启。设置和最近文件历史保存在本机用户配置目录的 `ZanMind/settings.json` 中；也可在设置内直接填写 OpenAI 兼容 AI 服务地址、模型与 API Key（留空时自动回退读取 `ZANMIND_AI_BASE_URL` / `ZANMIND_AI_MODEL` / `ZANMIND_AI_API_KEY` 环境变量）。

## 核心效率能力

- **直达画布交互**：双击节点原地编辑；点击节点右侧 `↗` 直接在浏览器打开外链，点击 `N` 打开多行备注编辑器；直接点选/双击/删除画布上的联系线、外框与概要；右键画布空白处新建自由主题并自由拖拽定位；支持给任意节点添加标注气泡与嵌入图片（PNG/JPEG/GIF/WebP/BMP）。
- **多选、批量与格式刷**：按住 `Ctrl/Cmd` 点选或 `Shift+左键拖拽` 拉框多选；「批量编辑」支持粗体/斜体/删除线/字号/配色/标签与批量删除（单步撤销）；支持格式刷（`Ctrl+Shift+C` / `Ctrl+Shift+V`）；剪贴板粘贴多行缩进文本或 Markdown 自动生成多级子树。
- **专注、搜索与模板**：`F6` 仅显示当前分支（下钻专注）；`Ctrl+F` 跨画布查找与替换；`Ctrl+T` 从商业模板新建（空白导图、产品路线图、SWOT、组织架构、鱼骨图、会议纪要）。
- **可视化演说与 AI 工作台**：`F5` 进入带主题卡片与进度条的演说模式并可同步定位画布；「AI 助手」支持文本转分支、带上下文的头脑风暴扩写、分支提炼总结与一键翻译。
- **多格式导出与分页打印**：工具栏「导出」统一提供 2x PNG、纯矢量 SVG（含内嵌图）、A4 单页 PDF、A4 多页高清海报分页 PDF、单文件交互式 HTML（可缩放拖拽与大纲检索）、Markdown、OPML 与 FreeMind（`.mm`）。

## 构建与验证

在 Windows、macOS 或 Linux 上安装适用于本机的 Zan SDK 和 PowerShell 7。从仓库根目录运行：

```powershell
pwsh -NoProfile -File scripts/test_core.ps1
pwsh -NoProfile -File scripts/build_app.ps1
pwsh -NoProfile -File scripts/build_app.ps1 -Release
```

Windows 也可以使用 Windows PowerShell（将 `pwsh` 替换为 `powershell -ExecutionPolicy Bypass`）。桌面程序生成在 `build/ZanMind.exe`（Windows）或 `build/ZanMind`（macOS、Linux）。
