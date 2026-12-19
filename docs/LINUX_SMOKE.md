# Linux 桌面启动验收

## 2026-12-19 自动后端白窗复现

`build/linux-delivery/dynamic-tdtft7wd` 使用 `0139` 候选 SDK 和包含连线修复的应用源码。首次复测 `smoke-gxc68vsx` 中，示例窗口已映射，整屏截图只有黑白两级。打开文档的旧脚本可以完成界面树检查，但不要求首帧完成。两轮都要求重绘后，`smoke-0a0o2d21` 两次均超时。同一 ELF 强制 CPU 的 `smoke-a2p3a04i` 通过。

`build/render-1219-diag.log` 记录了 `App.PresentFrame` 进入步骤 27 后转入步骤 20 的异常处理。`build/render-exc.log` 中首次数组越界的调用栈经过 `LinuxGlContext.PresentBegin` 和 `GlGpuDevice.PresentRegion`。`build/render-present.asm` 记录 `ProbeFbConfigForDepth` 内联后的数组头长度固定为零，循环上界使用 `glXChooseFBConfig` 经 `ref count` 写回的值。`EscapeAnalysisPass` 统计直接赋值时未考虑取地址后的间接写入。编译器回归用例 `case_escape_stack_promote_safety` 同时检查原生回调增长和普通 `ref` 缩短数组长度的情形。

## 0259 修复候选的首帧和缩放

`build/linux-delivery/dynamic-pkc9vv01/ZanMind` 在隔离 Xvfb 中使用自动后端和强制 CPU 均完成示例和文档的四次重绘。见同级 `smoke-l71ym_wu` 和 `smoke-mckwu0ow` 的 `frame-initial.png`、`results.log` 与报告。`dpi-0g59jsac` 覆盖 96、144、192 和 Xft 144。对应的安装包及 SDK 摘要见 `build/render-verified.json`。

```powershell
wsl -d Ubuntu --exec python3 -I -B qa/linux_first_frame.py --source build/linux-delivery/dynamic-pkc9vv01/ZanMind
```

`first-frame-rhqyts5p/report.json` 在隔离 Xvfb 中交替启动 16 次，按 25 ms 间隔采样画布颜色，分别记录首次可见像素和首次可见且已产生重绘后界面树的时间。以下为前者。自动后端有 GLX 子窗口，使用 WSL2 软件渲染。CPU 两轮的缓存目录均为空，不能推断缓存命中。样本仅适用于该环境。

| 后端及 XDG 缓存 | 次数 | 范围（ms） | 中位数（ms） |
| --- | --- | --- | --- |
| 自动，新目录 | 4 | 2129–2256 | 2255 |
| 自动，复用已填充目录 | 4 | 1849–2237 | 2142.5 |
| CPU | 8 | 128–153 | 128 |

16 次均验证重置至 100% 再放大至 120%。自动后端的 8 张截图摘要一致。CPU 的 8 张截图有两种摘要，逐像素差异限于屏幕坐标 `[435,1409) × [869,912)` 的底栏，画布相同。`build/render-cpu-check.png` 中可见异步适应窗口前后的 100% 和 68% 读数。首次界面树和截图并非原子采集，不能用截图底栏作为重置后的缩放断言。

## 0.2.22 早期候选 SDK 验收结果

2026-12-19 在 WSL2 Ubuntu 24.04.3 LTS 上用固定 SDK `../zan-lang/_scratch/zanmind-11d8c095edb0-c` 直接编译了 51 个应用和本地包源文件。动态 glibc CPU 版在两套隔离 Xvfb 环境中均通过启动、缩放和文档检查。未传 `--cpu`，未设置运行时后端。下列路径相对 `build/linux-delivery/`。

- **交付 ELF** 为 `dynamic-dh2vtegl/ZanMind`，x86-64 PIE，11,768,032 字节，SHA-256 为 `a24a7d28fe78378234c1c5ca0d0a3086b2df237be2b7a2655d6c8a0a0563e16e`。本次重编产物与此前的 `dynamic-axgswm5n/ZanMind` 字节一致。验证升级时若需证明文件内容被替换，请选用摘要不同的旧版。
- **构建证据** 见 `dynamic-dh2vtegl/build.json`、`runtime/zan-runtime.sha256`、`elf.log` 和 `fonts-host.log`（后三项均在构建目录内）。编译和验收后再次核对了 54 项构建输入，包括源文件、两个嵌入资源和编译器。13 个运行时文件校验通过。
- **SDK 快照** 见 `sdk-audit-11d8c095/before-summary.json` 和 `after-summary.json`。编译前及两次验收后，候选清单所列 9,583 个文件的 SHA-256 均匹配。对比包含目录和清单自身的 11,011 项快照，路径、修改时间、文件大小和内容摘要均无变化，未发现 SDK 内新增缓存。

| 验收报告 | 内置 19 主题 | 中文路径 4 主题样本 | 结果 |
| --- | --- | --- | --- |
| `smoke-7rffye8w/report.json` | 3.78 秒 | 3.76 秒 | PASS |
| `smoke-t90jykmg/report.json` | 3.85 秒 | 3.77 秒 | PASS |

时间包含脚本等待和退出。每次均有 1360×840 的可见窗口、非空画面和 848×708 的语义画布。重置、放大、缩小的读数均为 `100% → 120% → 100%`，四个进程退出码均为 0。`原始文档.xmind` 进入最近文件，原件的 SHA-256 和修改时间保持不变，ZIP 和内容校验通过。每份报告旁的 `presentation/` 和 `document/` 下有 `frame-2.png`、`windows-1.txt`、`results.log` 和逐步语义树。截图取自缩放前，缩放读数由语义树核对。

**打包和显示限制**

- 本机 GCC 13.3.0、glibc 2.39。`readelf` 显示 `fmod@GLIBC_2.38`，打包时需考虑 `libc6 (>= 2.38)`，以及运行时动态加载的 X11。尚未在其他发行版、GPU、真实桌面或安装后的 DEB 上验证该构建。
- 截图中英文、连线和图标可见，中文标题和主题显示为方框。X11 窗口名正确保留中文。`fc-list :lang=zh` 和 `fc-list :charset=539f` 均无匹配，`fc-match :lang=zh` 回退到 DejaVu Sans。未安装字体，中文排版仍待有中文字形的环境复核。

## 动态 Linux 构建与复验

在项目根目录从 Windows PowerShell 运行。以下命令选择固定的 0.2.22 候选 SDK，使用 WSL Ubuntu 已有的 GCC 与 glibc。每次生成独立的 `build/linux-delivery/dynamic-*/`，最后一行给出 ELF 路径及 SHA-256。将该路径换成项目相对路径或 WSL 绝对路径交给 `qa/linux_smoke.py --source`。

```powershell
python -I -B qa/build_linux.py --sdk-root ../zan-lang/_scratch/zanmind-11d8c095edb0-c
```

`--sdk-root` 支持绝对路径和相对当前工作目录的路径。省略时默认使用项目相邻的 `../zan-lang`。按下表顺序选择一套完整布局，要求同一根目录有 `stdlib/` 和 `packages/Zan.Gui/src/Zan/Gui/icons/tabler.json`。找不到有效布局会退出。

| 布局 | 编译器 | `ZAN_RUNTIME_SRC` | `ZAN_ACCEL_SRC` |
| --- | --- | --- | --- |
| 候选 SDK | `toolchain/zanc.exe` | `runtime/` | `accel/` |
| 开发树 | `build/zanc.exe` | `src/runtime/` | `src/accel/` |

构建进程清除继承的 `ZAN_*` 和 `ZANMIND_*` 配置，设置 `ZAN_STDLIB_DIR`，用 `--pkg-dir` 指定所选 SDK 的 `packages/`。`build.json` 记录 SDK 路径、布局、`VERSION` 内容及可用的 `sdk-bootstrap-candidate.json` 摘要。脚本本身不限定版本。

构建器直接枚举 `packages/Zan.MindMap/src`、`packages/Zan.Gui.MindMap/src`、`src` 中的 `.zan` 文件，嵌入 `src/ZanMindApp.html` 和 SDK `icons/tabler.json`。不复制源码树。对项目源码、嵌入资源和编译器在编译前后分别取样，发现变化会停止。两个取样点不能排除中间变化或 SDK 其他文件并行修改。

1. 设置绝对私有 `ZAN_RUNTIME_CACHE_DIR`、`ZAN_CACHE_DIR`、`LOCALAPPDATA`、`TEMP` 和 `TMP`，关闭后端缓存。用 `--target linux-x64 --precompile-runtime` 在私有 `runtime/` 生成并校验 SDK 运行时。
2. `--publish -c` 生成 `ZanMind.o`。默认定义 SDK 支持的 `ZAN_GUI_CPU_ONLY`。`--auto-renderer` 可构建自动选择渲染后端的对照版本。
3. 在无网络的 WSL 用户命名空间内，按 SDK `RuntimeLocator` 和 `NativeLinker` 的 POSIX 规则链接多线程 I/O、同步、文件、解压、内存管理、计时器、崩溃和加密运行时。用 `gcc -pie`、分配器包装、`-pthread -lm -ldl` 和 glibc 启动文件，检查 `INTERP` 与 `libc.so.6`。保留符号便于定位问题。`build.json` 包含命令、输入及输出摘要，`elf.log`、`ZanMind.map` 和 `runtime/zan-runtime.sha256` 记录链接结果和运行时。

### 开发树对照

开发树 CPU 构建 `dynamic-axgswm5n/ZanMind` 在 `smoke-kuktgdjm` 和 `smoke-1lixzpiu` 均通过，运行时未指定后端。以下自动渲染测试同样使用开发树。

`dynamic-w0prcoyy/ZanMind` 的 SHA-256 为 `0eb730db1d5f9aa4918be1ee36b0afdfdde82123d97707d66d42b819998a33e1`。该构建使用自动选择渲染后端，直接对比同一个 ELF。

- `smoke-i4l4dvfv/report.json` 中默认后端创建了 1360×840 窗口，但内置示例停在 `redraw full` 超过 30 秒。`presentation/frame-8.png` 显示白窗，2、4、8、16 秒采样全屏均只有黑白两级。另一次 `smoke-fs9hp9bp` 使用 12 秒超时，也未完成重绘。
- `smoke-k0ij1b12/report.json` 中显式设置 `ZAN_GUI_BACKEND=cpu` 后两轮通过。内置示例和外部文档均完成 `100% → 120% → 100%`，有实际画面并正常退出。对照表明渲染后端选择会影响本机 Xvfb 结果，未定位到具体 GL 驱动或 SDK 内部缺陷。

## 旧静态 ELF 对照

**未通过。** 在 WSL2 Ubuntu 的独立 Xvfb 上，现有 `cross-01/current/ZanMind` 能启动进程并执行部分 UI 脚本，但没有创建可见的 X11 窗口。等待完整呈现的脚本超时。此结论针对该 ELF，桌面入口和 DEB 安装流程另行验收。

2026-12-19 正式复测使用 Ubuntu 24.04.3 LTS、Xvfb `:99`。验收脚本退出码为 `1`。本轮未附加调试器。完整记录在 `build/linux-delivery/smoke-_pjdxd8e/report.json`，以下文件均相对该次运行目录。

| 检查 | 结论 | 证据 |
| --- | --- | --- |
| 虚拟显示 | 通过 | `display.txt` 确认 X.Org 21.1.11 正常响应，`report.json` 记录私有命名空间及唯一的 `lo` 接口 |
| X11 窗口 | 失败 | `presentation/windows-{1,2,4,8}.txt` 和 `document/windows-{1,2}.txt` 六次采样均为 `0 children` |
| 首帧完整呈现 | 失败 | `presentation/results.log` 停在 `redraw full`，12.01 秒后验收程序发出 SIGTERM，进程返回 `-15`。未到达缩放步骤 |
| 文档加载 | 通过 | `document/initial.json` 显示 `Opened`、`Topics: 4` 和 848×708 的语义画布。`document/settings.json` 的最近文件路径匹配测试样本 |
| 文档轮缩放 | 失败 | `document/results.log` 记录正常退出及零命令错误。`document/reset.json`、`in.json`、`out.json` 的读数均为 `115%`，保持初始值 |
| 原件保留 | 通过 | `document/原始文档.xmind` 前后 SHA-256 均为 `3b400488fee2feb5439adf4387431a0144a7ae8a9b9a1c6b1a0d3baa499a7dc6`，修改时间一致，ZIP 校验及重新读取 `content.json` 对比通过 |

文档轮在 3.68 秒后返回 `0`。语义树中的可见标志和尺寸只能证明内部控件状态，无法证明实际窗口可见。缩放结果记录的是当前启动条件下观察到的行为，尚不能判定缩放算法本身存在缺陷。早期 `smoke-j9w9dvub` 在启动应用前因读取 `/proc/1/ns/net` 受限而中止，现已改为比较自身隔离前后的命名空间。

## 隔离与验收规则

在仓库根目录，以普通用户从 PowerShell 运行。将示例中的目录替换为实际构建输出目录。

```powershell
wsl.exe -d Ubuntu --exec env -i PATH=/usr/bin:/bin LC_ALL=C.UTF-8 python3 -I -B qa/linux_smoke.py --source build/linux-delivery/dynamic-dh2vtegl/ZanMind
```

也可在 WSL Ubuntu 仓库目录运行 `python3 -I -B qa/linux_smoke.py`。不传 `--source` 时复验旧静态 ELF `build/linux-delivery/cross-01/current/ZanMind`。`--cpu` 仅在本次隔离进程内设置 `ZAN_GUI_BACKEND=cpu`。验收脚本不编译、不安装软件、不调用 SDK。使用系统已有的 Python、`unshare`、`mount`、`xvfb-run`、`Xvfb`、`xauth`、`xdpyinfo`、`xwininfo`、`file` 和 `readelf`。隔离失败即停止。每次新建 `build/linux-delivery/smoke-*/`，输出结果路径，任一必要检查失败均返回非零。

- 从空白环境开始，设置固定 `PATH`、区域设置和私有缓存等参数。`unshare -Urnm --propagation private` 创建私有用户、网络和挂载命名空间，只有未启用的回环接口。以私有 tmpfs 覆盖 `/tmp` 和现有 `/mnt/wslg`，不继承外部显示器或桌面会话。
- 只通过 `xvfb-run -a` 创建 1600×1000、24 位色、禁用 TCP 的虚拟显示。核对显示锁对应的 Xvfb 进程、命名空间和路由，使用 `xdpyinfo` 验证连接。各实例分别使用临时 HOME、XDG 配置、状态、缓存、数据、运行目录和 TMPDIR。配置副本仅来自本轮新建的测试用户目录。
- `presentation` 用内置示例启动，按 `scripts/test_app.ps1` 的缩放序列等待每次完整重绘，采样根窗口树并检查 ZanMind 窗口是否 `IsViewable`。每个实例 30 秒到期时只终止本轮子进程。新版脚本同时读取私有 Xvfb 帧缓冲，保留 `frame-*.png`，要求至少一张截图的 RGB 通道合计有超过 16 种不同字节值。这能筛掉单色白窗，不能保证所有图文正确。
- `document` 生成带一个根主题和三个子主题的 `原始文档.xmind`，作为命令行参数打开。与示例一样，在启动、重置、放大、缩小后逐次等待 `redraw full` 完成，再读取语义树。核对 `BtnZoomReset` 文本为 `100% → 120% → 100%`，同时要求可见且尺寸为正的 `MindCanvas`、最近文件命中及原件未变化。
- 两个场景都要保留首个完整重绘后的 `frame-initial.png`，要求该图的 RGB 通道合计超过 16 种不同字节值。定时截图用于定位卡顿。`qa/verify_delivery.py` 复核四次重绘与界面树事件的顺序、退出诊断、截图摘要及文档摘要。旧版只读界面树的文档记录不满足新要求。

## 旧静态 ELF 根因证据

以下本地路径均相对 `build/linux-delivery/`。诊断探测同样使用独立命名空间、私有 Xvfb 和隔离 profile，未重编或修改 ELF。

1. `cross-01/current/compile.log` 显示 `-static` 及 `linux-musl/libc.a`，`smoke-tree/headers.txt` 显示该 x86-64 ELF 没有 `INTERP` 或 `DYNAMIC` 段。SHA-256 为 `25e6349333fa7491b68db0c6e23b347272c108dfd47f4d7ccf523ace83ffa238`。
2. `smoke-tree/host-x11.txt` 中 `ldconfig -p` 能列出 `libX11.so.6` 和 `libX11.so`。`smoke-probe/display.txt` 记录 `xdpyinfo` 成功，`smoke-probe/trace.log` 记录该 ELF 运行至超时，未观察到 `socket` 或 `connect` 调用。
3. `smoke-tree/references.log` 是加载失败路径的反汇编片段。单独用离线 GDB 在该 ELF 的 `0xadcfdc` 和 `0xadcfeb` 观察请求名称及返回值，见 `smoke-tree/loader.gdb`、`loader.log`。两次 X11 加载均进入引用 `Dynamic loading not supported` 的分支并返回 0。该提示来自调试器读取的加载器字符串，程序本身的 stderr 为空。地址只适用于本次二进制。
4. SDK 中 `packages/Zan.Gui/src/Zan/Gui/Platform/Linux/LinuxPlatform.zan` 的 `EnsureX11` 通过 `Interop.Load` 依次加载上述两份库。`stdlib/System/Platform/Posix/PosixLibraryLoader.zan` 调用 `dlopen`。两次均失败时 `LinuxPlatform.Window.zan` 的 `CreateWindowPhysical` 返回零句柄。`packages/Zan.Gui.Testing/src/Zan/Gui/Testing/UiDriver.zan` 在 `redraw full` 后等待 `NotifyPresented`，等待期间跳过后续命令。
5. `smoke-tree/windows.txt` 记录虚拟根窗口没有子窗口。独立示例探测去掉完整呈现等待后正常退出，`smoke-tree/results.log` 中三次 `clickid` 均被识别，但 `reset.json`、`in.json`、`out.json` 的缩放文本均为 `68%`。

保留旧静态 ELF 和当时的失败证据。动态构建单独输出，未修改 SDK、应用或公共脚本，未使用真实桌面、WSLg、在线服务或真实用户文档。
