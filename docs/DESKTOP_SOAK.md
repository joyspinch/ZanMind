# Windows 桌面内存与句柄验收

在同一个 `build/ZanMind.exe` 进程中重复开关对话框、翻页和缩放。每轮回到同一画布状态后取样，检查进程私有提交量和句柄数是否持续增长，同时记录线程、GDI 和 USER 对象数。另提供快速默认渲染模式，连续提交 `redraw full`，用 UiDriver 的实际呈现记录确认每次提交完成。适用于比较相同机器、显示设置和轮数下的构建。

## 短时预检与异常复算

在 10 轮预热、60 秒尾段的交互长测期间，可用 `python -I -B qa/soak_progress.py --exe 固定程序路径 长测目录` 只读检查进度。脚本按 `progress.json` 的最后完整轮次读取 CSV，核对进程路径、程序、输入文件、脚本、时间、采样连续性和该轮界面状态。输出包含当前测量轮数、相邻轮次的跳升和跳升之前的静置内存。便携包完成首个 30 秒采样周期后，可加 `--portable-idle 便携包测试目录` 同步检查两个后端的进程和采样记录。运行中的跳升须保留至最终复核。程序结束后改用 `qa/verify_delivery.py --long-soak`，同时复核对应的 `--portable-idle`。进度报告不能用于签收。

`python -I -B qa/soak_prechecks.py --exe 程序路径 会话目录1 会话目录2` 读取完整的短时预检，核对实际操作、时序、检查点和进程退出，从 CSV 重新计算跳升、趋势和尾段中位数。输出 JSON 保留每次结果，任一场次超限即返回非零。该工具仅用于定位问题。正式长测仍由 `qa/verify_delivery.py` 复算。

新样本使用固定 ZIP 时间戳。若要求归档字节一致，加 `--same-archive`。旧样本各自保留原始 ZIP 哈希，复核时还需逐字节比对 `content.json` 中 17 个任务的标题、标签和标记。TXN12 首次预检和后续三次同参数复测见 `build/txn12-rest-trends.json`，其中第一次超限。尾段 6 秒和 30 秒分组记录。

## 便携包普通窗口长时间静置

使用默认离线 ZIP。先运行 30 秒预检，确认 `portable-idle-*/report.json` 完整且两个窗口均正常关闭。以下示例将输出路径保存在独立桌面的 `stdout.log`。替换为本轮验收的包目录，已经启动的会话无需重开。

```powershell
$release = 'build/release-0.1.0-9bf97af1d72f-11d186'
python -I -B qa/windows_desktop.py qa/portable_idle.py --release $release --seconds 30
if ($LASTEXITCODE) { throw 'Idle precheck failed' }
python -I -B qa/windows_desktop.py qa/portable_idle.py --release $release --seconds 172800
```

两个独立配置各打开一个合成文件，分别使用默认和 CPU 渲染。程序启动后等待五秒，核对窗口归属，再每约两秒采集进程累计 CPU 时间、私有内存、句柄、线程、GDI 和 USER 对象。每约 30 秒刷新 `progress.json`。窗口消失或进程退出中止该组，私有内存超过 1536 MiB 或句柄超过 8000 也会中止。到时向本测试进程的原窗口发关闭请求，等待正常退出。`complete` 仅表示采集结束，稳定性另行核验。

在 `qa/verify_delivery.py` 原有参数后追加 `--portable-idle build/test_artifacts/portable-idle-具体目录`。验收入口至少要求 172800 秒，核对包、程序、说明文档、输入文件、两个进程及窗口、退出记录、最终检查点和 `samples.jsonl` 摘要。独立计算全部单调时钟间隔，最大允许 5 秒，日历时间跨度与单调时钟相差不超过 5 秒。`--idle-precheck` 是 `qa/evidence_mutations.py` 的独立短测选项，依次接收 30 秒预检目录及版本目录，检查短测、截断、后端错配和异常增长会被拒绝。

本机暂用工程阈值，尚未确认为产品承诺。平均 CPU 不超过单核 5%。首末各五分之一采样的中位数增量、全程线性拟合增量、最后一个样本相对首段中位数的增量，三者分别检查。私有内存上限为增加 32 MiB，句柄 16，线程 4，GDI 和 USER 各 8。保留峰值供人工复查。静置结果仅适用于同一 ZIP 和窗口负载，交互、外部请求及长期编辑需独立测试。

## 仅验证采样器，无需占用桌面

Windows 上使用 Python 3.10+，无需第三方包。以下两条命令都只采样当前 Python 进程，运行合成曲线检查，结果输出到控制台。不读取或启动 `ZanMind.exe`，不操作窗口，不生成测试目录。

```powershell
python -B qa/desktop_soak.py --self-test
python -B qa/desktop_soak.py --self-test --idle-seconds 30
```

自测临时创建 4 个等待中的 Python 线程并读取五项计数，随后回收线程。第二条命令还会实际空闲采样 30 秒，检查线程数是否回落。合成曲线覆盖末段跳升、回落、持续高位、阈值以下波动和长期增长。

## 桌面集成运行

以下命令在 Windows 独立桌面中启动应用。先确认仓库里有待验收的 `build/ZanMind.exe`。建议集成新版本时从仓库根目录运行带 30 秒尾部静止观察的诊断。`private-desktop-*` 目录的 `stdout.log` 提供实际采样路径。

```powershell
python -I -B qa/windows_desktop.py qa/desktop_soak.py --warmup 10 --cycles 100 --idle-seconds 30
if ($LASTEXITCODE) { throw 'Desktop soak failed' }
```

原命令 `python -B qa/desktop_soak.py` 仍预热 10 轮、测量 100 轮，不追加空闲时间。`--idle-seconds` 可设为 0–1800 的整数，默认 0。可用 `--cycles 720` 做约一小时的持续测试，实际用时随机器负载变化。`--warmup 1 --cycles 2` 只适合检查环境和脚本。运行期间保持窗口大小、DPI 和桌面会话不变，避免其他 UI 自动化或人工输入。循环及可选空闲阶段结束后应用自行退出。中断时，启动器会清理本次启动的进程。

### 等待开销与长测

```powershell
python -I -B qa/windows_desktop.py qa/idle_cpu.py --exe build/ZanMind.exe
python -I -B qa/windows_desktop.py qa/desktop_soak.py --diagnostic-exe build/wait-probe.exe `
    --warmup 10 --cycles 1440 --rest-seconds 120 --idle-seconds 60
```

第一条命令需要 Python 3.11+，用默认和 CPU 后端各启动普通进程及脚本进程。启动 4 秒后，每秒记录一次进程内核与用户 CPU 时间，覆盖 10 秒。`logical_cores` 为 CPU 时间增量除以实际秒数，1 表示占满一个逻辑核心。脚本使用 `wait 18000` 后退出，普通进程只向本次 PID 的唯一可见窗口发出关闭请求。每次使用独立的合成文档和临时配置。CPU 计时存在量化误差。

第二条命令使用本地独立编译的诊断程序。用对应待测文件替换路径，记录依赖和 SHA-256，并确保长测期间该文件不会被覆盖。SDK 0336 旧版自动化驱动等待时持续轮询，因此脚本中的静止阶段不能代表普通进程空闲。2026-12-19 的 `wait-probe.exe` 改用定时唤醒，尚未进入 SDK 锁定包。

`--rest-seconds` 为 0–1800 的整数，预热结束后每轮测量前等待指定时间。1440 × 120 秒的计划等待合计 48 小时，另计预热、交互和最后的静止观察。等待阶段多数样本约每秒一次，临近操作时恢复约 100 ms 一次。每轮通过后原子更新 `progress.json`。`samples.csv` 的 `rest` 行不计入轮末趋势。单次间隔超过 5 秒、计划时长不足、脚本未正常退出或缺少尾段证据均不能签收。`qa/verify_delivery.py --soak` 在复核同一程序的交付记录时还会按 CSV 重算趋势、跳升及回落，对照脚本和实际时长。不同程序的部分数据禁止拼接。

交付复核时用 `--long-soak` 单独提供交互长测目录。它同时要求至少 48 小时计划间隔及实测运行时长，并核对末次进度文件中的程序、进程、文档、轮数和资源计数与 CSV 的一致性。`--soak` 仍可单独记录短测。用 `--portable-idle` 复核无脚本的双后端静置长测，三项证据分别计入清单。运行多日测试时可通过 `--diagnostic-exe` 指向已核对 ZIP 内容的独立 `ZanMind.exe` 副本，避免锁住后续构建的输出文件。

TXN10 的配对目录为 `build/test_artifacts/soak48-9bf97af1d72f` 和 `build/test_artifacts/portable-idle-z3zryvzs`。先分别确认交互 `summary.json` 和静置 `report.json` 已生成，再给同一版本的 `qa/verify_delivery.py` 完整命令追加这两个选项。`progress.json` 只用于观察进度。若运行中断，保留原目录及失败记录，另开独立测试，不拼接时长。

### 快速默认渲染压力

快速模式只提交渲染请求。首个窗口稳定等待 1 秒，之后立即连续发送指定数量的 `redraw full`，命令之间没有固定 `wait`。每条请求后紧跟 `dump tree quick-N.json`。UiDriver 的 `waitFullPresent` 门控会在实际呈现到达后才允许下一条命令执行，因此每个成对的 `redraw full` 和 `dump tree` 都是一次完成的 driver 提交验证。当前 UiDriver 默认不输出 `stage=29` 呈现日志，脚本不会依赖该可选 trace。默认 100 次，可用以下命令运行 1,000 次。

```powershell
python -I -B qa/windows_desktop.py qa/desktop_soak.py --quick-redraw --redraws 1000 `
    --redraw-timeout 45 --output-dir D:\soak-evidence\quick-1000
if ($LASTEXITCODE) { throw 'Quick redraw soak failed' }
```

`--redraws` 要求 2–100000。`--redraw-timeout` 是连续两次实际呈现之间允许的无进展时间，默认 45 秒。它只用于快速模式，旧模式的 45 秒轮末超时规则保持不变。快速模式成功时会校验请求编号严格为 `1..N`，然后等待进程自行退出。它不依赖固定延迟判断完成。

`--output-dir` 是本次运行的确切证据目录。目录可以不存在，或必须为空。脚本不会覆盖已有文件。未提供时仍使用 `build/test_artifacts/desktop-soak-*` 的独立临时目录。快速模式在该目录写入 `redraw_samples.csv`，每约 20 ms 采集一次私有内存、句柄、线程、GDI 和 USER 对象计数。窗口卡住时写入 `stuck.json`，其中包含预期和已完成的 driver 请求数、最后资源值和最近 20 条采样。`results.log` 与 `diagnostics.log` 同时保留，分别用于提交验证和进程诊断。

### 使用独立诊断程序

`--diagnostic-exe PATH` 会以相同的隔离环境、合成文档、UiDriver 脚本和输出目录启动指定程序，替代 `build/ZanMind.exe`。它适合运行带同一 GUI 自动化协议的诊断构建或独立验收 exe。程序路径、SHA-256 和 PID 都会写入 `summary.json`。不提供时仍使用现有 `build/ZanMind.exe`。

```powershell
python -I -B qa/windows_desktop.py qa/desktop_soak.py --quick-redraw --redraws 500 `
    --diagnostic-exe D:\build\ZanMind-diagnostic.exe `
    --output-dir D:\soak-evidence\diagnostic-500
```

诊断程序仍须接受文档路径参数并使用 `ZAN_UI_SCRIPT`、`ZAN_UI_OUT` 等现有隔离配置。脚本不会为它编译、注入额外代码或启动网络服务。

脚本沿用 `scripts/test_ai.py` 的程序路径、输出根目录和隔离配置方式，直接使用 `scripts/test_workflows.py` 的 `click` 序列。不编译、不接收外部文档路径。每次在 `build/test_artifacts/desktop-soak-*` 下创建独立目录。子进程清除继承的 `ZAN_UI_*` 和 `ZANMIND_*` 配置，重定向 `LOCALAPPDATA`、`HOME`、`XDG_CONFIG_HOME`、`XDG_STATE_HOME` 和 `ZAN_UI_OUT`。只打开新建的 `ZanMind/soak.xmind`。AI 配置使用合成值和回环地址，脚本只查看来源并取消，不启动模型服务器，也不点击发送或连接测试。

## 每轮操作和证据

加载后先重置缩放。每次点击后等待 350 ms 并重绘。每轮保存六份界面树，在该轮取样后检查相应的可见、启用控件及内容。

| 文件名后缀 | 操作与检查 |
| --- | --- |
| `-board.json` | 打开看板，待办列翻到第二页，检查 `Board1Item4Locate` 和关闭按钮 |
| `-filter.json` | 关闭看板并打开筛选，检查首条结果和清除按钮 |
| `-palette.json` | 清除筛选并打开命令面板，检查首条命令和关闭按钮 |
| `-ai.json` | 关闭命令面板并打开 AI 分支对话框，逐行比对来源中的根主题和 17 个合成任务 |
| `-zoom.json` | 取消对话框并放大，检查缩放读数为 120% |
| `-end.json` | 缩小，检查读数回到 100% 且看板入口可用，停留 500 ms |

控制台的 `Running` 行给出证据目录。编号从 1 开始并包含预热轮。`steps.txt` 是实际命令，`results.log` 是 UiDriver 日志。标准输出和标准错误直接写入 `diagnostics.log`，避免采样期间未读取的管道堵塞。`DONE pass=0` 表示脚本没有内嵌探针断言，界面树检查由 Python 执行，需同时查看 `summary.json` 的 `verified`、`sample_count` 和 `passed`。摘要还记录带时区的起止时间、进程号、程序和输入文件的 SHA-256、预热值、测量区间、趋势和失败原因。即使中途失败，只要有两个测量样本就会计算部分趋势，不能据此判为通过。

快速模式不使用六阶段界面树，因此 `verified` 表示已确认的完整旧模式轮数，快速模式应查看 `summary.json.quick.observed_requests`、`summary.json.quick.driver_requests`、`summary.json.passed` 和 `results.log`。只有 `driver_requests` 严格等于 `1..N`，并且每个对应的 `quick-N.json` 存在，才算所有提交已通过 driver 的实际呈现门控。

`samples.csv` 每次等待 100 ms 再读取进程计数，每轮刷新到磁盘。实际间隔含采样开销，以 `seconds` 单调时钟为准。保留原前五列，在其后追加三列。`cycle_end` 有值的行取自 `-end.json` 写完后 100 至 450 ms 的停留窗口。筛选 `phase=measure` 且 `cycle_end` 非空的行即可复算趋势。其余行可用于排查启动和操作期间的峰值。

| CSV 指标 | Windows 数据来源 |
| --- | --- |
| `private_bytes` | `GetProcessMemoryInfo` 的 `PROCESS_MEMORY_COUNTERS_EX.PrivateUsage`，摘要中按 2²⁰ 字节换算为 `private_mib` |
| `handles` | `GetProcessHandleCount` |
| `threads` | Tool Help 进程快照中目标 PID 的 `PROCESSENTRY32W.cntThreads` |
| `gdi_objects` | `GetGuiResources` 的 `GR_GDIOBJECTS` |
| `user_objects` | `GetGuiResources` 的 `GR_USEROBJECTS` |

## 定位跳升与空闲回落

先看 `summary.json` 的 `passed` 和 `unresolved_jumps`。测量期发生跳升后，没有空闲证据的指标标记为 `no_idle_evidence`，空闲后仍超过回落界限的标记为 `above_baseline`。两者均要求复核，脚本退出非零。跳升全部回落且满足其余条件时，`has_jump` 和 `passed` 可以同时为真。`cycle_ranges` 记录测量轮末五项指标的最小值和最大值。未回落不足以断定泄漏。快速重绘模式不做轮末回落判定。

每个测量轮末与上一轮末比较，第一次使用最后一轮预热作参照。单轮增加至少 **4 MiB 私有内存、16 个句柄、4 个线程、8 个 GDI 对象或 8 个 USER 对象** 中的任一项即打印 `JUMP`。这些是诊断用初始阈值，写入 `jump_thresholds`。`jumps` 中每条事件记录 `cycle`、触发的 `metrics` 和全部指标的 `before`、`after`、`delta`。测量途中超时或失败时，`incomplete_jump` 另行比较最后一个测量样本和上一轮末，排查尚未到达下一个轮末的异常。它可能包含仍打开的对话框，不能直接与轮末趋势混用。

指定 `--idle-seconds 30` 后，最后一轮的 500 ms 停留结束，驱动写出 `idle-start.json`，保持画布静止 30 秒，写出 `idle-end.json`，再等待 500 ms 退出。仅两份标记之间的 `phase=idle` 样本参与回落判断。`settle` 和 `exit` 行均排除，避免将进程销毁时的资源释放误判为回落。

- `idle.samples`、`span_seconds` 和 `tail_samples` 分别记录空闲样本数、首末样本间隔和末段样本数。`idle.tail_median` 取最后 3 秒的各项中位数，`idle.delta_from_last_cycle` 为该中位数减去最后一轮读数。
- 每条 `jumps` 事件的 `idle_residual` 为末段中位数减去跳升前的值。对每项触发指标，剩余增量不超过原跳升幅度的 25% 时，`recovered` 对应项为 `true`。例如句柄从 318 升至 422，空闲末段中位数不高于 344 即判为回落。未运行或未完成空闲采样时不生成此结论。
- 多次跳升共用同一个空闲末段，各自与跳升前的读数比较。若线程、GDI 或 USER 与句柄同步变化，可据此选择后续排查方向。各项计数无法直接相加，也不能仅凭同步变化确定原因。

## 判定

退出码 0 表示当前轮数通过全部检查。遇到以下情况返回非零，先查摘要的 `error`、日志尾部和相应编号的界面树。

- 程序首尾 SHA-256 不一致、应用异常退出、诊断日志含 `guard (`、`fatal (` 或 `Unhandled exception`、驱动未完成 `quit` 和 `DONE`、断言或命令错误、隔离设置中出现持久化的 `aiApiKey`。
- 界面树缺失、控件或内容不符、输入文档哈希改变、轮末样本不齐、读取计数器失败或错过取样窗口。
- 快速模式中 `results.log` 缺少任一 `redraw full` 后的 `dump tree -> quick-N.json`，请求编号不连续，或在 `--redraw-timeout` 内没有新的呈现后 dump。失败时保留 `stuck.json` 和 `redraw_samples.csv`，可比较卡住前后的五项资源。
- 连续 45 秒没有新的轮末样本且应用仍未退出，或任一采样超过 1536 MiB 私有内存或 8000 个句柄。此时终止本次子进程并保留已有证据。只在最后一轮完成后给退出时限加上请求的空闲秒数。
- 已请求空闲采样，但缺少起止标记、首末样本间隔比请求时长短超过 0.5 秒、相邻样本间断超过 1 秒或末段不足 3 个样本。
- 任一测量指标触发下表的增长判据。两列中满足任一列即失败。

| 指标 | 首尾中位数增量 | 增量和斜率同时超限 |
| --- | --- | --- |
| 私有内存 | > 32 MiB | 增量 > 8 MiB 且斜率 > 0.25 MiB/轮 |
| 进程句柄 | > 16 | 增量 > 4 且斜率 > 0.10 个/轮 |

排除预热后，各取最前和最后 `max(1, ⌊测量轮数 / 5⌋)` 个轮末样本，增量等于末段中位数减首段中位数。斜率按全部测量轮末样本对轮次做最小二乘线性回归。默认比较第 11–30 轮和第 91–110 轮。中位数降低瞬时波动影响，组合判据用于发现幅度较小的持续增长。以上阈值是本脚本的初始回归判据，尚未用多台机器标定。

通过仅说明该构建在指定工作负载和时长内未触发判据。私有提交量包含运行时和分配器保留的内存，进程句柄总数也不能单独定位资源类型。发现增长时应保留同一构建的原始曲线，延长轮数复测，检查增长是否趋于平台。此流程不覆盖真实大图、保存、模型请求或跨小时空闲，也不能排除更慢的泄漏。

## 2026-12-19 诊断版离线验证

`--self-test --idle-seconds 30` 在 Python 进程中采得 257 个空闲样本，首末间隔 29.953 秒。线程数从 4 升至 8，末段中位数回到 4。GDI 为 0，USER 为 1。合成数据验证了五项指标的跳升与回落标记。模拟驱动时钟验证了默认退出、30 秒空闲、缺失结束标记和操作超时路径。

离线回放下方两次旧版 CSV，分别识别出第 43 轮未完成时及第 107 轮末的句柄跳升，增量均为 104。默认 UI 命令与旧版完整长跑一致。旧数据没有线程、GDI、USER 和空闲采样。此次诊断版验证未启动 ZanMind，应用实测仍待集成运行。

## 2026-12-19 旧版桌面实测

当时的程序 SHA-256 为 `1dd9ea84d5e7ebe75cd1fea701f96e0924c35fa4df4e50c20cfa71ac72d51a92`。以下时间均为北京时间，证据目录均相对于 `build/test_artifacts/`，只保存在本机。

- 初版长跑 `ai-desktop-soak-0zb9uijv` 在第 43 轮清除筛选后 45 秒没有新的轮末样本，00:15:06 超时终止。此前 42 轮界面树经离线复核通过。停顿期间句柄从 318 升至 431，随后停在 422。初版在应用退出后才检查界面树，因此失败摘要中 `verified` 为 0。最终脚本逐轮校验并将进程输出直接写入文件。
- 完整重跑 `desktop-soak-nm5krd11` 从 00:16:08 至 00:24:38，PID 40620，退出码 0。10 轮预热加 100 轮测量，共 1,211 次点击、660 份已校验的界面树和 4,738 条进程采样。`diagnostics.log` 为空，`results.log` 以 `DONE pass=0 fail=0 command_errors=0` 结束。00:24:54 确认测试进程均已退出，桌面释放。

| 指标 | 预热首轮 → 末轮 | 首段中位数 | 末段中位数 | 增量 | 每轮斜率 | 测量轮末范围 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 私有内存（MiB） | 112.27 → 104.66 | 104.56 | 104.47 | −0.094 | +0.0126 | 104.47–110.25 |
| 进程句柄 | 326 → 323 | 324 | 318 | −6 | +0.1889 | 318–423 |

重跑通过脚本判据，稳定性风险仍需跟踪。第 106 轮为 104.47 MiB、318 个句柄，第 107–110 轮为 110.25 MiB、422–423 个句柄，最后一次轮末采样仍未回落。末段 20 个样本的中位数对最后 4 轮跳升不敏感，句柄斜率虽超过 0.10，增量未超过 4。复核时需同时查看 `samples.csv` 最后几轮和 `summary.json` 的最大值。两次运行均出现句柄跳升，现有证据无法判定是否泄漏，也无法确定首次超时原因。

### 独立记录 Windows 退出码

`qa/soak_exit.py` 在交互及两个静置窗口都生成检查点后启动。指定已核实的交互驱动和静置驱动 PID，按此顺序传入 `--drivers`。`--exe` 指固定交互程序，`--interaction` 和 `--portable` 分别指两项长测目录，`--log` 需使用新的 JSONL 文件路径。观察器先复核测试程序摘要、检查点、进程路径和父子关系，再通过系统句柄等待这五个进程退出。它没有终止进程的权限，不改变采样周期。每次退出都会单独刷新本地记录。

按 `exit_100ns` 排序可区分系统记录的实际退出顺序与观察器接收通知的顺序。`all_exits_observed` 仅表示已收齐退出记录。仍须检查持续时间、样本、应用日志、界面动作和归档。观察器本身中断、断电或整组进程同时被终止时可能没有完整回执。保留原始日志，列为未验收。

两项长测均结束后，在 `qa/verify_delivery.py` 的同次核对中传入 `--long-soak`、`--portable-idle` 和 `--soak-exits`。最后一项指向本次观察器的 JSONL。核对程序比对三个应用 PID、启动与退出时间、驱动覆盖的生命周期和五个退出码。应用正常退出但驱动返回失败时仍拒绝通过。不能把短测代入长测参数。

在 Windows 运行 `python -I -B qa/test_soak_exit.py -v` 可独立检查异常退出、错配进程、模拟记录和进度文件占用。普通读取可能阻止 Windows 原子替换。交互及静置驱动写入 `progress.tmp` 后，仅对 Windows 错误 5 或 32 每隔 20 毫秒重试，最多重试 10 次。持续占用时保留上次完整检查点和新临时文件，并报告失败。已启动的旧驱动不会自动加载这一修改。
