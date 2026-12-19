# ZanMind Linux DEB 安装验收

在 WSL Ubuntu 的普通用户会话中，从 ZanMind 仓库根目录执行。需已有 Python 3.11+、`unshare`、`dpkg`、`dpkg-deb`、`dpkg-query` 和 `readelf`，内核需允许非特权用户命名空间。无需启动桌面程序。

## 中文桌面字体

新版安装器支持 `--deb-recommends`。ZanMind 在 Linux 打包时请求 `fonts-noto-cjk | fonts-wqy-microhei`，旧 SDK 缺此参数时会提示单独检查字体。使用 `qa/linux_accept.py --require-cjk-recommendation` 验收新包，除正常参数外增加该开关。它对照 `dpkg-deb --field` 的实测值、控制文件及安装记录。旧包复验可不传此开关。

一般使用 APT 安装时会解析推荐包。使用 `dpkg -i`、禁用推荐包或离线时，应另行确认中文字体是否可用。应用不捆绑字体。`fc-list :lang=zh` 可以检查系统字体，还需查看 ZanMind 实际界面。用独立挂载空间对照 Ubuntu 24.04 的两种字体包，示例从仓库根目录运行，`$FONT` 为本地字体 DEB 路径，`$HASH` 为发行版包索引中的 SHA-256。

```sh
python3 -I -B qa/linux_routes.py --source "$CURRENT"
python3 -I -B qa/linux_routes.py --source "$CURRENT" --font-deb "$FONT" --font-sha256 "$HASH"
```

第二条命令对两种包分别执行一次。测试仅解包到私有临时挂载，不运行字体包安装脚本，不修改宿主字体。保存三次 `routes-*` 目录及原字体包。在 Windows 上给交付和反例复核各增加 `--linux-routes 基线目录 --linux-fonts Noto目录 Noto包 文泉驿目录 文泉驿包`。标题像素基准对应 144 DPI Xvfb 和默认主题，字体或渲染环境变化后应重新人工检查。真实发行版安装、菜单启动及多显示器缩放需分别记录。

每组包含 `branch`、`ports`、`offset` 三份合成文件。适应窗口后等待 2200 毫秒，让缩放提示消失再录制。折叠并重新展开后，整幅分支画布应逐像素一致。用 `--offset-routes Windows默认目录 WindowsCPU目录` 加验四边中点受阻时的偏移端点，核对两端留出的空隙、十个主题内部及横向虚线，详见 `qa/README.md`。

## 同一 SDK 构建和打包后的桌面复验

`build/linux-delivery/accept-uo0dm3kf/report.json` 通过。使用 SDK 0.2.22 候选包、`dynamic-dh2vtegl/ZanMind` 动态 glibc CPU 构建，安装、升级、卸载记录在 `run-r6agns22/`。升级包 `ZanMind-0.1.0-linux-x64-0d167d9e7d94.deb` 中的程序、隔离 dpkg 安装后程序和重新解包的程序 SHA-256 一致。最后使用解包的程序运行 `smoke-44028yfe/`，默认渲染下，示例及外部文档均显示非空窗口，缩放 100% → 120% → 100%，原始文档哈希和修改时间不变。动态构建方式见 `docs/LINUX_SMOKE.md`。

以下命令假定已设置本机 Linux 下的三个绝对路径，分别指向解压后的 Windows SDK 根目录、旧版和新版 Linux 程序。用非 root 身份从 WSL Ubuntu 执行。实际安装与虚拟显示分别使用独立的命名空间。

```sh
python3 -I -B qa/linux_accept.py --sdk-root "$SDK" --previous-source "$PREVIOUS" --source "$CURRENT"
```

这次验证使用 `0.0.1` 测试旧版号和另一份真实动态 ELF，未验证真实历史发行版。桌面检查在已具备 X11 依赖的 Ubuntu 24.04 环境执行。未在空白发行版自动安装桌面依赖，也没有通过桌面环境的菜单实际启动。早期 `cross-01` 静态 ELF 在本机无法加载 X11，请勿将其作为桌面交付包。

## 早期静态 ELF 的隔离安装复验

修复后的本地报告为 `build/linux-delivery/run-dmk974li/report.json`。WSL2 Ubuntu 24.04.3 LTS 的隔离 dpkg 测试通过。同一批真实 ELF 的首装、原地升级、卸载均保留三份用户文件，系统 dpkg 数据库与日志哈希未变。两份 DEB 分别为 `ZanMind-0.0.1-linux-x64-0a8966062bd9.deb` 和 `ZanMind-0.1.0-linux-x64-7305ad769cbb.deb`。两版包均未签名，旧版号为测试版本。

SDK 增加 `--desktop-icon`。ZanMind 的 `scripts/package_installer.ps1` 在 Linux 使用 `assets/ZanMind.ico`，验收脚本直接调用同一 SDK 参数。安装和升级分别核对 `.desktop` 的启动路径、名称、可见性、终端模式和图标标识。hicolor 目录下的 256 像素 PNG 与 ICO 原图层散列一致。卸载后无程序、文档、启动项或图标残留。真实桌面菜单刷新、发行系统签名信任与历史版本迁移仍需验证。

## 首次测试记录

**初测未通过。** WSL2 Ubuntu 24.04.3 LTS、amd64、dpkg 1.22.6。使用真实 ZanMind ELF，退出码 `1`。唯一失败项是安装和升级后均无系统桌面入口。

| 项目 | 结论 | 直接证据 |
| --- | --- | --- |
| 首装 | 通过 | `0.0.1` 为 `install ok installed`，程序 14,764,880 字节，SHA-256 前缀 `1a7b9334986e` |
| 原地升级 | 通过 | dpkg 记录 `upgrade org.zan.zanmind:amd64 0.0.1 0.1.0`，程序变为 10,119,344 字节，摘要前缀 `25e6349333fa` |
| 文件和权限 | 通过 | 两次安装后均有程序和两份文档，字节摘要、权限、属主和 dpkg 文件归属符合预期 |
| 桌面入口 | 失败 | 两份 `dpkg-deb --contents` 和两次 `dpkg-query -L` 都没有 `.desktop`，安装树中也未找到 |
| 卸载 | 通过 | 最终 `not-installed`，查询为空，`/usr` 下无残留文件。因入口从未安装，无法证明能卸掉已有入口 |
| 数据保留 | 通过 | 三份预置文件在首装、升级、卸载后均与基线一致 |
| 系统隔离 | 通过 | UID 0 映射至宿主 UID 1000，真实 dpkg 状态和日志前后 SHA-256 相同 |

初测时，SDK 只安装程序及附加文档。`--extra` 仅用于文档，不能注册菜单入口。

本地证据位于 `build/linux-delivery/`，由 Git 忽略。

- `run-9rhiwfha/report.json`、`commands.log`、`dpkg.log`、三个状态快照及两个包为本次完整验收证据。两包文件名的 SHA-256 前缀分别为 `d4666b948b1f` 和 `25ac6e2f6e0c`。早先 `run-hmga0jo9` 因测试进程 PATH 缺少 `sbin` 在首装前中止，已修正。
- 另用 `sha256sum -c` 复核两份 DEB 均成功，确认上述两次运行的临时根已清理。普通用户直接运行被拒绝并返回 `2`。`run-3qb51ci_/report.json` 为单独的合成模式复测，同样仅在桌面入口项失败。
- `cross-01/inputs.json` 记录 51 个项目源码文件、两个嵌入资源与编译器的哈希。`previous/` 和 `current/` 各有 `args.txt`、`compile.log` 和 `ZanMind`。按项目构建脚本的源码分组和资源参数交叉编译 `--target linux-x64`，后者增加 `--publish --strip`。两者来自同一份本地快照，`0.0.1` 是测试包版本，未用历史发行二进制，也不覆盖后续并行源码变更。
- 构建期间即使设置了 `ZAN_BUILD_CACHE=0`、私有 `ZAN_CACHE_DIR` 和临时目录，编译器仍刷新了相邻 SDK 的 `build/rt_cache/linux-x64/`。这超出预期写入范围。`cross-01/runtime-cache-observed.json` 记录该时段观察到的缓存文件及时间，无法仅凭时间排除并行写入。未删除共享缓存，未编辑 SDK 源码。复验脚本只接受现成负载，不调用编译器。

本次未执行 GUI、真实系统安装、桌面菜单刷新、签名信任、依赖解析或历史数据迁移。包未签名，使用 SDK 默认占位维护者邮箱。编译日志中有目标特性提示和 `MindTopic` 的 `W2209` 循环引用警告，安装验收未评估运行时影响。

## 复验

```sh
unshare -Ur python3 -I -B qa/linux_delivery.py \
  --sdk-root ../zan-lang \
  --previous-source build/linux-delivery/cross-01/previous/ZanMind \
  --previous-version 0.0.1 \
  --source build/linux-delivery/cross-01/current/ZanMind
```

在 Windows PowerShell 中可以用一行运行。

```powershell
wsl.exe -d Ubuntu --exec unshare -Ur python3 -I -B qa/linux_delivery.py --previous-source build/linux-delivery/cross-01/previous/ZanMind --source build/linux-delivery/cross-01/current/ZanMind
```

`cross-01` 是本次本机构建目录。复验正式交付时把两个路径分别换成历史版和候选版的 Linux 可执行文件，例如候选版 `--source build/ZanMind`。两者需匹配 Ubuntu 的架构，SHA-256 必须不同。旧包版本默认 `0.0.1`，可用 `--previous-version` 指定更早的实际发行版本。新包使用仓库 `VERSION`。请核实所给 ELF 的构建来源，脚本不能凭 ELF 头确认应用身份。

没有 ELF 时只可显式运行 `unshare -Ur python3 -I -B qa/linux_delivery.py --synthetic`。此模式打包两个不同的 shell 占位文件，报告标为 `synthetic`，只能验证打包布局与 dpkg 行为。不会自动回退到此模式。

## 隔离和判定

- 使用 `unshare -Ur` 将当前普通用户映射为命名空间内的 UID 0。脚本拒绝直接以系统 root 运行，也拒绝系统 dpkg 状态文件或日志可写的环境。不要使用 `sudo`。仅使用可信的本地 SDK。
- 脚本按 `scripts/package_installer.ps1` 的参数直接调用 SDK 的 `scripts/zan_installer.py`。包名为 `org.zan.zanmind`，程序名为 `ZanMind`，附带 `README.md` 和 `PRIVACY.md`。检查 SDK 的 SHA-256 回执、包名中的摘要前缀和 control 文件。遇到维护脚本等额外控制文件会中止。
- 每次在 WSL `/tmp` 建立独立根目录和空状态库。写操作显式指定 `--root`、`--admindir`、`--log` 和 `--no-triggers`。查询指定同一根和数据库。退出后清理临时目录，对比真实 `/var/lib/dpkg/status` 和 `/var/log/dpkg.log` 前后哈希。
- 安装和原地升级后查询包标识、版本、架构、`install ok installed` 状态和文件归属。核对 `/usr/bin/ZanMind` 的 SHA-256、`0755` 及两份文档的 SHA-256、`0644`。文件在命名空间内均应为 `0:0`。卸载用 `dpkg --remove`，要求空状态库且 `/usr` 下无残留文件。
- 桌面入口独立判定。检查 `/usr/share/applications` 下是否有且只有一个 `.desktop`，读取 `Type`、`Name`、`Exec`、`Hidden` 和 `NoDisplay`，要求直接指向 `/usr/bin/ZanMind`，并验证 `Icon` 和 `Terminal=false`。缺失时记录失败并继续卸载。只检查静态字段，不模拟实际点击。
- 在隔离根的 `/home/qa` 预置 `.config/ZanMind/settings.json`、`.local/state/ZanMind/recovery/*.xmind` 和 `Documents/验收.xmind`。路径依据 `ZanMindApp.Settings.zan` 与 `ZanMindApp.Recovery.zan` 的 Linux 默认值。每个阶段比较完整文件清单、哈希、长度、权限和属主。这些是测试数据，未调用应用读取、恢复或迁移。

每次结果写到单独的 `build/linux-delivery/run-*/`。`report.json` 记录输入、各阶段清单和失败项，`commands.log` 记录打包、包内容、dpkg 命令和输出，`dpkg.log` 为隔离事务日志。`install.status`、`upgrade.status`、`remove.status` 是当时的数据库快照，两个 DEB 及其 `.sha256` 留作复核。退出码 `0` 表示所选模式的所有检查通过，`1` 表示验收失败，`2` 表示参数或隔离前置检查失败。未执行到的步骤没有通过结论。
