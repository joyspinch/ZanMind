# ZanMind

基于 Zan 和 `Zan.Gui` 的商业思维导图桌面应用。支持读写 XMind ZEN 归档（`.xmind`、`.xmin`），读取 XMind 8（`content.xml`）后以 ZEN 格式保存，并支持 FreeMind（`.mm`）、Markdown（`.md`）与 OPML 2.0（`.opml`）大纲双向互通。

## 分层架构

- `packages/Zan.MindMap/` — 无头核心包（零 GUI 依赖，服务端/CLI/桌面通用）：强类型文档模型、`MindI18n` 多语言引擎（简体中文 / 繁體中文 / English / Español）、商业模板库（6 套场景模板）、`MindAnalytics` 分析引擎（任务自动 Rollup、数值属性公式汇总、聚光灯筛选、看板分组与 `xmind:#` 内部双链）、XMind ZEN (`content.json`) 与 XMind 8 (`content.xml`) 编解码器、Undo/Redo 命令栈、6 结构布局引擎、SVG / 交互式 HTML / Mermaid / CSV / Markdown / OPML / FreeMind 编解码器。
- `packages/Zan.Gui.MindMap/` — 可复用思维导图 GUI 控件包：`MindCanvas`（抗锯齿贝塞尔曲线、内嵌图片渲染缓存、真斜体与字号/删除线/连线样式、自由主题与标注气泡、外链直开与备注弹窗、联系线/外框/概要画布直接点选与编辑、Shift+拖拽框选、格式刷、分支专注、小地图、原地 IME 编辑）、`MindInspector`、`MindOutlineView`、高清 PNG 与单页/多页海报分页 PDF 导出器。
- `src/` — `ZanMind` 桌面工作台应用外壳：持久化偏好设置与最近文件列表、四语即时切换、命令面板（`Ctrl+K`）、聚光灯筛选（`Ctrl+Shift+F`）、实时任务看板、本地历史快照、禅模式（`F11`）+ 番茄专注计时、全局查找替换（`Ctrl+F`）、多行备注编辑器、可视化演说模式（`F5`）、10 模式 AI 导图工作台、统一导出中心与崩溃恢复草稿。

## 多语言与偏好设置

点击工具栏「设置」（`Ctrl+,`）或底部工作表栏的语言按钮可即时切换 **简体中文 / 繁體中文 / English / Español** 与浅色/深色工作台皮肤，无需重启。设置和最近文件历史保存在本机用户配置目录的 `ZanMind/settings.json` 中。协议、地址和模型会保存到本机。手动输入的密钥只在当前进程使用，旧设置中的 `aiApiKey` 会在启动时尝试移除，迁移结果通过提示显示。

## AI 工作台

1. 在「设置」选择 OpenAI 兼容的 Chat Completions 或 Anthropic Messages，填写服务的 Base URL 和模型名。地址以服务前缀结尾，例如 `https://api.openai.com/v1`、`https://api.anthropic.com/v1` 或 `http://127.0.0.1:11434/v1`。远程连接要求 HTTPS。地址中不要放密钥、查询参数或完整的请求路径。
2. 可选的「测试连接」会发送简短的 `ping` 请求，可能产生费用。也可通过环境变量 `ZANMIND_AI_PROTOCOL`（`openai` 或 `anthropic`）、`ZANMIND_AI_BASE_URL`、`ZANMIND_AI_MODEL`、`ZANMIND_AI_API_KEY` 提供配置。已保存的协议优先，地址和模型留空时回退到环境变量。环境密钥只用于与环境地址一致的服务。
3. 用 `Ctrl+Shift+A` 打开工作台，或在 `Ctrl+K` 中选择文本建图、头脑风暴、总结、翻译、评审、SWOT、任务拆解、问答、演说提纲或会议纪要。可用当前分支、选中主题或当前画布的普通与自由主题标题填入正文。备注默认关闭。更改范围或备注选项后，重新填入会替换编辑框正文。点生成前请核对服务地址和两处输入内容。
4. 服务收到任务和语言指令、用户填写的要求与正文。上下文最多 500 个主题，要求与正文合计最多 16,000 UTF-8 字节。每次生成只发起一次请求。关闭生成窗口时应用会请求取消本地任务，并忽略迟到的结果。服务端可能仍会处理和计费。
5. 在预览中检查和编辑生成的 Markdown。插入分支或新画布要求单个根标题、至少一个子标题、连续层级，最多 6 层、160 个主题、每行 512 字节，整份草稿最多 24,000 字节。按 `##` 标题勾选需要的分支，应用时会保留根标题和所选分支的完整子树。部分勾选后改动顶层分支列表，需要重新选择。追加备注使用编辑框全文。操作可用 `Ctrl+Z` 撤销。

## 保存与隐私

保存时在目标目录写入并刷盘临时文件。ZanMind 在同目录持有 `.zanmind-文件名.lock` 对应的系统锁，复核文件大小和 SHA-256 后替换正式文件。清理恢复草稿前也会核对内容摘要。锁文件会保留，进程退出会释放锁。其他编辑器可能不遵循此协议，发现外部修改时请另存。XMind 8 原稿默认另存为 ZEN。

应用 AI 草稿前需成功创建本地快照。快照写入失败时保留草稿，导图不变。检查本机存储空间、目录权限和快照索引后，点原操作按钮即可重试，无需再次生成。快照及恢复文件可能含完整导图和附件，详见 [数据与隐私说明](PRIVACY.md)。恢复历史快照会打开一份待另存的副本，当前文档有未保存更改时先提示处理。

保存、自动恢复和后台导出各自使用独立的文档副本。如果关闭窗口时提示文件操作尚未完成，请在读写结束后再关闭。

「最近」分行显示文件名和目录。长名称保留开头和末尾，方便区分版本号与扩展名。确认是否保存时，文件名与操作提示也会分行显示。另存和导出的建议文件名沿用 48 字节限制，截断时保留完整的中文和表情字符，原文件名不受影响。

## 查看长列表

- 打开看板后，各任务列可以独立翻页。用卡片上的左右箭头改变任务状态，用「定位」返回对应的画布主题。
- 用 `Ctrl+Shift+F` 打开筛选，可以搜索标签并翻页查看命中的主题。没有筛选条件时列出全部主题。任务行右侧的按钮会直接修改任务状态，清除聚光灯只取消高亮。
- 用 `Ctrl+K` 翻页或搜索命令。选择「绑定内部主题双链」后可以按画布名或主题名查找目标，也可以直接翻页选择。
- 快照列表汇集本机文档，每个文件路径分别保留最近 20 份可用快照。未命名文档按当次文档区分。新快照记录 SHA-256，恢复和删除前会复核内容。外部替换的文件及缺少摘要的旧快照不会自动删除，保留总数可能超过 20 份。旧快照手动操作时只能核对打开列表后文件是否改变。新建快照后列表回到第一页。
- `F1` 快捷键速查表分四页显示。管理注释对象时支持翻页，返回原页仍可继续编辑未提交的标题。命令面板中的协作演示只操作本地临时副本。

## 核心效率能力

- **直达画布交互**：双击节点原地编辑；点击节点右侧 `↗` 直接在浏览器打开外链，点击 `N` 打开多行备注编辑器；直接点选/双击/删除画布上的联系线、外框与概要；右键画布空白处新建自由主题并自由拖拽定位；支持给任意节点添加标注气泡与嵌入图片（PNG/JPEG/GIF/WebP/BMP）。
- **多选、批量与格式刷**：按住 `Ctrl/Cmd` 点选或 `Shift+左键拖拽` 拉框多选；「批量编辑」支持粗体/斜体/删除线/字号/配色/标签与批量删除（单步撤销）；支持格式刷（`Ctrl+Shift+C` / `Ctrl+Shift+V`）；剪贴板粘贴多行缩进文本或 Markdown 自动生成多级子树。
- **专注、搜索与模板**：`F6` 仅显示当前分支（下钻专注）；`Ctrl+F` 跨画布查找与替换；`Ctrl+T` 从商业模板新建（空白导图、产品路线图、SWOT、组织架构、鱼骨图、会议纪要）。
- **可视化演说**：`F5` 进入演说模式。用左右方向键或翻页按钮切换主题，底部可开关画布同步定位。页码旁的 `+N` 表示还有 N 个子主题未在本页展开。点击「查看备注」可以滚动阅读完整备注，翻页时会自动返回幻灯片。
- **多格式导出与分页打印**：工具栏「导出」统一提供 2x PNG、纯矢量 SVG（含内嵌图）、A4 单页 PDF、A4 多页高清海报分页 PDF、单文件交互式 HTML（可缩放拖拽与大纲检索）、Markdown、OPML 与 FreeMind（`.mm`）。

## 构建与验证

在 Windows、macOS 或 Linux 上安装 PowerShell 7 和使用 `Zan.*` 包命名空间的完整 Zan SDK。桌面端依赖 `Zan.Ai`、`Zan.Gui.Markup`、`Zan.Gui.Workplace` 和 `Zan.Gui.Testing`。可通过 `ZANC` 指定编译器路径。以下命令从仓库根目录运行。

```powershell
pwsh -NoProfile -File scripts/test_core.ps1
pwsh -NoProfile -File scripts/test_core.ps1 -Scale
pwsh -NoProfile -File scripts/build_app.ps1
pwsh -NoProfile -File scripts/build_app.ps1 -Release
pwsh -NoProfile -File scripts/test_app.ps1
python scripts/test_ai.py
python scripts/test_layout.py  # Windows
python scripts/test_workflows.py  # Windows
python scripts/test_dialogs.py  # Windows
python scripts/test_recovery.py  # Windows
pwsh -NoProfile -File scripts/package_windows.ps1  # Windows
```

`test_core.ps1` 一次编译并运行全部核心测试，包括 XMind ZEN 和 XMind 8 归档用例。所有用例均开启整数溢出检查（`--checked`）、严格运行时检查（`--strict-runtime`）、ARC 和泄漏检查。若旧版 SDK 在 `Zip.Read` 读取最高位为 1 的 CRC32 时抛出 `OverflowException`，请更新 `Zan.IO`。

`test_app.ps1` 需要可用的桌面会话。它用独立的临时配置启动最近一次构建的应用，检查画布可见性，并点击重置、放大和缩小按钮，验证缩放读数依次为 100%、120%、100%。测试日志与界面控件树保存在 `build/test_artifacts/ui-*`。

`-Scale` 使用 100、1,000、5,000 和 10,000 节点的合成导图，检查布局、批量修改与归档往返。输出为核心操作耗时，不包含屏幕渲染。桌面集成测试需要 Python 3。`test_ai.py` 使用本机模拟服务验证两种协议及异常路径，无需真实密钥。`test_layout.py` 在 Windows 当前显示缩放下把测试窗口缩至 960×600，检查四种语言的画布标签、操作按钮及弹窗控件边界。`test_workflows.py` 在临时文档上跨页修改任务、保存并重新打开，检查标签搜索、内部链接、快照和长篇 AI 备注，同时校验归档内容和控件边界。截图和控件树在 `build/test_artifacts` 中。

`test_dialogs.py` 在四种语言下，从最近文件重新打开长文件名导图，检查演说翻页、完整备注、取消新建与保存后新建，并核对原文件中的任务和备注。桌面测试建议依次运行，避免多个窗口争用焦点。

Windows 也可以使用 Windows PowerShell（将 `pwsh` 替换为 `powershell -ExecutionPolicy Bypass`）。桌面程序生成在 `build/ZanMind.exe`（Windows）或 `build/ZanMind`（macOS、Linux）。

`test_recovery.py` 在隔离配置中终止测试进程，制造一份损坏的较新草稿，验证稍后恢复、恢复后未保存提示和原文件完整性。使用含 ZIP 中文文件名 UTF-8 标记修复的 Zan.IO。旧版 SDK 可能导致第三方工具无法读取中文附件名。

## 安装与发布

应用版本由 `VERSION` 指定。Windows MSI 按用户安装到 `%LOCALAPPDATA%\Programs\org.zan.zanmind`，支持开始菜单快捷方式、覆盖升级和系统卸载。升级时请保持应用标识不变并递增版本。若确需回退，请先另存文档并备份配置，卸载高版本后再安装已核验的旧包。

安装器使用 Zan SDK 的 `scripts/zan_installer.py`，需要 Python 3.11+。在 Windows 可用以下命令准备 WiX 5 并执行完整本地发布验收。

```powershell
dotnet tool install wix --version 5.0.2 --tool-path build/tools/wix
pwsh -NoProfile -File scripts/release_windows.ps1
```

验收依次运行核心、规模、Release 构建和桌面用例，校验产物后生成 `build/release-*/`。`release.json` 记录 Git 版本、工作区状态、输入文件与编译器哈希、测试程序和包的 SHA-256。正式构建可加 `-RequireClean` 与 `-CompilerSha256` 固定干净检出和编译器。报告另含 19 个关键 SDK 包、标准库、运行时和加速库的指纹。完整依赖锁定及干净构建仍需在正式发行环境复核。桌面测试需可交互的 Windows 会话，不能并行争用焦点。

如果仅需封装已测试的程序，可运行 `pwsh -File scripts/package_installer.ps1`。Windows 默认生成未签名 MSI，如需签名，通过 `-Signing` 传入本地 JSON 文件，使用 `thumbprint` 指定证书存储区中的证书指纹，可选 `timestamp` 指定时间戳服务。通过 `ZAN_SIGNTOOL` 指定 Windows SDK 的 signtool。签名或验签失败会中止打包。`package_windows.ps1` 单独提供未签名便携 ZIP，完整发布传入 JSON `null` 或 `{}` 等同于不签名，仍生成便携包。指定证书时只生成签名 MSI，并复核其中的程序及文档。错误配置会阻止发行。

Linux 使用 `-Target linux -Source build/ZanMind` 生成带菜单启动项和图标的 DEB。请先在目标系统验证窗口能够显示。静态 musl 版本无法通过 `dlopen` 加载 X11。macOS 在运行 `scripts/build_app.ps1 -Release`（或显式加 `-MacAppBundle`）时会自动装配 `build/ZanMind.app`（含 `Contents/MacOS/ZanMind` 与 `Info.plist`），随后可用 `scripts/package_installer.ps1 -Target macos -Source build/ZanMind.app` 生成 PKG。可通过 `-SdkRoot` 指定 SDK 根目录。其他平台的工具和签名条件见 SDK 中的 `docs/APP_INSTALLER.md`。

### Windows 便携版离线更新

默认构建没有更新助手，也不会自动检查更新。仅随包提供 `ZanMindUpdate.exe` 和 `portable.version` 的便携版支持此功能。保存文档，关闭所有 ZanMind 窗口，将发行方提供的 `manifest.json` 与 `release.zip` 放在独立目录，再从原便携目录运行以下命令。MSI 用户请通过新版 MSI 升级。

```powershell
.\ZanMindUpdate.exe --apply 'D:\Downloads\ZanMind-update'
```

退出码 0 表示安装与复核均成功，旧文件保存在 `_backup`。失败或中断后保留同一对更新文件和 `_appupdate` 事务目录，在排除占用、空间或权限问题后用原命令重试。请勿直接解压覆盖文件。更新不接触用户文档和配置。发布端流程见源码仓库的 `docs/PORTABLE_UPDATE.md`。

如需提供脱敏诊断，源码仓库提供 `scripts/export_diagnostics.ps1`，仅在本机手动生成 JSON。字段和使用步骤见 `docs/DIAGNOSTICS.md`。
