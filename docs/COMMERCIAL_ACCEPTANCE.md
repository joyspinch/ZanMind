# ZanMind 与 Zan SDK 商业化验收

当前阶段为候选版本验证。每条记录说明验证的平台和范围。生产签名、物理设备、外部服务或真实用户数据未参与的检查只代表本地结果。`build/` 下的日志只存在于执行验收的工作区，其他机器可用表内的入口重跑。

**正式验收未通过。** 先核对下方的阻断记录，再看各场景的历史证据。旧构建的通过结果不沿用到新构建。正式签收需逐项写明构建及 SDK 身份、环境、测试数据、执行结果和原始证据位置。模拟服务、WSL、交叉编译和目标平台真机分列。桌面端允许空签名，显式签名和平台强制签名都必须验签。外发和上线需另行授权。

### 2026-12-20 TXN24 具名保存的原稿身份与恢复

[TXN24 本机与 WSL2 证据索引](evidence/TXN24-checkpoint.json) 固定 181 份记录。`build/txn24/night/receipts.log` 复核无摘要差异。以下路径相对 `build/txn24/`。本地基线为 ZanMind `f6d2fdb`、SDK `def230b1fc`，包含工作区改动。候选 SDK 从 TXN23c 归档生成，未验证后续远端 SDK 提交。仅使用合成文件，未发布。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN24-BEFORE | 旧版复现覆盖 | `before-win.json`、`before-linux.json` 使用 TXN23c Windows 和 TXN23b Linux 强制具名夹具。各 8 次在版本回调期间换入同内容、同修改时间、同模式但文件 ID 不同的原稿，旧版均覆盖替换件。另测原先没有文件、回调时才出现的目标。`night/before-linux.json` 中 4 次均被覆盖。旧 Windows 夹具输出额外诊断，通用断言提前退出，`night/before-win.exit` 为 1，空报告不计通过。`night/legacy_create.py` 单独复测 4 次，目标保留，退出 6 并提示目标已存在。 |
| P0-TXN24-ID | Windows 本机及 WSL2 定向通过 | `MindFile.zan` 为 `a1eaa8c74ca6`。SDK `FileStage` 保留原稿句柄到最终身份检查，Linux 在复制权限前也比对原稿。新出现的目标只允许排他新建。`late-win/` 和 `late-linux/` 的 `destination_identity.json` 各 12 项均返回冲突 5，外部文件未变，重试退出 0。Windows 已打开目标拒绝直接替换，实际完成 8 次双改名、4 次新建。WSL2 完成双改名、直接替换、新建各 4 次。`night/audit-destination.json` 独立复核。Windows 发布流程已接入此检查并固定脚本摘要，`policy.err` 为 15 项离线模拟测试，`night/destination-tests.log` 为 4 组模拟证据检查。 |
| P0-TXN24-OPEN | **具名强杀残留仍阻断** | `night/audit-replace.json` 及 `night/audit-replace.exit` 核实两端 `QA_NAMED_STAGE` 各 8 次强杀均遗留编辑内容，重试均成功，校验器仍退出 1。默认本机 NTFS 36 项含发布前 16 次及 SDK 发布后 8 次强杀，无残留。WSL2 匿名覆盖 20 项含链接前 8 次强杀，无残留。强制路径不能代表实际非 NTFS 与网络卷。最后一次核对到改名之间的并发变更、Linux 链接至改名窗口、断电及其他文件系统仍待验。 |
| P0-TXN24-REG | 定向通过 | `pinned-win.log` 与 `pinned-linux.log` 分别通过 482 和 475 项，竞争覆盖与排他新建各 8 轮。两端 `boundary-*.log` 各 6 项。`handles-*.json` 强制具名保存各 405 组冲突与重试，五次检查的句柄或文件描述符中位数分别保持 87、3。`late-*.log` 另含暂存内容、身份、权限及附加信息。短测不计长期内存验收。 |
| P0-TXN24-SDK | 本机自举与定向集成通过 | SDK ZIP `6ca4a5b37d8d`。`build/p0-sdk-txn24/changes.json` 仅变更 `FileStage.zan` 和 `LinuxReplacement.zan`。自举第 2、3 代规范化摘要一致，运行探针通过。`sdk-checks.log` 两端各 3 项，`publication.log` 记录缓存占用拒绝及恢复。`sdk-checks.err` 保留目标特性及 `file_reparse_point` 的 W2216 警告。Windows x64 `fba8ed02488e` 与 ARM64 `30650940e257` 均编译链接，`night/*.pe.txt` 核对架构、GUI 子系统与导入。ARM64 未执行，真机、整包安装与新版本回滚未验。 |
| P0-TXN24-RECOVERY | Windows x64 实测通过 | `night/launch.txt` 使用独立桌面运行上述 x64 应用。`recovery-cold-3jewiql6` 两个后端各 12 轮，`recovery-parallel-*` 共 128 路、`save-parallel-z8zgucev` 共 32 路，最短实测重叠分别为 2.719、13.521 秒。`recovery-replace-wpokyhnl` 和 `recovery-touch-zj0dyzfs` 各后端各 2 次，保留同时间替换与仅改时间的外部草稿。原始结果位于 `build/test_artifacts/`，`night/checkpoint.py` 逐项复核进程、退出、文档、草稿和操作记录。 |
| P0-LONG-2154 | 七组旧版仍在运行 | `night/interim.json` 于 21:54 复核 TXN13、15、16、20b、21b、22、23b 的交互及双后端静置。含预热检查点分别为 1018、981、953、876、851、838、806。交互最大采样间隔 1.390 秒，静置 2.469 秒，无采样缺口。15、14、13、2、4、1、3 次资源跳变待终态复核。均未满 48 小时，不能转计 TXN24。 |

### 2026-12-19 TXN23c Windows 交叉链接修复

[SDK 与交叉编译索引](evidence/TXN23c-checkpoint.json) 固定 100 份证据，默认目录为 `build/txn23c/`。SDK ZIP `5af8acb8652b` 与 TXN23b 使用的 `817797519dca` 分列。下方 Windows x64 整包、符号和长测不转计给新 SDK。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN23C-SDK | 修复两套 Windows 交叉工具链的缺库问题 | `build/p0-sdk-txn23c/changes.json` 仅新增 `win-arm64` 和 `win-x64` 工具链的 `libntdll.a`。由 `zan-lang/toolchain/ntdll.def` 的单个函数声明生成，分别重复生成并逐字节比对。`zan-lang/tests/test_windows_stage_imports.py --sdk <SDK目录> --out <输出父目录>` 核对归档架构、标准库依赖、链接产物和导入表，`windows-stage-ezv7yzli/report.json` 中两目标均通过。 |
| P0-TXN23C-ARM | **仅交叉编译通过** | `cross.log` 原先失败的 3 个夹具和核心均链接成功。`arm-app.ps1` 使用 `--target win-arm64 --publish --strip` 编译 52 个源码文件，`app.pe.txt` 核对 `6ec750ab9075` 为 ARM64 GUI 且导入 `ntdll.dll` 中的 `NtSetInformationFile`。未执行 ARM64 程序，真机安装、启动、权限、保存和故障恢复未验。 |
| P0-TXN23C-REG | Windows x64 本机及 WSL2 分项通过 | `pinned-win.log` 核心 `fabf5ea8858b` 通过 482 项，并发新建及覆盖各 8 轮。`late-win/protected.json` 的 36 项通过，含发布前 16 次及发布后 8 次强杀。`late-win/interruption.json` 的具名回退仍有 8 次遗留，阻断未解除。`sdk-checks.log` 两端各 3 项通过。`publication.log` 记录缓存持锁拒绝和恢复。`integration-started.log` 与 `finish-integration.ps1` 用于核对自举、并发编译和 WSL2 安装报告。 |
| P0-TXN23C-BOOT | 本机 SDK 自举及并行编译通过 | [集成索引](evidence/TXN23c-integration.json) 固定 24 份证据。常规和检查模式各 3 轮、缓存压力 6 轮，最短并行重叠分别为 26.078、34.468、13.360 秒。`installer-check-fw3yg71i` 在 WSL2 隔离环境通过 38 项，跳过需 Windows 的 MSI 生命周期和文件共享、DevEco HAP 工具及 macOS PKG 共 4 项。未在新 SDK 上签收 Windows 整包。 |

### 2026-12-19 TXN23b 严格编译修复及跨平台回归

[修正版核心索引](evidence/TXN23b-checkpoint.json) 固定 89 份记录，[集成索引](evidence/TXN23b-integration.json) 固定 55 份。SDK ZIP `817797519dca`。本轮 `MindFile.zan` 为 `b687dd169e47`，对照 `build/txn23/MindFile.zan` 仅增加可空标记。以下默认目录为 `build/txn23b/`。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN23B-WIN | 本机定向通过 | Windows x64 通过 482 项核心测试、6 项边界、405 组冲突及重试。`late-win/protected.json` 的覆盖 `4239907aa69b`、新建 `3cd8e4a8954b` 及链接后夹具 `e8f91e2294d2` 共 36 项通过。发布前 16 次、发布后 8 次强杀无残留，后者直接测试 SDK。`release.log` 为独立桌面的发布流程，实际被测程序固定在 `build/test_artifacts/txn23-pinned/ZanMind.exe`。 |
| P0-TXN23B-RECONCILE | 本地整包复核通过 | [整包索引](evidence/TXN23b.json) 固定 180 份记录。`reconcile.log` 核对 152 项构建输入及 406 个模拟反例，`build/txn23b-symbols.log` 的 `302cc051102a` 映射与实际 EXE 字节一致的重建程序对应。`build/txn23c/final-receipts.log` 核对本轮 9 个索引，TXN23 的旧版 `MindFile.zan` 使用 `build/txn23/MindFile.zan` 复核。 |
| P1-TXN23B-UI | 本机模拟分项通过 | `reconcile.log` 核对 18 个窗口的实际尺寸及进程退出。简中、繁中、英语、西班牙语的 AI 分支预览、快照和保存树在回环模拟服务通过。未验生产模型和真实服务。 |
| P0-LONG-1821 | 七组仍在运行 | [本机预检和旧版中期记录](evidence/TXN23b-local.json) 核对便携版 30 秒双后端预检。18:20 时前六组含预热检查点分别为 221、184、156、80、54、41，交互和双后端静置无采样缺口，15、13、11、2、3、1 次跳变待终态复核。新一组 `soak48-20c1d7abb0b2` 和 `portable-idle-_4hlwzjd` 于 18:21 启动，`pipeline2.log`、`long-launch.log` 及 `exits.jsonl` 仅证明启动和观察器登记。终态复核使用 `python -I -B qa/long_session.py docs/evidence/TXN23b.json`。 |
| P0-TXN23B-GATE | 门禁夹具及短测通过 | [门禁索引](evidence/TXN23b-gate.json) 另按发布日志摘要定位 `staging-f7d91d1865ba4db399d492ffb27ec722`。36 个实测场景独立复核通过，修改报告中的残留数、独占状态、摘要、退出码、重试、竞争结果得到 216 个模拟反例，全部拒绝。`txn23-soak` 预热 10 次后 100 次短测，耗时 554.562 秒，最大采样间隙 0.297 秒。WSL2 元数据与共享权限报告分别拒绝 29、31 个反例。 |
| P0-TXN23B-RECOVERY | Windows 本机通过 | [恢复及回滚索引](evidence/TXN23b-recovery.json) 对照实际 EXE，128 路恢复与 32 路保存最短运行重叠分别为 2.883 和 13.732 秒。默认与 CPU 后端各 12 轮恢复保存，外部替换和仅修改时间各 2 轮。离线便携更新从 `b00f0ab939a8` 到 `20c1d7abb0b2`，核对中断后的回滚、拒绝占用、重试、备份和拒绝重放。独立验签使用临时签名和合成版本 `0.1.1`，未验证生产发布者及线上更新服务。 |
| P0-TXN23B-PACK | 本机未签名交付测试通过 | `build/release-0.1.0-20c1d7abb0b2-c3678e/release.json` 对应 MSI `05f939745893`、便携 ZIP `8ef2a5063b12`。`local-inputs.log` 核对 119 项项目和 33 项 SDK 输入。`build/txn23b-delivery.log` 验证万节点文档、缩放、快照及历史保留。Windows 安装测试 `installer-check-csbx972_` 通过 37 项、跳过 5 项，WSL2 `installer-check-75mo6hew` 通过 38 项、跳过 4 项。跳过项未计通过。未外发。 |
| P0-TXN23B-IDENTITY | 首次比对拒绝，已查明原因 | `pipeline.err` 拒绝与独立编译程序 `37611ff8888f` 摘要不同的程序。`timestamp.json` 确认两个文件大小同为 9,424,896 字节，仅偏移 128、129 两字节不同，均在 PE 时间戳内。`pipeline2.py` 校验其余全部字节，并要求实际 EXE 与固定副本均为 `20c1d7abb0b2`。符号、包和长测仍须以实际程序摘要复核。 |
| P0-TXN23B-LINUX | WSL2 x64 定向通过 | `pinned-linux.log` 475 项，`late-linux/anonymous.json` 20 项，`production/` 47 项，6 项边界和 405 组冲突重试。`rebuild.log` 核对 `dynamic-5ug6oar7` 与 `dynamic-y42gqtr5` 中 ELF `da9e8eb207e8`、目标文件 `35c715fe4610` 一致，自举编译器复现该目标文件。`build/txn23-linux-recovery.log` 两个后端各 12 轮冷启动及保存。 |
| P0-TXN23B-DEB | 首次升级证明失败，更换基线后通过 | `build/txn23-accept2.log` 拒绝使用同一 ELF 证明升级。改用 TXN21b `fd3cb61b722d` 为旧版，`run-2h4ypvei` 和 `accept-5ij8khwg` 在 WSL2 隔离 dpkg 及 Xvfb 下核对安装、升级、卸载及启动，DEB `f7f2eecb9482`。`dpi-pdc_8bsc` 为 Xvfb 缩放验证，物理屏幕与发行版真机未验。 |
| P0-TXN23B-ARM | Linux 模拟通过，Windows 交叉链接失败 | `arm64/run.log` 在 WSL2 x86-64 下用 QEMU 8.2.2 用户态运行，核心 475 项、共享权限 12 组、匿名覆盖 20 项、新建 47 项通过。405 组冲突和重试的描述符中位数均为 3。`run.err` 保留编译器忽略目标特性的警告。`win-arm64/run.err` 中 Windows ARM64 三个夹具和核心均缺 `-lntdll`。 |
| P0-TXN23B-OPEN | **具名回退仍失败** | `replace-audit.json` 及 `replace-audit.exit` 核实两端各 8 次强杀均遗留编辑内容，校验器退出 1。强制回退不能证明真实磁盘行为，默认 NTFS 路径也不能覆盖非 NTFS 和远程卷。未验最后检查至提交间的并发变更、物理断电、真机和长期内存。 |

### 2026-12-19 TXN23 Windows 本地 NTFS 保存中断

[第一轮核心与故障索引](evidence/TXN23-checkpoint.json) 固定 183 份输入和实测证据。`build/txn23/` 中的 `MindFile.zan` 为 `2ac72087cd78`，保留了修正严格空值声明前的源码。SDK ZIP `817797519dca` 沿用编译器 `4dc2b5041781`，相对 TXN22 的候选包仅变更 `WindowsFileStage.zan`、`FileStage.zan` 和 `PlatformNewFile.zan`。下表中未注明目录的日志位于 `build/txn23/`。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN23-API | 本机合成探针，发现数据丢失 | `probe.json` 表明保留关闭时删除标记直接改名会使目标消失。`link.json`、`relative.json` 的 `rename` 事件实际调用硬链接 API，保留临时名上的删除标记。方案仅在支持硬链接的本机固定 NTFS 卷启用，使用父目录句柄发布，不在发布失败后重试其他写法。 |
| P0-TXN23-LOCK | 初次并发失败，调整后通过 | `core.err` 记录四进程全部返回 3。将版本校验保存锁提前到打开原件之前，`core2.log`、`repeat.log` 合计覆盖新建和替换各 56 轮，每轮仅一名写入者成功。`conform.err` 保留 SDK 测试少判空的编译错误，`probe3.err` 保留驱动误读 Windows 拒绝访问错误的失败。 |
| P0-TXN23-NTFS | Windows x64 本机 36 项通过 | `late-win/protected.json` 对应默认覆盖 `e3fbe8d96014`、新建 `82d8197eeffc` 和 SDK 发布后夹具 `d04a3df3a1cf`。发布前强杀 16 次，第二写者被拒，旧文件或空目标保持不变，重试成功。发布后关闭句柄前强杀 8 次，最终文件可读。均无暂存残留，保留未知邻居。另测文件身份、内容、只读、硬链接、附加数据流、权限、占用、同名冲突、空文件及跨块数据。 |
| P0-TXN23-FALLBACK | **仍失败** | 两端以 `QA_NAMED_STAGE` 强制进入具名回退。`late-win/interruption.json` 和 `late-linux/interruption.json` 各 8 次强杀遗留编辑内容，原件保护及重试成功。`replace-audit.json` 和 `replace-audit.exit` 的退出码 1 表示证据有效且存在阻断。`replace-tests.log` 为 6 组模拟校验，`prior-audit.json` 复核旧版。没有实测非 NTFS 盘和网络卷。 |
| P0-TXN23-CORE | 本机及 WSL2 定向通过 | `pinned-win.log`、`pinned-linux.log` 通过 482、475 项，`boundary-*.log` 各 6 项，`handles-*.json` 各 405 组，五次中位数分别为 87 个句柄、3 个描述符。WSL2 `late-linux/anonymous.json` 覆盖 20 项，`production/` 新建 47 项。Linux `linkat` 至 `renameat` 窗口、各端最后一次检查到发布的竞态、实际断电、ARM64 真机未验。 |
| P0-TXN23-SDK | 定向通过 | `ctest.log` 定向 1 项，`sdk-checks.log` 两端各 3 项，`publication.log` 缓存占用与恢复，`sdk.log` 自举，`parallel.log` 常规和检查模式各 3 轮、缓存压力 6 轮。WSL2 隔离 `installer-check-75mo6hew` 通过 38 项、跳过 4 项。`policy.err` 的 15 项发布策略测试均为离线模拟。 |
| P0-TXN23-PUBLISH | **首次发布编译失败** | `build/txn23-release.err` 记录 `--publish` 启用严格空值检查后触发 E3108。Windows 打包在生成新安装包前停止。修正版 `build/txn23b/MindFile.zan` 为 `b687dd169e47`，将初值为空的暂存句柄声明为可空。修正版单独验证。 |
| P0-LONG-1749 | 六组运行中 | `progress/` 的 TXN13、TXN15b、TXN16b、TXN20b、TXN21b、TXN22 含预热检查点分别为 206、169、141、65、39、26，各计划 1450 个。交互和双后端静置无采样缺口。13、11、10、2、1、0 次跳变待终态判定。六组均不能作为修正版长测结果。 |

### 2026-12-19 TXN22 覆盖保存时延迟创建暂存文件名

[核心与故障索引](evidence/TXN22-checkpoint.json) 固定 141 份记录。应用 `MindFile.zan` 为 `d0a68eba361b`，SDK 候选 ZIP `eae75895eabf` 相对 TXN21b 仅变更 `AnonymousFileStage.zan` 和 `LinuxReplacement.zan`。旧版源码映射见 `previous_sources`。下表默认目录为 `build/txn22/`。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN22-REPLACE | WSL2 默认路径 20 项通过 | Linux x86-64 在支持 `O_TMPFILE` 的目录中保留原件及父目录描述符，匿名写入、刷盘、取得版本确认，核对原件身份、权限、附加信息及暂存内容，应用最新 ACL 后才为 `renameat` 创建同目录临时名。`late-linux/anonymous.json` 与 `949558475558` 对应。版本回调期间强杀 8 次均无残留，第二个写入者均被拒，原件未变，重试成功。其余 12 项覆盖正常提交、同内容换文件、父目录替换、主数据、权限、硬链接、ACL 和附加属性变化。 |
| P0-TXN22-NAMED | **强杀残留仍失败** | `late-win/interruption.json` 和 `late-linux/interruption.json` 各 8 次强杀均遗留编辑内容。Windows `220a75528802` 使用默认路径。Linux `96e8d7321882` 由夹具直接调用具名回退方法，未验证真实不支持匿名文件的磁盘。两端原件保护和重试成功，仍有数据泄露风险。另有权限、身份、内容、附加信息拒写及原件权限变化回归通过。 |
| P0-TXN22-AUDIT | 校验器确认存在阻断 | `qa/storage_replace_evidence.py` 对照三个二进制及实测报告，`replace-audit.json` 的 `evidence_valid` 仅说明证据有效。`replace-audit.exit` 为 1，具名残留两组均判失败。`replace-tests.log` 为 5 组模拟测试。 |
| P0-TXN22-CREATE | WSL2 47 项通过 | `production/fresh.exe` 为 `0b3deb2444e4`。`create-after.json` 24 项、`parent-after.json` 12 项、`space.json` 3 项、`integrity.json` 8 项。`creation.err` 保留夹具入口 W2216 异常警告。 |
| P0-TXN22-CORE | 本机及 WSL2 分项通过 | `pinned-win.log` 的 `8422919e1feb` 通过 482 项，`pinned-linux.log` 的 `8146211fa913` 通过 475 项。两端各 8 轮并发新建、8 轮并发覆盖及 6 项分块边界。Linux 12 种共享权限组合一致，忽略 0600 的挂载目录三项均拒写且未留临时文件。 |
| P0-TXN22-SDK | 定向回归通过 | `ctest.log` 的共享树单测和 `sdk-checks.log` 中固定包两端各 3 项通过。`handles-*.json` 各 405 组冲突及重试，5 次中位数均为 Windows 87 个句柄、WSL2 3 个描述符。`publication.log` 核对缓存持锁拒绝及恢复。`policy.err` 为 15 项离线模拟，未使用生产凭据。 |
| P0-TXN22-BOOT | 自举和并行编译通过 | [集成索引](evidence/TXN22-integration.json) 固定 45 份记录。SDK 自举通过，常规和检查模式各 3 轮、缓存压力 6 轮通过。`installer-check-adf9h50m` 的 WSL2 隔离安装测试 38 过 4 跳，跳过项未计通过。 |
| P0-TXN22-ARM | **仅 QEMU 用户态模拟通过** | `arm64/run.log` 记录 WSL2 x86-64 下 QEMU 8.2.2 和 `linux-arm64-musl` 静态 ELF。核心 `07c2018ea2c5` 通过 475 项，另测 12 组共享权限。`388704cb0e0f` 的 20 项覆盖回归含版本回调中强杀 8 次，无残留。`5caa49cabd49` 的 47 项新建回归通过。`0c617f65197e` 完成 405 组冲突及重试，5 次描述符中位数均为 3。`arm64/run.err` 留有目标特性及夹具 W2216 警告。文件系统调用由宿主环境处理，未验 ARM64 原生内核、物理存储或设备安装。 |
| P0-LONG-1653 | 五组仍在运行 | `progress/` 的 TXN13、TXN15b、TXN16b、TXN20b、TXN21b 含预热为 179、142、114、38、12 个检查点，各计划 1450 个。交互及双后端静置无采样缺口。12、10、10、2、0 次跳变待最终静置判断。 |
| P0-TXN22-PACK | 本机整包复核通过，长测待验 | [整包索引](evidence/TXN22.json) 固定 168 份证据。Windows `b00f0ab939a8`，ELF `da9e8eb207e8`，未签名 MSI `c23317025bb6`、ZIP `0fd93d91c7c0`、DEB `f2a34116bc5d`，符号映射 `7be7198b9e25`。`reconcile.log` 核对 115 项项目输入、33 项 SDK 输入、406 个反例、18 个实际窗口和四语本机模拟 AI。安装测试 Windows 37 过 5 跳、WSL2 38 过 4 跳。128 路恢复和 32 路保存最短运行重叠 2.744、13.522 秒。便携更新中断采用合成版本和临时签名。`long-launch.log` 仅核对启动，17:13:43 起的长测尚未完成。 |
| P0-TXN22-OPEN | **未验收** | 默认 Linux 路径已缩短具名时间，`linkat` 至 `renameat` 之间仍有强杀窗口。最后一次身份检查与改名或清理之间的竞态、真实断电、旧内核、ARM64 真机与强制签名验签均待核实。无对外发布。 |

### 2026-12-19 TXN21b 整包复核与证据更正

[整包索引](evidence/TXN21b.json) 固定 169 份记录。[复核记录](evidence/TXN21b-validation.json) 对照原始报告修正了早期索引的范围，另存原始字节于 `build/txn21b/checkpoint.before`。修正后 [故障索引](evidence/TXN21b-checkpoint.json) 固定 114 份记录，覆盖保存的强杀结果与普通冲突测试分列。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN21b-VERIFY | 本机候选复核通过 | Windows `d37e34f56aa9`、ELF `fd3cb61b722d`、SDK `1c99b847606a`。`build/txn21b/reconcile.log` 核对 115 个项目输入及 33 个 SDK 输入、18 个窗口并拒绝 406 份异常证据。四语 AI 使用回环模拟服务。Windows 本地 MSI `61aa97fbc006`、便携 ZIP `a11663d2d7b2`，WSL2 隔离 DEB `6209e32cdffb`。万主题交付通过，符号复编一致。SDK 安装测试 Windows 37 过 5 跳，WSL2 38 过 4 跳。 |
| P0-TXN21b-RECOVERY | 分项通过 | `build/txn21b/verified.json` 核实 Windows 私有桌面并发冷启动 128 会话、并发保存 32 会话，实际最短重叠分别 2.701、13.51 秒。便携更新中断使用临时签名和合成版本。WSL2 双后端恢复、草稿保护、快照事务、权限与元数据验证通过。 |
| P0-TXN21b-LONG | 短测完成，长测启动 | 16:47 开始 `soak48-d37e34f56aa9`，进程 63276。`portable-idle-hbe33b3u` 默认与 CPU 后端进程 15024、50212，观察器 75668。`build/txn21b/long-launch.log` 只核实启动。 |

### 2026-12-19 TXN21b 新建文件在版本确认前不落临时文件名

本轮只改 Linux x86-64 和 ARM64 非 Android 的排他新建路径。实测环境为 WSL2 Ubuntu x86-64，使用合成数据。支持 `O_TMPFILE` 的目录内用匿名文件写入并刷盘，固定父目录描述符，核对内容、权限和目录身份后通过 `linkat` 排他发布，再对原目录刷盘。不支持匿名文件的目录仍有具名回退路径。SDK 候选 ZIP 为 `1c99b847606a`，应用 `MindFile.zan` 为 `dbacbeb443da`。明细索引为 [TXN21b-checkpoint.json](evidence/TXN21b-checkpoint.json)。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN21-CREATE | 旧版失败，本轮 WSL2 分项通过 | `build/txn21/create-before.json` 中 4 次强杀均留下 131073 字节，重试后仍在。`build/txn21b/production/create-after.json` 使用固定 SDK 与主代码编译的 `d0f37c4c94de`，强杀重试、正常、空文件、版本冲突、同名占用和悬空链接各 4 次，刷盘时链接数为零，结束无暂存残留。 |
| P0-TXN21-PARENT | 首版误发布 8 次，修复后 12 项通过 | `build/txn21/parent-before.json` 中 4 次同名目录替换后写入错误位置，另 4 次目录换成符号链接时虽报错却已经写入。`build/txn21b/production/parent-after.json` 中上述两类和父目录移走均拒绝发布，恢复目录后全部重试成功。当前提示仍可能将目录变化归为目标占用。 |
| P0-TXN21-SPACE | WSL2 注入故障 3 项通过 | `build/txn21b/production/space.json` 使用文件长度限制和独立挂载的 tmpfs，分别制造短写、剩零块和剩一块。均拒写，保留未知临时文件，解除限制后成功。 |
| P0-TXN21-INTEGRITY | WSL2 8 项通过 | `build/txn21b/integrity.json` 对 0、边界偏移、追加、截短、权限和附加属性修改逐项拒绝发布，目标保持不存在，重试后恢复为预期内容、0600 权限、无附加属性。 |
| P0-TXN21-SDK | 本机及 WSL2 定向通过 | `build/txn21b/ctest.log` 的 `case_file_write_new` 和 `production/sdk.log` 两个目标通过。Linux 增加同名占用、重复发布、关闭后发布、重复关闭。`lifetime.json` 在固定 SDK 和同字节隔离应用下完成 405 组冲突、占用和重试，5 个采样点的描述符中位数均为 3。 |
| P0-TXN21-OPEN | **仍阻断** | `build/txn21b/interruption.json` 的隔离版已有文件覆盖强杀 8 次仍有残留。Windows、具名回退、最后一次目录检查至发布的竞态、旧内核、ARM64、真实断电及物理设备未完成验收。保留用户数据，禁止按临时文件名或时间批量清理。 |

### 2026-12-19 TXN20b 整包复核与 48 小时长测启动

[整包索引](evidence/TXN20b.json) 固定 182 份记录。Windows `4f109d866784`、Linux `1eb60c274419`、SDK `a00d306d52c9`，仅代表该轮本机候选。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN20b-VERIFY | 本机复核完成 | `build/txn20b/verified.json`、`reconcile.log`、`mutations.log` 核对 115 个项目输入、33 个 SDK 输入，拒绝 406 份异常证据。Windows 私有桌面 `private-desktop-keh77775`，本地 MSI `081301d621de`、便携 ZIP `abaa5b2f6846`，万主题交付通过。符号复编 EXE 一致，MAP `e14e051e818e`。Windows SDK 安装测试 37 过 5 跳。便携更新中断用合成版本与临时签名，四语 AI 用回环模拟服务。 |
| P0-TXN20b-LONG | 短测完成，长测进行中 | `txn20b-soak` 含预热 110 个检查点，1 次跳变，尾段未恢复 0。15:54 开始 `soak48-4f109d866784` 进程 39700，`portable-idle-zqhfsben` 默认与 CPU 后端进程 63404、72492，退出观察器 71124。`build/txn20b/long-launch.log` 仅核实启动。 |
| P0-LONG-1556 | 四组进行中 | `build/txn21b/progress-155646/` 的 TXN13、TXN15b、TXN16b、TXN20b 分别完成 152、115、86、10 个检查点，均含预热，总数各 1450。交互和静置无采样缺口，12、9、9、0 次跳变待尾段核对。 |

### 2026-12-19 TXN20b 接入权限保护并修复挂载目录拒写后的空文件残留

[核心与故障证据索引](evidence/TXN20b-checkpoint.json) 固定 128 份记录。SDK 候选 ZIP `a00d306d52c9` 从 TXN20 `749b58c6ed12` 仅修改 `FileStage.zan`、`LinuxReplacement.zan`。下表默认目录 `build/txn20b/`，`previous_sources` 指向 TXN19 发布输入的原始字节。工作树 `MindFile.zan` 与隔离测试版一致。测试使用本机临时目录、WSL2 及合成文档。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN20b-MOUNT | 初次失败，修复后 WSL2 三项通过 | `build/txn20/drvfs.json` 记录原版本在忽略 0600 的挂载目录上保存、另存、新建时均拒写，分别剩一个 0 字节文件。实测 0777，查询 ACL 返回 95。新版本仅在拒写前核对同一文件身份、所有者与组、权限位、单链接、长度为零且附加属性列表为空后才允许清理此类文件。`core-linux.log` 三次拒写均保留原件，未发布副本，无临时文件。与刷盘后强杀残留分列。 |
| P0-TXN20b-CORE | Windows 本机及 WSL2 分项通过 | `core-win.log` 的 `c0b1eac42d85` 通过 482 项，`core-linux.log` 的 `a1af514676b1` 通过 475 项。Linux 优化版核心使用工作树标准库及隔离的同字节 `MindFile.zan`。两端各 8 轮竞争新建、8 轮覆盖及 6 项分块边界，Linux 另测 12 种共享保存组合。 |
| P0-TXN20b-PERM | 双端分项通过 | 固定 SDK 包下 `late-win/` 的 `c1f2f26890fe`、`late-linux/` 的 `8112ffbfeaec`。暂存权限变更 2、4 项均拒写 5 并保留外部修改，重试成功。身份、附加数据、原件元数据各 4 项，内容 5 项，另验原件权限变化。`policy.err` 中 15 组离线模拟通过，涵盖新增权限检查失败时禁止打包。 |
| P0-TXN20b-SDK | 本机与 WSL2 短测通过 | `ctest.log` 共享树 `case_file_write_new` 通过 1 项。候选包 `sdk-checks.log` 两端各 3 项。`handles-*.json` 各 405 组冲突和重试，5 个采样点中位数分别 87 个句柄、3 个描述符。`lifetime-*.log` 各 100 轮，5 个采样点存活对象 15，循环 0。`handles-linux.err` 保留 WSL 启动等待告警。 |
| P0-TXN20b-GUI | WSL2 首轮两例超时 | ELF `1eb60c274419`，`build/linux-delivery/recovery-q9cwtwje/xattr` 和 `recovery-tcg6ahcg/link` 的 `results.log` 结束于 `wait 6200`，24 秒未产生 `ready.json`，驱动终止进程，未到文件变更步骤。见各自 `exit.json`、`process.json`、上级 `report.json`。原限时串行复测见 `serial.ps1` 与 `build/txn20b-linux-*-retry.log`，并发下根因未定。 |
| P0-TXN20b-PACK | 本机整包复核完成 | `started.log` 登记各驱动。Windows 私有桌面 `private-desktop-keh77775`，`build/txn20b-release.log`。首次便携静置预检驱动在日志创建前退出，见 `precheck.err`，仅补启 `precheck2.ps1`。WSL2 `dynamic-bkmou1c9` 与 `accept-ch3mq6sm` 完成隔离打包及 Xvfb 初检。 |
| P0-LONG-1530 | 旧候选进行中 | `progress-153015/` 的 TXN13、TXN15b、TXN16b 含预热分别 139、102、74 个检查点，交互及双后端静置采样无缺口。9、7、7 次跳变待最终静置判断。 |
| P0-TXN20b-OPEN | **正式验收未通过** | `late-*/interruption.json` 两端各 8 次强杀后仍遗留含编辑数据的暂存文件，原件未变，重试成功。最后检查至改名或清理间的竞态、断电、长期内存和真实平台仍需验证。未外发。 |

[SDK 与 WSL2 集成索引](evidence/TXN20b-integration.json) 固定 60 份记录，含两次超时及原限时串行复测。整包结果见 P0-TXN20b-VERIFY。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN20b-BOOT | 本机通过 | `sdk.log` 自举通过。常规、检查模式各 3 轮及缓存压力 6 轮并行编译均通过。`runtime-publication-jdi8wx2s` 验证持锁拒绝、释放后修复及模拟发布中断。 |
| P0-TXN20b-LINUX | WSL2 分项通过 | `accept-ch3mq6sm` 的 DEB `99b8f8472d1c`，`run-c765wbhg` 在隔离的 dpkg 环境从 TXN19 升级后卸载。`smoke-bdblejd1` 和 `dpi-nm7gifbj` 经 Xvfb 验证 96、144、192 DPI 和 Xft 144。未覆盖物理桌面。 |
| P0-TXN20b-RETRY | 串行复测通过，并发超时未关闭 | `recovery-y_w7jpd9`、`recovery-_0sbom4x` 在原 24 秒限时内各完成两项。分别拒绝 29、31 个错误证据样本，见 `metadata-retry-negative.log` 与 `shared-retry-negative.log`。 |
| P0-TXN20b-INSTALL | WSL2 通过 38 项，跳过 4 项 | `installer-check-udtfmkc9/tests.log` 中 MSI 生命周期需启用 Windows 测试，文件共享冲突需 Windows 语义，未设置 DevEco 验签工具，原生 PKG 需 macOS 工具。各项需单独查目标平台结果，未计通过。真机安装与强制签名验签仍待验。 |
| P0-TXN20b-WIN | 已核实长测启动 | `build/test_artifacts/txn20b-pinned/ZanMind.exe` 为 `4f109d866784`。`after.py` 收齐各会话终态后运行 `reconcile.py`。`start-after.ps1` 仅在复核通过、版本一致、反例数量与尺寸证据满足要求且无既有会话时启动候选长测。按 `long-launch.log`、`long-launch.err` 和 `exits.jsonl` 核实，排队不计入已测时间。 |

[恢复、回滚与系统接口实验索引](evidence/TXN20b-recovery.json) 固定 64 份记录。Windows `4f109d866784`、Linux `1eb60c274419` 和 SDK ZIP `a00d306d52c9`。系统接口实验单独使用 Python 子进程和合成文件。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN20b-RECOVER | Windows 本机分项通过 | `build/txn20b-parallel-recovery.log` 中 128 次并行冷启动，驱动及进程记录最短重叠 2.750、2.770 秒。`build/txn20b-parallel-save.log` 中 32 次并行保存，最短重叠均为 13.563 秒。`build/txn20b-save-loop.log` 另验双后端 24 次。外部替换和修改草稿时间各 4 次。 |
| P0-TXN20b-UPDATE | 本机模拟通过 | `build/txn20b-interruption.log` 从 TXN19 到 TXN20b 的便携更新中断与回滚。使用临时签名及合成版本 0.1.1，生产更新及签名未验。 |
| P0-TXN20b-WSL | WSL2 分项通过 | `recovery-orj9ezul` 冷启动和保存各 24 次，`recovery-y_hle3t0` 保护外部变更草稿 4 次。另核对只读、链接、快照创建及删除恢复。`bootstrap-codegen-z57ev3rf` 自举 gen3 重编对象 `3df5c734687d` 与原对象一致。 |
| P0-TXN20b-PROBE | **系统实验，未接入应用** | `native_probe.py`、`native-win.json` 44 次、`native-linux.json` 36 次。Windows 保留待删除标记时按句柄改名 4 次均被拒绝，取消标记后立即强杀，新建和覆盖各遗留 4 份。WSL2 通过匿名文件直接链接新目标，发布前强杀无残留，发布后强杀仅有目标文件。覆盖已有目标时命名后强杀仍剩 4 份。两个平台的目标冲突用例均保留原件。未验证断电持久性。 |

### 2026-12-19 TXN20 保存时保护外部修改的暂存权限

[权限证据索引](evidence/TXN20-permissions.json) 固定 57 份记录。使用真实文件和保存回调测试程序，未动用户文档。`build/txn20/` 下的 `trial-*.err` 记录首次自动加载重复类型，`isolated-*.err` 记录关闭所有包发现后缺失依赖。`project.ps1` 指定候选 SDK 包目录，`project-*/loaded.txt` 确认只载入一份试验版 `MindFile.zan` 及工作树标准库。桌面整包另验。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN20-LOSS | TXN19 共 6 项失败 | `permissions-19-win.json` 中暂存文件的 DACL 改变后，无论原件是否同时修改，均误删暂存文件。`permissions-19-linux.json` 中两次模式变化、一次命名 ACL 变化后误删，另一次命名 ACL 变化后误提交。命名 ACL 用例将组掩码置零，文件权限位仍为 0600。`txn19-superseded.json` 记录取消尚未启动的长测排队。 |
| P0-TXN20-PERM | 本机及 WSL2 分项通过 | Windows `cad4d343809a` 核对所有者和 DACL，WSL2 `b704f13d8c8f` 核对所有者、组、权限位、访问 ACL 和安全标签，并通过创建时保留的文件描述符同步权限。`project-*/stage_permissions.json` 各 2、4 项均返回冲突 5，原件及外部改动保留，重试均返回 0。另各复测 4 项身份、5 项内容、4 项附加数据、4 项原件元数据及权限变化。 |
| P0-TXN20-OPEN | **未通过** | `project-*/interruption.json` 仍各有 8 次强杀后暂存文件残留。`core-linux.err` 显示 WSL2 挂载目录忽略私有创建权限时 `storage_mount.py` 首项失败。最后检查到改名或删除之间的并发更改、物理断电仍待验。 |

### 2026-12-19 TXN19 保留暂存文件上新增的链接和附加数据

[核心证据索引](evidence/TXN19-checkpoint.json) 固定 77 份记录。SDK 候选 ZIP `6f5ef38d3832` 仅相对 TXN18 调整 `FileStage.zan`、`PlatformNewFile.zan` 和 `LinuxReplacement.zan`。核心和故障注入使用固定编译器及工作树标准库。句柄、边界和 SDK 文件接口测试使用新候选包。下表默认目录为 `build/txn19/`。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN19-LOSS | TXN18 两端各 4 项失败 | `attachments-18-win.json`、`attachments-18-linux.json` 在文件 ID 和主数据不变时，给已刷盘的暂存文件创建硬链接或添加 NTFS 数据流、Linux 用户扩展属性，并分别保持或改动原件。旧程序返回 3 或 5，保留原件但删掉暂存文件名。硬链接场景另一名称仍在，附加数据场景随文件删除。 |
| P0-TXN19-ATTACH | 两端核心分项通过 | `attachments-19-win.json`、`attachments-19-linux.json` 绑定 `07388cf3667f`、`ea44d7dcc43e`。SDK 核对已持有文件的链接数和附加信息，再决定能否发布或清理。各 4 项均拒写 5，保留原件和外部更改，重试均为 0。`late-win/`、`late-linux/` 另各复测 4 项身份变化、5 项内容变化、4 项原件元数据变化及权限。 |
| P0-TXN19-CORE | Windows 本机和 WSL2 musl 分项通过 | `core-win.log` 的 `a8b332c0764f` 通过 482 项，`core-linux.log` 的 `433ad89fcff4` 通过 475 项，含另测并行新建和覆盖、权限与满盘恢复。`boundary-*.log` 各 6 项通过。`sdk-checks.log` 两端各 3 项，编译器警告保留在 `sdk-checks.err`。 |
| P0-TXN19-HANDLES | 短测通过 | `qa/StageLifetime.zan` 和 `qa/storage_stage_lifetime.py` 在同一进程内连续执行 405 组拒写与重试，检查原件、最终内容及临时文件。第 5、105、205、305、405 组后各采样 5 次，`handles-win.json` 句柄中位数均为 87，`handles-linux.json` 文件描述符中位数均为 3。未代替长期内存测试。 |
| P0-TXN19-OPEN | **正式验收未通过** | `late-*/interruption.json` 仍各有 8 次强杀后残留。最后检查至文件操作间的竞态、设备断电、远程文件系统及真实平台待验。完整桌面包及长期结果须另行核对。 |

[SDK、WSL2 与旧版回放索引](evidence/TXN19-integration.json) 固定 84 份证据。`txn18_replay` 只指 TXN18 的 Windows 程序。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN19-SDK | 分项通过 | `sdk.log` 自举通过。普通、检查模式各 3 轮、另 6 轮缓存压力通过。`runtime-publication-bvlqco0y` 复核缓存锁、修复及模拟中断。`lifetime-*.log` 两端各 100 轮，5 个采样点存活对象均为 15，无循环引用。`policy.err` 15 组离线测试通过，含新附加信息测试失败时阻止打包。 |
| P0-TXN19-WSL | WSL2 分项通过 | `dynamic-vq_z9kbe` 的 ELF `f29c47b3562d`、`accept-rqlra6of` 的 DEB `db4d05b0f07e`，`run-l_581eqi` 从 TXN18 升级，`smoke-_mf39mik` 和 `dpi-xbf65_2v` 通过。`recovery-gy3scs_i`、`recovery-mupknocc` 拒绝 29、31 个反例。`installer-check-_c09jksc` 安装器测试通过 38 项，跳过 4 项。 |
| P0-TXN19-WIN | 本机整包复核完成，因权限缺陷淘汰 | [本机索引](evidence/TXN19-local.json) 170 份，`a012f09a36cf`，私有桌面 `private-desktop-6o2l1o6b`。`build/release-0.1.0-a012f09a36cf-3f16fa` 核对 113 个项目输入、33 个 SDK 输入及 18 个窗口，拒绝 406 个反例，四语 AI 仅本机模拟。日志混合编码导致首次读取失败，`local.py` 逐行提取 ASCII 会话路径，保留原日志。`txn19-soak/summary.json` 含预热 110 项通过，无跳变。未启动 48 小时长测，见 P0-TXN20-LOSS。 |
| P0-LONG-1507 | 旧候选进行中 | `progress-150724/` 启动身份与采样复核。TXN13、TXN15b、TXN16b 含预热分别 128、91、63 个检查点，交互与静置无采样缺口，8、5、5 个跳变待最后静置复核。旧候选不能替代 TXN19。 |

[恢复与回滚索引](evidence/TXN19-recovery.json) 固定 52 份记录，Windows 程序 `a012f09a36cf`、Linux 程序 `f29c47b3562d`、SDK ZIP `6f5ef38d3832`。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN19-RECOVER | Windows 本机分项通过 | 私有桌面并行冷启动 128 次，驱动和进程记录的最短共同运行时间分别为 2.797、2.779 秒。外部修改草稿时间、替换草稿各 4 次。见 `build/txn19-parallel-recovery.log`、`build/txn19-draft-*.log`。 |
| P0-TXN19-ROLLBACK | 本机模拟通过 | `build/txn19-interruption.log` 从 TXN17 `18055d17df98` 到 TXN19 模拟便携更新中断与回滚，使用临时签名及测试版本 0.1.1。生产签名、真实发布渠道和断电恢复未验。 |
| P0-TXN19-WSL-RECOVER | WSL2 分项通过 | 冷启动及保存恢复各 24 次，外部改动草稿保护 4 次，另核对只读文件、链接及快照创建删除。索引分别列出杀进程和模拟状态。`bootstrap-codegen-syqekqad` 自举 gen3 重编对象 `eedfdac3eb56` 与原对象逐字节一致。 |

### 2026-12-19 TXN18 防止误提交或误删同内容替换件

[核心索引](evidence/TXN18-checkpoint.json) 与[集成索引](evidence/TXN18-integration.json) 分别固定 78、39 份记录。文件身份测试使用一次性合成文件和真实写入进程。下表默认目录为 `build/txn18/`。SDK 候选 ZIP `e5be7b20ec82` 使用本地修改的 `System.IO`，TXN17 的 SDK 包未包含 `FileStage`。已更新的 SDK 标准库源码按原摘要从 `build/p0-sdk-txn18/zan-sdk-candidate-0.2.22-win-x64/stdlib/` 复核。保留 TXN17 的 `MindFile.zan`、`release_windows.ps1`、`test_release_policy.py` 和 `storage_stage_integrity.py` 原始字节，分别见同名 `.before` 文件。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN18-LOSS | 两端旧版实测失败 | `before-win.json`、`before-linux.json` 对 TXN17 程序各做 4 次替换。新文件内容和修改时间相同，文件标识不同。无附加信息时各误提交 1 次，带 NTFS 流或 Linux 扩展属性时拒写却删除替换件 1 次，原件也被外部编辑时另误删 2 次。WSL 启动警告见 `before-linux.err`。 |
| P0-TXN18-ID | Windows 本机及 WSL2 musl 分项通过 | SDK 在独占创建的句柄关闭前核对并保留文件身份。Windows 比较卷序列号和 128 位文件 ID，Linux 比较设备号和 inode。`late-win/stage_identity-v2.json`、`late-linux/stage_identity.json` 各 4 次返回冲突 5，原件和替换件完整，重试均返回 0。Windows 首次直接替换因打开的句柄报 WinError 5，见 `late-win.err`。修订夹具实际移走原暂存文件后再移入替换件，核对身份后才继续。原有暂存字节变化各 5 项和元数据变化各 4 项也已复测。 |
| P0-TXN18-CORE | 本机及 WSL2 分项通过 | 固定编译器 `4dc2b5041781` 配合 SDK 工作树标准库。`core-win.log` 的 `6222786dcf0d` 通过 482 项，`core-linux.log` 的 `afe2480b4e3c` 通过 475 项。重测保存冲突、ACL、硬链接、附加信息、WSL2 拒写和满盘。`boundary-*.log` 各 6 项通过。SDK 共享构建树定向 `case_file_write_new` 通过，见 `ctest.log`。 |
| P0-TXN18-OPEN | 未验收 | `late-win/interruption-v2.json`、`late-linux/interruption.json` 各 8 次终止后能重试，但仍留有编辑数据。身份检查到改名或删除的间隙、同一文件仅变更附加信息的清理、网络盘、真实断电、原生 Linux 和 ARM64 仍待验证。`/mnt/d` 9p 不遵守 0600 时继续拒写。 |
| P0-TXN18-OS | 独立系统机制实验，未集成 | `stage-probe.py`、`probe-win.json`、`probe-linux.json` 分别试验 Windows 待删除标记与 Linux O_TMPFILE。各 4 次刷新后终止只保留原件，各 4 次取消删除标记或创建文件名后终止仍有残留，各 4 次正常提交成功。不能据此认定产品已解决残留。 |
| P0-TXN18-SDK | 本机及 WSL2 分项通过 | `sdk.log` 自举通过，`build/txn18-bootstrap.log` 的第三代编译器输出对象 `2719916469c0` 与初始编译器一致。核对普通、检查模式和 6 轮并行缓存、`runtime-publication-4oa0ug1j` 缓存中断恢复、WSL2 安装器 38 项通过 4 项跳过。`policy.err` 15 组离线策略测试通过。 |
| P0-TXN18-DESKTOP | 分项通过 | Windows `6d0d51d51dfb` 的 128 个并行恢复会话、32 个并行保存会话通过，保存最短共同运行 13.743 秒。模拟版本、临时签名的便携回滚 `portable-stop-85e0d4c25a704156b6ca35974bf1aadb` 和两类外部草稿修改通过。`txn18-soak` 预热 10 轮、正式 100 轮，551.203 秒，未发现静置后仍未消退的跳变。 |
| P0-TXN18-WSL | WSL2 隔离环境分项通过 | `dynamic-co7wdex0` 的 ELF `a0db2726415f`，`accept-2m3katw5` 的 DEB `b364bdfa8705`，复核隔离 dpkg 安装、升级、卸载与 Xvfb 启动。`dpi-7g366xa8` 四组 DPI 通过。共享权限与附加数据分别拒绝 31 和 29 个反例。`build/txn18-linux-recovery.log` 两后端完成各 12 次冷启动与保存。 |
| P1-TXN18-RELEASE | **Windows 整包失败，原始原因未确认** | `build/txn18-release.err`、`private-desktop-ifec__lc`、`ai-branches-__fkalbx`。繁中分支用例在 45 次窗口轮询后失败，驱动终止进程 64644，`process.json` 记录响应正常。未打包，依赖该包的三个等待进程已结束，见 `cancelled-waits.log`。仅重测旧程序的四语分支用例。 |
| P1-TXN18-REPLAY | 同一程序本机回放通过 | 测试驱动在总时限内确认进程仍存活、首次脚本重绘前完成调整并核对真实尺寸。首次诊断在空桌面读到旧错误码 122，见 `private-desktop-zwj_ly4j`。清除旧错误码后，`private-desktop-5gy6_qo2` 四语各一次回环请求，144 DPI 实际窗口均为 1440×900，耗时 0.41 至 0.52 秒。首轮缺少窗口采样，回放通过不能证明已消除原故障。`build/txn19/window-unit.log` 记录模拟进程缺少退出码的夹具错误，修订后 `window-unit-v2.log` 6 项模拟通过。 |

### 2026-12-19 TXN17 保存前核对暂存内容

[核心及故障证据](evidence/TXN17-checkpoint.json) 固定 67 份记录。应用基线 `cfdfceba9c62` 含未提交修改。为单独核对保存修复，继续使用 SDK ZIP `2d376e8f0540` 和编译器 `4dc2b5041781`。SDK 工作树后续提交未用这批结果验收。下表中的文件默认位于 `build/txn17/`。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN17-LOSS | **旧版实测丢失，修订版核心分项通过** | `before-win.json`、`before-linux-v2.json` 为真实 Windows、WSL2 musl 写入进程配合合成文件。临时文件落盘后，另一进程截短、等长改写、追加或替换文件，并还原时间戳。旧测试程序 `7dd43af9b6e2`、`842a2ff78536` 各 4 次返回 0 且把错误内容写成正式文件。两文件同时变化时原件保留，但各误删 1 份被改动的暂存文件。首次 WSL2 替换夹具创建为 0644，触发权限拒写，见 `before-linux.err`。修正为匹配 0600 后才比较内容。 |
| P0-TXN17-STAGE | Windows 与 WSL2 分项通过 | `MindFile.zan` 在版本回调后逐块核对长度和字节，缓冲区上限 64 KiB。异常清理前再次确认内容，避免删除已改写文件。`late-win/stage_integrity.json`、`late-linux/stage_integrity.json` 对应 `624172233e39`、`b240bde101fd`，各 5 项均返回冲突 5，保留原件与外部改动，重试均为 0。`boundary-win.log`、`boundary-linux.log` 各测 0、1、65535、65536、65537 和 131073 字节，非空样本末字节改动均拦截，正常写入逐字节核对。 |
| P0-TXN17-CORE | 本机及 WSL2 核心通过 | `core-win.log` 的 `0050013ce105` 通过 482 项及 8 项 NTFS 权限测试。`core-linux.log` 的 `66bbf0043bc3` 通过 475 项、12 项共享模式与 ACL、6 项拒写、满盘与短写恢复。两端各完成硬链接和附加信息 4 项、持锁退出重试、四进程保存和新建各 8 轮。另验 `late_permissions.json` 与 `report.json`。`archive.log` 为 Windows 10 项离线归档往返和拒绝测试，含 64 MiB 边界。Linux 目标特性警告和 WSL 分发进程等待警告保留在 `*.err`。 |
| P0-TXN17-POLICY | 离线模拟通过 | 新增 6 个 QA 输入纳入 Windows 发布指纹，运行暂存保护和内容冲突测试，失败阻止打包。`policy.err` 15 组通过，含失败阻断和测试输入变化。TXN16 补充索引引用的旧 `tests/test_release_policy.py` 已按原摘要归档为 `policy-before.py`，其余 271 份仍按原路径核对。 |
| P0-TXN17-OPEN | **未通过正式验收** | 两端各 8 次强制终止仍有暂存文件残留，见 `late-win/interruption.json`、`late-linux/interruption.json`。本次修复覆盖内容变化，不能证明同内容不同身份、检查后至改名或删除前的竞态已解决。禁止按文件名批量清理。网络盘、物理断电及 `/mnt/d` 9p 可用性仍待验。旧版 ARC 及超时、真机和生产验签、P1 和 P2 依赖仍按下表跟踪。 |

[桌面集成索引](evidence/TXN17-integration.json) 固定 28 份记录，绑定 Windows `18055d17df98`、WSL2 ELF `f0e3555887a1` 和 SDK ZIP `2d376e8f0540`。`build/txn17/integration.py` 复核阶段索引、Linux 输入、安装包与测试报告。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN17-WIN | Windows 本机分项通过 | `build/test_artifacts/txn17-pinned/ZanMind.exe` 与当前候选摘要一致。`recovery-parallel-pqbumrge` 完成 128 个并行恢复会话，进程采样与运行时日志复算最短共同存活 2.781、2.793 秒。`recovery-replace-3ns5nvfv`、`recovery-touch-bqdd7xfj` 各 4 次验证外部草稿替换与时间变化。 |
| P0-TXN17-ROLLBACK | 本机临时签名演练通过 | `portable-stop-8814bd4844d54e9fa8528e62c937fa5e` 使用模拟版本 0.1.1，核对 `30294f19d0e5` 到 `18055d17df98` 的更新中断、回滚、备份、重试、重放及草稿恢复启动。无生产证书或真实渠道。 |
| P0-TXN17-LINUX | WSL2 分项通过 | `build/linux-delivery/dynamic-x3h8oywd`、`accept-m4znuang`、`run-2jstho4c`、`smoke-q9od5crz` 核对 DEB `5f88ea8ddcdc` 和隔离 dpkg 生命周期，初装旧 ELF `883dcddd64b2`，升级到新 ELF 后验证卸载及独立 Xvfb 启动。`recovery-97l0p3sh`、`recovery-ayh1vby2` 验证硬链接、扩展属性及共享权限，分别拒绝 29、31 个反例。 |
| P1-TXN17-DPI | WSL2 Xvfb 分项通过 | `dpi-vr71t2e0` 复核 96、144、192 DPI 与 Xft 144 的初始、复位、缩放、适配及截图摘要。未覆盖原生 Linux 真机和跨显示器切换。 |

[交付复核索引](evidence/TXN17.json) 固定 120 份本机证据。TXN17 因同内容替换件保护失败保留作对照，未签收。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN17-PARALLEL | 首轮采集失败，修复后复测通过 | `save-parallel-547ttrgh` 的 32 个保存会话漏记 PID、处理器掩码和启动时间，`private-desktop-8we1nuu9/stderr.log` 报 `KeyError: pid`。`qa/recovery_parallel.py` 改为显式注入进程观察器并逐用例检查。`save-parallel-gue6ak3e` 重新执行 8 批共 32 个会话，运行时日志最短共同存活 13.675 秒。原报告未补写。 |
| P0-TXN17-DELIVERY | 本地整包分项通过 | `build/release-0.1.0-18055d17df98-757560` 未签名 MSI `1b2b7af647e8` 和便携 ZIP `1a28b5d80724`。`verified.json`、`reconcile-v2.log`、`mutations.log` 复核 111 项项目输入、33 项 SDK 指纹、53 项跨平台输入、恢复与快照中断、四语保存保护，拒绝 406 个反例。`windows-symbols-n6ebsx_0` 复链接逐字节一致，映射文件 `96fa2723db12`。 |
| P0-TXN17-INSTALL | 首轮证据错配被拦，重跑通过 | `installer-mismatch/` 保留旧 MSI 载荷 `30294f19d0e5` 导致的拒绝。新 `installer-check-mzqyzbl1` 用 TXN17 载荷在 Windows 通过 37 项、跳过 5 项，WSL2 `installer-check-58u2rthi` 通过 38 项、跳过 4 项。跳过项不计通过。 |
| P0-TXN17-MEM | 短测通过，长期未验收 | `txn17-soak` 实测预热 10 轮、正式 100 轮，664.563 秒。私有内存前后窗口中位数增加 2.258 MiB，句柄减少 4，静置尾段无未消退跳变。`lifetime-*.log` 两端各 100 轮，5 个采样点均为 15 个存活对象，循环引用为 0。`progress-143518/` 记录 TXN13、TXN15b、TXN16b 分别完成 112、76、47 个检查点，均包含预热，跳变待最终静置判定。 |
| P1-TXN17-DESKTOP | 本机及回环模拟分项通过 | `build/txn17-release.log`、`build/txn17-delivery.log` 覆盖万节点、缩放、快照保留、四语布局和离线 AI。`branch-changes-exmb2hgy` 复核四语预览、选择、撤销、重做、快照及保存树。未使用真实 AI 服务。 |

### 2026-12-19 TXN16 覆盖保存时保护硬链接与附加数据

首轮 Windows `b3f97dfdf7d3`、WSL2 ELF `53ca7bf1301c`，SDK 候选 ZIP `2d376e8f0540`，SDK 本地提交 `934f376d77`。应用工作树有未提交修改。以下日志未注明目录时均在 `build/txn16/`。[阶段证据索引](evidence/TXN16-checkpoint.json) 固定 92 份本地记录，包括首轮失败、恢复回放和 TXN15 追加压力测试。正式验收仍未通过。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN16-LOSS | 旧版复现，候选核心分项通过 | `win-before.log` 和 `linux-before.log` 记录旧核心 `940899fde424`、`4f4f74b8ba49` 的 8 次错误成功。重存和另存覆盖都会拆分硬链接、丢失 NTFS 命名数据流或 Linux 用户扩展属性。候选 SDK 在无法保全这些数据时拒写，应用提示另存新文件。`core-win.log` 和 `core-linux.log` 中 `2b81b5088f9c`、`6c29be74ded3` 分别通过 482、475 项核心测试以及各 4 项故障复测，保留原件、未保存状态及附加数据，撤掉测试条件后重试归档正常。 |
| P0-TXN16-UI | Windows 首轮失败，WSL2 分项通过 | Windows `save-hardlink-ba805yh1/conflict.json` 的西班牙语提示在 `Guard...` 处截断，`private-desktop-d76w1xuq` 返回 1。`initial-release.log`、`initial-release.err` 保留失败。已缩短提示，仍要求显示完整文本。WSL2 Xvfb 首轮 `build/linux-delivery/recovery-f5tf2nyw` 实测硬链接、扩展属性，`recovery-5lck9h0f` 实测共享权限。`metadata-negative.log`、`shared-negative.log` 分别拒绝 29 和 31 个反例。 |
| P0-TXN16-RECOVERY | **首轮超时未归因，草稿恢复通过** | WSL2 `recovery-5lpnxvs3/save/default-002` 在等待 `ready.json` 24 秒后被测试驱动终止，最后事件 `wait 6200`，尚未点击保存。原件仍为 `task-0`，草稿为 `task-50`。在断网 Xvfb 的独立 tmpfs 中用草稿副本和空锁文件重启，首轮 `retry-timeout-8qewqljy`、修订版 `retry-timeout-dufkg_dp` 两种渲染均验证恢复提示、任务板进度、未保存确认与取消，原件及草稿摘要不变。未放宽超时。`build/txn16b/test-counters.log` 仅以模拟阻塞与忙循环验证新增 Linux 超时诊断，不能推断本次超时原因。 |
| P0-TXN16-SDK | 部分验证 | `sdk-checks.log` 在 Windows 与 WSL2 各验独占新建、属性查询及链接 3 项。`sdk-checks.err` 保留编译警告。`sdk.log` 双代自举通过，`parallel.log` 常规、检查及扩展冷缓存 3+3+6 轮，`publication.log` 验证运行时缓存发布。`build/txn16-installer-wsl.log` 为 38 过 4 跳。`cross.log` 中 macOS 两架构、iOS、Android、鸿蒙、Linux ARM64 仅生成对象文件。`accept.err` 因西语文案变化拒绝旧 Linux 对象复核，待用修订版重新验证。 |
| P0-TXN16-MEM | 仅首轮短测 | `txn16-soak` 完成 100 轮且尾段无未回落跳升。`private-desktop-bluwcsfh` 误计两个 Windows 输入指示窗而中止。修正为只识别被测 PID 唯一可见 `ZanGuiApp` 后，`idle-cpu-s6t2tg9p` 四项测量完成。`txn15-current.json` 为 TXN15 交互 21/1450，便携静置各 616 样本。第 21 轮私有内存增加 9.586 MiB，须用后续静置样本复核。`txn13-current.json` 为 TXN13 交互 58/1450。两组长测尚未完成。 |
| P0-TXN16-OPEN | 未验收 | SELinux 标签、EFS、网络盘、并发外部元数据变化、其他原生平台尚未实测。WSL2 当前 9p 挂载仍拒写。旧版长测继续，不能替代本候选的长期内存验证。真实 AI、授权服务、协作审计、强制签名平台与真机仍按下表跟踪。 |

`backward.log` 离线复核 TXN15 结果与旧记录一致，仍拒绝 347 个反例。`unit.log`、`exit-unit.log` 分别通过 7、3 项离线测试。

#### TXN16b 修订版分项验证

[恢复与内存证据](evidence/TXN16-recovery.json) 绑定 Windows `30294f19d0e5` 和 WSL2 ELF `883dcddd64b2`。`build/txn16b/core-win.log`、`core-linux.log` 分别验证 Windows 核心 `21a6856c9aee` 482 项、WSL2 核心 `a1357424b63d` 475 项及各 4 项元数据保护。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN16b-WIN | 本机分项通过 | `build/txn16b/metadata-ui.log` 硬链接、NTFS 命名数据流各 4 语，核对完整错误文本、未保存提示、原件与重试归档，拒绝 30 个反例。`recovery-save-u_26s7uf` 两种渲染各 12 次保存通过。 |
| P0-TXN16b-LINUX | WSL2 分项通过 | `accept-_6q9v2t0` 验证 DEB 与 Xvfb。`recovery-5spbo3aq` 与 `recovery-okaiw7_1` 复核元数据和共享权限，分别拒绝 29、31 个反例。`recovery-se4mxahr` 两种渲染各 12 次冷启动及各 12 次保存按原超时通过，`recovery-mgnd5lla` 验证外部替换与时间戳变化。首轮超时保留。`bootstrap-codegen-0y1wwfv4` 确认 SDK 编译器和第三代自举产出的应用对象摘要同为 `bbe4caa4e62f`。 |
| P0-TXN16b-HEAP | 仅核心诊断通过 | `build/txn16b/lifetime-win.log` 与 `lifetime-linux.log` 对应诊断程序 `50dd4771d8b9` 和 `c046ccff338a`。各 100 轮往返，5、25、50、75、100 轮均为 15 个存活对象、0 个孤立环。`qa/lifetime_evidence.py` 核对 10 份快照总数、类型和分配位置。`lifetime-unit.log` 为 2 项模拟测试。 |
| P0-TXN16b-LONG | 旧版长测继续 | `build/txn16b/txn15-following.json` 记录 25/1450 轮。第 21 轮从 107.082 升至 116.668 MiB，随后静置 117.563 秒时尾段中位数 104.551 MiB。`txn13-following.json` 记录 62/1450 轮。`exit-unit-v2.log` 为 5 项观察器及采样测试。下一轮静置结果仅供定位，不替代最终静置及退出验收。 |

[TXN16b 交付索引](evidence/TXN16.json) 固定 91 份记录，含上面两份阶段索引。应用 `cfdfceba9c62` 工作树有改动，SDK 固定为 `934f376d77` 对应 ZIP `2d376e8f0540`。SDK 后续提交 `2be1b95304`、`9b6bf7a1f5` 未用这组结果验收。下表中的相对日志路径均从 `build/txn16b/` 起算。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN16b-DELIVERY | 本地交付复核通过 | `verified.json`、`arguments.json`、`reconcile.log`、`mutations.log` 核对 105 项项目输入和 53 项跨平台应用输入，拒绝 406 个反例。`build/release-0.1.0-30294f19d0e5-66996b` 的 MSI `805d7944a0bb`、便携 ZIP `5c3b1926840c` 均未签名。WSL2 验证 DEB `8377e1499528`。`windows-symbols-27bf2agh` 重建逐字节一致，映射文件 `0b8a7715ff7a`。SDK 安装器 Windows 37 过 5 跳，WSL2 38 过 4 跳。跳过项不计通过。 |
| P0-TXN16b-ROLLBACK | 本机模拟通过 | 从 `e44410257756` 到 `30294f19d0e5` 的便携更新中断及回滚使用临时签名与模拟版本 0.1.1。未验证生产更新服务、正式证书或真机升级。 |
| P0-TXN16b-PARALLEL | Windows 本机通过 | 并行恢复 128 会话、并行保存 32 会话。`build/test_artifacts/txn16b-soak/summary.json` 记录 100 实测轮 539.719 秒，私有内存中位数 123.441 → 123.422 MiB，句柄 382 → 378，静置尾段 101.320 MiB，未见未回落跳升。 |
| P0-TXN16b-48H | **进行中，禁止提前签收** | 13:15:56 交互 `soak48-30294f19d0e5`，13:16:02 便携 `portable-idle-notqcz0k` 开始。`long-initial.json`、`exits.jsonl` 绑定两个驱动与三个应用进程。`qa/long_session.py docs/evidence/TXN16.json --startup-only` 通过，完整命令按预期拒绝未完成会话，见 `unfinished.err`。13:23 `progress-1323/` 中 TXN13、TXN15b、TXN16b 分别 78、41、13 轮，目标各 1450 轮，便携两后端分别各 3871、1831、211 样本，未见采样间断。仍需完成 48 小时、原始采样、尾段回落和进程退出复核。 |
| P1-TXN16b-DESKTOP | 本机分项通过 | `build/txn16-release.log`、`build/txn16b-delivery.log` 覆盖修订后的西语提示、四语布局、离线 AI、万节点缩放与快照保留。`branch-changes-7jlu6ybj` 仅用回环模拟服务。真实 AI、无障碍真机及全平台多 DPI 仍待验。 |

#### TXN16b 保存中断与发布回归

[补充索引](evidence/TXN16-supplement.json) 固定 272 份本地记录。复测入口见 [QA 说明](../qa/README.md)。以下文件默认位于 `build/txn16b/`。本次未变更产品二进制或生产验签逻辑。SDK 工作树已继续到 `4209408ac446`，不沿用旧 SDK 包的验收结果。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN16b-LATE | Windows、WSL2 分项通过 | `qa/SaveMetadataBarrier.zan` 在真实 `MindFile.WriteBytesChecked` 刷新暂存文件、取得保存锁后暂停，另一进程修改原件。`late-win-v3/report.json`、`late-linux-v3/report.json` 对应独立测试程序 `7dd43af9b6e2`、`842a2ff78536`。各 4 项，硬链接和 NTFS 数据流或 Linux `user.*` 属性返回 3，只读返回 4，内容变化返回 5。保留外部改动，无暂存残留，移除测试条件后重试均为 0。`permissions-win.json` 检查暂存文件所有者和 DACL，原件权限改变后拒写并按新权限重试成功。`permissions-linux.json` 中暂存权限 0600，新增和撤销命名 ACL 两种情况均按最新权限保存。最后一次检查到系统改名之间的外部竞态仍未验。 |
| P0-TXN16b-STOP | **保住原件，遗留文件未解决** | `stop-win.json`、`stop-linux.json` 各 8 次。持锁期间第二个进程均收到锁忙错误。强制终止第一个进程后原件未变，重试 16/16 成功。每次均剩一份含编辑内容的 `.zanmind-*.tmp`，重试后仍在，测试目录已清理。WSL2 残留权限 0600。未证明其他 ACL 或共享目录下的保密性，仍需验证残留文件归属、恢复和安全清理。未按名称批量删除生产文件。物理断电未验。 |
| P0-TXN16b-TIMING | WSL2 诊断，首轮超时仍未归因 | `build/linux-delivery/save-timing-xer81t6o` 的默认、限制 Mesa 线程、CPU 后端各 3 次，就绪中位数 14.160、14.058、9.831 秒。最慢一次进入 `wait 6200` 前已用 11.281 秒，就绪共用 17.498 秒。随后才加入缓存对照参数，`save-timing-chmg2z0o` 默认后端独立与复用缓存各 4 次，就绪中位数 11.402、11.165 秒，复用组首轮为空，后 3 轮缓存文件数和字节数连续。共 17 次，等待开始至就绪观察值 6.181 至 6.217 秒，保留 24 秒时限。样本不足以判断缓存效果或解释旧版超时。`timing-verified.json`、`cache-verified.json` 逐例核对真实进程、脚本、事件、退出、草稿及保存归档，对应 `*-negative.json` 拒绝 19 和 20 个变异副本。 |
| P0-TXN16b-POLICY | **初测失败，修复后离线模拟通过** | `policy.log` 中 14 组测试有 29 个失败断言，模拟项目缺少 `qa/ai_branch_changes.py` 等输入，且 Python 模拟器错误识别隔离测试命令。`tests/test_release_policy.py` 补齐 7 个 QA 输入，区分安装器调用，新增 ACL、附加信息与 AI 分支失败阻断。`policy-v2.log` 15 组全过，含桌面空配置、显式签名时 EXE 和 MSI 的签名状态及证书匹配、验收期间改动输入。仅模拟 Authenticode。原 105 个项目输入中仅该测试文件发生变化，原件 `original-inputs/tests/test_release_policy.py` 摘要为 `13d0762f282c`。新工作树未重新整包验收。 |
| P0-TXN16b-OBSERVE | **长测仍在运行** | `progress-133217/` 13:32 复核 TXN13、TXN15b、TXN16b 交互分别 82、45、17 轮，便携两后端分别各 4141、2101、466 样本，无采样间断。前两版 5 次、2 次内存跳升在随后静置时均低于跳升前值，TXN16b 暂无跳升。`long-session-tests.log` 4 组模拟测试、`exit-unit-v3.log` 5 组、`lifetime-unit-v3.log` 2 组通过。完整长测及退出待核。 |

测试程序初编译 `barrier-win.err`、`barrier-linux.err` 报 E2004，调整测试命名空间后通过，未扩大产品接口。`barrier-*-v2.err` 的 W2216 经补充测试入口异常处理后消失。Linux 目标特性警告仍在，`late-linux-v3.err` 另有 WSL 等待分发进程退出 60000 ms 超时的警告，测试进程完成并生成独立结果。该警告与应用就绪超时分别跟踪。

#### 三组 Windows 长测的独立复核

13:37 在 `build/txn16b/history/` 复核三组 9 个应用进程，交互与便携均无采样间断。`*-startup.json` 仅表示已绑定构建和进程身份。`*-finish.err` 均为预期的 `Long sessions unfinished`。每组的交互、两种静置和退出观察器都完成后再单独运行 `python -I -B qa/long_session.py docs/evidence/<索引文件>`，检查原始样本、时长、尾段和 5 个进程退出记录。命令只读，结果仅适用于对应的历史程序。

| 索引文件 | 已核对交互轮数（含预热） | 静置样本（默认 / CPU） | 证据范围 |
| --- | --- | --- | --- |
| [TXN13-long.json](evidence/TXN13-long.json) | 85/1450 | 4291 / 4291 | `txn13-progress.json`。复用 TXN14 索引固定的 TXN13 运行中检查点，`history/verified.json`、`history/long-initial.json` 与原件逐字节一致。现工作树已有 9 项项目输入不同。 |
| [TXN15-long.json](evidence/TXN15-long.json) | 48/1450 | 2251 / 2251 | `txn15b-progress.json`。绑定原始交付和 `build/txn15b/long-initial.json`，现工作树已有 7 项项目输入不同。 |
| [TXN16.json](evidence/TXN16.json) | 19/1450 | 631 / 631 | `txn16b-progress.json`。仅 `tests/test_release_policy.py` 与发布时不同。 |

观察器均在应用启动后接入。前两组本次追加固定观察器首行摘要，不能声称在启动前已完成绑定。旧索引中已发生变化的 QA 工具不作原始版本使用，完整长测须记录实际复核工具摘要。三组均未签收。

### 2026-12-19 TXN15 Linux 覆盖保存与恢复

SDK 本地提交 `5160456e8a`，候选 ZIP `c661fffdbf79`。Linux 核心 `4f4f74b8ba49`，桌面 `c29ac91fca11`。首轮 Windows `3312d208a70e` 发布验收失败，保留首轮报告。重建的 Windows `e44410257756` 与首轮仅 PE 时间戳不同，见 `build/txn15b/pe.json`。按独立程序重新验收。以下记录未授权发布。

[TXN15 证据索引](evidence/TXN15.json) 固定 74 份本地记录和工具摘要。`build/txn15/verified.json` 和 `build/txn15b/reconcile.log` 核对 103 项项目输入、53 项跨平台应用输入，拒绝 347 个反例。`build/txn15b/unit.log` 的 7 项离线测试通过。工作树含未提交修改，未在干净检出和正式 CI 环境验收。

`build/release-0.1.0-e44410257756-9252e9` 含未签名 MSI `06d4bd9f14d9` 和便携 ZIP `8b8bfeec91e2`。`windows-symbols-4z974iny` 重建程序与本次 Windows 候选逐字节相同。`build/txn15-release.log`、`build/txn15-delivery.log` 验证四语窄窗口与对话框、离线 AI、万节点缩放和快照保留。`installer-check-73m_xz2_` 在 Windows 37 过 5 跳。WSL2 验证 DEB `fc3093e7b738`。原生 macOS、受信 iOS 和鸿蒙签名与真机升级仍未验。

交互长测 `soak48-e44410257756` 和便携静置 `portable-idle-mkge_oiq` 分别于 12:17:18 和 12:20:54 开始。`build/txn15b/long-initial.json` 仅核实 11/1450 轮和两个各 16 样本的静置检查点。`build/txn15b/exits.jsonl` 待收齐 5 个实际退出记录。两项结束后执行 `python -I -B qa/long_session.py docs/evidence/TXN15-long.json`，以完整时间线、原始样本、最终状态与退出记录为准。原交付重验脚本 `build/txn15b/verify-long.py` 另行保留。

12:24 起追加历史 ARC 与保存重绘故障复现。`recovery-cold-lwi887q8` 默认和 CPU 各 128 次冷启动、`recovery-save-oal_raza` 各 32 次保存通过，使用与本轮符号表相符的固定程序。驱动退出后 `build/txn15b/extended.py` 复核每个会话，结果见同目录 `extended-startup.json` 和 `extended-save.json`。旧程序 ARC 和重绘超时根因仍未确定。`build/txn15b/progress-1225.json` 记录交互 13/1450、静置各 121 个样本，均无采样缺口。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN15-POSIX | WSL2 ext4 分项通过 | `build/txn15/before.log` 记录旧核心 10 项共享权限失败。`build/txn15/regress.log` 新核心 475 项通过，重存和另存覆盖共 12 项权限测试核对 0600、0640、0660、0644、命名用户 ACL 和目录默认 ACL。另测只读、链接、新建、满盘、短写、持锁退出重试和并发。`build/linux-delivery/recovery-oapv7smp` 在 Xvfb 验证 0640、0660 与私有草稿，`build/txn15/shared-negative.log` 拒绝 31 个反例。 |
| P0-TXN15-MOUNT | **挂载盘保存未通过** | `build/txn15/linux2.err` 中持锁退出后无法重试。`fs.log`、`mount.log` 记录当前 WSL2 `/mnt/d` 9p 请求 0600 实得 0777。新建、重存和另存均拒绝写入，保留原件和未保存编辑，无临时残留。拒写测试通过不代表该挂载盘可用。 |
| P0-TXN15-DENIED | WSL2 普通用户通过 | `build/txn15/denied.log` 中 UID 1000 使用附加组，另存覆盖和重存分别触发属组不同、所有者无写权限但 ACL 掩码允许写、可执行原件。6 项均拒写，保留 inode、完整字节、权限和未保存状态。尚未验证不同所有者间的协作保存。 |
| P0-TXN15-WIN | 首轮失败，修正观察器后分项通过 | `build/txn15/initial-release.log` 核心 482 项、权限 8 项、便携更新中断恢复通过。`snapshot-transaction-5zb6w0sy` 未观察到删除意图，退出码 0，原归档和索引尚在。`build/txn15/index-observe.log` 独立复现普通读句柄阻止重命名。原故障的具体时序未确定。观察器改用索引长度触发终止，仍严格核对退出、完整意图、归档和重启恢复。首轮程序 `private-desktop-g1okfpgh` 连续 8 次验证通过，重建后 `snapshot-transaction-dk5_fs5g` 6 项、`snapshot-creation-7916wobu` 4 项通过。`build/txn15b/permissions.log` 核对四语外部替换、只读和拒写，拒绝 29 个反例。 |
| P0-TXN15-SDK | 本机与 WSL2 分项通过 | `build/txn15/sdk.log` 双代自举、`bootstrap-codegen-3ymr4bbq` 目标文件比对、`runtime-publication-gq7742jl` 运行时缓存。`build/txn15/sdk-checks.log` 独占新建、元数据和链接。`cross-imports.log` 仅目标文件和导入符号。`accept-rg0y1et0` 本地 DEB 与 Xvfb，`installer-check-0b1f5utn` WSL2 安装器 38 过 4 跳。 |
| P0-TXN15-REC | WSL2 模拟与进程中断分列 | `snapshot-transaction-1cp051te`、`snapshot-creation-ccano19d` 分别含强制终止、预置中断状态、锁冲突与模拟满盘。`recovery-ai7zy_kc` 核对草稿替换及时间变化。物理断电、历史 ARC 和保存重绘超时未关闭。 |
| P0-TXN15-RETRY | Windows 隔离桌面通过 | `recovery-cold-5kytm_i9` 冷启动 24 次、`recovery-save-pvjxuwur` 保存 24 次、`recovery-rotation-zn2ci4eb` 轮换 120 次。`recovery-parallel-ld9xr_18`、`save-parallel-md7newa_` 并发冷启动 128 进程和保存 32 进程。`portable-stop-0df53ce07b6845239f2e760cce88638d` 本地演练中断回滚、重试、备份和重放。WSL2 `recovery-33a8cwvo` 冷启动及保存各 24 次。 |
| P0-TXN15-MEM | **长期未验** | `build/txn15/regress.log` 模型百轮五次采样均为 15 个存活对象、0 孤立环。`txn15b-soak` 预热 10 轮、实测 100 轮及 30 秒静置，共 548.219 秒，首末 20 轮私有内存中位数 122.488 → 125.512 MiB，句柄 382 → 378，尾段 101.594 MiB，无未回落跳升。`soak48-e44410257756` 于 12:17:18 启动。旧版 TXN13 数据独立保留。 |
| P0-TXN15-OBS | 观察器本机演练，旧版内存异常未关闭 | `build/txn15/test-exit-v2.log` 证实允许共享删除仍可使 Windows 文件替换报错。改为进度写入端有限重试，`build/txn15b/test-exit.log` 通过短时占用、持续占用、真实退出和模拟记录核对。旧版 TXN14 `exit-rehearsal-8kic4arb` 第 4 轮私有内存跳升 6.387 MiB，6 秒静置后未回落，应用退出 0，驱动退出 1，离线核对拒绝。`exit-rehearsal-456cf9am` 60 秒静置对照，五个退出码均为 0，尾段 100.816 MiB，未重现相同跳升。不能推定延长静置已修复问题。 |
| P1-TXN15-AI | 本机回环模拟，分项通过 | `qa/ai_branch_changes.py` 的首次西语用例误用英文撤销与重做按钮名，`ai-branches-126vxc8i` 两项指令失败。修正后 `branch-changes-mj7jguw6` 四语各一次请求。英语和西语分别选取第一个和第二个同名分支，撤销再重做。简体和繁体中文分别撤销后保存。核对预览数量、原始快照、存盘树、原有 ID、链接、标签和备注，确认合成私有备注与链接未发送给模型。尚未验收用户可见的完整差异对比或生产 AI。 |

继续保留下方未关闭的 P0、P1、P2 条目，尤其是真机安装与强制签名验签、生产 AI、授权、同步和审计。

### 2026-12-19 TXN14 Windows 覆盖保存权限

Windows `0ac7b241836c`，Linux `1f7effd31cc4`，SDK 0.2.22 本地候选 ZIP `9b735a0b4332`。SDK 本地提交 `f7ea9a94f6`，没有推送。以下会话位于 `build/test_artifacts/`，WSL2 桌面会话位于 `build/linux-delivery/`。仅使用合成数据。

[TXN14 证据索引](evidence/TXN14.json) 固定 35 项记录与工具摘要。`build/txn14-verified.json` 复核 103 项项目输入及 53 项跨平台应用输入。`build/txn14-mutations.log` 拒绝 315 个反例，7 项离线单测通过。`build/release-0.1.0-0ac7b241836c-49afe6` 含本地未签名 MSI `bc532f41092b` 和 ZIP `aea6defbaa3d`，Linux DEB `20fe6ddfb54d`。`windows-symbols-20uyc4nk` 重建程序与原程序逐字节一致。Windows 安装器检查 37 过 5 跳，WSL2 38 过 4 跳。原生 macOS PKG、iOS 和鸿蒙受信签名与真机仍未验收。`build/txn14-release.log` 和 `build/txn14-delivery.log` 覆盖离线模拟 AI、四语对话框和窄窗口、文件往返、快照与万节点操作。该版本没有 48 小时终场结果。

| 编号 | 状态 | 验证范围与证据 |
| --- | --- | --- |
| P0-TXN14-ACL | 旧版 6 项失败，本机复测 8 项通过 | `build/txn14/baseline.log` 中旧核心 `d28acf60ed1b` 丢失显式及受保护的 DACL，拒绝写入的文件也被替换。`qa/storage_windows.ps1` 在新核心 `f372541f0338` 验证重存和另存覆盖的继承、显式、受保护和拒写规则，拒写时保留原件与未保存状态，解除限制后重试。`acl-a853dd8b89024948b46f09ef5435d025` 及 `build/txn14-release.log`。只核实所有者和 DACL，SACL、EFS、其他所有者、网络盘与最终检查至改名之间的外部变化仍待验。 |
| P0-TXN14-UI | Windows 隔离桌面分项通过 | `save-acl-051zhbpo`、`0j_gmdui`、`4pm8ajef`、`nyncxy0f` 在打开编辑后拒绝写入，核对原件、权限摘要、未保存对话框、解除限制后的归档与正常退出。四语各含外部替换、只读和权限拒绝。`build/txn14/permissions.log` 拒绝 29 个反例。 |
| P0-TXN14-POSIX | **共享权限失败，阻断** | `build/txn15/before.log` 在 WSL2 临时目录复现 10 项失败。重存与另存覆盖均把 0640、0660、0644 收紧到 0600，命名用户和目录继承两组 ACL 也不再匹配。0600 原件两项通过。`recovery-pnspo98i` 只验证只读、链接和草稿保护。共享权限修复单独构建和复验。 |
| P0-TXN14-ARC | 当前分项通过，历史故障未关闭 | `recovery-cold-95j_u9fd` 24 次、`recovery-save-6kmklb5a` 24 次、`recovery-rotation-c47rj5ol` 120 次轮换。`recovery-parallel-ki4zoj2u` 冷启动 128 进程，`save-parallel-cci2j4fe` 保存 32 进程。另用历史诊断程序 `56cfc15ade7a` 和 `fe99b6a0729c` 各 64 次，`arc-schedule-5fzn740l` 未见重复释放，单核 `case0/default-028` 超过 15 秒判失败，运行时记录 15.305 秒正常退出。旧程序 `ad2c48201d3e` 缺匹配符号，不能据此认定原因。 |
| P0-TXN14-MEM | 短测通过，一次窗口预检失败，长期未验 | `txn14-soak` 预热 10 轮、实测 100 轮和尾段 30 秒，542.422 秒，私有内存首末 20 轮中位数 117.523 → 117.641 MiB，句柄 384 → 380，第 19 轮跳升后尾段 102.133 MiB。`txn14-rest-precheck` 通过。`idle-cpu-lcrlvkst` 默认脚本预检未确认唯一可见窗口，测试驱动终止进程。相同等待时长加窗口诊断重跑 `idle-cpu-t_svfah_` 通过。首次原因未确定。 |
| P0-TXN14-SDK | 本机与 WSL2 分项通过 | Windows 482 项、WSL2 musl 475 项核心回归。`build/txn14/sdk-checks.log` 独占写、文件信息、链接各两端实测。`build/p0-sdk-txn14/bootstrap` 双代自举、`bootstrap-codegen-59rgb8yk` 应用目标文件对比。`parallel-sdk-9ov8k6gp`、`parallel-sdk-okqilg1q`、`parallel-sdk-hgw5j3_6` 共 12 对冷编译，`runtime-publication-32zm97ix` 8 项缓存发布、争用、修复与模拟中断。 |
| P0-TXN14-UPDATE | 本地演练 | `portable-stop-3460b90326aa43e0b2079316d2682a5f` 从 TXN13 使用测试版本、临时密钥演练更新中断、回滚、重试。`accept-7f2_qn46`、`run-yoilye_h`、`smoke-5jiet0du` 为 WSL2 隔离环境 DEB 及 Xvfb 证据，`dpi-lbx_k3u2` 是模拟 DPI。真实渠道、真机和强制签名平台有效验签仍待验。 |

TXN13 原长测继续独立运行。11:33:02 启动只读退出观察器，`build/txn14/txn13-exits.jsonl` 仅记录观察到的进程、创建时间、退出时间和退出码。`build/txn14/test-exit.log` 记录受控退出和错配反例。11:39 的 `build/txn14/txn13-current.json` 记录交互 28/1450 及双后端各 826 个样本，没有采样中断。当前工作树已改变，TXN13 的结果仅适用于原程序。

### 2026-12-19 TXN13 私有文档、只读原件与链接

Windows `ae87072b4a3e`，Linux `c04aff77c24c`，本地 SDK 0.2.22 候选 ZIP `c1973c90d84a`。完整摘要与 29 份记录和复核工具的 SHA-256 见 [TXN13 证据索引](evidence/TXN13.json)。ZanMind 工作树含未提交内容。SDK 本地提交 `05ac4c2dca`，候选由 0751 归档仅替换 `File.zan` 并加入 `PlatformNewFile.zan`，见 `build/p0-sdk-txn13/changes.json`。以下 Windows 会话在 `build/test_artifacts/`，Linux 桌面会话在 `build/linux-delivery/`。所有文档均为测试数据。

| 编号 | 状态 | 场景及证据 |
| --- | --- | --- |
| P0-TXN13-DATA | 旧版失败，新版本机和 WSL2 分项通过 | `build/txn13/storage-before.log` 复现 TXN12 的 7 项失败。umask 0022 下，重存及另存覆盖把 0600 放宽到 0644，替换了只读原件和有效符号链接，新草稿也为 0644。`build/txn13/regress.log` 中同样 7 项通过，另验悬空链接、零空间、短写、释放空间重试、持锁退出和并发保存与新建各 8 轮。Linux musl 核心 475 项、Windows 482 项通过。POSIX 新文件权限上限 0600，可能收紧原有共享权限。Windows 新文件继承目录 ACL。原有自定义 ACL、共享组权限保留、网络盘、外部进程在最终检查与替换之间修改路径及物理断电均未验。 |
| P0-TXN13-UI | Windows 本机和隔离 Xvfb 通过 | Windows `save-readonly-cnh8e46k`、`5zlm2zc7`、`7_lvvkt2`、`prkyy_ei` 在编辑后设只读，核实四种语言提示、未保存对话框、原件和解除保护后保存的标记。Linux `recovery-h23o2e59` 另将目标换成指向相同内容的链接，确认两种拒绝均保留原件、0600 草稿及锁，重试后草稿清理，最终归档含编辑。`build/txn13/permissions-negative.log` 拒绝 31 个证据反例。 |
| P0-TXN13-ARC | **历史故障仍阻断** | `build/txn13/runtime-before.log` 复现独立运行时复核接受旧 `recovery-cold-nx3b9huq/cpu-004` 的正常退出日志，stderr 实有重复释放。完整冷启动检查此前已拒绝此类诊断。统一检查 stderr 后，`build/txn13/runtime-complete.log` 拒绝历史样本及异常记录。`runtime-after.log` 是冷启动未跑完时的拒绝记录。`recovery-cold-du80mmyb` 完成后 24 次通过。旧重复释放、`recovery-xzhqvk34` 保存重绘超时根因仍未确定。 |
| P0-TXN13-SDK | 独立候选本机通过，其他平台部分验证 | `build/p0-sdk-txn13/bootstrap/sdk-bootstrap-acceptance.json` 两代自举通过。`bootstrap-codegen-iewi2l42` 应用目标文件一致 `625efe957e4e`。`build/txn13/sdk-checks.log` 中独占写、元数据、链接在 Windows 和 WSL2 输出均与 `.out` 一致。`parallel-sdk-bqlxhp7p`、`parallel-sdk-rm2g3xd1`、`parallel-sdk-16nxzrsd` 共 12 对冷编译，`runtime-publication-6ni4huhm` 共 8 次缓存生成、争用、恢复及模拟中断。`build/txn13/cross-imports.log` 只核实 SDK 独占写用例的 macOS 双架构以及 iOS、Android、鸿蒙、Linux ARM64 目标文件与原生调用符号，未在设备运行。 |
| P0-TXN13-MEM | 短测通过，长期**进行中** | `txn13-soak/summary.json` 预热 10 轮、实测 100 轮、尾段 30 秒，共 549.219 秒。首末 20 轮私有内存中位数 116.539 → 124.586 MiB，句柄 382 → 378，第 35 轮跳升 7.609 MiB，尾段回落到 101.617 MiB。模型 100 轮 5 次采样均为 15 个存活对象、0 个孤立环。`txn13-rest-precheck` 通过。11:00:32 启动固定程序 `txn13-pinned/ZanMind.exe` 的 `soak48-ae87072b4a3e`，10 轮预热、1440 轮测量、间隔 120 秒。第 11 轮 118.891 → 127.500 MiB，第 12 轮 107.043 MiB。终场还要核对跳升回落、趋势、采样和退出。 |
| P0-TXN12-STOP | **旧长测中断，未通过** | 11:09 核实 TXN12 原进程均已不在。`soak48-fae248558017` 最后完整轮次为 85/1450，时间 11:03:08。`portable-idle-yrjsvucy` 的两个检查点为 11:03:56、11:03:57。没有终场报告和正常退出记录。`private-desktop-apz6_ru2`、`private-desktop-t8bdgpw3` 也无退出回执。原因未知，不能判为程序崩溃或通过。`build/txn13/stale-negative.log` 复核陈旧检查点及程序不一致均被拒绝。 |
| P0-TXN13-LINUX | WSL2 隔离分项通过 | `dynamic-vk55mng_`、`accept-yzdcwlk8` 的未签名 DEB `488073f1b755`，`run-i3dfg1a6` 从 TXN12 演练升级与卸载，`smoke-24t6ecrx`、`dpi-w_ahcall` 覆盖离线 Xvfb 和四档模拟 DPI。`recovery-vf58tyda` 24 次冷启动和 24 次保存，`recovery-30hikpun` 外部替换及时间变化，`snapshot-creation-_hohr4qd` 和 `snapshot-transaction-l1n0ninv` 覆盖快照中断、磁盘不足、占用及模拟恢复。`build/txn13/regress.err` 有 LLVM 特性提示和 WSL 启动等待提示。真实桌面及跨屏待验。 |

#### 本地交付与复核

`build/txn13-verified.json` 汇总本轮 Windows、WSL2 与 SDK 结果，`build/txn13/reconcile.log` 核对 102 项项目输入与 53 项跨平台应用输入。`build/txn13-mutations.log` 共拒绝 297 个反例，含 31 个权限反例。`build/txn13/evidence-tests.log` 7 项离线测试通过。`windows-symbols-p5_aaiu7` 以相同时间戳重放链接，逐字节复现候选程序，符号表 `bc4431e0499e` 仅适用于当前程序。

Windows `recovery-save-hcsn_8lk` 24 次保存，`recovery-rotation-cb7gr0in` 两个后端合计 120 次轮换，`recovery-replace-_izlk97e` 和 `recovery-touch-toxnw0az` 保护外部修改。`snapshot-transaction-f07lcgiy`、`snapshot-creation-aw0gqwq5` 验证中断与恢复。`recovery-parallel-5aciujsl` 的 128 个进程分 32 组，运行时日志复算最短重叠 2.842 秒。`save-parallel-6zld8oei` 的 32 个进程分 8 组，最短重叠 13.666 秒。

本机未签名候选 `build/release-0.1.0-ae87072b4a3e-a3dec1` 的 MSI `c79baf85fdf2` 和便携 ZIP `b0ca3a31c39e` 已比对程序及两份文档。`build/txn13-release.log`、`build/txn13-delivery.log` 覆盖模拟 AI、四语对话框、窄窗口、偏好、归档和一万主题操作。万主题布局、批量、保存、加载单次分别为 37、5、107、96 ms。`portable-stop-62d12631536d421dab6da30383104cea` 用临时签名和测试版本 0.1.1 演练从 TXN12 更新中断、回滚、重试和恢复启动。真实渠道尚未启用。

`installer-check-xaeibotd` 在 Windows 通过 37 项、跳过 5 项，`installer-check-yxqhjcwi` 在 WSL2 通过 38 项、跳过 4 项。Windows 另用测试标识验证 MSI 生命周期。两端合并仍缺 macOS 原生 PKG。Android 以临时身份调用真实验签工具，鸿蒙工具拒绝未签名 HAP。无法据此确认 iOS 或鸿蒙有效受信签名及真机升级。

`portable-idle-9eriyx36` 30 秒预检通过。11:11:36 起 `portable-idle-tm9l9qie` 运行 172800 秒的双后端静置，和交互长测共同观察。两项运行时可从项目根执行下列命令，检查进程路径、程序摘要和原始样本。

```powershell
python -I -B qa/soak_progress.py --exe build/test_artifacts/txn13-pinned/ZanMind.exe build/test_artifacts/soak48-ae87072b4a3e --portable-idle build/test_artifacts/portable-idle-tm9l9qie
```

两项均结束且退出记录收齐后执行 `python -I -B qa/long_session.py docs/evidence/TXN13-long.json`。旧 `build/txn13/reconcile.ps1` 会重写 `build/txn13-mutations.log` 并比较当前工作树，不能直接用于历史长测签收。

#### 当前签收依赖

- **P0** 需要完成当前程序的交互和便携包静置长测，核实历史 ARC 与超时故障，补真机安装升级卸载、强制签名平台有效验签、生产更新信任与断电演练、干净检出和可复现构建。桌面允许空签名。模拟签名和临时密钥仅作演练。
- **P1** 本机 AI 模拟服务不能替代经授权的真实模型、费用策略和数据处理核实。分支变更对比、完整键盘流程、屏幕阅读器、四语真实多屏 DPI、长期编辑性能和第三方文件往返待验。
- **P2** 授权及试用期限、撤销和离线宽限政策待产品确认。协作仍是本地演示。组织角色、服务端同步、跨设备冲突、撤权和审计留存未验收。未使用生产凭据，未向外发送或上线。

### 2026-12-19 TXN12 从边框空隙绕行

本轮程序为 Windows `fae248558017` 和 Linux `33bbab6142fd`，SDK 0751。完整摘要在 `build/txn12-verified.json`。Windows 证据目录为 `build/test_artifacts/`，Linux 应用证据目录为 `build/linux-delivery/`。三份合成复现文件在 `build/txn12-examples/`，见 `build/txn12-examples.log`。工作树含未提交改动，产物仅用于本机复核。生产凭据、强制签名平台的真机验签、真实 AI 服务、辅助技术及 P2 权益与组织权限决策仍待验。

| 编号 | 状态 | 实测、证据和未验范围 |
| --- | --- | --- |
| P0-TXN12-DATA | 本机和 WSL2 分项通过 | `recovery-cold-o0q11axf`、`recovery-save-lv2yj0b1` 和 Linux `recovery-ya_rmqe_` 各平台 24 次冷启动、24 次保存。`recovery-rotation-_bq_rs2p` 120 次轮换。`recovery-replace-ivbhsu5w`、`recovery-touch-94m4wmdj` 和 Linux `recovery-4jeboww6` 共 12 次外部修改保护。`recovery-parallel-yfjunmjr` 128 次并发启动，采样和运行时最短重叠 2.781、2.735 秒。`save-parallel-6avkdxqb` 32 次并发保存，两种记录最短重叠均为 13.474 秒。`windows-symbols-acmnirsz` 的 map `07eececdcd83` 对应本轮逐字节一致的程序。旧版 ARC 重复释放和保存重绘超时仍待定位。 |
| P0-TXN12-LONG | **中断，见 P0-TXN12-STOP** | 08:26:37 启动 `soak48-fae248558017`，预热 10 轮、测量 1440 轮，每轮间隔 120 秒，尾段 60 秒。`portable-idle-r7w5ubxc` 30 秒预检通过，08:27:12 启动 `portable-idle-yrjsvucy`，默认和 CPU 后端计划各 172800 秒。两项均未达到时长。 |
| P0-TXN12-WIN | 本机未签名包通过 | `build/release-0.1.0-fae248558017-f12796` 的 MSI `8f7af6a6fd65` 和 ZIP `4735036cf44f`。`build/txn12-release.log` 473 项核心、四语桌面、模拟 AI、数据保护与归档通过。万主题布局、批量、保存、加载单次 25、4、75、75 ms。`build/txn12-delivery.log` 核对载荷和两份文档。`installer-check-gqzrvykw` 37 过 5 跳，WSL2 `installer-check-asxb65rp` 38 过 4 跳。测试 MSI 使用随机产品标识。`build/txn12-inputs.log` 核对 102 项项目输入和 53 项跨平台输入，`build/txn12-mutations.log` 拒绝 260 个反例，`build/txn12-unit.log` 七项单测通过。 |
| P0-TXN12-RECOVERY | 本地演练通过 | Windows `snapshot-transaction-ze_m6tdu`、`snapshot-creation-02r0_ydl` 和 WSL2 `snapshot-transaction-qikrtx4o`、`snapshot-creation-uzk4vqn9`，含注入故障和 Linux 空间不足。`portable-stop-af5a90495503405b8df68a614cd47b35` 由 TXN11 升级，使用临时签名和版本，覆盖中断、回滚及重试。物理断电和生产更新渠道待验。 |
| P0-TXN12-SDK | 本机通过 | `runtime-publication-6fy1vclj` 的检查脚本误将计时器归档诊断当成核心对象错误。分开验证后 `runtime-publication-qqgsjzbn` 和留存完整日志的 `runtime-publication-0w0oylms` 均通过。八次编译中两次持锁按预期失败，解锁后修复成功，另测模拟中断。`build/txn12-publication-negative.log` 拒绝 11 个错误记录。沿用同一 SDK 的 12 对冷编译证据，未重复计次。`bootstrap-codegen-q3eio0ht` 两代编译器生成相同应用对象 `91cb46e324d1`。 |
| P0-TXN12-MEM | 短测通过，**预检曾超限** | `txn12-rest-precheck` 预热 2 轮、测量 3 轮、间隔和尾段各 6 秒，第 5 轮私有内存跳升 11.691 MiB，尾段仍高于基线。原参数 `txn12-rest-precheck2`、`3`、`4` 通过，保留首轮失败，原因待查。独立 `txn12-soak` 预热 10 轮、测量 100 轮、尾段 30 秒，共 532.922 秒，首末 20 轮中位数 115.820 → 115.824 MiB，尾段 102.113 MiB，句柄 382 → 378，无跳升。`idle-cpu-dmxzs4rt` 通过。模型 100 轮五次采样各 15 个活对象、0 个孤立环。 |
| P0-TXN12-LINUX | WSL2 隔离分项通过 | `dynamic-cae2bye8`、`accept-x_dvitgi`，未签名 DEB `34144b8c4557` 推荐两套中文字体任选一套，`run-9tbwuoh7` 从 TXN11 演练升级和卸载。`smoke-j944raqk`、`dpi-s0a_qx8v` 覆盖断网 Xvfb 和四档模拟 DPI。`build/txn12-regress-run.log` 466 项核心、磁盘、并发和偏好通过，`.err` 记录 LLVM 特性警告。真实桌面、自动安装推荐包和多显示器切换待验。 |
| P1-TXN12-OFFSET | 合成复现通过 | 同一 XMind `b0f6d8cdc3a8`，旧 `ai-offset-check-k2r2f7s0` 的曲线穿过两个节点。新 `ai-offset-check-4iuk2_8x`、`ai-offset-check-ierv9212` 默认与 CPU 后端从上沿空隙垂直接出，在终点向下连接。`build/txn12-offset-canvas.png`、`txn12-px2.log`、`txn12-offset-mutations.log` 验证十个节点、起点、横段和箭头，拒绝 20 个反例。`build/txn12-svg-match.log` 核对 `build/route-svg-81cvtxry` 和 `svg-linux-6twhdevi` 的 11 份 SVG 逐字节相同。模型测试另核对命中位置及移除障碍后恢复默认端口。搜索最多分割三层，空段宽度至少 14 个布局单位。用户原文件、重叠、完全封闭、极窄缝隙和任意线宽未验。 |
| P1-TXN12-CANVAS | Windows 与隔离 Xvfb 通过 | `ai-branch-check-noqot150`、`ai-branch-check-yavdvct7`、`ai-branch-fold-50ov4xce`、`ai-branch-fold-le67sut1`、`ai-port-check-39qlis_i`、`ai-port-check-f56p101d` 验证父子线、折叠实点和关系线。首轮 Linux 录制在链接完成前被拒绝。`routes-40bufi0t` 和 `routes-s2vknvy5` 折叠前后出现缩放提示差异，见 `build/txn12-overlay.png`。等候 2200 毫秒再录制，`routes-1gpqs391`、文泉驿 `routes-4k2aq6kg`、Noto `routes-4jbkq4o6` 三组均通过展开后整图逐像素比对。缺字体环境仍存在中文方框。 |

`route-comparison-go7rx9mr` 与 `route-comparison-g8hbu2r1` 两次录制均核对六种常规布局，逐像素一致。当前实测对照图见 `build/txn12-branch-canvas.png`、`build/txn12-ports-canvas.png`、`build/txn12-offset-canvas.png` 和 `build/txn12-fold-canvas.png`。

**P1-TXN12-SIDES** 使用 `qa/RouteOpenings.zan` 单独编译 Windows 与 Linux musl 程序。四条出边、四条入边及两种镜像组合共 32 份 SVG，每份都验证箭头存在、端点位于空段、沿法线进出和所有节点内部无穿越。`build/txn12-opening-results.log` 的 32 对文件逐字节相同，`build/txn12-opening-negative.log` 拒绝 96 个错配的出边、入边与镜像条件。此项为额外导出几何测试，未逐个录制桌面。

**P0-TXN12-FIXTURE** 旧预检归档的写入时间不同，17 个任务的内容摘要均为 `fbb3537a6315`，见 `build/txn12-rest-docs.log`。`build/txn12-rest-trends.json` 从原始样本复算首轮失败及三轮通过，整体仍返回失败。新工具固定 ZIP 时间戳，并检查解包后的内容。增加三个工作簿反例后再次完整复核，`build/txn12-inputs2.log`、`build/txn12-mutations.log` 共拒绝 263 个反例，包含前述 260 个。`build/txn12-unit2.log` 七项单测通过。

固定输入 `d866a2b4eebc` 后另跑 `txn12-fixed-doc-1` 至 `txn12-fixed-doc-3`，尾段延长至 30 秒。`build/txn12-fixed-trends.json` 独立读取三个目录，核实归档字节一致，三次均通过，尾段私有内存中位数依次为 101.250、101.234、101.125 MiB。因静置时长不同，未合并首轮统计，跳升原因仍待定位。

### 2026-12-19 TXN11 字体依赖、SDK 缓存与边框空隙

完整摘要见 `build/txn11-verified.json`，Windows `4f72dfd9a904`，Linux `82217afec64e`，SDK 0751 ZIP `11652a883b9a`，编译器 `4dc2b5041781`。本节 Windows 会话位于 `build/test_artifacts/`，Linux 应用会话位于 `build/linux-delivery/`。本轮复核后发现新的穿线场景，继续在 TXN12 修复。改动前的四份源码及测试保存在 `build/test_artifacts/txn11-original/`，已对照本轮清单。

| 编号 | 状态 | 实测、证据和未验范围 |
| --- | --- | --- |
| P0-TXN11-DATA | 本机与 WSL2 通过，旧异常待定位 | `recovery-cold-8n6nsxeq`、`recovery-save-h27hrpfq`、Linux `recovery-_qcp13_7` 各平台 24 次冷启动及 24 次保存。`recovery-rotation-f_o_8dmx` 120 次轮换。`recovery-replace-jiw88mnp`、`recovery-touch-vp_b73p6` 和 Linux `recovery-6q_v_1q6` 共 12 次外部修改保护。`recovery-parallel-iif7qjwn` 128 次并发启动，采样与运行时日志最短重叠 2.719 和 2.734 秒。`save-parallel-c1tks1qw` 32 次并发保存，最短重叠 13.458 秒。`windows-symbols-6a4m415g` 匹配本轮程序，map `0a5c5f985268`。旧版重复释放及重绘超时不能据此关闭。 |
| P0-TXN11-SNAPSHOT | 本机与隔离检查通过 | 四语冲突和删除、恢复、过期、清理已复核。Windows `snapshot-transaction-_9a9jen5`、`snapshot-creation-0_vpid4x` 和 Linux `snapshot-transaction-eb9z55c1`、`snapshot-creation-mbauujco` 覆盖中断和故障注入。物理断电与网络卷待验。 |
| P0-TXN11-UPDATE | 本机演练通过 | 首轮 `private-desktop-gipsqlmx` 旧更新器拒绝不匹配的 SDK。用 0631 与 TXN9 原发布目录重试，`portable-stop-2c63a235de80412c9f026ea08a51b643` 覆盖中断、回滚冲突和恢复。临时版本与密钥仅用于本地演练。Linux 首轮 `accept-tfr847dr` 拒绝与 TXN10 完全相同的 ELF，改用 TXN9 旧程序后 `run-jsgw4ixn` 升级卸载通过。 |
| P0-TXN11-SDK | 0751 本机分项通过 | 0742 默认冷缓存 `parallel-sdk-m_ljumjj`、`parallel-sdk-ltlilee_` 首对编译失败，checked `parallel-sdk-05g2pu2b` 三对通过。旧版 `runtime-publication-byaaj826` 外部持锁仍写入。0751 对每个运行时对象与归档分别加锁，锁内复查，最后提交标记，`runtime-publication-i32hiz2t` 覆盖占用拒绝、释放后修复、模拟中断。两个版本均通过自举。`bootstrap-codegen-9bmh5r2q` 默认与第三代生成同一对象 `fd347463cb4c`。`parallel-sdk-qv0qx2_f`、`parallel-sdk-c0vrlsn7`、`parallel-sdk-4t3lbcyn` 共 12 对 24 次编译运行，最短重叠 12.312 秒，每组 21 个对象、3 个归档及对应锁与标记，见 `build/txn11-cache-proof.json`。缺旧版完整写入时序，异构配置共享同一缓存仍待验。 |
| P0-TXN11-MEM | 短测通过，长期未验 | `txn11-soak` 预热 10 轮、测量 100 轮、尾段 30 秒，共 531.844 秒，首末 20 轮私有内存中位数 107.813 → 113.875 MiB，尾段 101.574 MiB，句柄 382 → 378。模型 100 轮五次采样各 15 个活对象、0 个孤立环。`txn11-rest-precheck`、`idle-cpu-88egitbr`、`portable-idle-uybvaton` 通过。此版因穿线用例失败未另启 48 小时长测，旧版长测不得移用。 |
| P0-TXN11-WIN | 本机未签名包通过 | `build/release-0.1.0-4f72dfd9a904-09680b` 含 MSI `b076b91fc163` 和 ZIP `cb6076afc22e`。`build/txn11-release.log` 470 项核心、四语桌面、模拟 AI、偏好、归档及更新检查通过。万主题布局、批量、保存、加载单次 31、5、88、85 ms。`txn11-delivery.log` 核对程序与文档。`txn11-inputs.log` 核对 102 项项目输入和 53 项跨平台输入。`txn11-mutations.log` 拒绝 229 个反例，`txn11-unit.log` 七项单测通过。`installer-check-804_7ev7` 37 过 5 跳，WSL2 `installer-check-am_kohge` 38 过 4 跳。 |
| P0-TXN11-LINUX | WSL2 分项通过 | `dynamic-nyhbi4bg`、`accept-72a61zyi` 未签名 DEB `fa78e2907e68`，`smoke-lw0u7w2z` 和 `dpi-isrcmnp3` 使用断网 Xvfb。`build/txn11-regress-run.log` 463 项核心、磁盘、并发及偏好通过，`.err` 记录 LLVM 特性警告。真实桌面、生产凭据、平台强制签名真机验签以及商店安装仍未验。 |
| P1-TXN11-FONT | 两套字体隔离复测通过 | 0742 SDK `c06c1ba77910` 新增 DEB 推荐包声明。`accept-vgyn5nul`、`accept-pf5geysy` 和 `package-0742-b80e222f` 验证过渡打包。0751 的 DEB 声明 `fonts-noto-cjk \| fonts-wqy-microhei`。`font-inputs-24c93048/apt.log` 记录 Ubuntu 发行索引签名与包摘要。`routes-ijy85bz7` 无字体仍缺字，`routes-5qmi3zbn` 文泉驿、`routes-ls8hy92r` Noto 临时挂载恢复“大纲视图”，见 `build/txn11-font-menu.png`。未安装或捆绑字体。真实 APT 自动推荐、无字体恢复与 Linux PowerShell 打包入口待验，`dpkg -i` 不自动安装推荐包。 |
| P1-TXN11-ROUTE | 常规通过，**四边中点受阻失败** | `ai-branch-check-wk_j53kb`、`ai-branch-check-22rr8ipk`、`ai-branch-fold-31nf5d_r`、`ai-branch-fold-n35_386n`、`ai-port-check-4ex4zcpf`、`ai-port-check-d06ppo0s` 通过。`route-comparison-ebxoj8f9`、`route-comparison-tz7lan_o` 六布局逐像素一致。`build/txn11-svg-match.log` 十份跨平台 SVG 相同。新增 `ai-offset-check-k2r2f7s0` 实际画布与 `build/offset-svg-yj5tiu77/ports.svg` 同时复现穿过两个节点，见 `build/txn11-offset.log`。 |

### 2026-12-19 TXN10 绕线、折叠与候选包复核

Windows 程序 `9bf97af1d72f`、Linux ELF `82217afec64e` 和 SDK 0631 的完整摘要见 `build/txn10-verified.json`。以下 Windows 会话位于 `build/test_artifacts/`，Linux 应用会话位于 `build/linux-delivery/`。工作区含未提交改动。候选包仅留在本地。

| 编号 | 状态 | 实测、证据和未验范围 |
| --- | --- | --- |
| P0-TXN10-DATA | 本机与 WSL2 常规回归通过 | `recovery-cold-o5wnoer0`、`recovery-save-4jvbc5c1` 和 Linux `recovery-c8r7eggc` 各平台 24 次启动、24 次保存。`recovery-rotation-qr8yyhqn` 两后端共 120 次轮换。`recovery-replace-z1i9fe3k`、`recovery-touch-2sw9622a` 及 Linux `recovery-0135h0u9` 共 12 次保护外部修改。复核 Windows 58 份进程的运行时和退出日志。 |
| P0-TXN10-COLD | 并发通过，**历史异常未关闭** | `recovery-parallel-sc9hsycw` 32 组各四进程，轮换 1、2、4、32 个逻辑处理器，最短共同存活 2.719 秒，128 份独立草稿均保留。运行时日志独立复算最短重叠为 2.729 秒。旧版 `recovery-cold-nx3b9huq` 的 ARC 重复释放和 `recovery-xzhqvk34` 的保存重绘超时仍需定位。 |
| P0-TXN10-SAVE | Windows 本机通过，历史超时待定位 | `save-parallel-0ihduf3x` 八组各四进程独立编辑、保存、重绘及退出，默认和 CPU 各 16 次，最短共同存活 13.462 秒。首轮 `save-parallel-cdojn0zq` 汇总函数参数错误，单独复核通过，未计入。`build/txn10-recovery-archive.log` 证实旧超时现场与新 `recovery-btty7ien` 的 `ordinary.xmind` 同为 `4043c7927390`，ZIP 完整且保留任务修改。旧进程日志停在重绘，缺退出记录。 |
| P0-TXN10-SYMBOLS | Windows 精确匹配 | `windows-symbols-660esy3y` 首次重编仅 PE 时间戳不同。用原时间戳重新链接并生成 `link/ZanMind.map`，摘要 `d7c03d5376de`，产出 EXE 与原 ZIP 内程序逐字节相同。只用于本机该版诊断，旧版 `ad2c48201d3e` 缺匹配符号。后续 Linux 打包脚本改动前，已在此目录留存 `package_installer.ps1`，摘要 `120ea484dfc4` 与本轮清单一致。 |
| P0-TXN10-SNAPSHOT | 本机与隔离测试通过 | `snapshot-transaction-3kfgab60`、`snapshot-creation-5vpodi3l` 和 Linux `snapshot-transaction-tgnn9_su`、`snapshot-creation-odtbfd3g` 覆盖中断、占用、重试、注入故障及 Linux 空间耗尽。另核对四语保存冲突和快照删除、恢复、到期、清理。物理断电和网络卷待验。 |
| P0-TXN10-UPDATE | Windows 本机通过 | `portable-stop-fcb5702b353a41edaf5a9b36856c1c8e` 从 TXN9 升级，实测中断、回滚冲突和重试。递增版本与密钥仅供本地演练。 |
| P0-TXN10-SDK | 本地分项通过 | `bootstrap-codegen-pit7apdr` 两代编译器输出对象相同。`installer-check-qnawsd41` 使用本轮程序和随机产品标识 MSI，37 过 5 跳。复核同一 SDK 的 WSL2 `installer-check-bp_wv3ro` 及 `parallel-sdk-lj1rtoa0`、`parallel-sdk-604f_mmx`，不重复计次。临时签名 APK、未签 HAP 拒绝和模拟 iOS 的范围见 TXN8。实际强制签名平台及正式产品升级仍待验。 |
| P0-TXN10-MEM | 短测通过，**长测进行中** | `txn10-soak` 预热 10 轮，测量 100 轮，尾段 30 秒，共 533.219 秒。首末 20 轮私有内存中位数 111.090 → 111.289 MiB，尾段 101.629 MiB，句柄 382 → 378，无超阈值跳升。模型 100 轮五次采样各存活 15 个对象、0 个孤立环。`idle-cpu-gehj15_m`、`txn10-rest-precheck`、`portable-idle-270g7r5s` 预检通过。07:15:08 启动 `soak48-9bf97af1d72f`，预热 10 轮、测量 1440 轮，每轮间隔 120 秒，尾段 60 秒。07:26:07 启动 `portable-idle-z3zryvzs` 两后端各 172800 秒。终态须同版复核原始样本、时长、趋势和退出记录，见 `DESKTOP_SOAK.md`。 |
| P0-TXN10-WIN | 本机未签名包通过 | `build/release-0.1.0-9bf97af1d72f-11d186` 中 MSI `434e0b66e43c`、ZIP `6d573a7cec6c`。`build/txn10-release.log` 470 项核心、四语桌面、模拟 AI、偏好与归档通过。万主题单次布局、批量操作、保存、加载为 25、4、66、69 ms。`txn10-delivery.log` 核对程序、两份文档和万主题操作。`txn10-inputs2.log` 核对 102 项项目输入、53 项跨平台输入。`txn10-mutations.log` 拒绝 210 个反例，含 17 个 Linux 画布、13 个并发保存与 8 个符号记录反例。`txn10-unit2.log` 七项离线单测通过。 |
| P0-TXN10-LINUX | WSL2 隔离分项通过 | `dynamic-e5k__i2b`、`accept-1r2ttcbs` 未签名 DEB `585f3c3bc82f`，`run-b3h6zmfo` 从 TXN9 载荷演练升级和卸载。`smoke-i_8m_wxp`、`dpi-09806js4` 覆盖断网 Xvfb 和四档模拟 DPI。`build/txn10-regress.log` 463 项核心、磁盘、并发及偏好通过，`.err` 有 LLVM 特性警告。真实桌面待验。 |
| P1-TXN10-ROUTE | 合成样例通过 | Windows 150% 默认和 CPU 后端 `ai-branch-check-akljvs18`、`ai-branch-check-ggtq2rd2` 验证蓝色父子线绕行，`ai-port-check-zco0ao4f`、`ai-port-check-nyz7c4xu` 验证橙色关系箭头。`route-comparison-p6jkq2_x` 和 `route-comparison-bd5naat9` 六种常规布局与参考画布逐像素一致。`build/txn10-svg-match.log` 核对 `build/route-svg-b178r1ik` 和 `svg-linux-ri8w9iwg` 十张 SVG 逐字节一致。用户原文件、完全封闭、重叠和任意线宽仍未验。 |
| P1-TXN10-FOLD | Windows 和 Xvfb 点击通过 | TXN9 `ai-branch-fold-zwqyyn2e`、`ai-branch-fold-z415nkvv` 实点发现命令拒绝中心节点。现支持单点折叠、全部展开和撤销，隐藏数排除仍可见的自由主题。`ai-branch-fold-wzbya2gr`、`ai-branch-fold-bnobs2y0` 及 Linux `routes-c80lp20c` 实点两次后恢复原画布，见 `build/txn10-fold-canvas.png` 和 `build/txn10-fold-x11.png`。Linux 同时核对关系箭头。首轮 `routes-42isb74n` 生成的 ZIP 平台字节不同，已拒绝，固定平台后两端各自生成相同输入 `fbc421c97264` 和 `2d4c5ca0ec98`。 |
| P1-TXN10-FONT | **Linux 中文未通过** | `branch-00cqgb12` 中文控件出现方框，环境缺少中文字体。`branch-o59uttx0` 在临时挂载空间借用本机 Noto Sans SC 后恢复，仅用于定位。未安装、打包或分发该字体。DEB 控制文件未声明字体依赖。 |

### 2026-12-19 TXN9 父子线与节点控件避让

勘误：本轮折叠按钮仅覆盖绘制及命中，后续实点发现中心节点命令无效，修复和回归见 P1-TXN10-FOLD。

本轮 Windows 程序 `2f6702b94f54`、Linux ELF `4f732f842ab9`，使用 0631 本地 SDK。完整摘要见 `build/txn9-verified.json`。Windows 会话位于 `build/test_artifacts/`，Linux 应用会话位于 `build/linux-delivery/`。工作区有未提交变更。仅核对本地候选，未对外发布。

| 编号 | 状态 | 实测、风险与后续 |
| --- | --- | --- |
| P0-TXN9-DATA | 本机与 WSL2 常规回归通过 | Windows `recovery-cold-olw97xlg`、`recovery-save-0q6gyxfg` 和 Linux `recovery-a8nc73b9` 各平台 24 次启动、24 次保存。`recovery-rotation-3_wbi4v2` 两后端共 120 次轮换。`recovery-replace-79tf8v6r`、`recovery-touch-4a8to3ix` 及 Linux `recovery-lcz1pbnq` 12 次外部草稿变更。Windows 58 个进程同时核对运行时日志与退出凭据。 |
| P0-TXN9-COLD | 并发通过，**历史阻断保留** | `recovery-parallel-gkzkhqp6` 32 组各四个真实进程，轮换 1、2、4、32 个逻辑处理器，最短共同存活 2.719 秒。128 份独立草稿均保留。`build/txn9-runtime-negative.log` 拒绝旧版 `recovery-cold-nx3b9huq/default-004/Zan/logs/zan_crash.log`，其中记录主线程在启动后约 0.551 秒读访问异常，程序偏移 `0x530D3E`，保留原始地址栈。没有匹配的符号，仍需定位 ARC 重复释放和旧版保存重绘超时。 |
| P0-TXN9-SNAPSHOT | 本机及隔离测试通过 | `snapshot-transaction-hjo0_01c`、`snapshot-creation-5l70hs7v`，Linux `snapshot-transaction-9ri26dt5`、`snapshot-creation-zg_fool1` 涵盖占用、中断、重试、模拟故障和 Linux 空间耗尽。另核对四语保存冲突及快照删除、恢复、到期、清理。物理断电、网络卷未验。 |
| P0-TXN9-UPDATE | Windows 本机通过 | `portable-stop-b49f0ef691e24416b2630d69365fd62c` 以 TXN8 为旧版实测中断、回滚冲突及重试。密钥和递增版本为演练。 |
| P0-TXN9-SDK | Windows 及 WSL2 分项通过 | `bootstrap-codegen-25154rsm` 两代编译器输出对象相同。`installer-check-q3zxk63a` 使用本轮程序重做 Windows 随机产品 MSI 演练，37 过 5 跳。复核同一 0631 SDK 的 `installer-check-bp_wv3ro` 及两组并行冷编译，沿用范围和签名限制见 TXN8，不重复计次。 |
| P0-TXN9-MEM | 短测通过，**两项长测待验** | `txn9-soak` 预热 10 轮、测量 100 轮、静置 30 秒，共 530.828 秒，最大采样间隔 0.141 秒。私有内存首末窗口中位数 106.539 → 114.945 MiB，第 30 轮增加 6.613 MiB，尾段回落至 101.523 MiB，句柄 382 → 378。模型 100 轮五次采样均为 15 个存活对象、0 个孤立环。`idle-cpu-kuvlc8vu`、`txn9-rest-precheck`、`portable-idle-1gxxtmj6` 预检通过。06:54:35 启动 `soak48-2f6702b94f54`，预热 10 轮、测量 1440 轮，每轮等待 120 秒，尾段 60 秒。07:04:54 启动 `portable-idle-5i6tzm_h` 两后端各 172800 秒。结束后通过 `--long-soak` 和 `--portable-idle` 复核，不拼接其他版本。 |
| P0-TXN9-WIN | 本地未签名包通过 | `build/release-0.1.0-2f6702b94f54-1439ca` MSI `9ad1ee169e01`、ZIP `18ed1cb9feba`。`build/txn9-release.log` 465 项核心、四语桌面、本地模拟 AI、归档及偏好等回归通过，万主题单次布局、批量操作、保存和加载分别为 25、3、68、71 ms。`txn9-delivery.log` 比对程序、两份文档和万主题操作。`txn9-inputs2.log` 102 项项目输入与 53 项跨平台输入。`txn9-mutations.log` 合并静置预检和运行时复核后共拒绝 162 项反例，早期 `txn9-idle-negative.log` 不重复计次，`txn9-unit.log` 七项离线单测通过。 |
| P0-TXN9-LINUX | WSL2 隔离通过 | `dynamic-9m3jz9ny`、`accept-d7xa6ezr` 未签名 DEB `2a6ef62ea373`，`run-o1o23g_9` 从 TXN8 升级及卸载，`smoke-x59g8ij_`、`dpi-8nakfvb8` 覆盖断网 Xvfb 及四档模拟 DPI。`build/txn9-regress.log` 458 项核心、磁盘、并发和偏好回归通过，`txn9-regress.err` 有 LLVM 特性警告。真实 Linux 桌面仍待验。 |
| P1-TXN9-ROUTE | 已复现样例通过 | 同一合成 XMind `fbc421c97264` 在 TXN8 的 `ai-port-check-yba6qk7k` 出现断线和按钮压字。TXN9 `ai-branch-check-b4zff0b_`、`ai-branch-check-u626l24o` 分别在 Windows 150% 默认和 CPU 后端验证三段直角绕行、文字及快捷添加按钮。`build/txn9-branch-canvas.png` 为真实画布裁图，`txn9-compare.log` 记录两次程序和输入摘要。关系线 `ai-port-check-5ed7hudb`、`ai-port-check-r04svlta` 两后端通过。`route-comparison-t0wnwtmo`、`route-comparison-cs53qc7j` 六种常规布局与参考画布逐像素一致。`route-svg-bfgt1n6f` 与 `svg-linux-i36byanc` 十张 SVG 各自检查且跨平台逐字节一致。完全封闭、重叠、任意线宽和用户原文件仍未验。 |

### 2026-12-19 TXN8 安装器并发修复与复核

本机候选 SDK `build/p0-sdk-0631` 的 ZIP 摘要为 `ad69b2b3d10a4e56280dfe632a86129621feedc35ef76bcf811261705daa315a`。相对 0552 仅替换 `scripts/zan_installer.py` 并重建清单。`changes.json`、`build/txn8-inventory.log` 和 `build/txn8-verified.json` 可核对文件差异、9715 项文件及应用证据。下列 Windows 会话位于 `build/test_artifacts/`，Linux 应用会话位于 `build/linux-delivery/`。

| 编号 | 状态 | 实测、风险与后续 |
| --- | --- | --- |
| P0-TXN8-SDK | Windows 本机修复通过，首次竞争时序未确定 | 0552 的 `installer-check-_zwsh8qi/tests.log` 记录同名 MSI 并发读取时权限拒绝，`build/txn7-publish-before.log` 另跑 200 轮未重现。`txn7-lock-before.log` 独占文件复现首次读取失败。现在 Windows 仅对访问拒绝做 5 次有界重试，每次重新核对文件类型与摘要。`txn7-lock-fixed.log` 定向通过 11 项、跳过 1 项。`txn7-publish-after.log` 通过 500 轮共 6000 次模拟同名发布。持续占用时保留原产物及回执。 |
| P0-TXN8-INSTALL | 本机及隔离环境分项通过 | `installer-check-d483j5ut` Windows 37 过 5 跳，`installer-check-bp_wv3ro` 断网 WSL2 38 过 4 跳。Windows 使用便携包内程序、WiX、随机标识测试产品及演练版本，实际安装、升级、拒绝降级和卸载。正式产品 MSI 就地升级尚未验。Linux 使用临时 GPG 签名及改包拒绝。两端使用外部 apksigner 和临时 JKS 验证测试 APK。SDK ZIP 未随附该工具。DevEco 仅验未签名 HAP 被拒，iOS 正向仅模拟，macOS 原生检查跳过，强制签名平台仍缺真机及有效签名验收。 |
| P0-TXN8-BUILD | 本机及 WSL2 通过 | `bootstrap-codegen-70uni0rl` 默认及第三代对象相同。`parallel-sdk-lj1rtoa0`、`parallel-sdk-604f_mmx` 默认及 checked 各三组并行冷编译通过。`build/release-0.1.0-a3b38b97a62b-8a7388` 未签名 MSI `2d2653d6237b`、ZIP `28ac79195bda`。`build/txn8-release.log` 456 项核心、四语、模拟 AI、更新和恢复回归，`txn8-delivery.log` 核对程序、文档及万主题操作。`txn8-inputs.log` 102 项项目输入、53 项跨平台输入。`txn8-mutations.log` 拒绝 117 项反例，`txn8-unit.log` 七项通过。 |
| P0-TXN8-LINUX | WSL2 通过 | `dynamic-5njfh5e9` ELF `f8d13764a9f5` 与 TXN7 相同，`build/txn8-accept-identical.log` 正确拒绝相同程序升级。改用 TXN6 旧程序，`accept-d3xq3f11` 未签名 DEB `4b91bb69e3ea`、`run-ds3fx2a5`、`smoke-kk3y73v8` 和 `dpi-axp5p_gw` 通过隔离升级、卸载、Xvfb 与四档模拟 DPI。`txn8-regress.log` 449 项核心、磁盘、并发和偏好通过，另有 LLVM 特性警告。 |
| P0-TXN8-DATA | 本机及 WSL2 通过，历史故障仍跟踪 | `recovery-cold-53j59hc3`、`recovery-save-bfepypru`、Linux `recovery-qyq2ncw5` 各平台 24 次冷启动、24 次保存。`recovery-rotation-_nlh9rn2` 120 次轮换，`recovery-replace-4x_ucryv`、`recovery-touch-zcrehpto` 和 Linux `recovery-yl9xodlr` 共 12 次外部草稿变更。`snapshot-creation-xhadqp_m`、`snapshot-transaction-27wh94f3` 和 Linux `snapshot-creation-dz5uqahv`、`snapshot-transaction-v1q2f3gf` 检查快照中断与重试。`portable-stop-8d1a4b0b701642e8afa5c1a1339b0c9c` 验证 TXN7→TXN8 便携更新中断及回滚。历史 ARC 与重绘异常未关闭。 |
| P0-TXN8-MEM | 短测通过，长测未验收 | `txn8-soak` 预热 10 轮、测量 100 轮、尾段 30 秒，共 531.328 秒，最大采样间隔 0.156 秒。第 18 轮私有内存跳升 9.207 MiB，静置后回落，首末窗口中位数 116.168 → 116.148 MiB，尾段 101.359 MiB。`txn8-rest-precheck` 五轮通过，`portable-idle-dljfgwm4` 双后端各 30 秒，`build/txn8-idle-negative.log` 拒绝 19 项反例。`build/txn8-exe-compare.log` 显示 TXN7 与 TXN8 仅 PE 时间戳两字节不同，旧长测不计入本构建。因另发现父子线穿过节点，后续长测转向修复构建。 |
| P1-TXN8-ROUTE | 关系线通过，父子线仍有缺陷 | `ai-port-check-_1o8k672`、`route-comparison-nqsu3n6u`、`route-comparison-d3ib13lz` 两次 Windows 150% 六布局及遮挡关系线核对。`route-svg-z9l30lwr` 和 `svg-linux-e7100v6i` 九张 SVG 一致。新增组织结构图样例在 `build/branch-before/branch.svg` 穿过自由主题，实机 `ai-port-check-yba6qk7k` 父子线被盖住，快捷添加按钮覆盖文字。`build/branch-reject.log` 和 `build/txn9-branch-before.log` 为负例。 |

### 2026-12-19 TXN7 连线修复与交付回归

本轮使用 0552 本地 SDK，基于 0528 替换三个源码文件，上游依赖锁未更新。Windows 证据目录位于 `build/test_artifacts/`，WSL2 证据位于 `build/linux-delivery/`。Windows 应用 `493e42583c10`，Linux ELF `f8d13764a9f5`。`build/txn7-verified.json` 汇总本机证据和完整摘要。签收前仍需逐条复核本文后续章节的历史阻断及外部条件。

| 编号 | 状态 | 实测、风险与后续 |
| --- | --- | --- |
| P0-TXN7-RECOVERY | Windows 及 WSL2 的常规回归通过 | Windows `recovery-cold-vk73kss3`、`recovery-save-g52ir35a` 和 WSL2 `recovery-q02hy8vp` 各 24 次冷启动、24 次保存。`recovery-rotation-e9qa_t1d` 另测 120 次提示轮换。`build/txn7-guard.log` 对旧版 `recovery-cold-nx3b9huq/cpu-004` 实际退出码 0、界面脚本完成但有 ARC 诊断的记录拒绝通过。只在内存中隐藏该诊断的对照用例通过。历史双重释放和重绘超时仍未定位。 |
| P0-TXN7-DRAFT | Windows 八次及 WSL2 四次通过 | 默认与 CPU 后端在保存前替换草稿或仅改时间。`recovery-replace-2d1yggjp`、`recovery-touch-9et8si4p`、Linux `recovery-ktggw4i7` 保留外部编辑和锁，原文档保存本次更改。复核自动草稿、正式文件、变更前后时间、保存前按钮、完整操作顺序和退出状态。 |
| P0-TXN7-SNAPSHOT | 本机及 WSL2 隔离回归 | Windows `snapshot-creation-nqv6qtjt`、`snapshot-transaction-aps4yuec`，Linux `snapshot-creation-zjs086jm`、`snapshot-transaction-rtociz6i`。覆盖进程终止、模拟中断、冲突文件、删除占用、重试与当前文档保护，Linux 另测空间耗尽。断电及网络卷未验。 |
| P0-TXN7-UPDATE | 本机实进程通过 | `portable-stop-7d1c76f3fa6741dfaa186bf7602892dd` 使用 TXN6 与 TXN7 实际程序、中断发布、占用回滚、重试、备份和重放拒绝。密钥及版本递增为本地演练。 |
| P0-TXN7-SDK | 本机对象一致 | `bootstrap-codegen-8bo7v8q6` 使用同一 SDK 的默认编译器与第三代编译器，应用对象均为 `ba64386bb457f0f67460cfbcbf118df65184b6f5f42262b9e839979d2e0cad3e`。沿用同一份 0552 SDK 的两组三轮并行证据并重新核对，不重复计次。 |
| P0-TXN7-WIN | 本机未签名包通过 | `build/release-0.1.0-493e42583c10-f6e822` MSI `7cf28c8346ba`、ZIP `a590819349e2`。`build/txn7-release.log` 456 项核心、四语桌面、模拟 AI、归档、偏好、更新及恢复回归通过。万主题单次布局 25 ms、批处理 4 ms、保存 71 ms、加载 70 ms。`txn7-delivery.log` 核对两个包内的程序和文档，万主题缩放、快照和历史通过。`txn7-inputs.log` 核对 102 项项目输入、53 项跨平台输入。`txn7-mutations.log` 拒绝 85 项反例，`txn7-unit.log` 七项离线单测通过。 |
| P0-TXN7-LINUX | WSL2 隔离通过 | `dynamic-bic90cgk`、`accept-j2zhkima` 未签名 DEB `71defc3b8298`，`run-pfmjg1l9` 从 TXN6 升级，`smoke-09skx8cl`、`dpi-suc9ainm` 离线 Xvfb 和四档模拟 DPI。`build/txn7-regress.err` 有 LLVM 特性和 WSL 启动警告。另跑 `txn7-linux-core.log`、`txn7-linux-storage.log`、`txn7-linux-conflict.log`，449 项核心、空间故障和并发回归通过，三份错误日志为空。 |
| P0-TXN7-LONG | **进行中，未验收** | `idle-cpu-gbt0092s` 测得默认普通与脚本进程分别占用 0.0031、0.0046 个逻辑核心，CPU 后端两次在计时精度内均为零。`txn7-rest-precheck` 及 `build/txn7-rest-binding.log` 核对独立副本、预检及冷启动程序身份。`soak48-493e42583c10` 从 06:15:14 开始预热 10 轮、测量 1440 轮，每轮等待 120 秒，尾段 60 秒。正常结束后用 `--long-soak` 复核，不能拼接旧版数据。 |
| P0-TXN7-MEM | 短测通过，**静置长测未验收** | `txn7-soak` 预热 10 轮、测量 100 轮、尾段 30 秒，532.406 秒，最大采样间隔 0.157 秒。660 份界面树及完整操作序列已复核。私有内存首末各 20 轮中位数 113.645 → 113.656 MiB，句柄 382 → 378，尾段 101.617 MiB，无超阈值跳升。模型 100 轮五次采样均为 15 个存活对象、0 个孤立环。`portable-idle-m9deebsw` 双后端各 30.046 秒，`build/txn7-idle-negative.log` 拒绝 19 项反例。便携 ZIP 解包后于 06:22:34 开始 `portable-idle-_kmm3ion` 双后端 48 小时无脚本静置，完成后用 `--portable-idle` 复核。 |
| P1-TXN7-ROUTE | 合成图本机回归通过 | 三边被挡时允许关系线重新选择两端的可用边，保留文档中的原始控制点。`build/route-svg-aj9yosxh`、`build/route-svg-tiw7clnt` 九张 SVG 各通过，`ports.svg` 摘要 `c08d9c518316`。`ai-port-check-j988_bnk` 旧版失败，`ai-port-check-yun9zj2v`、`ai-port-check-1jf5l6q0` 新版两次实际 Windows 150% 画布一致，合成 XMind `2d4c5ca0ec98`。见 `build/txn7-ports-canvas.png`、`build/ports-comparison.png`。Windows 画布从上方绕行，独立 SVG 样例从下方绕行。`route-comparison-s53sj508`、`route-comparison-ta3sszvf` 原六布局通过。用户原图、重叠、所有方向封闭及任意线宽仍未验。 |

### 2026-12-19 TXN6 本地集成验证

本轮使用 0552 本地 SDK 0.2.22。`build/p0-sdk-0552/changes.json` 记录相对 0528 的三个源码差异，仅包含 MD5 压缩函数与两个界面自动化等待驱动文件。尚未更新上游锁定依赖。Windows 证据目录位于 `build/test_artifacts/`，WSL2 证据位于 `build/linux-delivery/`。

| 编号 | 状态 | 实测、风险与后续 |
| --- | --- | --- |
| P0-TXN6-SDK | 本地自举及更新用例通过 | `build/txn6-inventory.log` 核对 9715 个文件，清单 `81094abc8b0d`，默认编译器 `9d3d63b3de41`。`bootstrap-codegen-n4bkcjbf` 默认和第三代编译器生成的应用对象均为 `aaa8d516561db68c50cabdba883a2c4608f94f99f871884fbb8877de08d66dc1`。`parallel-sdk-pylluezl` 默认模式与 `parallel-sdk-wll8ilw9` 检查溢出模式各三对冷编译，12 次运行均匹配预期，编译时间重叠 12.188 至 13.578 秒。`build/txn6-sdk-negative.log` 核对两个用例分别加载 190 和 181 个 SDK 源文件，拒绝 24 份改动记录。历史并行链接失败未定位。 |
| P0-TXN6-RECOVERY | 两平台各 24 次冷启动及 24 次保存通过 | Windows `recovery-cold-pev2edeu`、`recovery-save-gv9vchri`，另有 `recovery-rotation-ib_rgjmn` 两后端共 120 次提示轮换。WSL2 `recovery-wvxhcev1`，另在 `recovery-crwuswtp` 两后端核对等长等时间外部替换和只变更时间共四例。历史重复释放和保存重绘超时继续跟踪。 |
| P0-TXN6-SNAPSHOT | 本机及隔离 Linux 验证 | Windows `snapshot-transaction-whclygbi`、`snapshot-creation-0spthbbk`，WSL2 `snapshot-transaction-idc2yw_7`、`snapshot-creation-p13b85m8`。每平台两个真实进程终止，另有模拟中断与冲突。Linux 另验挂载占用、释放后重试和剩余 0、2 块空间。断电、网络卷未验。 |
| P0-TXN6-UPDATE | 本地中断与恢复通过 | `portable-stop-1b3bab3c01e149569d152674726960bc` 从 TXN5 升级到 TXN6，覆盖中断、占用、回滚、重试、备份和拒绝重放。使用临时密钥及模拟版本号。 |
| P0-TXN6-WIN | 本地未签名包复核通过 | `build/release-0.1.0-ea78be91b887-99b726` EXE `ea78be91b887`、ZIP `59b656bf6259`、MSI `cc7012437788`。`build/txn6-release.log`、`txn6-delivery.log` 452 项核心、四语、模拟 AI、万主题和保留策略通过。`txn6-verified.json`、`txn6-inputs.log` 复核 SDK ZIP `32977c0517fe`、53 项跨平台及 102 项项目输入。`txn6-mutations.log` 共拒绝 75 份改动记录，`txn6-unit.log` 七项通过。`portable-idle-oifbyx67` 两后端各静置 30.032 秒，`txn6-idle-negative.log` 拒绝 19 项反例。 |
| P0-TXN6-LINUX | WSL2 通过 | `dynamic-6akuon8_` ELF `e15644b9849c`，`accept-motp58m1` DEB `96b2182b9d2f`，`run-9a3hzfja` 从 TXN5 升级，`smoke-c8hedxnl` 离线 Xvfb，`dpi-m7emhryo` 四档模拟 DPI。`build/txn6-regress.log` 445 项 musl 核心测试及磁盘、锁、并发写入回归通过。保留 LLVM 忽略目标 CPU 特性警告。 |
| P0-TXN6-MEM | 短测通过，长测未验收 | `idle-cpu-xzzj9vx2` 默认普通及脚本进程分别占用 0.0031、0.0031 个逻辑核心，CPU 后端分别为 0.0015、0.0154。`txn6-soak` 预热 10 轮，测量 100 轮，静置 30 秒，共 531.468 秒。私有内存首末各 20 轮中位数 106.953 → 108.879 MiB，句柄 382 → 378，无超阈值跳升，尾段 102.012 MiB。模型 100 轮五次采样均为 15 个存活对象、0 个孤立环。其他程序长测单独记录。 |
| P1-TXN6-ROUTE | **新增样本未通过** | `build/route-svg-cvhhqb3p`、`build/route-svg-uvhux2qe` 原八例及 `route-comparison-8h07x23g` 原六种画布通过。另构造两端各有三边被相邻节点挡住的图，`build/ports-7okl6hmn/ports.svg` 和 `build/txn6-ports-before.log` 证实原曲线穿过第 3、6 号障碍。`build/txn6-ports-after2.log` 是独立源码副本验证，未进入 TXN6。 |

### 2026-12-19 TXN5 历史记录

ZanMind 0.1.0 TXN5 使用 Zan SDK 0.2.22 的 0528 冻结副本。Windows 会话目录位于 `build/test_artifacts/`，Linux 目录位于 `build/linux-delivery/`。`build/txn5-verified.json` 记录本次复核的 SHA-256 和有效范围。候选来自有未提交更改的工作区，未外发，未上线。

| 编号 | 状态 | 实测、风险与后续 |
| --- | --- | --- |
| P0-TXN5-TIME | SDK 已修复，本机和 WSL2 回归通过 | `recovery-8q5r5x0s` 中 TXN4 两个后端都在正常保存后留下同内容草稿及锁。POSIX `GetTime` 固定返回 0，清理保护无法确认文件。`build/txn4-file-info-linux.log` 复现时间读取不一致及写入后读回失败。现接入运行时 `zan_file_time`，保留应用的时间、摘要及锁检查。`build/mtime-build.log`、`mtime-test.log` 的 Windows `case_file_info` 及 `txn5-file-info-linux.log` 的 WSL2 musl 测试通过。Linux 的 ctime 表示文件状态变更时间。 |
| P0-TXN5-RECOVERY | 两平台各 24 次冷启动及 24 次保存通过 | Windows `recovery-cold-xszc3bq8`、`recovery-save-hnhilhox`、`recovery-rotation-r9zldukx` 另含 120 次恢复提示轮换。Linux `recovery-kw1taqjk` 的默认及 CPU 各 12 次冷启动、12 次保存。`recovery-xbc12a83` 两后端另测等长等时间外部替换及仅修改时间，四例均保留外部文件。证据含界面树、归档、操作及退出记录。历史 ARC 重复释放及保存重绘超时未定位，继续跟踪 `P0-COLD`。 |
| P0-TXN5-SNAPSHOT | 本机与 WSL2 隔离验证通过 | `snapshot-creation-9xfeoe_n`、`snapshot-transaction-6prjwmor` 及 Linux `snapshot-creation-qtjbxfly`、`snapshot-transaction-1_b3ph_9`。每平台各两次真实进程终止、五项预置中断或冲突状态、两项文件占用及当前文档保护。Linux 另测 0、2 块可用空间，绑定挂载阻止替换及删除后解除重试。Windows 另核对四项快照替换和四语保存冲突。断电和网络卷仍待验。 |
| P0-TXN5-UPDATE | 本机实进程回滚通过 | `portable-stop-362c0460245a435f8b2fbae04a7b3872` 以 TXN4 工具链生成更新器，使用 TXN4 与 TXN5 实际程序。发布时终止、占用文件触发回滚、重试升级、重放拒绝，分别启动回滚和升级后的程序。版本标记 0.1.1 与签发方为模拟，未验证生产更新。 |
| P0-TXN5-SDK | 自举及产物输入复核通过 | `build/mtime-stage.log`、`txn5-inventory.log` 核对 9715 个文件，SDK ZIP `d2a141548403`，编译器 `9d3d63b3de41`。`bootstrap-codegen-gjroc53_` 默认和第三代编译器的应用对象摘要同为 `ed58b0835505ef45008d19548dc87f000ca4958c9bbd90568b006724a2ba07ae`。`build/txn5-inputs.log` 复核 53 项跨平台和 102 项项目输入，`txn5-mutations.log` 拒绝 47 项修改副本，`txn5-unit.log` 七项独立离线测试通过。 |
| P0-TXN5-PARALLEL | 默认算术模式通过，历史并行失败待定位 | `parallel-sdk-zpmr0syf` 用 0528 的两个并行编译进程，每组共享全新运行时缓存，输出和工作目录隔离。三组共六次编译及实际运行与预期输出一致。`build/goal-sdk-recovery.log` 中早期并发链接失败尚无可靠复现。 |
| P0-TXN5-CHECKED | **冻结 SDK 失败，独立包已修复，待集成** | `parallel-sdk-73zwsiu1` 两项链接均成功，`app_update` 在 `--checked` 下整数溢出，退出 9。`build/txn5-digest-baseline.log` 用 `abc` 复现。独立 `zan-security` 将兼容 MD5 的两个重复轮函数合并，只在按 2³² 取模的轮函数内允许回绕，`txn5-digest-fixed.log` 验证 10 个向量及原有摘要集。全本地依赖有四处差异，另在 `txn5-md5-only` 复测，`build/txn5-md5-only.log` 两个更新用例分别核对 190、181 个依赖，仅 `Md5.zan` 内容变化，两项均通过。该修复及独立 GUI 等待修复未进入 0528。 |
| P0-TXN5-WIN | Windows 本机未签名包通过 | `build/release-0.1.0-e6a68bd8caf0-465b1b` 的 EXE `e6a68bd8caf0`、MSI `becc920be41c`、ZIP `86425f463a39`。`build/txn5-release.log` 452 项核心、归档、偏好、模拟 AI、四语桌面、恢复与更新通过。`txn5-delivery.log` 确认程序及说明文档、万主题、缩放、快照和历史。单次万主题布局 30 ms、批处理 4 ms、保存 81 ms、加载 89 ms。 |
| P0-TXN5-LINUX | WSL2 隔离验证通过 | `dynamic-bknvs6jz` ELF `dba9850b7fd1`，`accept-6bfo30mx` 未签名 DEB `5c27a98cff0d`，`run-kyr_zvf4` 安装、从 TXN4 升级及卸载，`smoke-uira3p90` 离线 Xvfb 和 `dpi-t72mmcj6` 四档模拟 DPI。`build/txn5-regress.log` 445 项 musl 核心、磁盘故障和并发保存通过，LLVM 有忽略目标 CPU 特性的警告。 |
| P0-TXN5-MEM | 短测通过，**长测未验收** | `txn5-soak` 预热 10 轮、测量 100 轮、尾段 30 秒，530.735 秒，最大采样间隔 0.157 秒。私有内存首末各 20 轮中位数 123.617 → 123.594 MiB，句柄 382 → 378。第 11 轮增加 11.660 MiB，静置尾段 101.316 MiB。模型 100 轮五次采样均为 15 个存活对象、0 个孤立环。`portable-idle-h4u1hbyg` 两后端预检各 30.031 秒，`build/txn5-idle-negative.log` 拒绝 19 项反例。`portable-idle-m6lcqmoq` 于 05:47:28 开始双后端 48 小时静置。TXN4 静置和旧驱动诊断的进度单独保留，各自需正常退出后复核。 |
| P1-TXN5-ROUTE | 新增回穿样本修复通过 | `build/txn4-tangent.log` 与 `build/route-svg-71ui177y/tangent.svg` 复现导入控制点让曲线在前两次采样间回穿起点。布局增加控制点包围盒裁剪与递归细分，保留原始文档控制点。`build/route-svg-n46tpumm` 和 `build/route-svg-w_kqiu0m` 八张 SVG 均通过，六种布局及密集样例与修复前字节相同。`route-comparison-qa9j5ikt`、`route-comparison-18a28f34` 两次 Windows 150% 画布通过。`build/txn5-tangent-comparison.png` 为 SVG 局部放大，`build/txn5-canvases.png` 为桌面缩图。用户原图、重叠节点、封闭端口、极端障碍和线宽覆盖仍待验证。 |

### 2026-12-19 TXN4 历史记录

TXN4 使用 0336 冻结副本。已发现 Linux 草稿和导入关系线缺陷，当前仅用于回归对照。完整摘要见 `build/txn4-verified.json`。

| 编号 | 状态 | 实测、风险与后续 |
| --- | --- | --- |
| P0-TXN4-CREATE | Windows 本机及 WSL2 隔离验证通过 | `snap-create-stop-a3rmced6` 在 TXN3 发布归档前终止进程，下一次创建后索引两条、归档一份，另有 26,533,888 字节未完成文件。TXN4 在新记录加 `zanMindPendingCreation` 并核对摘要，载入时排除未发布的预留记录，下次成功修改索引时持久化清理。保留未知字段、无标记历史记录及来源不明的临时文件。`snapshot-creation-12997ag6` 和 Linux `snapshot-creation-bza04dta` 各有一次真实强制终止及三项模拟状态，覆盖发布后中断、外部替换及冲突标记。断电、网络盘仍待验。 |
| P0-TXN4-SPACE | WSL2 本地文件系统故障通过 | `build/txn4-linux-space.log` 和同一 Linux 创建会话的 `disk-0`、`disk-2` 在 1 MiB tmpfs 分别预留 0、2 个空闲块，索引 inode 分别为 3 → 3、3 → 8。索引预留失败和随后归档写入失败均保留原文档、旧快照及索引。腾出空间后原窗口重试，128 KiB 附件字节一致。 |
| P0-TXN4-RECOVERY | Windows 本机通过，历史故障未关闭 | `recovery-cold-oexcale1` 24 次冷启动，`recovery-save-8lb3er5g` 24 次自动草稿及保存，`recovery-rotation-2bfjk7uv` 120 次提示和锁轮换。`snapshot-transaction-ka45p88a` 六项删除及重启、另四项替换和四语保存冲突通过。旧版 `recovery-cold-nx3b9huq` 的 4/24 次 ARC 重复释放含退出码 0 的情况，`recovery-xzhqvk34` 保存重绘超时，根因均未确定。 |
| P0-TXN4-UPDATE | 本机进程中断与回滚通过，版本和签发方模拟 | `portable-stop-07ea1d94f4f7410dbb3bdedecb2a85b3` 用 TXN3 和 TXN4 实际程序、临时密钥和测试版本号 0.1.1。在新程序替换后、版本标记提交前终止更新器，占用 `PRIVACY.md` 后重试触发回滚（7），解锁升级成功（0），重放被拒（6）。复核签名、事务记录、旧文件和备份，回滚和升级后各实际启动并检查恢复提示。尚无产品自动启动健康判定，未接入生产更新。 |
| P0-TXN4-WIN | Windows 本机未签名包通过 | `build/release-0.1.0-a02324233c25-81f889` 的 EXE `a02324233c25`、MSI `2a3a56fb39e2`、ZIP `9a0c7bfe24cb`。`build/txn4-release.log` 核心 446 项、归档 10 项、偏好、模拟 AI 和四语界面等通过。`build/txn4-delivery.log` 复核程序、文档、一万主题、缩放和历史快照。单次一万主题布局 28 ms、批处理 5 ms、保存 85 ms、载入 91 ms，不作为稳定性能结论。 |
| P0-TXN4-LINUX | WSL2 本机未签名包通过 | `dynamic-sx23ruc4` 的 ELF `08f368e467eb`，`accept-tr0qmhim` 的 DEB `7a18db9c48a9`，`run-kao3dkol` 隔离安装、从 TXN3 升级、卸载。`smoke-gkcelw10` 为离线 Xvfb，`dpi-k1hh8okz` 为四档模拟 DPI。未覆盖原生 Linux 真机。 |
| P0-TXN4-SDK | 本地输入及自举复核通过 | `build/txn4-inventory.log` 核对 9706 个 SDK 文件。SDK ZIP `e73663a79d20`，编译器 `a06ed217bb8c`。`bootstrap-codegen-6x77a7s0` 默认及第三代编译器应用对象摘要同为 `6b941f068391e71c44a33acafde7bfd956ab75a607f29371186581f3adbe0679`。`build/txn4-inputs.log` 核对 53 项跨平台输入及 100 项项目输入。`build/txn4-mutations.log` 拒绝 39 组篡改副本，`build/txn4-unit.log` 七项离线测试通过。独立测试驱动修复尚未进入冻结 SDK 或 TXN4，SDK 并行缓存及链接稳定性仍待验证。 |
| P0-TXN4-SOAK | Windows 本机交互短测通过 | `txn4-soak` 10 轮预热、100 轮测量及 30 秒静止，共 532.078 秒，最大间隔 0.187 秒。首尾各 20 轮私有内存中位数 107.945 → 110.730 MiB，尾部 101.50 MiB，句柄 382 → 378，未触发跳升。脚本等待仍轮询。 |
| P0-TXN4-IDLE | **48 小时运行中，未验收** | `portable-idle-95zcc42v` 的 30 秒预检两组各 16 个样本。`portable-idle-31nb0_dq` 于 12 月 19 日 05:20:14 启动，来自同一 TXN4 ZIP 的默认及 CPU 普通窗口，独立配置，不使用界面脚本。需等正常关闭后重算完整采样、资源趋势及文件摘要。下方 `P0-SDK-48H` 使用单独诊断程序，两组长测不能互相替代。 |
| P1-TXN4-ROUTE | Windows 六布局及 SVG 样本通过 | `route-comparison-yh8z1mjg` 与 `route-comparison-7671htpj` 两次 150% 桌面画布与参考一致，见 `build/txn4-canvases.png`。`build/txn4-route-svg.log` 与 `build/route-svg-u22d2m3r` 独立检查六张示例及 81 个障碍物组成的密集样本，路径中心线未穿过节点。未取得用户原件，重叠、端口封闭和复杂自由布局仍待验证。 |

### 2026-12-19 TXN3 历史记录与独立驱动诊断

TXN3 已由 TXN4 替代，保留为升级起点。独立测试驱动仍单独跟踪。

| 编号 | 状态 | 实测、风险与后续 |
| --- | --- | --- |
| P0-TXN3-DELETE | Windows 本机修复通过 | `build/test_artifacts/snapshot-transaction-cmptgiod` 复现旧版在索引被占用时删除归档、通过大小写不同的路径删除当前文档。新版本先写入删除意图，持锁复核文件和索引，保护当前文档。`snapshot-transaction-m3tvof3u` 的 `index-busy`、`archive-busy` 在占用期间保留索引和原文件，解锁后重试成功。`active` 保留正在编辑的同一文件。不能排除不遵循锁协议的写入者在最终检查后改写。 |
| P0-TXN3-RESTART | Windows 本机 1 项强制终止、2 项模拟中断通过 | 同目录 `kill-before-delete` 观察到持久化意图后强制终止测试子进程，重启保留原文件和扩展字段，未重放删除。`simulate-after-delete` 模拟归档已删除，`simulate-legacy` 模拟旧索引，重启后清理失效记录或保留无摘要的历史条目。三项均能新建快照。未模拟断电、磁盘缓存丢失或网络盘。 |
| P0-TXN3-WIN | Windows 本机未签名候选通过 | `build/txn3-verified.json`、`txn3-inputs.log` 核对 53 项跨平台输入、98 项本项目输入和 SDK 身份。`build/release-0.1.0-c5b57f495bf3-575f12` 包含 MSI `88bff4d87d1e` 和便携 ZIP `b465721538b3`。`build/txn3-release.log` 核心 446 项、归档 10 项、四语保存冲突、四项快照替换、便携更新中断与回滚、偏好、模拟 AI 和桌面流程通过。`txn3-delivery.log` 核对两个包的程序和文档、一万主题、缩放及快照。`recovery-cold-peiah83t` 和 `recovery-save-ynpwsvsf` 分别完成 24 次冷启动、24 次自动草稿及保存，均使用合成数据。 |
| P0-TXN3-LINUX | WSL2 本地隔离验证通过 | `build/txn3-inventory.log` 复核 SDK 0336 的 9706 个文件。`build/linux-delivery/dynamic-rvk5mh1j` 的 ELF `3ab3d2af44ff`，`accept-eqev536k` 的 DEB `ee3af746c7b7`。`run-gqays92w` 验证隔离安装、升级和卸载，`smoke-e8dixzby` 和 `dpi-h_t_4we7` 为 Xvfb 桌面和四档模拟 DPI。`bootstrap-codegen-2lmri004` 中默认和第三代编译器的对象文件摘要同为 `b8cb1492753e24c85772cbd4eb622c70b88c9b2cacc69df69104043fe7362982`。`build/txn3-regress.log` 记录 100 轮模型、五次采样各 15 个存活对象和 0 孤立环，musl 核心 439 项、磁盘故障、名称竞争与并发保存通过。LLVM 有忽略目标 CPU 特性的警告。 |
| P0-TXN3-SOAK | Windows 本机短测通过 | `build/test_artifacts/txn3-soak` 记录安装包程序 `c5b57f495bf3` 的 10 轮预热、100 轮测量、30 秒静止。耗时 533.406 秒，最大采样间隔 0.157 秒。首尾各 20 轮私有内存中位数 120.613 → 120.914 MiB，句柄 382 → 378。第 17 轮跳升 13.871 MiB，尾部 101.457 MiB，低于跳升前。旧驱动脚本等待仍消耗 CPU。 |
| P0-SDK-WAIT | 独立包本机通过，SDK 集成待验 | `zan-gui-testing` 用 64 位单调时钟和事件循环定时唤醒处理 `wait`。`private-desktop-3hgu4koe` 五项包回归通过。`build/wait-probe.deps`、`wait-inputs.json` 记录诊断程序 `b32b3425e790` 及依赖。`idle-cpu-gs6czijk` 和 `idle-cpu-szovc9un` 在同一应用源码下分别使用原版和改动后的测试包。普通窗口 10 秒采样均在单核 0.16% 以内，默认和 CPU 后端的脚本等待分别从 100.00%、99.84% 降至 0.31%、0.00%（计时分辨率内）。未改 SDK 锁定来源，未发布包。 |
| P0-SDK-48H | **运行中，未验收** | `soak48-1e6174df30ae` 使用旧程序，因持续轮询主动停止，`aborted.json` 和失败摘要保留 10 轮预热和 7 轮测量。第 17 轮增加 5.805 MiB，未验证回落。`wait-precheck` 通过后，12 月 19 日 04:48:43 在 Windows 独立桌面启动 `soak48-b32b3425e790`，使用独立驱动诊断程序。10 轮预热后计划 1440 轮，每轮先静止 120 秒，尾段 60 秒。仅 `progress.json` 表示进度，须复核最终时间线、退出、采样连续性及资源回落。不能转用于 TXN3 安装包。 |
| P0-TXN3-ROTATE | Windows 本机 120 次恢复提示通过 | `build/test_artifacts/recovery-rotation-sx5qflhw` 含两个进程各 60 次提示、界面树、`locks.jsonl` 与退出记录。默认及 CPU 后端均轮换三个可读草稿，跳过占用和损坏草稿，选择稍后后释放锁。合成文档摘要未变。最初 `recovery-rotation-h2005rrj` 的 Python 读锁探针缺少 Windows 错误码，改为 `CreateFileW` 区分共享冲突后重测。旧版 ARC 报错未复现。 |
| P0-TXN3-PROOF | 本机离线复核通过 | `build/txn3-mutations.log` 原始证据通过，19 组被修改的内存副本均被拒绝，包含恢复锁记录、强制终止、历史字段、时间跨度、采样缺口和伪造趋势。`txn3-unit.log` 的 7 项离线测试通过。 |
| P1-TXN3-ROUTE | 本机示例及密集样本通过 | `build/test_artifacts/route-comparison-luswhcpe` 与 `route-comparison-nc727bfa` 两次 Windows 150% 六布局画布均与已复核参考一致。`build/txn3-canvases.png` 为缩略汇总。`build/route-svg-n2jylxnp` 的六个示例和 81 个障碍样本通过几何检测。未取得用户原件。节点重叠、端口被封闭、任意复杂障碍场景仍需单独验证。 |

### 2026-12-19 早期候选记录

| 编号 | 状态 | 实测、风险与后续 |
| --- | --- | --- |
| P0-SNAP2-DELIVERY | Windows 本机、WSL2 本地候选核对通过 | `build/snap2-verified.json` 对齐 53 项跨平台应用输入、SDK 自举、四语保存冲突、四组快照操作、冷启动、草稿保存、内存、画布及 DPI。`build/snap2-final-inputs.log` 另核对 97 个项目侧构建及验收输入，未发现漂移。`build/release-0.1.0-1e6174df30ae-6b141a` 的 MSI `5f5efc79362c`、便携包 `2642d389f85d` 与 WSL2 的 DEB `1be2a11ab9fe` 均为未签名桌面候选。`build/snap2-release.log` 覆盖 446 项 Windows 核心、10 项归档、偏好、保存竞争、更新中断及回滚、恢复、离线模拟 AI 和四语桌面。`build/snap2-delivery.log` 复核包内应用和文档，以及一万主题、缩放、快照和旧索引保留。`build/snap2-gui-check.log` 记录再次比对六图通过。工作区有未提交更改，未启用生产更新，未外发。 |
| P0-SNAP2-SOAK | Windows 短测通过，多日待验 | `build/test_artifacts/snap2-soak/summary.json` 和 `samples.csv` 对应 `1e6174df30ae`。10 轮预热、100 轮测量、30 秒空闲。首尾各 20 轮私有内存中位数 114.156 → 121.613 MiB，增加 7.457 MiB，空闲尾部 101.922 MiB。句柄 382 → 378，未触发跳升。 |
| P0-SNAP2-GUI | 合入后 Windows 本机通过 | `build/snap2-gui-check.json` 复核程序 `1e6174df30ae3d8fb55e996a510a1ee3677343e2a3f1107e8b9d6c7550096072` 的原始证据。`build/test_artifacts/private-desktop-fowja1uo` 记录四语冲突提示、保护外部替换文件、取消和重试。`private-desktop-kyzz6w1p` 覆盖替换后删除、恢复、自动清理及正常删除四个场景。`recovery-cold-tu3exzq9` 中默认与 CPU 后端各 12 次冷启动通过。旧版重复释放未定位。 |
| P0-SNAP2-SAVE | Windows 24 次完成，历史超时未定位 | `qa/recovery_save.py` 两个后端并行，各 12 次用独立配置和合成文档，按原超时步骤编辑、等待自动草稿、保存、重绘、退出。`build/test_artifacts/recovery-save-l08shw9h/report.json` 及 `build/snap2-recovery-save.json` 的 24 份草稿与各自落盘结果逐字节相同，均保留本地任务进度，未遗留草稿、锁或临时文件。每个进程含脚本等待时间共 13.578 至 16.359 秒，不能视作保存延迟。 |
| P0-SNAP2-SDK | 本机与 WSL2 复验通过 | `build/snap2-inventory.log` 核对 SDK 0336 的 9,706 个文件。`build/linux-delivery/dynamic-0vlg30sp` 的 ELF `399cc49b588b`，`accept-44afa4y7` 的 DEB `1be2a11ab9fe`。`run-op6pq87f` 从上一候选升级，`smoke-7nhp8ur9` 和 `dpi-pl0qq6ba` 验证 Xvfb 自动后端和 4 档模拟 DPI。`bootstrap-codegen-thf67ak9` 复核默认及第三代编译器生成的 `ZanMind.o` 同为 `9543a05ba832918270be4535e492e856292758f0666f17ed28d89b9ea45fba39`。`build/snap2-regress.log` 记录核心模型 100 轮，5 次采样均为 15 个存活对象及 0 孤立循环，WSL2 核心 439 项、磁盘故障、名称竞争和并发操作通过。`snap2-regress.err` 有 LLVM 忽略 CPU 特性的警告。 |
| P1-SNAP2-ROUTE | 最新 Windows 六图及 SVG 通过 | `build/test_artifacts/route-comparison-qquhn0wc` 对比 `ai-routes-gv_9y756` 的六张画布，均与已复核版本一致。`build/snap2-svg.log` 的 `route-svg-m05t323f` 增加外框标题及关系标签的穿越检测。`snap2-svg-negative.log` 对两份人为移到连线上的标题均检出相交。未覆盖用户原件、节点互相重叠、封闭端口或任意迷宫。 |
| P0-SNAPSHOT-FIX | Windows 隔离副本通过，已合入 | 程序 `0c3416a07023` 在 `build/test_artifacts/private-desktop-mmy81yqt` 的四组实测通过。新快照写入前将同一份归档的 SHA-256 存入索引，恢复及删除前复核。`snapshot-expire-f6ynd7h4` 留下 20 份正常快照及 1 份被替换的文件和原记录。`snapshot-delete-yza0jk57`、`snapshot-restore-ow39gjoz` 阻止误删及错误恢复，`snapshot-clean-p3uek9sj` 能正常删除。旧格式缺少摘要时跳过自动清理，手动操作只能检查打开列表之后的变化。不能防止索引和文件同时被改写，也不能保证不遵循锁协议的并发写入安全。 |
| P1-SAVE-LANG | Windows 隔离副本四语通过 | `private-desktop-iv81q2w_` 的 `save-identity-bjbuje9x`、`save-identity-ka01eqlh`、`save-identity-3u66tjvb`、`save-identity-dds5i184` 复核英语、西班牙语、简中、繁中保存冲突提示，未保存对话框及恢复原件后的编辑结果。`save-identity-b_5y2u9y` 首次因西班牙语状态栏省略长路径报错，目标归档内容正确。改为验证可见成功提示和实际目标归档。 |
| P0-ID-EVIDENCE | 本机模拟拒绝通过 | `build/snap2-negatives.log` 的 15 组故意损坏证据副本均被拒绝，包括程序不匹配、索引和文件变化、跳过交互、无提示、运行时警告以及错误的重试结果。`build/snap2-unit.log` 另有 7 项离线回归通过。新检查已接入 `scripts/release_windows.ps1`。 |
| P0-ID-DELIVERY | 历史候选已核对，不可签收 | `build/identity-verified.json` 对齐 `8a38c3ffffb0` 与 `2966adb5e60f`、53 项应用输入、SDK、冷启动、六图和 DPI。`build/identity-release.log` 的 `recovery-12qqq9lm` 通过草稿替换复测。`build/identity-delivery.log` 通过包内容和一万主题。`identity-soak-8a38` 指标为首尾 20 轮中位数 120.375 → 124.051 MiB，句柄 382 → 378，空闲尾部 101.938 MiB。不同中间版 `identity-soak-0402` 增加 15.688 MiB，两次跳升后回落至 102.566 MiB。两者均为 10 轮预热、100 轮测量、30 秒空闲。多日运行待测。 |
| P0-SNAPSHOT-ID | Windows 复现，禁止以 `8a38c3ffffb0` 签收 | `qa/snapshot_identity.py` 在独立桌面创建快照后，以另一份有效归档替换。`build/test_artifacts/private-desktop-fex6dttk/stdout.log` 及 `snapshot-delete-75h_xd4t`、`snapshot-restore-8g5s7ctw`、`snapshot-expire-kr6plnx5` 分别记录手动删除、恢复、到期清理误认外部文件。`snapshot-clean-64kv18jk` 的正常删除执行成功，但该版索引缺少摘要。`8a38c3ffffb0` 的其他通过项目仅作分项证据。 |
| P0-SAVE-ID | Windows 和 WSL2 回归通过 | `build/identity-before.log` 记录旧核心将同长度同 CRC32 的不同文档认作同一版本，误写并清除脏状态。`build/test_artifacts/save-identity-869t3hun` 在旧便携包 `262a4bf6cff3` 复现覆盖。新核心记录实际读写字节的 SHA-256，持锁时流式复核。Windows 核心 446 项通过，见 `build/identity-release.log`。`save-identity-hhrbnpm8` 对应 `8a38c3ffffb0`，318 字节、CRC32 为 521248979、修改时间相同的外部替换件逐字节保留，出现保存失败和未保存提示，恢复原件后成功保存本地任务进度。英文界面的冲突原因仍为中文。 |
| P0-DRAFT-ID | Windows 复现并验证修复 | `build/test_artifacts/private-desktop-8i50m1vb/stderr.log`、`recovery-2fiz3p_b/collision` 记录旧程序放弃恢复时删除外部替换文件。`recovery-lr_z1kix` 在中间版 `267ae1c4484e` 验证按摘要保留替换件、正常退役、轮换及失败保护。未排除不遵循锁协议的写入者在检查和删除之间修改文件。 |
| P0-LINUX-ID | WSL2 隔离回归通过 | `build/identity-regress2.log` 的 Linux musl 核心 439 项通过。新建和另存新路径均用不可覆盖的硬链接发布，保留指向不存在文件的符号链接。另验零空间、短写、释放空间重试、持锁崩溃和各 8 轮并发写入及新建。首次测试直接调用包内方法未通过编译，见 `identity-regress.err`，改由公开保存入口执行。`dynamic-gyw6uvjq` 的 ELF `2966adb5e60f`、`accept-l3k8qk9g` 的 DEB `c4d443b035e0` 经隔离 dpkg 首装、升级、卸载及 Xvfb 启动，`dpi-5eo777qc` 验证四档模拟 DPI。`bootstrap-codegen-4rmjur56` 复核默认和第三代编译器生成的对象摘要同为 `4251160d58f699501e26f9ec670fd7936741547b5a6d13142de15067f9faf23c`。 |
| P0-COLD-SCHEDULE | Windows 未复现，历史阻断保留 | `build/test_artifacts/arc-schedule-6t8drnlr/report.json` 实测 32 组，每组并行 4 个独立进程。限制为 1、2、4、32 个逻辑 CPU，分别使用默认及 CPU 后端。诊断程序 `56cfc15ade7a`、候选 `262a4bf6cff3` 各 64 次通过。另有 `8a38c3ffffb0` 在 `recovery-cold-50rd7m3v` 各后端 12 次通过。历史重复释放和保存超时仍未判明原因。 |
| P1-ROUTE-ID | Windows 画布及独立 SVG 通过 | `build/test_artifacts/route-comparison-z672aa9i` 将 `8a38c3ffffb0` 的 `ai-routes-vsw59xdo` 与已复核的六张画布逐像素比对。`build/route-svg-w4_mnj2k` 的六种布局和 81 节点横排 SVG 均通过路径检查。 |
| P0-SOAK-0336 | Windows 100 轮通过，多日运行待验 | `build/test_artifacts/strict-soak-0336/summary.json` 对应本次 Windows 程序 `262a4bf6cff3`。独立桌面预热 10 轮，实测 100 轮，首尾各 20 轮私有内存中位数 112.359 → 114.234 MiB，增加 1.875 MiB。句柄 382 → 378，未触发跳升，空闲 30 秒后尾部中位数降至 101.332 MiB。核心模型另跑 100 轮，5 次采样均存活 15 个对象、0 个孤立循环，见 `build/strict-regress.log`。`build/strict-verified.json` 已将原始采样、六图、冷启动、SDK 自举和跨平台交付记录合并核对。 |
| P0-DELIVERY-0336 | Windows 本机与 WSL2 候选包核对通过 | `build/strict-check.json` 对齐 53 项应用输入、SDK、冷启动、六图录制、Linux 重绘与 DPI。`build/release-0.1.0-262a4bf6cff3-ee31eb` 中未签名 MSI `47ea0cc354bc`、便携 ZIP `d9f05f0f1fb1` 与 Linux DEB `4bdfde2aef73` 均留在本地。`build/strict-release.log` 覆盖 Windows 核心 437 项、归档 10 项、偏好、并发写入、更新回滚、恢复草稿、模拟 AI、四语言桌面。`build/strict-delivery.log` 核对两个包内的程序和文档并验证一万主题、缩放、快照及逐文档历史保留。`build/strict-gui-check.log` 第二次六图比对仍一致。工作区有未提交的变更，未启用生产更新。 |
| P0-SDK-0336 | 本机归档、自举和应用代码生成通过 | `build/strict-sdk.log` 和 `strict-sdk-retry.log` 记录共享工具链更新期间编译器尚未对齐、知识索引缺件。等待工具链生成完成后，重新取样到 0336。`build/strict-stage.log` 的 SDK 0.2.22 ZIP SHA-256 为 `e73663a79d2066308d516c11675ccd57c2036b8bd26729e37fe02e28fff9dbb3`。`build/strict-inventory.log` 核对候选包 9,706 个文件。`build/p0-sdk-0336/bootstrap/sdk-bootstrap-acceptance.json` 记录两代自举及运行探针。`build/strict-normalized.log` 复算后两代规范化摘要同为 `5aa62a21c12503379158f8ce5ed77a74aebb8df520eef464af5b6e30ca13a7de`，与包内默认编译器仍不同。`qa/bootstrap_codegen.py` 使用第三代编译器重新生成 Linux 应用目标文件，`bootstrap-codegen-7c4lafjb/report.json` 与 `dynamic-17cid7mv` 的 `ZanMind.o` 均为 `ee61859ff6d00221532dae094a9563515aa5e3d2ffb72cdaee94e99336acab9c`。未判明编译器本体差异来源。 |
| P0-LINUX-0336 | WSL2 隔离验收通过 | `build/linux-delivery/dynamic-17cid7mv` 的自动渲染 ELF `64b5a1220548` 与 0254 迁移验证版相同。`accept-c4430ccn` 和 `run-m0sec7yr` 的 DEB `4bdfde2aef73` 经隔离 dpkg 首装、升级、卸载。`smoke-p4af2zif` 验证解包程序，`dpi-e0s627u5` 四档模拟 DPI 通过。`build/strict-regress.log` 的 Linux musl 核心 430 项、磁盘零空间及短写、释放空间后重试、持锁进程退出、并发保存与新建各 8 轮通过。`strict-regress.err` 有 LLVM 忽略 CPU 特性及 WSL 等待进程提示，命令退出码为 0。物理设备仍待验。 |
| P0-COLD-0336 | 新候选 24 次通过，历史阻断保留 | `build/test_artifacts/recovery-cold-122py35k` 的 Windows 程序 `262a4bf6cff3` 在独立桌面使用合成草稿，默认及 CPU 各通过 12 次。旧诊断版 `56cfc15ade7a` 另跑 48 次，见 `recovery-cold-u9ebc1cj`、`private-desktop-pwal5lk4`，未捕获重复释放。诊断版数据不计入新候选通过次数。 |
| P1-ROUTE-0336 | 实际 Windows 画布与独立路径校验通过 | `build/test_artifacts/ai-routes-igrjuxmo` 用 Windows 程序 `262a4bf6cff3` 录制。`route-comparison-svwyos9n` 从界面树读取 1272×1062 画布，六张 RGB 与 `ai-routes-final-kqopz8i7` 相同。比对旧故障版的 `route-comparison-332_ex7j` 如期失败。`build/strict-canvas-negatives.log` 保留六种模拟错误的拒绝结果。`build/strict-regress.log` 中常规六图和密集横排 SVG 摘要与 0259 复测相同。使用内置样例和自建数据，未覆盖用户原件。 |
| P0-STRICT-NULL | 0254 发布编译和 WSL2 启动通过，旧 SDK 仍不可交付 | `build/strict-before.log` 保留迁移前 `--publish --check-only` 的 148 条错误。模型查找、可选资源、撤销记录、筛选条件及编辑参数已明确可空，调用处使用局部引用和缺失检查。`build/strict-linux.log` 使用相同编译器实际生成 `dynamic-rlobmprr`，ELF SHA-256 为 `64b5a12205488e33d28fe47c54ccc7fd2d306c97b6bd5e72d49048152b8c173d`。`smoke-qm48t17e` 通过示例和文档启动、重绘、缩放和原件校验。Windows `build/strict-core2.log` 和 `build/strict-pinned-core.log` 分别用 0254 和 0259 通过 437 项，`build/strict-scale.log` 一万主题布局 41 ms。 |
| P1-ROUTE-DENSE | 两个方向的密集样例通过 | `build/dense-before.log` 复现纵列 81 个互不重叠的自由主题遮住局部绕行候选点，双向连线均穿过节点，4 项失败。局部搜索无路后追加外围矩形四角和两端投影，仍逐段检查。`build/dense-after.log` 437 项通过。`qa/route_svg.py` 另验横排 81 个自由主题，检查导出路径绕过整排节点且未被视口裁切。`build/strict-svg.log` 记录 `route-svg-zhkbzqxf/wall.svg` 及 6 张常规 SVG，常规图摘要与修复前一版相同。此用例不保证封闭端口、重叠或任意迷宫布局可达。 |
| P0-PATCH-DELIVERY | 0259 本机与 WSL2 对齐 | `build/render-verified.json` 复核 53 项应用输入、独立 SDK 的编译器和图标、两代自举、冷启动、长测、Linux 重绘与 DPI。`build/release-0.1.0-fa0d2cd46454-9a24a4` 的 Windows MSI `d603fa07eaff`、便携包 `fbcd74f438ca` 及 Linux DEB `33dc5fcff43a` 均为本地未签名候选。`build/render-inventory.log` 确认 SDK 9,697 个文件不变。`build/render-evidence-final.log` 的 7 项离线回归覆盖 SDK 位于项目内外两种情况和无效报告。源码工作区含未提交修改。 |
| P0-PATCH-SOAK | 0259 本机短期通过 | `qa/windows_desktop.py` 在独立桌面运行，`build/test_artifacts/private-desktop-bw3j0gah` 记录退出码 0。`render-soak-0259/summary.json` 的 `fa0d2cd46454` 预热 10 轮、测量 100 轮、空闲 30 秒。首尾 20 轮私有内存中位数由 113.879 升至 113.883 MiB，句柄由 388 降至 384，空闲尾部中位数 103.254 MiB。仍待多日验证。 |
| P1-PATCH-GUI | 0259 Windows 六图复验 | `build/test_artifacts/ai-routes-render0259-jnm7ulp0` 中的六种布局与上一修复版画布区域逐像素一致，见 `build/render-pixels.json`、`build/render-pin-gui.log`。未覆盖客户文件。 |
| P1-LINUX-LATENCY | WSL2 首帧基线 | `build/linux-delivery/first-frame-rhqyts5p/report.json` 共 16 次，自动后端首次可见像素 1,849 至 2,256 ms，CPU 为 128 至 153 ms。截图与状态栏时序差异见 [Linux 桌面记录](LINUX_SMOKE.md)。尚无物理 GPU 数据。 |
| P0-SDK-ARRAY | 编译器本机及 WSL2 集成回归通过 | `build/render-exc.log`、`build/render-present.asm` 定位 Linux GLX 配置数由 `ref` 写回后仍被编译成零长度栈数组。`build/render-escape-before.log` 的两个最小回归分支返回 -2 和 3，修复后 `render-escape-post.log` 返回 97 和 1。`build/render-zanc.log` 两阶段构建完成，`render-ctest.log` 定向 `case_escape_stack_promote_safety` 通过。见 [Linux 桌面记录](LINUX_SMOKE.md)。 |
| P0-SDK-PATCH | 基于 0139 归档的修复候选通过自举 | 0139 原解压目录多了 48 个运行时缓存文件。改用经核对的原始 ZIP 重建。`build/p0-sdk-0259/changes.json` 确认仅变更 `EscapeAnalysisPass.zan` 与 `toolchain/zanc.exe`。新 ZIP SHA-256 为 `5aa52ca6cfafed07b6cf32b637e7dabdf02a2279dccb4cb0ecf40a0255bc382f`，解包自举两代规范化摘要均为 `e3e7972555a40cf79ffd3d52212a284b6935439ab7328a953329aded1e9b4e3d`。见同目录 `bootstrap/sdk-bootstrap-acceptance.json`。不覆盖 0254 的其他工具链变更。 |
| P0-SDK-COMPAT | **0254 快照不可交付** | `build/p0-sdk-0254/bootstrap/gen2-compile.json` 中 `CompilerPipeline` 引用了未包含的 `WebPublisher.Pwa`，未通过自举。`build/linux-delivery/dynamic-38pp9o0n/compile.log` 记录直编本地包后得到的 148 条严格空值错误。`build/render-isolated-release.err` 中 75 条测试空值诊断已改为明确检查缺失结果，`build/render-new-core.log` 的 433 项通过。后续迁移见 P0-STRICT-NULL。 |
| P0-LINUX-FRAME | 旧版本已复现，校验用例通过 | 自动后端 `dd551472a9dc` 在 WSL2 的 `smoke-gxc68vsx` 出现示例白窗。要求打开文档也等待重绘后，`smoke-0a0o2d21` 两轮均失败，CPU 对照 `smoke-a2p3a04i` 通过。`build/render-evidence-v2.log` 有 6 组离线证据用例。新核对要求两个场景都保存首个完整重绘后的截图并复核摘要、文档和事件日志。 |
| P0-ID | 本机与 WSL 回归通过 | `MindMapTests.TestConcurrentIds` 由 8 个线程各申请 4,096 次。修复前仅 32,737 个不同 ID，见 `build/p0-id-before.log`。使用原子序号和只读种子后，Windows 连续 8 次每次 368 项通过，WSL Ubuntu 的 `linux-x64-musl` 连续 5 次每次 361 项通过。两端均验证持锁进程退出、8 轮并发写入及新建，WSL 另验零空间与短写后重试。见 `build/p0-id-win.log`、`build/p0-id-wsl.log`。不涵盖跨设备协作 ID 分配。 |
| P0-COLD | **阻断，间歇性重复释放待定位** | `build/test_artifacts/recovery-cold-nx3b9huq/report.json` 记录旧程序 `ad2c48201d3e` 的 24 次冷启动中 4 次出现 ARC 诊断，其中 1 次退出码为 0。同一程序 `recovery-cold-q_hgrmd5` 重跑 24 次通过。新版 `afc8e0e70939` 在 `recovery-cold-dvwqcukm` 用模拟崩溃草稿在本机 Windows 启动真实进程，默认和 CPU 后端各 12 次通过，程序首尾 SHA-256 一致。已找到原始地址栈，尚无匹配符号，不能据此关闭缺陷。另追踪 `build/goal-release-2.log` 的恢复保存超时。 |
| P0-GATE | 模拟通过，桌面冷启动通过 | `scripts/release_windows.ps1` 已纳入 `qa/recovery_startup.py` 文件指纹和 24 次冷启动检查。检查两个恢复按钮、稍后恢复、退出诊断和草稿字节。`build/p0-policy.err` 14 组离线策略用例通过，含冷启动异常阻止打包。 |
| P0-MOBILE | 部分通过 | APK、IPA、HAP 在验签过程中被同长度改写的 3 项模拟均复现，见 `build/p0-mobile-before.log`。SDK 源码现将验签前后的摘要与交付摘要比对。`build/p0-publish-win.log` 40 项中 34 通过、6 跳过，`build/p0-publish-wsl.log` 37 通过、3 跳过。Android 用真实 `apksigner` 及临时 JKS 验签并拒绝改包，Windows 的 DevEco 工具拒绝未签名 HAP。iOS 和有效 HAP 正向流程仅模拟，真机、受信发布身份和设备升级均未验。 |
| P0-PAIR | 本机与 WSL 回归通过 | `build/p0-receipt-before.log` 复现校验文件受阻留下安装包、同名冲突覆盖原件。SDK 先创建回执，安装包最后发布，冲突不覆盖，同内容可重试。两端 `p0-publish-*.log` 含 4 线程 12 次重复发布。中断后可能只留下回执，不能据回执判定发布成功。 |
| P0-SDK | Windows 本机候选包自举通过 | `build/p0-sdk-0139/zan-sdk-candidate-0.2.22-win-x64.zip` 的 SHA-256 为 `7a094ee3562ee513e28b71593519c541f5a64b3381d4af5ef1fcf1c2efaf2bb2`。两代自举规范化哈希一致，见同目录 `bootstrap/sdk-bootstrap-acceptance.json`。旧程序 `c2f07e18ba01` 的开发树打包通过，不能用来代替候选包的跨平台核对。 |
| P0-DELIVERY | 本机及 WSL2 候选交付核对通过 | `build/release-0.1.0-4c34f2ae47b8-5974d0/release.json` 记录未签名 MSI、便携 ZIP 和测试程序。`build/route-isolated-release.log` 覆盖 433 项核心、10 项归档、更新回滚、恢复、模拟 AI 和四语言桌面回归。`build/route-isolated-delivery.log` 复核两个包中的程序、文档，以及一万主题缩放、快照和历史保留。`build/route-isolated-verify.json` 对齐 Windows、Linux 的 53 个应用输入、SDK 工具、安装器脚本和三个包的摘要。工作树含未提交修改，未启用生产更新，未发布。 |
| P0-REC-EVIDENCE | 模拟回归与候选程序本机验证通过 | 逐次保留合成草稿的原始文件名与字节摘要。交付核对同时检查两组按钮状态、稍后恢复事件、退出诊断和磁盘上唯一保留的草稿。`tests/test_cold_evidence.py` 3 组离线测试通过，见 `build/route-cold-evidence.log`。Windows 候选程序 `4c34f2ae47b8` 的默认、CPU 后端各 12 次通过，见 `build/test_artifacts/recovery-cold-kq3reguy/report.json` 和 `build/route-evidence-identity.log`。旧报告未记录逐次摘要，不能作为这版核对输入。 |
| P0-LIFETIME | Windows 核心模型通过 | 每轮额外计算鱼骨图及关系线并检查弱引用。100 轮中 5 次采样均为 15 个存活对象、0 孤立循环，见 `build/route-lifetime.log` 和 `build/test_artifacts/lifetime-200d90d1-34fe-42c6-ac77-b1cc5d9d05d1`。同一轮普通一万节点树布局耗时 35 ms，不能外推到密集关系图或长期开窗。 |
| P0-LINUX-RENDER | 修复后 WSL2 自动后端与 CPU 均通过 | 旧 `dynamic-3o7sd1zz` 在 Xvfb 中首帧超时，见 `build/linux-delivery/smoke-5fq32myp`、`dpi-r3pow_ja`。新 `dynamic-pkc9vv01` 的 ELF SHA-256 为 `2107fe682f2ea79da0a3d9f9241d8743fbe5513d89b5c436945612bdf4dcafdc`。`accept-qx_c3zv5` 核对 DEB 安装、升级、卸载与解包启动。`smoke-l71ym_wu` 默认后端、`smoke-mckwu0ow` 强制 CPU 均完成示例与文档各四次重绘。`dpi-0g59jsac` 的 96、144、192 与 Xft 144 通过。真实 GPU 和物理 Linux 桌面仍待验。 |
| P0-PATCH-REGRESSION | 核心与恢复回归通过，历史间歇性故障仍阻断 | `build/render-regress.log` 中 6 张 SVG 摘要与 `route-evidence.log` 一致。模型 100 轮，5 次采样均为 15 个存活对象、0 个孤立循环。WSL musl 426 项、零空间、短写重试和并发保存通过，编译时有未识别的 CPU 特性警告。`build/test_artifacts/recovery-cold-ychd3lvk` 的 Windows 程序 `fa0d2cd46454` 24 次真实冷启动通过，草稿是合成样本。 |
| P1-LINUX-CJK | 隔离字体对照，默认环境未通过 | `smoke-l71ym_wu` 的中文主题为方框。`font-jl2a8rwr` 只在私有挂载命名空间将本机已有的微软雅黑只读映射到 `/usr/local/share/fonts`，同程序显示中文。见 `build/render-font-pair.png` 及 `font.json`。未安装或随包分发字体，仍需验证目标发行版的字体依赖及排版。 |
| P0-LINUX-CPU | WSL2 隔离环境通过 | 含标签避让的候选程序 `build/linux-delivery/dynamic-y66_8t5u`，ELF 摘要 `3b4a799b32b6173947d1989830fb3422b8e6a6753eee649c08c6adec831178c0`。Ubuntu 24.04 隔离 dpkg 首装、升级、卸载及解包程序 Xvfb 启动通过，见 `accept-gzdlmfly/report.json`。四组模拟 DPI 96、144、192、Xft 144 的布局和缩放通过，见 `dpi-8ybghgek/report.json`。 |
| P0-SOAK | 候选程序本机通过，需继续跟踪 | `build/test_artifacts/route-soak-candidate/summary.json` 使用与 MSI、ZIP 一致的 `4c34f2ae47b8`。独立 Windows 桌面 10 轮预热、100 轮实测和 30 秒空闲。首尾各 20 轮私有内存中位数相差 +7.60 MiB，句柄 387 降至 383。第 24 轮跳升 5.89 MiB，空闲尾部中位数 102.92 MiB，低于跳升前 8.23 MiB。未重现历史句柄突增，不能代替多日压力测试。前版 `2185d7005d0a` 另见 `desktop-soak-razshksp/summary.json`。 |
| P0-EVIDENCE | 本机与 WSL2 证据一致 | `build/route-verified.json` 汇总同一 SDK 的自举、Windows 冷启动和长测、Linux DEB 和四组模拟 DPI。核对原始 CSV 的 110 个轮末采样、跳升记录和空闲回落，以及 8 张 Linux PNG 摘要。删除轮末记录、漏报跳升、程序摘要不一致的模拟均被拒绝，见 `build/route-soak-validation.log`、`build/route-soak-jumps.log`、`build/route-extra-evidence.log`。 |
| P1-ROUTE | 核心和 SVG 回归通过 | `build/route-before.log` 在平衡图、组织架构、鱼骨、自由主题和导入控制点 5 组复现。`MindMapTests` 对示例六种布局的 20 个可见节点分别穷举 380 个有向对，另查折叠、混合布局、时间轴主干、鱼骨连接和绕行后的点击。Windows `build/route-core3.log` 433 项通过，WSL musl `build/route-musl.log` 连续 3 次各 426 项通过，含后续零空间、短写和并发测试。`qa/route_svg.py` 独立检查 6 张实际 SVG，每张含 18 条分支和 1 条关系线，见 `build/route-evidence.log` 和 `build/route-svg-pzdadh_q`。重叠自由主题、完全封闭的端口和超过单次 32 个障碍物搜索上限的路径仍有穿线风险。 |
| P1-ROUTE-GUI | Windows 实际画布复核 | `build/test_artifacts/ai-routes-before-jd4h_st0` 与 `ai-routes-final-kqopz8i7` 分别使用 `c2f07e18ba01` 和 `a2a992d4c401`，均运行六种布局并适应窗口，原始像素、界面树和命令日志保留。`build/route-comparison.png` 为鱼骨图局部对照，`build/route-sheet.png` 为修复后六图。第一版 `ai-routes-first-iz_m8gyf` 的子刺悬空已修复。最终版标签避开主干分叉，仍允许两条线相交。此处截图没有覆盖用户自有文件。 |
| P1-ROUTE-CANDIDATE | 画布一致 | 候选程序 `4c34f2ae47b8` 在独立 Windows 桌面使用临时配置再次运行六种布局，`build/test_artifacts/ai-routes-candidate-wel0gw17` 的六个画布区域与上一行的修复版 PNG 摘要逐张相同。见 `build/route-gui-candidate.log` 和 `build/route-pixel-hashes.json`。 |
| P1-AI-INPUT | 独立桌面复测通过，来源待查 | `build/route-win-release.err` 记录一次西班牙语预览多出两个未预期字符，`ai-branches-hletdo29` 的界面树及保存结果一致。该轮禁止打包。使用同程序在独立 Windows 桌面重跑，`ai-branches-xe299tmm` 逐字匹配，14 个离线场景全部通过，见 `build/route-ai-private.log`。尚未确认多余字符来源，AI 服务仅使用本机模拟。 |

## P0 数据安全、恢复与交付

| 项目 | 通过条件 | 证据及待办 |
| --- | --- | --- |
| 文档原子保存 | 竞争、目标变化、写入失败后原件完整，文档仍可重试 | Windows 和 WSL 通过四进程并发保存与新建各 8 轮，`tests/test_save_conflict.py`。Linux 1 MiB tmpfs 的零空间和短写通过，见 `qa/storage_linux.py`。真实断电和网络文件系统待测 |
| 偏好与会话密钥 | 并发更新按操作合并，服务配置冲突拒绝覆盖，密钥不落盘，损坏文件保留 | `tests/test_preferences.ps1` 本机 Windows 17 项通过，交叉编译 Linux musl 在 WSL `/tmp` 同样通过，见 `build/preferences.log`、`build/prefs-linux.log`。`qa/preferences_gui.py` 另用两个真实进程共享临时配置，确认历史清空、语言合并、拒绝覆盖另一窗口的提供方配置及密钥隔离，见 `build/goal-prefs-gui.log` |
| 恢复草稿与快照 | 已写入的草稿能跨进程恢复，取消和写失败不丢内容，快照按文档保留 | Windows 已验证进程终止、较新损坏文件、稍后恢复、保留 20 份，见 `scripts/test_recovery.py` 和 `tests/test_delivery.py`。`build/goal-recovery-ui-3.log` 已验证多草稿切换、跳过被占用的草稿、轮换、取消关闭、写失败重试保护、同长度及时间戳替换文件的保留。历史记录删除遇到文件占用时保留快照及索引，见 `build/goal-release.log` |
| 更新事务 | 签名、产品、文件清单、版本、哈希均匹配，更新失败或中断可恢复，旧版备份保留 | Windows 便携版 `tests/test_portable_update.ps1`，发布中和已提交两种状态均验证。修复前 `build/pending-update-baseline.log`，修复后 `build/pending-update-fixed.log`。SDK `case_app_update` 通过，`case_app_update_persistence` 并行编译首次链接运行时失败，单独重试通过。见 `build/goal-sdk-recovery.log`、`build/goal-sdk-persistence.log`，并行构建稳定性待复核 |
| 发行信任 | 桌面签名可空，显式签名必须校验，更新必须独立验签 | 当前默认产物未签名，未启用更新。历史 13 组模拟见 `build/goal-policy-3.log`。最新离线回归先失败，修复后 15 组通过，见 `build/txn16b/policy.log`、`policy-v2.log`。临时 RSA 密钥演练通过，生产公钥、签名证书及独立可信分发待配置。见 `docs/PORTABLE_UPDATE.md` |
| 跨平台安装器 | 每个受支持平台均验证真实安装、升级、卸载及签名要求 | Windows 本机 MSI 生命周期、WSL DEB 构建与临时 GPG、Android 测试 APK 签名验签已执行。详见 SDK `docs/APP_INSTALLER.md`。WSL2 隔离 dpkg 使用动态 ELF 完成首装、升级、卸载，补齐入口及图标后通过，实际 DEB 解包程序已通过独立 Xvfb 启动及缩放，见 `docs/LINUX_DELIVERY.md`。Linux 实际桌面系统安装、macOS 真机构建、移动设备安装和苹果有效签名待验。鸿蒙目前支持已签名包验证 |
| SDK 分发 | 独立工具链能从包内源码自举，生成器齐全，能完成真实 GUI 构建 | 首次 `build/goal-check-2.log` 缺少 `zan-gui-aot.exe`，`build/goal-sdk-bootstrap.log` 发现 0.1.0 与 0.2.22 错配。修复打包后 3 项定向检查通过，见 `build/goal-sdk-staging-test.log`。已将候选包和链接工具指纹接入 `release.json`。`build/sdk-11d8c095edb0-c/bootstrap/sdk-bootstrap-acceptance.json` 确认从实际 ZIP 生成的两代编译器规范化哈希一致，均为 0.2.22，运行探针通过。首份缺件及版本错配的 ZIP 不能用于交付 |
| 可追溯发布 | 干净检出、锁定编译器与依赖、包内文件及报告一致 | `scripts/release_windows.ps1` 和 `tests/test_delivery.py` 本机未签名候选包已验证，正式干净检出与 CI 待验 |
| 内存稳定性 | 检查重复载入、窗口操作后堆、句柄及进程内存变化 | `qa/MindLifetime.zan` 完成 100 轮核心模型测试，5 次采样均 15 个存活对象、0 孤立循环。基线桌面 10 轮预热和 100 轮实测，首尾私有内存中位数下降 0.094 MiB。首次超时，重跑尾部 4 轮句柄突增，一次较新构建的 5 轮预热、42 轮测量及 30 秒空闲观察未复现突增，见 `build/test_artifacts/desktop-soak-nwbf958i/summary.json`。早期构建有 W2209，长期稳定性未完成最终验收。见 `docs/DESKTOP_SOAK.md` |

## P1 用户工作流

| 项目 | 已有证据 | 未覆盖的验收条件 |
| --- | --- | --- |
| AI | 本机模拟 OpenAI 兼容与 Anthropic，分支选择、撤销、快照失败保护、取消和错误路径，见 `scripts/test_ai.py` | 分支级变更对比、模型能力差异、真实服务的合成数据验证和费用策略 |
| 交互与无障碍 | Windows 150% 缩放下四种语言、窄窗口、长文本和分页，见 `scripts/test_layout.py`、`scripts/test_dialogs.py` | 其他真实 DPI、跨显示器、键盘全流程、屏幕阅读器 |
| 性能与文件兼容 | 一万节点桌面缩放与快照、核心归档往返、附件及未知字段保留，见 `tests/test_delivery.py`、`packages/Zan.MindMap/tests/` | 已修复标记扩展、控制点字段及多标注丢失，离线归档样本 10 项含 64 MiB 边界通过，见 `docs/ARCHIVE_COMPATIBILITY.md`。待测长时间编辑、第三方客户端往返、混合 XML 与 ZEN 文档的兼容边界 |
| 诊断与反馈 | 本机手动脱敏导出，7 组白名单和失败路径测试，见 `tests/test_diagnostics.py` | 应用内预览、用户主动反馈流程及保留策略 |

## P2 商业功能

| 项目 | 通过条件 | 依赖 |
| --- | --- | --- |
| 授权与试用 | 离线校验、到期与撤销、离线宽限、时钟异常、保留文档访问与导出 | 产品权益与期限、发行方公钥、隐私与授权条款。未上线 |
| 协作与同步 | 离线队列、重连幂等、冲突可见、权限收回、隔离与审计可核对 | 当前为本地副本演示。待落实服务端、身份、组织权限与数据存储策略 |
| 权限与审计 | 跨组织访问被拒、角色变更和撤销可追踪、离线重连重新鉴权、审计记录可查且不含密钥和文档正文 | 角色矩阵、管理员权限、日志保留与导出规则待确认。真实多租户和离线重连未验 |

## 发布记录

`0.1.0` 本地基线 `build/release-0.1.0-1dd9ea84d5e7-ab074a/release.json` 标记了未提交工作区。Windows 核心 353 项、WSL 核心 346 项均通过，见 `build/commercial-release-final.log`、`build/commercial-delivery.log` 和 `build/musl-core.log`。后续源码改动需重新运行完整发布验收，旧包不自动获得新功能。
