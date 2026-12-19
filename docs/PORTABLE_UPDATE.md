# Windows x64 便携版离线更新

此通道只处理 `org.zan.zanmind.windows-x64.portable.stable`。用户手动选择本地目录。程序不请求更新服务器，不接收命令行提供的信任公钥，也不自动关闭应用。MSI 通过 Windows Installer 升级。

## 制作首次安装包

发布机需要 PowerShell 7.4 或更高版本、Windows x64、完整 Zan SDK、Python 3.11 和 WiX 5。公钥为单个 SubjectPublicKeyInfo PEM，RSA 2048、3072 或 4096 位，指数 65537。请独立核对公钥指纹。私钥留在签名服务或硬件设备中。

```powershell
pwsh -NoProfile -File scripts/release_windows.ps1 -RequireClean -UpdatePublicKey D:\publisher\stable.pem
```

在便携 ZIP 中，`ZanMindUpdate.exe` 内置公钥及初始版本下限，`portable.version` 存储当前版本。省略 `-UpdatePublicKey` 时不生成这些文件。`-Signing` 只生成系统签名 MSI，不能与便携版公钥参数合用。更新签名不替代首次安装包的来源验证，首次分发必须经可信渠道完成。更换公钥或升级助手时需要重新分发可信的完整便携版。

## 生成更新清单

递增 `VERSION`，使用同一条发布命令验证新版本。版本由三段十进制数字组成，禁止前导零，每段最长六位，同时需满足 MSI 版本限制。下面的 `$release` 指本次通过验收的输出目录，`$update` 必须是新目录。

```powershell
$release = 'D:\releases\verified-build'
$update = 'D:\releases\offline-update'
pwsh -NoProfile -File scripts/portable/publish.ps1 -Release $release -Directory $update
```

1. 核对可信构建记录、提交号、工作区状态、编译器和公钥哈希。`release.json` 的本地校验只检查文件一致性。
2. 核对 `signing-request.json` 中的产品、版本、ZIP 和四个文件的 SHA-256。更新包包含完整程序、README、隐私说明与版本文件。
3. 让签名设备对 `signing-request.json` 的原始字节执行 RSASSA-PKCS1-v1_5 / SHA-256，导出二进制签名 `signature.bin`。禁止格式化 JSON 或添加换行、BOM。
4. 运行以下命令验证签名并生成 `manifest.json`，只分发 `manifest.json` 和 `release.zip`。若验证失败，禁止继续分发。

```powershell
pwsh -NoProfile -File scripts/portable/publish.ps1 -Directory $update `
  -Signature D:\publisher\signature.bin -PublicKey D:\publisher\stable.pem
```

## 安装与恢复

先保存所有文档，退出每个 ZanMind 实例。从本地可信、仅授权用户可改写的原便携目录运行 `.\ZanMindUpdate.exe --apply D:\releases\offline-update`。不要用管理员权限运行。操作期间不要启动应用。禁止将便携版覆盖解压到 MSI 安装目录。不要在网络盘或同步文件夹上执行更新。

| 退出码 | 处理 |
| --- | --- |
| 0 | 安装并复核成功。可重新打开应用。 |
| 2 | 检查参数，提供包含清单和 ZIP 的目录。 |
| 3 | 核对原便携版的安装位置和版本标记。 |
| 4 | 来源、签名、内容清单或产品与当前安装不匹配。停止使用该包。 |
| 5 | 等待其他更新进程退出，检查本地目录权限。 |
| 6 | 当前安装是相同或更高版本。 |
| 7–9 | 无法确认成功。保留更新文件和事务目录，检查程序占用、磁盘和权限，修复后用原包重试。 |

助手只接受比现有版本高的签名更新。若上次更新在发布版本标记后中断，可用相同版本的原包继续事务。SDK 在写入前校验 ZIP 和每个文件，按序发布，写入失败时逆序回滚。中断恢复依赖原始签名清单与同一 ZIP，禁止删除 `_appupdate`、`_appupdate.lock`、`portable.lock` 或自行修改 `portable.version`。`_backup` 保存上次替换前的文件，不能用作绕过版本检查的安装来源。若重试仍失败，停止操作并保留现场。

整个目录不会在同一瞬间切换版本。Windows 的文件刷盘不能保证突然断电后目录元数据的持久性。更新后应用功能异常需发布更高版本的修复包。当前未实现远程下载、启动健康检查或跨版本数据库迁移。

若版本标记已经显示新版本，但仍留有事务，助手先用 `AppUpdater.RecoverPendingPackage` 验证原包并处理未完成状态。若事务尚未提交，回滚到原版本后再执行升级。若已经提交，只完成清理与完整性核对，避免新程序覆盖 `_backup` 中的旧版。没有待处理事务时，同版本更新仍会被拒绝。

## 回归

运行 `pwsh -NoProfile -File tests/test_portable_update.ps1`。测试只使用独立目录和一次性内存密钥，检查清单与 ZIP 篡改、跨产品、非许可文件、版本不一致、降级、占用回滚、重试、备份及重复安装。独立测试进程分别在版本标记落盘后和已提交但清理未完成时留下事务，随后验证更新助手可以保留原版备份。

### 中断实际更新助手

在 Windows 本机，用上一个未签名便携候选和当前 `build/ZanMind.exe` 做离线演练。`ZANC` 必须指向与上个候选摘要一致的 SDK 编译器。演练只在 `build/test_artifacts/portable-stop-*` 内操作，用一次性内存密钥签名。`TestVersion` 为高于旧版的演练版本，不能用于正式发布。

```powershell
$old = 'build/release-0.1.0-c5b57f495bf3-575f12'
$hash = (Get-FileHash build/ZanMind.exe).Hash
python -I -B qa/windows_desktop.py qa/portable_interruption.ps1 `
    -PreviousRelease $old -CandidateSha256 $hash -TestVersion 0.1.1
```

脚本在主程序被替换时终止本次启动的更新助手，核对发布阶段、更新日志、程序和版本标记。若已错过中断窗口，演练失败。随后占用 `PRIVACY.md` 并用同一签名包重试，要求完整回滚。释放占用后，重新更新并验证备份及同版本重放。回滚和重试后各实际启动一次程序，检查恢复提示与草稿。该流程没有使用生产签名服务、远程分发或真实断电。

`qa/verify_delivery.py --portable-stop <演练目录> <上次候选目录>` 用 OpenSSL 复核签名请求，核对四个文件、ZIP、事务日志、备份、退出记录、界面树与草稿。可使用 PATH 中的 OpenSSL 或 Windows 默认路径下 Git 自带的 OpenSSL。更新清单验签与首次安装包的平台签名分别验收。
