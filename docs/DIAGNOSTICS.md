# ZanMind 离线诊断导出

支持人员需要核对系统和程序版本时，可手动生成一份 UTF-8 JSON。脚本不会启动 ZanMind、调用 SDK、联网、上传报告或安排后台任务。导出后先用文本编辑器检查内容，只在同意分享时自行发送这份 JSON。系统版本、程序摘要和提交号可能识别特定构建。

## 手动执行

使用 PowerShell 7，在本地仓库根目录运行。默认需要 `VERSION` 和已经构建好的 `build/ZanMind.exe`（macOS、Linux 为 `build/ZanMind`）。下面两行环境设置用于关闭本次会话中新启动的 PowerShell 主机的遥测和更新检查。

```powershell
$env:POWERSHELL_TELEMETRY_OPTOUT = '1'
$env:POWERSHELL_UPDATECHECK = 'Off'
pwsh -NoProfile -NonInteractive -File .\scripts\export_diagnostics.ps1 -OutFile '.\build\诊断 报告.json'
```

`-OutFile` 必填。选择已有本地目录下尚不存在的 `.json` 文件。路径按字面处理，支持中文、空格和方括号。相对路径以执行命令时的工作目录为准。请避开网络挂载、云同步目录和链接目录。脚本拒绝 UNC 路径、Windows 网络驱动器及检测到的重解析点。

如需核对安装目录中的程序与发布清单，并附上手工统计的错误总数，可在替换示例目录后运行下列命令。三个可选参数均可单独使用。

```powershell
pwsh -NoProfile -NonInteractive -File .\scripts\export_diagnostics.ps1 `
  -OutFile '.\build\发布核对.json' `
  -AppDir 'D:\应用\ZanMind' `
  -ReleaseDir 'D:\发布\本次验收' `
  -ErrorCount 3
```

- `-AppDir` 指定程序所在目录。只读取固定名称的程序，计算字节数和 SHA-256。应用版本始终取自脚本所在仓库的 `VERSION`。请使用与程序对应的仓库版本。
- `-ReleaseDir` 指定 `scripts/release_windows.ps1` 生成的 `release.json` 所在目录。仅当清单的 `version` 与 `VERSION` 一致、`testedExe` 与程序实际 SHA-256 一致时，才附上提交号和 SDK 版本。清单应来自可信来源。校验只能确认文件与清单相符，不能证明发布者身份。省略此参数时不会查找清单或核实版本与程序的对应关系。
- `-ErrorCount` 只接受十进制整数 `0` 至 `2147483647`，不带符号或多余前导零。省略时报告中没有该字段。脚本不读取日志，不接受错误文本或日志文件。

## 报告字段白名单

| 字段 | 内容 |
| --- | --- |
| `schemaVersion` | 固定为 `1` |
| `system.os`、`system.version`、`system.architecture` | 系统类别、运行时报告的数字系统版本、系统架构 |
| `application.name`、`application.version` | 固定为 `ZanMind`，以及 `VERSION` 的三段数字版本 |
| `build.bytes`、`build.sha256` | 程序字节数、64 位小写十六进制 SHA-256 |
| `build.revision`、`build.sdkVersion` | 仅指定清单且核对成功时包含，分别为 40 位小写十六进制提交号、三段数字版本 |
| `errorCount` | 仅显式提供时包含的错误总数 |

脚本不扫描用户目录、导图、配置、快照、恢复草稿或日志，不读取用户名、凭据或环境变量中的密钥。路径仅用于定位本地输入和输出。报告不含文件名、路径、清单的 `inputs` 和 `packages`、主机名、用户标识或自由文本。请勿将密钥或错误原文写进命令行，终端可能保留历史记录。

## 失败处理和自测

成功时退出码为 `0`。参数错误、输入缺失、版本格式错误、清单不匹配或无法新建文件时退出码为 `1`，脚本只显示固定提示，不回显参数和底层异常。请确认输入文件属于同一版本，输出目录存在且可写，文件名未占用。脚本不会覆盖已有文件。

在仓库根目录运行 `python -B tests/test_diagnostics.py -v`。测试使用临时目录、模拟程序和虚构敏感字符串，检查字段白名单、摘要、中文路径、错误输入和文件保护，无需桌面会话或 SDK。
