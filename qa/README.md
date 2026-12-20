# ZanMind 核心压力与存储故障测试

从项目根目录打开 PowerShell 7。以下流程只使用独立输出，编译器路径按本机 SDK 调整。

```powershell
$src = @(Get-ChildItem packages/Zan.MindMap/src -Recurse -Filter '*.zan' |
    Sort-Object FullName | ForEach-Object { $_.FullName -replace '\\','/' })
New-Item -ItemType Directory -Force build | Out-Null
& ../zan-lang/build/zanc.exe @src qa/MindLifetime.zan --auto-stdlib --check-leaks --checked --strict-runtime -O2 -o build/lifetime.exe
if ($LASTEXITCODE) { throw 'build failed' }
& build/lifetime.exe
if ($LASTEXITCODE) { throw 'lifetime test failed' }
```

`MindLifetime` 每轮创建含普通主题、标注、概要、自由主题的 1,001 个节点，复制、归档再读取。每轮还会计算示例鱼骨图。通过弱引用检查各类主题、布局节点和关系线在调用返回后能否释放，并在第 5、25、50、75 和 100 轮检查孤立环和存活对象数，快照位于 `build/test_artifacts/lifetime-*`。测试进程独占堆，显式启用 Zan 运行时的堆诊断。不要将该诊断入口用于运行中的多线程应用。此测试不包含窗口、图像缓存或长时间用户操作。

将程序输出保留到日志，确认退出码为零。用 `python -I -B qa/lifetime_evidence.py <快照目录> <日志路径>` 对照五轮计数、堆快照总量、类型表与分配位置，并记录快照摘要。`python -I -B qa/test_lifetime_evidence.py` 仅对验证器运行模拟测试。

## 连线与 SVG 回归

```powershell
pwsh -NoProfile -File scripts/test_core.ps1
python -B qa/route_svg.py
pwsh -NoProfile -File scripts/test_core.ps1 -Scale
```

核心测试逐段检查线与节点内部的相交情况，包括两端回穿、折叠、浮动障碍、导入控制点及主骨改道后子刺的位置。SVG 检查在独立的 `build/route-svg-*` 目录生成六种示例、密集障碍与导入曲线共八个文件，读取实际的节点矩形、折线和三次贝塞尔曲线。每条曲线细分为 1,024 段，矩形内缩 0.02 个单位以容纳小数序列化舍入。此检查覆盖路径中心线，文字、箭头宽度、缩放与真实画面另行核对。使用候选 SDK 时先把 `ZANC` 设为该 SDK 编译器的绝对路径。

## Linux 存储故障

`storage_create_integrity.py` 在版本回调期间修改匿名新建文件的边界字节、截短内容、追加数据、权限和扩展属性。每项都应拒绝发布，目标名称应保持不存在，随后重试应生成预期内容、0600 权限且没有扩展属性。入口和固定 SDK 组合见 `build/txn21b/integrity2.ps1`，证据见 `docs/evidence/TXN21b-checkpoint.json`。

需要 SDK 中的 `linux-x64-musl` 工具链，以及支持非特权用户命名空间的 Linux 或 WSL 2 环境。`storage_linux.py` 在私有挂载命名空间内使用独立的 1 MiB tmpfs。它检查写入失败时原文件、未保存标志、文件指纹和临时文件，并在释放空间后验证存档内容。请保持 Python 断言开启。

```powershell
& ../zan-lang/build/zanc.exe @src packages/Zan.MindMap/tests/MindMapTests.zan --auto-stdlib --target linux-x64-musl --check-leaks --checked --strict-runtime -o build/mindmap-musl
if ($LASTEXITCODE) { throw 'build failed' }
wsl -d Ubuntu -- unshare -Ur -m python3 -B qa/storage_linux.py build/mindmap-musl
if ($LASTEXITCODE) { throw 'storage test failed' }
wsl -d Ubuntu -- python3 -B tests/test_save_conflict.py build/mindmap-musl
if ($LASTEXITCODE) { throw 'concurrent save test failed' }
```

Windows 原生并发验收可运行 `python -B tests/test_save_conflict.py`。并发用例会启动独立的测试进程，检查同时写入、同时创建和持锁进程异常终止。真实断电、网络盘以及不遵循该锁协议的其他编辑器需要额外测试。

### 保存权限与失败重试

编译需使用包含 `File.WriteNewBytes` 的 Zan SDK。`storage_linux.py` 在 umask 0022 下检查私有原件、另存为、独占新建、只读及符号链接。测试进程返回 3 表示已拒绝保存且仍保留未保存标志、原路径和磁盘指纹。脚本另查原件字节、链接本身、权限和临时文件。

```powershell
python -I -B qa/windows_desktop.py qa/save_identity.py --language all --readonly
wsl -d Ubuntu --exec python3 -I -B qa/linux_recovery.py --source $elf --permissions
```

`$elf` 为从项目根目录可访问的相对 Linux 程序路径。Windows 在工作簿已编辑时设为只读，检查四种语言的错误提示、未保存对话框和恢复写权限后的重试。Linux 在隔离 Xvfb 内分别设为只读及改成指向相同内容的链接。观察 tmpfs 中真实草稿权限和锁，保存失败后比对原件和草稿，恢复原路径后重试并重开检查任务标记。复制回 Windows 的样本不能证明 Linux 权限，原始权限在 `report.json` 中记录为十进制值。

离线复核 `qa/verify_delivery.py` 时为每个 `save-readonly-*` 目录各传一次 `--readonly`，另传 `--linux-permissions` 和该次 Linux 目录。`qa/evidence_mutations.py` 接受相同参数。原有四语 `--identity` 检查仍单独执行。

## Windows 独立测试桌面

`qa/windows_desktop.py` 在当前 Windows 会话创建独立桌面。启动工作进程后核对桌面名，再执行仓库中的 Python 或 PowerShell 测试。不会切换用户当前输入桌面。每次都在 `build/test_artifacts/private-desktop-*` 中记录输出、错误、PID、桌面名和退出码，并将子进程的退出码交给调用方。它只隔离桌面输入，文件、配置目录和网络仍由各测试脚本控制。

```powershell
python -I -B qa/windows_desktop.py qa/recovery_startup.py --exe build/ZanMind.exe --backend both --rounds 12
if ($LASTEXITCODE) { throw 'Cold start failed' }
python -I -B qa/windows_desktop.py qa/recovery_save.py --exe build/ZanMind.exe --rounds 12
if ($LASTEXITCODE) { throw 'Recovery save failed' }
python -I -B qa/windows_desktop.py qa/desktop_soak.py --diagnostic-exe build/ZanMind.exe --warmup 10 --cycles 100 --idle-seconds 30
if ($LASTEXITCODE) { throw 'Desktop soak failed' }
```

`qa/recovery_save.py` 使用独立的合成文档并行运行默认和 CPU 后端，保留保存前的草稿副本。用 `qa/verify_delivery.py --recovery-save` 指定 `recovery-save-*` 目录，可复核程序、自动草稿和正式文件中的任务进度、保存后的重绘及退出记录和目录清理。每轮耗时包含脚本等待时间。

```powershell
python -I -B qa/windows_desktop.py qa/recovery_save.py --rounds 2 --mutation replace
python -I -B qa/windows_desktop.py qa/recovery_save.py --rounds 2 --mutation touch
```

第一组在应用进程之外用等长、等修改时间的另一份文档替换自动草稿，第二组只将草稿修改时间增加 120 秒。保存应保留外部文件和锁，当前文档应包含本次编辑。用 `qa/verify_delivery.py` 和 `qa/evidence_mutations.py` 的 `--windows-protection 替换目录 时间目录` 复核两组证据。目录见独立桌面的 `stdout.log`。请保留原始卷上的证据，复核会直接读取草稿修改时间。WSL2 的文件从隔离文件系统复制出来，使用原始时间记录。

`python -I -B qa/windows_desktop.py qa/recovery_rotation.py --turns 60` 在默认及 CPU 后端各运行一个进程。每个进程使用单独配置、三个可读草稿、一个被占用草稿、一个损坏草稿。每轮在界面树落盘后检查 Windows 独占锁，最后选择稍后恢复。`qa/verify_delivery.py` 和 `qa/evidence_mutations.py` 都可用 `--recovery-rotation` 指定 `recovery-rotation-*` 目录。至少需要每后端 60 次提示。该测试覆盖同一进程的多次异步切换，冷启动次数单独统计。

## 外部替换与本地历史

`qa/save_identity.py` 在独立桌面编辑合成文档，用修改时间、长度和 CRC32 均相同的另一份归档替换原件。检查首次保存是否保留外部文件、失败提示是否可见、点击新建时是否提示未保存，并恢复原文件后重试。给 `qa/verify_delivery.py` 传入四次 `--identity`，每次指定一种语言的 `save-identity-*` 目录，复核程序摘要、交互记录、四份归档和编辑结果。无人值守时请使用独立桌面。

```powershell
python -I -B qa/windows_desktop.py qa/save_identity.py --language all
if ($LASTEXITCODE) { throw 'External edit protection failed' }
python -I -B qa/windows_desktop.py qa/snapshot_identity.py
if ($LASTEXITCODE) { throw 'Snapshot protection failed' }
python -I -B qa/windows_desktop.py qa/snapshot_transaction.py
if ($LASTEXITCODE) { throw 'Snapshot transaction failed' }
```

`qa/snapshot_identity.py` 分别检查替换后的手动删除、恢复、自动清理以及未被修改的正常删除。给 `qa/verify_delivery.py` 传入四次 `--snapshot`，分别指定四个 `snapshot-*` 目录。程序会重新核对每次的操作顺序、控件、索引和归档。`scripts/test_recovery.py` 单独测试放弃恢复时保留外部替换件。测试使用本机临时配置及生成的数据。未模拟所有文件系统和非协作进程在最终检查之后的竞争。

`qa/snapshot_transaction.py` 使用独立临时目录测试索引占用、归档占用、当前文档路径大小写别名，并在观察到删除意图落盘后终止本次启动的测试子进程。另两个预置磁盘状态模拟删除后中断和无摘要历史条目。`qa/verify_delivery.py --snapshot-transaction` 接受 `snapshot-transaction-*` 目录，复核界面树、操作、退出凭据、索引和剩余归档。

`qa/snapshot_creation.py` 在观察到新索引后终止正在创建快照的进程。重启后新建另一份快照，确认未发布的记录已清理，并保留原始文档和遗留临时文件。另有归档已发布、外部替换和两个标记冲突三种模拟状态。Windows 使用独立桌面，Linux 使用 `unshare`、tmpfs 和离线 Xvfb。复核时分别指定 `--snapshot-creation` 和 `--linux-creation`，传入各自的 `snapshot-creation-*` 目录。

```powershell
python -I -B qa/windows_desktop.py qa/snapshot_creation.py
wsl -d Ubuntu --exec python3 -I -B qa/linux_snapshot_creation.py --source build/linux-delivery/dynamic-sx23ruc4/ZanMind
```

Linux 创建矩阵还包含 `disk-0` 和 `disk-2`。在隔离的 1 MiB tmpfs 分别留下 0 和 2 个空闲块，覆盖预留索引和写入归档两阶段的空间错误，在原窗口重试并复核附件。删除矩阵通过临时绑定挂载阻止替换和删除，解除后重试。Linux 当前文档使用相同路径，Windows 另测大小写别名。

```powershell
$elf = 'build/linux-delivery/dynamic-bknvs6jz/ZanMind'
wsl -d Ubuntu --exec python3 -I -B qa/linux_snapshot_creation.py --source $elf --deletion
wsl -d Ubuntu --exec python3 -I -B qa/linux_recovery.py --source $elf --rounds 12
wsl -d Ubuntu --exec python3 -I -B qa/linux_recovery.py --source $elf --protection --rounds 1
```

将三条命令首行输出的目录分别交给 `qa/verify_delivery.py` 的 `--linux-transaction`、`--linux-recovery`、`--linux-protection`。普通恢复矩阵在每个后端至少运行 12 次冷启动和 12 次草稿保存。保护矩阵保留原时间和文件大小替换草稿，另测只将修改时间增加 120 秒。两种情况均需保留外部文件、完成当前文档保存并正常退出。时间记录来自原临时文件系统，证据复制后的文件时间不用于比较。

`qa/evidence_mutations.py` 只在内存中改变读取的验收记录。传入同一应用的 `--snapshot-transaction` 和 `--soak` 目录，以及 `--rest-precheck` 指定的带间隔预检目录（建议 2 轮预热、3 轮测量、6 秒间隔和 6 秒尾段）。原始记录必须通过，修改后的记录必须全部被拒绝。长测及等待时的 CPU 对照见 [桌面内存验收](../docs/DESKTOP_SOAK.md)。

## 连线避障

`python -I -B qa/route_svg.py` 使用 `ZANC` 指定的 SDK。按 SVG 路径逐段检查节点内部、外框标题和分支穿过关系标签的情况，并检查 81 个自由主题密集排列时的外围绕行在视口内。`tangent.svg` 故意让导入曲线在画布前两个采样点之间折回起点。`ports.svg` 两端各有三边被挡，检查两端都贴合空闲侧并向外绕行。该脚本已加入 Windows 发包前检查。

`python -I -B qa/windows_desktop.py qa/route_ports.py` 在 Windows 150% 缩放、默认后端、中文界面及 2040×1260 窗口打开合成 XMind 文件。按界面树裁出画布，检查八个自由主题的文字区域、两端的外侧连线及跨越障碍的线段。颜色和检测区域仅适用于此环境和默认配色。用 `qa/verify_delivery.py --ports` 指定 `stdout.log` 中的 `ai-port-check-*` 目录，可对照安装包所用程序重新读取文档、原始像素和退出记录。

追加 `--offset`，分别使用默认后端和 `--backend cpu`，得到两个 `ai-offset-check-*` 目录。此例在起点和终点的四边中点都放置障碍，只在上沿留出偏离中心的空段。`offset.svg` 检查端点、垂直引线及所有节点内部。桌面实测检查十个自由主题的文字、起点、虚线横段及终点箭头。将 `--offset-routes 默认目录 CPU目录` 和 `--linux-routes Linux目录` 同时传给 `qa/verify_delivery.py` 和 `qa/evidence_mutations.py`。三组画布必须使用相同字节的 XMind。存在 `--linux-fonts` 时，两套字体也要提供此用例。

扩展几何回归使用 `qa/RouteOpenings.zan`。与 `qa/RouteSvg.zan` 相同，编译时传入 `packages/Zan.MindMap/src` 下全部 Zan 源码，参数使用 `--auto-stdlib --strict-runtime --checked -O2`，Linux 交叉编译另加 `--target linux-x64-musl`。两次编译分别使用全新的绝对路径 `ZAN_RUNTIME_CACHE_DIR`，生成程序在各自空目录中运行。执行 `python -I -B qa/route_openings.py Windows输出目录 Linux输出目录`，比较全部 32 个文件，覆盖四种出边、四种入边和两种镜像方向。此项单独记录，未计入打包脚本的 11 张 SVG。

在相同环境加 `--branch` 打开组织结构图，检查紧贴子节点的自由主题、绕行的三段父子线和移位后的快捷添加按钮。将 `ai-branch-check-*` 目录传给 `qa/verify_delivery.py --branch`。`qa/route_svg.py` 的 `branch.svg` 使用无头测量器，按实际节点尺寸放置自由主题，检查两端贴合、避障和三段正交连线。桌面像素与 SVG 几何各自验收。

两个样例均可追加 `--backend cpu` 单独录制。复核时追加 `--cpu-routes CPU关系线目录 CPU父子线目录`，分别与默认后端核对输入文档及程序。不同渲染器的抗锯齿结果可能不同。用 `qa/evidence_mutations.py --branch 默认父子线目录` 在内存中模拟三段断线、按钮盖字、文字缺失等情形。

单独执行 `python -I -B qa/windows_desktop.py qa/route_ports.py --fold` 和追加 `--backend cpu` 的同一命令，收集 `ai-branch-fold-*`。复核时同时传入 `--ports`、`--branch`、`--cpu-routes` 和 `--fold-routes 默认折叠目录 CPU折叠目录`。前后两次点击移位后的折叠按钮，核对初始状态、隐藏子节点时仍然可见的自由主题以及展开后完整恢复的分支区域。

WSL2 的录制示例为 `wsl -d Ubuntu --exec python3 -I -B qa/linux_routes.py --source build/linux-delivery/dynamic-e5k__i2b/ZanMind`。替换为当次构建的 ELF，保留输出的 `routes-*` 目录。在 Windows 上给 `qa/verify_delivery.py` 和 `qa/evidence_mutations.py` 的完整命令各追加 `--linux-routes build/linux-delivery/routes-c80lp20c`，使用本次录制路径替换示例。前者对照 DEB 程序、固定 XMind 字节、操作日志、控件树和四帧原始像素，后者在内存中模拟断线、穿线、折叠失效及记录异常。

Linux 使用断网命名空间和 144 DPI Xvfb，实际客户区为 1360×808，画布为 592×658。判定区域仅适用于这组尺寸。中英文界面文字、中文字体覆盖和真实显示器缩放还需单独检查。`route_fixture.py` 固定 ZIP 创建平台，Linux 录制不需要 Pillow。

## Windows 并发恢复

```powershell
python -I -B qa/windows_desktop.py qa/recovery_parallel.py --exe build/ZanMind.exe
python -I -B qa/windows_desktop.py qa/recovery_parallel.py --exe build/ZanMind.exe --save
```

`--save` 单独运行 8 批共 32 个实时保存会话。每批核对各进程 PID、实际处理器掩码、启动时间和运行时退出记录，并要求四个进程至少共同运行 12 秒。采集不完整时保留首轮目录，用新目录重测，不能从退出记录回填启动信息。

在至少四个可用逻辑处理器的 Windows 主机上运行。脚本仅限制独立测试进程及其子进程的处理器范围。每组运行四个独立配置的应用，默认和 CPU 后端各两个，轮换使用 1、2、4 个和全部可用逻辑处理器，共 32 组。测试使用合成草稿，不更改用户资料。记录子进程实际处理器掩码及同时存活区间，未测量线程同时执行指令的时间。

将独立桌面 `stdout.log` 打印的 `recovery-parallel-*` 目录传给 `qa/verify_delivery.py` 和 `qa/evidence_mutations.py` 的 `--parallel-recovery`。复核检查进程重叠、程序摘要、恢复提示、退出、草稿保留及 `Zan/logs/zan_crash.log`。常规冷启动、保存、轮换和外部草稿变更同样保留运行时日志。用 `qa/evidence_mutations.py --cold 冷启动目录` 检查退出码正常但运行时日志不完整、有异常计数或进程不符的情况。

给上面的录制命令追加 `--save` 可运行八组四进程并发保存。每个进程独立打开测试文档，在待办板上修改进度，检查自动恢复副本，再保存、重绘并退出。给两条复核命令各追加 `--parallel-save save-parallel-目录`。复核以每个进程的运行时日志计算各组共同存活时长，另核对进程、后端、草稿、最终文件、清理结果和完整操作顺序。测试不模拟多个进程写入同一文档。

### Windows 本地符号留存

`python -I -B qa/windows_symbols.py --sdk $sdk --release $release` 需要同次源文件、已解包的 SDK 以及未签名本地发布目录。使用独立运行时缓存和 LLD 输入归档，在新目录重新编译。第一次编译仅允许 PE 时间戳变化。再次链接时使用原始时间戳并输出符号表，最终 EXE 必须与便携包内程序逐字节一致。归档、对象、符号及日志仅供本机诊断，不放入安装包。

给交付复核追加 `--windows-symbols $symbols`，给反例复核追加 `--windows-symbols $symbols $release`。`$symbols` 为打印的 `windows-symbols-*` 目录。定位故障前先核对会话程序摘要。不同程序的同一偏移不能作为故障函数证据。

`qa/route_canvas.py` 需要 Pillow。当前录制按 Windows 150% 缩放、中文默认界面及 2040×1260 窗口选择六种布局。比对前需在同一显示环境留存人工复核过的参考会话。当前工作区可用 `build/test_artifacts/ai-routes-final-kqopz8i7`。用已有会话离线比对时无需启动应用。

```powershell
$reference = 'build/test_artifacts/ai-routes-final-kqopz8i7'
python -I -B qa/route_canvas.py $reference --current build/test_artifacts/ai-routes-render0259-jnm7ulp0
if ($LASTEXITCODE) { throw 'Canvas comparison failed' }
python -I -B qa/windows_desktop.py qa/route_canvas.py $reference
if ($LASTEXITCODE) { throw 'Desktop canvas regression' }
```

程序核对退出状态、命令顺序、像素缓冲和每次界面树的画布范围。`build/test_artifacts/route-comparison-*/report.json` 记录 RGB 原始像素摘要和差异矩形，目录中保留六张画布及发生变化的差分图。更换字体、DPI 或后端后应重新审图。像素比对只用于复核同一环境中的外观，仍需独立运行路径几何检查。

`qa/verify_delivery.py` 的 `--canvas` 接受上述比对目录。会重新读取两组 ZPX 像素、界面树、命令和退出记录，确认本次录制程序的 SHA-256 与 Windows 安装包验收记录一致，再逐张核对裁出的 PNG。历史会话缺少 `exe.sha256` 时只能用作参考。

## SDK 自举与应用代码生成

`qa/bootstrap_codegen.py` 从本地 SDK 压缩包和自举验收目录核对默认编译器与第三代编译器的身份。确认当前应用源码、嵌入资源及自动渲染版 Linux 构建输入一致后，禁用构建缓存，使用第三代编译器重新生成 `ZanMind.o` 并比较全部字节。它只覆盖这一组应用输入，不能证明两个编译器对任意程序行为一致。

```powershell
python -I -B qa/bootstrap_codegen.py --sdk build/p0-sdk-0336/zan-sdk-candidate-0.2.22-win-x64.zip --bootstrap build/p0-sdk-0336/bootstrap --build build/linux-delivery/dynamic-17cid7mv
```

## Windows SDK 并行冷编译

```powershell
$sdk = 'build/p0-sdk-0552/zan-sdk-candidate-0.2.22-win-x64'
python -I -B qa/sdk_parallel.py --sdk $sdk
python -I -B qa/sdk_parallel.py --sdk $sdk --checked
python -I -B qa/sdk_parallel.py --sdk $sdk --rounds 6
python -I -B ../zan-lang/tests/test_runtime_publication.py --compiler "$sdk/toolchain/zanc.exe" --out build/test_artifacts
```

对支持逐文件发布锁的 SDK，在交付复核和反例测试中增加 `--sdk-cache-stress 六轮目录`。它要求额外的独立会话，对三组默认、三组检查模式及六组追加的共享冷缓存检查对象、归档、标记、锁文件和临时文件。测试编译器时仅同组两个进程共享全新目录。其他构建仍使用独立绝对缓存路径。

Windows 另跑 `python -I -B ../zan-lang/tests/test_runtime_publication.py --compiler "$sdk/toolchain/zanc.exe" --out build/test_artifacts`，把新建的 `runtime-publication-*` 目录传给上述两项复核的 `--sdk-publication` 参数。冷、热编译后分别持有核心对象和计时器归档的锁，要求编译失败并保留旧工件。释放锁后重试，再模拟提交标记前中断。离线检查逐次核对命令、编译器、日志、诊断、程序、输出及最终缓存。仅在测试的临时目录内改动标记和对象。

`test_runtime_publication.py` 在 Windows 验证已有缓存复用、陈旧标记、独占锁拒绝写入、解锁修复及模拟中断恢复。最后一项手工构造缺失标记和不完整的对象。操作范围仅限脚本创建的临时目录。进程重叠、持锁反例和模拟中断分别计入证据。

每次执行会打印独立的 `parallel-sdk-*` 目录。默认使用相邻工作区 `../zan-packages-split/zan-appupdate/tests/conformance` 中的 `app_update` 和 `app_update_persistence`。两个进程共用一组新建的缓存，分别在隔离目录中编译及运行。两种算术模式各执行三组，记录开始和结束时间、实际命令、编译日志、程序及输出摘要。

完整复核时给 `qa/verify_delivery.py` 加上 `--sdk-parallel 默认目录 检查目录`，保留 SDK ZIP 同名的解包目录及原始测试源文件。复核会检查每组编译时间重叠、冷编译日志、共享核心对象路径、自动加载源码与候选清单的一致性，以及两个程序的实际输出。`qa/evidence_mutations.py --parallel-inputs SDK解包目录 默认目录 检查目录` 对上述检查追加反例。编译进程时间重叠无法证明某个特定的缓存写入顺序。

## SDK 安装器

在 Windows 工作区根目录使用同一份自举通过的 SDK、ZIP、验收报告及匹配的本地应用发布目录。将 `$release` 指向本轮 `Verified release` 输出路径。示例采用本机 DevEco 和 WiX 路径，测试源码和 APK 工具来自相邻 `zan-lang` 工作区。WSL2 Ubuntu 需安装 Python 3.11 以上、Java、dpkg-deb、ar 和 GnuPG。

```powershell
$sdk = 'build/p0-sdk-0631/zan-sdk-candidate-0.2.22-win-x64'
$bootstrap = 'build/p0-sdk-0631/bootstrap'
$apk = '../zan-lang/toolchain/apk-shell'
$hap = 'C:/Program Files/Huawei/DevEco Studio/sdk/default/openharmony/toolchains/lib/hap-sign-tool.jar'
python -I -B qa/sdk_installers.py --sdk $sdk --bootstrap $bootstrap --msi-release $release --wix build/tools/wix/wix.exe --apk-shell $apk --hap-tool $hap
wsl -d Ubuntu --exec unshare -Urn python3 -I -B qa/sdk_installers.py --sdk $sdk --bootstrap $bootstrap --apk-shell $apk
```

`--msi-release` 会把便携 ZIP 内已核对的程序封装为随机产品标识的测试 MSI，在当前用户下实际安装、升级、测试拒绝降级并卸载。正式产品升级需另验。测试 APK 使用临时 JKS，HAP 只检查真实工具拒绝未签名包，iOS 成功路径使用模拟。Linux 使用临时密钥对测试 DEB 做签名、验签和改包拒绝检查。强制签名平台仍需实际签名产物和设备证据。

保存两次输出的 `installer-check-*` 目录，包含 `tests.log`、`report.json` 和跳过原因。给 `qa/verify_delivery.py` 加 `--sdk-installers Windows目录 Linux目录`，给 `qa/evidence_mutations.py` 加 `--installer-inputs SDK解包目录 Windows目录 Linux目录`。复核逐项比对框架事件和日志、签名检查、程序和脚本摘要。外部 WiX 与 DevEco 工具的摘要仅用于追溯。平台跳过单列，不计入通过。

### Windows 访问控制与 Linux 共享文档

使用与候选 SDK 配套编译的核心测试程序。所有权限变更仅施加在各测试生成的临时文件上。Windows 检查文档所有者与 DACL，未采集审计规则。拒写用例直接尝试非截断写入来验证限制已生效。Linux 共享用例应在支持 POSIX ACL 的本地文件系统中运行，检查实际用户、组、权限位和命名用户访问列表。不要把挂载盘上的结果归入原生 Linux。

```powershell
pwsh -NoProfile -File qa/storage_windows.ps1 build/mindmap_tests.exe
python -I -B qa/windows_desktop.py qa/save_identity.py --language all --deny-write
wsl -d Ubuntu --exec python3 -I -B qa/storage_sharing.py build/txn15-core-musl
```

桌面测试在已编辑的文档上动态禁止写入，记录拒写前后和恢复写入后的权限摘要，核实未保存提示、重试后的归档内容和进程退出。`qa/verify_delivery.py` 和 `qa/evidence_mutations.py` 都支持重复四次 `--deny-write` 参数，每次指定一个不同语言的 `save-acl-*` 目录。此项与只读属性和外部内容替换分别验收。

### Linux 私有草稿与共享原件分开复核

以 WSL2 为例，`/tmp` 是 Linux 本地测试目录，`build/txn15` 在本机映射到 Windows 9p 挂载盘。可先用 `stat -f` 查看实际文件系统。挂载盘用例只适用于忽略 0600 权限的环境，未复现该前提会直接报错。此项仅验拒绝写入，不能当作支持该盘读写的证据。

```powershell
wsl -d Ubuntu --exec python3 -I -B tests/test_save_conflict.py build/txn15-core-musl --parent /tmp
wsl -d Ubuntu --exec python3 -I -B qa/storage_sharing.py build/txn15-core-musl
wsl -d Ubuntu --exec python3 -I -B qa/storage_denied.py build/txn15-core-musl
wsl -d Ubuntu --exec python3 -I -B qa/storage_mount.py build/txn15-core-musl --parent build/txn15
wsl -d Ubuntu --exec python3 -I -B qa/linux_recovery.py --source build/linux-delivery/dynamic-hbk3a11q/ZanMind --permissions --shared
```

`--permissions` 复核 0600 原件，`--permissions --shared` 独立复核 0640 和 0660 原件。交付复核时分别指定 `--linux-permissions` 和 `--linux-shared`。离线复核根据原始界面树、退出、归档、权限记录及构建摘要交叉检查，Windows 工作区的复制件无法复原 Linux 原始权限，不能据复制件重新推断访问权限。

### 硬链接与附加数据

`$winCore` 和 `$linuxCore` 分别指向含 `--save-worker` 与 `--save-as-worker` 的 Windows、Linux 核心测试程序，`$elf` 指向 Linux 桌面程序。WSL 内使用 Linux 路径。Windows 应在 NTFS 上运行，Linux 临时目录需支持硬链接及 `user.*` 属性。

```powershell
python -I -B qa/storage_metadata.py $winCore
wsl -d Ubuntu --exec python3 -I -B qa/storage_metadata.py $linuxCore
python -I -B qa/windows_desktop.py qa/save_identity.py --language all --metadata hardlink
python -I -B qa/windows_desktop.py qa/save_identity.py --language all --metadata stream
wsl -d Ubuntu --exec python3 -I -B qa/linux_recovery.py --source $elf --permissions --metadata
```

核心测试覆盖重存和另存覆盖。桌面测试在打开文件后添加测试元数据，检查拒写、原件和未保存提示，随后仅移除测试夹具并重试。`qa/verify_delivery.py` 和 `qa/evidence_mutations.py` 均按语言各传一次 `--hardlink save-hardlink-…` 和 `--stream save-stream-…`，另传一次 `--linux-metadata` 及对应会话目录。请传完整路径。真实文件出现该提示时应另存到新路径，保留原件。

`storage_denied.py` 需要有附加组的普通 Linux 用户。重存与另存覆盖各测三种拒写条件，包括原件与临时文件属组不同、ACL 掩码允许写而所有者无写权限、原件带执行位。脚本在 `/tmp` 内检查原件及另存目标的设备号、inode、所有者、属组、模式、时间、ACL、内容和未保存状态。

### 保存提交前的并发改动与强制中断

在仓库根目录用 PowerShell 7 运行。`$compiler` 指向已核对摘要的 Windows SDK `toolchain/zanc.exe`。每次使用新目录，保留已有记录。测试程序利用版本检查回调在刷新文件并取得保存锁后暂停。仅在临时目录操作合成文件。

Windows 驱动要求临时目录位于本机固定 NTFS 卷。`protected.exe`、`create.exe` 分别通过默认入口验证覆盖和新建，`link.exe` 直接调用 SDK 并在发布链接后、关闭句柄前暂停。`storage_windows_replace.py` 输出 `protected.json`，共 36 项，包括发布前 16 次和发布后 8 次强杀。Windows 打包时自动执行。Linux 驱动先用默认入口编译 `anonymous.exe`，运行 `storage_anonymous_replace.py`，要求 `/tmp` 支持 `O_TMPFILE`。`anonymous.json` 包含强杀 8 次、保存成功、父目录替换、同内容换文件、原件及暂存修改等 20 项。强杀发生在 `linkat` 之前，不能证明 `linkat` 和 `renameat` 之间无残留。

两端随后以 `QA_NAMED_STAGE` 单独编译 `barrier.exe`，直接调用具名回退方法。这个符号只影响测试入口。TXN22 及更早的 Windows `barrier.exe` 使用当时的默认入口。回退测试不能代替真实网络卷或不支持相应能力的磁盘。

```powershell
$run = 'build/late-' + [guid]::NewGuid().ToString('N')
pwsh -NoProfile -File qa/test_storage_late.ps1 -Compiler $compiler -Platform win -OutputDirectory "$run-win"
pwsh -NoProfile -File qa/test_storage_late.ps1 -Compiler $compiler -Platform linux -OutputDirectory "$run-linux"
python -I -B qa/storage_stage_integrity.py "$run-win/barrier.exe"
wsl -d Ubuntu --exec python3 -I -B qa/storage_stage_integrity.py "$run-linux/barrier.exe"
python -I -B qa/storage_stage_identity.py "$run-win/barrier.exe"
wsl -d Ubuntu --exec python3 -I -B qa/storage_stage_identity.py "$run-linux/barrier.exe"
python -I -B qa/storage_destination_identity.py "$run-win/barrier.exe"
wsl -d Ubuntu --exec python3 -I -B qa/storage_destination_identity.py "$run-linux/barrier.exe"
python -I -B qa/storage_late_permissions.py "$run-win/barrier.exe"
wsl -d Ubuntu --exec python3 -I -B qa/storage_late_permissions.py "$run-linux/barrier.exe"
python -I -B qa/storage_interruption.py "$run-win/barrier.exe" --rounds 8
wsl -d Ubuntu --exec python3 -I -B qa/storage_interruption.py "$run-linux/barrier.exe" --rounds 8
```

`report.json` 中 3、4、5 分别表示附加信息或硬链接、只读、原文变化引发的拒写，重试应为 0。权限测试单独核对 Windows 所有者、DACL 和 Linux 命名访问条目。`storage_interruption.py` 核对第二进程的锁冲突、强制结束第一个写入进程后的原件、重试及遗留暂存文件。脚本退出 0 表示复现了具名残留，验收清单中仍须标为失败。测试结束时仅清理自己的临时目录。生产环境切勿按文件名批量删除，可能涉及仍在运行的保存操作。强制结束进程不能代表物理断电。

在保有原始记录的工作区复核 TXN22。第一条只使用模拟记录。第二条核对索引中两端三个夹具及对应报告的 SHA-256、运行平台、进程、退出码、残留数据摘要和重试结果。返回 `1` 表示已核实具名残留，返回 `2` 表示证据不完整或不匹配，均不能签收。

```powershell
python -I -B qa/test_storage_replace_evidence.py
python -I -B qa/storage_replace_evidence.py docs/evidence/TXN22-checkpoint.json build/txn22
```

`storage_stage_integrity.py` 在暂存完成后修改合成数据，核对截短、等长覆盖、追加、换文件和原件同时改动五种情况。每项均要求拒写、保留两边数据、重试成功。Windows 发布流程会自动执行。`StageBoundary.zan` 是独立边界测试，只允许在新建且仅含 `stage-boundary-fixture` 标志文件的测试目录内运行。TXN17 本地复测脚本为 `build/txn17/boundary.ps1` 与 `build/txn17/boundary.py`。

`storage_stage_identity.py` 要求 SDK 带有 `System.IO.FileStage`。程序持有保存锁时，夹具换入内容与修改时间完全一致的独立文件，交叉测试附加信息和原文是否发生变化。Windows 若拒绝直接替换打开的文件，夹具以两次改名完成替换，并再次验证文件 ID。四项都应返回冲突 5，保留替换件、附加信息与原件，重试返回 0。该测试只覆盖版本回调期间发生的操作。

`storage_destination_identity.py` 要求 SDK 带有 `FileStage.ConfirmReplacement`。用强制具名夹具分别检查两次改名、直接替换和原先不存在的目标突然出现，每种四轮。内容、修改时间与权限模式相同的替换件也必须保留。Windows 若拒绝直接替换，报告的 `actual` 记录实际采用的改名操作。要求每次退出 5、无暂存文件遗留、重试退出 0。编译 `StageLifetime.zan` 时传入 `--define QA_NAMED_STAGE` 可单独检查具名路径的句柄释放。以上测试不覆盖最后一次身份检查与改名之间的并发更改。

在保存了原始 `build/txn24/` 的本机上，可分别复核原稿身份与中断残留。第一个校验器应退出 0，第二个因具名强杀残留退出 1。单元测试仅检查模拟证据。

```powershell
python -I -B qa/test_storage_destination_evidence.py
python -I -B qa/storage_destination_evidence.py docs/evidence/TXN24-checkpoint.json build/txn24
python -I -B qa/storage_replace_evidence.py docs/evidence/TXN24-checkpoint.json build/txn24
```

`storage_stage_attachments.py` 保持文件身份与主数据不变，增加链接或附加数据，检查冲突时不能清理外部更改。`StageLifetime.zan` 需要与核心源码一起编译，运行方式见 `build/txn19/handles.ps1`。同一写入进程连续执行 405 组冲突和重试，第 5 组预热完成后每 100 组比较进程句柄或文件描述符中位数。

`storage_stage_permissions.py` 在刷盘后更改暂存文件权限。Windows 修改 DACL，Linux 分别改动权限位和命名 ACL，后者保持 0600。每种情况都覆盖原件不变和原件同时被编辑，要求返回冲突 5，完整保留两份文件及权限，重试成功。Windows 发布脚本会运行本机分项。Linux 还需在支持访问 ACL 的文件系统复测，并在忽略 0600 的挂载目录用 `storage_mount.py` 检查拒写及清理。

```powershell
python -I -B qa/storage_stage_permissions.py "$run-win/barrier.exe"
wsl -d Ubuntu --exec python3 -I -B qa/storage_stage_permissions.py "$run-linux/barrier.exe"
python -I -B qa/storage_stage_attachments.py "$run-win/barrier.exe"
wsl -d Ubuntu --exec python3 -I -B qa/storage_stage_attachments.py "$run-linux/barrier.exe"
python -I -B qa/storage_stage_lifetime.py build/txn19/handles-win.exe
wsl -d Ubuntu --exec python3 -I -B qa/storage_stage_lifetime.py build/txn19/handles-linux.exe
```

`python -I -B qa/test_window_readiness.py -v` 在 Windows 模拟窗口出现延迟、无匹配进程、提前退出、错过首次重绘、系统错误和尺寸不符。真实桌面回归另查对应私有桌面会话的 `window.json`、`exit.json` 和 `results.log`。

### Linux 保存延时诊断

以 WSL2 普通用户在仓库根目录运行。`$elf` 使用相对路径指向同一 Linux 桌面程序。每次使用独立断网 Xvfb 与私有 tmpfs。记录输出首行的会话目录，在 Windows 下把 `$baseline` 和 `$paired` 设为对应的 `build/linux-delivery/save-timing-…` 路径。

```powershell
wsl -d Ubuntu --exec python3 -I -B qa/linux_save_timing.py --source $elf --rounds 3
wsl -d Ubuntu --exec python3 -I -B qa/linux_save_timing.py --source $elf --rounds 4 --cache-pair
foreach ($tool in 'save_timing_evidence', 'save_timing_mutations') {
    python -I -B "qa/$tool.py" $baseline --source $elf --rounds 3
    python -I -B "qa/$tool.py" $paired --source $elf --rounds 4 --cache-pair
}
```

首组轮换默认、`LP_NUM_THREADS=2` 和 CPU 后端。第二组在默认后端轮换独立与复用 Mesa 缓存，复用组第一次也从空缓存开始。约每 50 ms 读取日志，事件时间表示观察时点。核对原始事件、进程、草稿与归档后再解释结果。各实验保留原 24 秒就绪时限，不调整应用和系统配置。

### Windows 长测核对

`python -I -B qa/long_session.py docs/evidence/TXN16.json --startup-only` 只核对启动记录与构建身份。待交互、便携两种渲染和退出观察器都结束后，去掉 `--startup-only` 核对完整样本及退出状态。`python -I -B qa/test_long_session.py -v` 使用临时模拟数据，不能用于真实长测签收。
