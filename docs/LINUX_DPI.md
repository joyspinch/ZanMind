# Linux X11 多 DPI 独立验收

**2026-12-19 旧基线结论为 FAIL。** 96、144 DPI 和 96 DPI 加 `Xft.dpi=144` 的对照组通过本次检查。192 DPI 下应用确实采用 200% 缩放，控件边界和缩放操作通过，但内置 19 主题示例在启动和点击“适应视图”后均有左右分支裁切。窗口未随 DPI 扩大。以下实测数据仅适用于旧基线。

## 产物和复验

从项目根目录用普通 WSL Ubuntu 用户复验修复版。将 `dynamic-XXXX` 替换成 `qa/build_linux.py` 的实际输出目录。`--source` 接受项目相对路径或 WSL 绝对路径，指向同目录有 `build.json` 的未剥离 x86-64 ELF。

```powershell
wsl.exe -d Ubuntu --exec env -i PATH=/usr/bin:/bin LC_ALL=C.UTF-8 python3 -I -B qa/linux_dpi.py --source build/linux-delivery/dynamic-XXXX/ZanMind
```

脚本解析 ELF 的实际路径，在启动 Xvfb 前验证可执行权限、ELF 类型、同目录 `build.json` 的 `sha256` 与实际文件摘要，以及 `sdk.version` 是否为本轮固定的 `0.2.22`。缺失、格式错误或不匹配时直接退出。每个隔离子进程复核清单和主进程传入的摘要，运行结束后再次核对。`report.json` 和各组 `metrics.json` 记录 `exe`、`sha256`、`sdk` 和 `build_json`。版本检查依据本地构建清单，不调用 SDK。运行时指定 X11 平台和英文界面，不强制渲染后端。

省略 `--source` 时仍使用 `build/linux-delivery/dynamic-dh2vtegl/ZanMind`，额外锁定旧基线 SHA-256 为 `a24a7d28fe78378234c1c5ca0d0a3086b2df237be2b7a2655d6c8a0a0563e16e`。该动态 glibc CPU 版可用以下命令复现。

```powershell
wsl.exe -d Ubuntu --exec env -i PATH=/usr/bin:/bin LC_ALL=C.UTF-8 python3 -I -B qa/linux_dpi.py
```

旧基线证据位于 `build/linux-delivery/dpi-24haqada/report.json`，验收脚本返回 1，四个应用进程均返回 0。每次运行产生独立 `dpi-*/`。先前 `dpi-e8z8jr29` 的 PASS 仅覆盖早期控件边界和三次缩放检查，未检查适应视图和画布内容裁切。

### 窄窗口复验规则

五个阶段分别在 `stages.<阶段>.collapsed_sidebars` 记录折叠的 `OutlineHost` 和 `InspectorHost`。仅这两个侧栏可隐藏、收至零宽或从语义树省略。折叠后中央面板和画布必须延伸至对应的表单边缘，允许 1 像素取整差，否则判为仍有空列。可见且有宽度的侧栏继续接受边界与重叠检查。每阶段的矩形数随侧栏状态变化。

画布必须可见、有正面积且位于中央面板内。核心按钮存在性、几何边界、同栏重叠、DPI 比例、缩放读数、初始与 Fit 截图裁切检查全部保留。折叠侧栏不能豁免任一项。两种 144 DPI 配置仍逐阶段比较布局和折叠状态。

## 实测

四个 Xvfb 屏幕均为 3200×2000，24 位色。`xdpyinfo` 返回的两轴 DPI 均与请求值相符。`xwininfo` 均测得窗口位置 `(920,580)`、大小 `1360×840`、状态 `IsViewable`。下表用像素表示尺寸。SDK 列为当前进程 `LinuxPlatform.cachedScale` 实测值，末列为导图内容的缩放值。

| 证据目录 | 显示 DPI | 毫米尺寸 | Xft.dpi | SDK | 画布 | 工具栏 | 打开按钮 | 放大按钮 | 初始及 Fit |
| --- | ---: | --- | --- | ---: | --- | --- | --- | --- | ---: |
| `dpi96` | 96 | 847×529 | 无 | 100% | 848×708 | 1360×40 | 24×24 | 20×20 | 68% |
| `dpi144` | 144 | 564×353 | 无 | 150% | 592×658 | 1360×60 | 36×36 | 30×30 | 26% |
| `dpi192` | 192 | 423×265 | 无 | 200% | 336×608 | 1360×80 | 48×48 | 40×40 | 20% |
| `xft144` | 96 | 847×529 | 144 | 150% | 592×658 | 1360×60 | 36×36 | 30×30 | 26% |

四组都按 `BtnZoomReset → BtnZoomIn → BtnZoomOut → BtnZoomFit` 执行，前三步读数均为 `100% → 120% → 100%`，Fit 返回初始读数。`dpi144` 和 `xft144` 的五阶段矩形与缩放值相同，初始截图的 SHA-256 也相同。显示仍为 96 DPI 时单独设置 Xft 可以改变应用布局。

### 边界和内容

以下为重置到 100% 时的 `(x,y,w,h)`，原点在客户区左上，右侧和底部为开区间。`xft144` 与 `dpi144` 一致。

| 控件 | 96 DPI | 144 DPI | 192 DPI |
| --- | --- | --- | --- |
| `mindcanvas` | 232,72,848,708 | 348,92,592,658 | 464,112,336,608 |
| `Open` | 60,40,24,24 | 90,44,36,36 | 120,49,48,48 |
| `Save` | 116,40,24,24 | 174,44,36,36 | 232,49,48,48 |
| `Settings` | 1332,40,24,24 | 1318,44,36,36 | 1304,49,48,48 |
| `BtnZoomOut` | 1220,786,20,20 | 1148,759,30,30 | 1080,733,40,40 |
| `BtnZoomReset` | 1244,786,53,20 | 1184,759,81,30 | 1128,733,106,40 |
| `BtnZoomIn` | 1301,786,20,20 | 1271,759,30,30 | 1242,733,40,40 |
| `BtnZoomFit` | 1325,786,31,20 | 1307,759,47,30 | 1290,733,62,40 |

每个阶段记录 44 个矩形。主区域互不重叠，画布位于中央面板，两个栏内可见具名按钮均有正面积且位于父栏内，同栏无重叠。对核心按钮另查存在性与唯一性。工具栏高度、打开、保存、设置和加减按钮尺寸以 96 DPI 为基准，按 SDK 预期比例允许 1 像素取整差。窗口和弹性画布单独记录。144 DPI 时部分底栏标签缩略，192 DPI 时多项仅显示图标。

**192 DPI 的内容裁切已人工确认。** 对比 `dpi192/client.png` 与 `dpi192/fit.png`，两张图中左右节点都被画布边界截断。后者状态栏已显示 `Fitted map to view`。脚本在浅色示例画布左右各向内 2 像素，取垂直中间一半，统计任一 RGB 分量低于 190 的像素。两次左右计数均为 26 和 9，其余三组均为 0 和 0。两侧均有命中时返回失败并要求查看截图。这是本样本的裁切提示，不能推断任意主题或文档的内容完整性。

## 读取路径和缺失

SDK 根为 `../zan-lang/_scratch/zanmind-11d8c095edb0-c`。下文 SDK 路径除 Markup 外均相对 `packages/Zan.Gui/src/Zan/Gui/`。

1. `Platform/Linux/LinuxPlatform.zan` 第 331–355 行绑定 X11 尺寸和资源函数并打开显示。`LinuxPlatform.Events.zan` 第 324–344 行先查进程缓存，再经 `XResourceManagerString` 读取 `RESOURCE_MANAGER`。`X11Input.zan` 第 177–217 行解析 `Xft.dpi:` 并按 `(dpi × 100 + 48) / 96` 整除，最低 100%。缺少资源时依水平像素宽度乘 25.4 除毫米宽度四舍五入，达到 120 DPI 后取 `dpi × 100 / 96` 整除，否则使用 100%。
2. `Core/App/App.Lifecycle.zan` 第 15–42 行通过 `Platform/Common/BackendWindow.zan` 的 `GetDpiScale()` 获取缩放并应用主题。X11 `LinuxPlatform.Window.zan` 第 70–74 行使用同一缓存，`DpiRevision` 返回 0。`Platform/Common/DesktopBase.zan` 第 77 行默认关闭动态 DPI 同步，X11 类未见覆盖。这里每组冷启动，未验证运行中迁移显示器。
3. `src/ZanMindApp.html` 第 7 行声明 1360×840、两侧栏 232 和 280。SDK 的 `packages/Zan.Gui.Markup/src/Zan/Gui/Markup/Forms/Form.Show.zan` 第 185–198 行读出宽高，`Form.zan` 第 30–34 行传给 App。`LinuxPlatform.Window.zan` 第 14–25 行将宽高直接交给物理窗口创建函数，本路径未看到初始尺寸按 DPI 放大。`LinuxPlatform.zan` 第 78 行把窗口记录的标题栏高度初始化为 32，实测每组主工具栏起点均为 y=32。
4. 200% 时两个侧栏占 464 和 560 像素，中间只剩 336 像素。项目 `packages/Zan.Gui.MindMap/src/Gui/MindMap/MindCanvas.zan` 第 295–305、2359–2396 行显示 `ApplyFitToView` 将最低倍率限制为 `0.2 × dpi`，显示百分比时再除以 DPI 倍率。实测已到 20% 下限。固定窗口、放大后的侧栏和最小缩放共同限制了可见范围。未更改代码做变量替换实验。

## 隔离及证据范围

- `qa/linux_dpi.py` 导入 `qa/linux_smoke.py` 的隔离、服务器核对和 UI 辅助函数。每组单独 `unshare -Urnm`，私有挂载覆盖 `/tmp` 和 `/mnt/wslg`，仅有回环接口，无外部路由。只用 `xvfb-run -a` 启动禁用 TCP 的 Xvfb，`-noreset` 保持私有 Xft 资源。每组有独立 HOME、XDG、临时目录和绝对私有运行时缓存路径。未使用真实桌面、网络或 SDK 构建器。
- `display.txt`、`resources.txt`、`windows.txt` 和 `window.txt` 保存显示和窗口原始输出。`metrics.json` 存每组测量，`report.json` 汇总跨组比较。脚本对选定的未剥离 PIE 使用 `nm` 定位 SDK 缓存符号，从本次启动的应用子进程只读采样 4 字节，取不到则记录失败。通过控件尺寸独立核对布局变化。
- `initial.json`、`reset.json`、`in.json`、`out.json` 和 `fit.json` 为各阶段重绘后的语义树，`results.log` 记录操作。`client.png` 和 `fit.png` 从隔离 Xvfb 帧缓冲裁出。控件矩形不能证明全部文字可读或真实鼠标命中。当前 Ubuntu 缺少中文字形，截图中中文为方框。本轮只覆盖内置示例与 X11 启动缩放，未测真实多屏、Wayland、GPU 或 DEB 生命周期。
