# P1 文件兼容专项

2026-12-19 在 Windows x64、Python 3.11.9 上复测，**专项 10 项全部通过，退出码为 0。核心测试 364 项断言通过，0 项失败。** 修复前同一专项为 7 项通过、3 项失败，退出码为 1。复测沿用原始样本和断言。

## 离线复现

在 ZanMind 根目录运行以下命令，使用 Python 3.11 或更新版本的标准库。

```powershell
python -B qa/archive_roundtrip.py
```

脚本直接调用相邻工作区已有的 `../zan-lang/build/zanc.exe`，按路径排序传入 `packages/Zan.MindMap/src` 下的 26 个 `.zan` 文件和 `qa/ArchiveRoundtrip.zan`，使用 `--auto-stdlib -O2 -o archive.exe` 普通编译。此次确认 PE 子系统为 3（Windows 控制台）。首次修复后编译曾报告 `MindTopic.zan:31` 强引用环警告 W2209，见 `build/qa-archive/run-rcifg2x8/compile.log`。最终两次编译成功且日志为空。本专项未评估内存泄漏。

每次新建 `build/qa-archive/run-*/`，编译、临时目录、逐例工作目录和保存锁均在其中。无需启动应用、第三方客户端或共享测试任务。修复前证据位于 `build/qa-archive/run-dlg3lbu6/`，修复后位于 `build/qa-archive/run-3xcjt1sd/`。另用相同核心源文件和 `packages/Zan.MindMap/tests/MindMapTests.zan` 以 `--auto-stdlib -g --checked --strict-runtime -o archive-core.exe` 编译，在 `build/qa-archive/core-1/` 独立执行，结果见其中的 `tests.log`。

- `build.json` 记录编译命令、Python 版本、编译器、显式输入文件和可执行文件的 SHA-256。`compile.log` 记录编译诊断。
- `results.json` 逐例记录输入文件和 ZIP 成员散列、子进程退出码、拒绝原因或差异。每个用例目录保留 `原稿.xmind`，成功写出时另有 `已编辑.xmin`。预期拒绝的用例须匹配具体错误且没有输出归档。
- `first.json` 和 `second.json` 是两次 `LoadFile` 后直接读取的活动页、根主题、元数据和资源散列。`first-content.json` 和 `second-content.json` 分别由正式 `XMindZenCodec` 将两次读入的模型序列化，前者在编辑前生成。原始输入以 `原稿.xmind` 内的条目为准。

## 结果

| 用例 | 结果 | 本次观察 |
| --- | --- | --- |
| `large` | 通过 | 固定种子的 16 MiB + 37 字节伪随机附件、PNG、未知二进制条目和空文件均保留。中文、日文、重音字符、组合字符、西里尔字母、空格与 emoji 路径一致 |
| `mixed` | 通过 | 包内先放旧 XML，再放两页 ZEN 和 8 MiB 附件。打开和重开均选中 JSON 第二页，XML 完整保留，仍为旧标题 |
| `legacy` | 通过 | 纯 XML 原地保存被拒绝。另存为 ZEN 后旧分支、附件和新标题、备注可读。输出不含原 `content.xml` |
| `limit` | 通过 | 单条目解压后恰好 67,108,864 字节，读取、编辑、写出、重开均成功，散列一致 |
| `oversize` | 通过 | 67,108,865 字节的压缩附件在读取时触发单条目上限，未生成目标 |
| `write-limit` | 通过 | 编辑后向模型加入 67,108,865 字节资源，保存被拒绝，仍为脏状态且原路径不变，未生成目标 |
| `bad-json` | 通过 | `content.json` 可解析但缺少 `rootTopic`，即使有可用的旧 XML 也明确报错，没有静默回退 |
| `marker` | 通过 | `rootTopic.markers[0].vendorMarker` 与 `markerId` 一同保留 |
| `control-point` | 通过 | `relationships[0].controlPoints["0"].vendorCurve` 与两个控制点的坐标一同保留 |
| `callouts` | 通过 | `rootTopic.children.callout` 保留 `c1`、`c2` 的标题、ID 和顺序 |

### 判定依据

Python 独立构造 ZIP，Zan 通过 `XMindArchiveCodec.LoadFile` 读取，用 `MindEditorOps.RenameTopic` 和 `SetTopicNote` 修改活动页根主题，通过 `XMindArchiveCodec.SaveFile` 另存并再次 `LoadFile`。Python 直接检查输出 ZIP 内部的 JSON，逐层比较键、值、数组顺序与长度，并拒绝重复键和重复条目。两页 ZEN 的预期内容只改第二页根标题为「已编辑 · 東京 🌏」及纯文本备注为两行「新备注」「第二行」。全部用例的原文件 SHA-256 在运行前后一致。

本次保留的扩展覆盖画布、主题、主题样式及属性、主题图片、备注、自由主题位置、未知子组、关系样式、主题配色、元数据及清单。清单按实际文件重建，已有条目描述符保留，补入 `vendor/empty`，移除不存在的 `gone.bin`。对重写的 JSON 做语义比较。对其余资源按名称比对解压字节的 SHA-256，并检查非 ASCII 名称在 ZIP 本地头和中央目录的 UTF-8 位。

| 条目 | 输入、首次读取、输出和重开一致的 SHA-256 |
| --- | --- |
| `large` 大附件 | `2c9639791cdc6873812fa75f35febfc0e3d1253fb7da5b12003bc59aeec6ec98` |
| `mixed` 大附件 | `7d212b9c884f5c77896de960ae17cc341cda43b14d6a971f34ca29ebd4badf7f` |
| `mixed` 的 `content.xml` | `d91411ebe95591fc910252dba147ab31003ed82c3ab40c1ac05507ed251a218a` |
| `limit` 大附件 | `281e519df3077b557c6b03f5da83c4e8d397219259615dd7c3308f89cae8f2a6` |

## 修复与边界

修复前，编辑前的模型序列化、保存后的 ZIP 实体、重开后的模型序列化三个阶段均缺少两类扩展字段及第二个标注。修复后三阶段都保留了对应值。核心测试 `TestZenEditingExtensions` 另覆盖编辑、命令历史与复制。

1. 首标注继续用 `MindTopic.callout`。删除后该字段为空，后续标注按原有顺序保存，重开后第一条剩余标注成为首标注。额外标注及子树参与深拷贝和 ID 重建，复制画布时同步更新关系端点及内部链接。已测首标注修改、删除、撤销、重做和重开。未新增多个标注的桌面操作入口。
2. 标记按 ID 和同 ID 的出现顺序匹配扩展。新增标记不继承其他 ID 的扩展。若多个标记共用同一 ID，编辑器的字符串列表无法区分各个实例，删除其中一项后按剩余数量依序匹配原始对象。
3. 控制点保留对象或数组结构，编辑坐标时保留扩展成员与后续条目。显式清除已建模的控制点会移除整个 `controlPoints` 容器。

混合归档存在双份内容分歧。`content.xml` 仍写着「旧版 XML」，仅消费 XML 的读取器可能看到旧内容。单独的 XML 导入则属于格式转换，原稿应保留。以上验证限于合成样本和正式核心编解码器，未执行桌面异步保存快照、真实第三方客户端互存或跨平台验证。未验证 ZIP 重压缩后的整包字节一致性、总容量上限或长时间编辑。
