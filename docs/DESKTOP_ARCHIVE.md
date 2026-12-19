# Windows 桌面归档兼容验收

**当前状态**　2026-12-19 已通过语法检查、离线夹具与断言自测。另用现有控制台程序验证了合成文件可以读取、编辑、保存和重开。Windows GUI 尚未运行，桌面验收待执行。

## 运行方式

在 ZanMind 根目录使用 Python 3.11 或更高版本。脚本只依赖标准库，不编译程序，不要求配置 `ZANC`。必须显式选择模式。

```powershell
# 只生成合成归档、驱动指令与模拟数据，不启动任何应用
python -B qa/desktop_archive.py --self-test

# 发布门禁结束后，在可交互的 Windows 桌面上运行
python -B qa/desktop_archive.py --gui
```

`--gui` 默认使用 `build/ZanMind.exe`。可通过 `--exe` 指定待验收的桌面可执行文件。应用须包含 `UiDriver` 和内嵌界面资源。运行时请让两个会话自行结束，避免手动操作测试窗口。脚本不调用 AI、网络服务或其他测试入口。

```powershell
python -B qa/desktop_archive.py --gui --exe .\build\ZanMind.exe --wait-ms 8000
if ($LASTEXITCODE -ne 0) { throw 'Desktop archive acceptance failed' }
```

`--wait-ms` 控制每次启动后的加载等待和工具栏保存后的等待，默认 4500 毫秒，可设为 1000 至 120000 毫秒。慢机上若出现过早打开看板或保存未完成，先检查本次日志和归档，再调整等待时间复测。单进程超时为 60 秒加两次配置的等待时间，超时会结束本次脚本启动的子进程。

## 验收流程

每次运行均在 `build/qa-desktop-archive/` 下创建独立目录，首行输出该路径。`gui-*` 包含合成原稿 `input.xmind` 和供应用编辑的 `工作副本.xmind`。两个进程分别使用 `edit/` 和 `reopen/` 作为工作目录、设置目录、临时目录和驱动输出目录。脚本清除子进程继承的 `ZAN_UI_*`、`ZANMIND_*` 设置，再指定英文界面、驱动脚本和输出位置。

| 检查点 | 桌面操作 | 必须观察到的结果 |
| --- | --- | --- |
| 首次加载 | 从命令行打开工作副本，进入看板 | 活动页为第二页，唯一任务在待办列，存在 `Board1Item0Right` |
| 另存本地快照 | 将任务右移至进行中，在快照面板创建 `before-save` | 看板显示进行中。独立快照的任务为 `task-50`，索引指向该工作副本 |
| 正式保存 | 退出快照面板，再将任务右移至完成，点击工具栏 `Save` | 正式文件为 `task-done`，先前快照仍为 `task-50` |
| 独立重开 | 新进程、新配置打开同一份已保存文件，检查完成列并创建 `after-reopen` 快照 | `Board3Item0Left` 可用，重开快照为 `task-done`。正式文件和上一次快照的整包 SHA-256 均未改变 |

每份归档都与独立的合成预期比较，仅允许任务状态按阶段变化。校验两页完整 JSON、活动页、备注、图片及附件引用、未知键、标记的 `vendorMarker`、对象和数组两种关系控制点及额外控制点、三个标注的顺序和 ID、第二个标注的子树和内部链接。检查清单描述符及 ZIP 成员集合，拒绝重复 JSON 键和重复 ZIP 名称。解压读取会检查 CRC，另核对非 ASCII 名称在本地头和中央目录的 UTF-8 位，以及各资源的 SHA-256。

夹具包含 8 MiB 加 5 字节的二进制附件、PNG、旧 `content.xml`、含组合字符的未知二进制条目和空条目。旧 XML 用于验证原始字节保留。两次快照均要求只有一条索引记录，名称、文档键、快照 ID、文件路径及实际归档对应。脚本也检查程序散列、退出码、运行时诊断、驱动完整退出和各阶段控件树。

## 结果与限制

仅当退出码为 0 且本次 `gui-*/report.json` 包含 `"mode": "gui"` 和 `"passed": true` 时，才算桌面验收通过。失败时查看 `stage`、`error`，再检查相应会话的 `steps.txt`、`results.log`、`diagnostics.log`、控件树和 `ZanMind/snapshots/index.json`。报告保留各阶段归档及 ZIP 成员的 SHA-256。脚本遇到首个错误即失败。

- `self-6aod16sk/report.json` 记录本轮离线自测。原稿及两个模拟编辑状态通过，15 个负例全部被拒绝，包括扩展丢失、标注删减或调序、附件等长篡改、资源缺失、错误活动页、旧状态、错误快照和驱动失败。`self-*` 内的控件树和日志为模拟数据。
- `console-7sw0epnw/console-check.json` 记录一次额外的无界面核验。复用了此前 `build/qa-archive/run-3xcjt1sd/archive.exe`，核对了其散列和控制台子系统。编解码器、模型与本次源码散列一致，`MindAiDraft.zan` 和 `MindI18n.zan` 已变化。该程序修改根标题和备注，不执行桌面看板或快照操作。
- 桌面流程使用应用的本地历史快照及工具栏保存。未覆盖 `Ctrl+Shift+S` 文件选择器、恢复历史快照、直接操作额外标注、真实第三方客户端互存、断电或跨平台场景。`UiDriver` 使用 `quit` 退出，未验证关闭窗口时的未保存提示。
