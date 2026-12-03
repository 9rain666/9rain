# 发布清单 · 9rain

当前线上版本：**v0.1.1**（2026-12-03）

## 产物

```
build/dist/9rain/                  onedir，约 33.2 MB
└── 9rain.exe                      入口

build/dist/9rain-vX.Y.Z-win64.zip  发布用压缩包，约 14.4 MB
```

分发：把整个 `9rain/` 目录压成 `9rain-vX.Y.Z-win64.zip`；解压后双击 `9rain.exe`。
**绝对不要只发 exe**——onedir 依赖同目录的 `_internal`，少了它双击直接无反应。

## 发布检查清单（每次发版照做）

- [ ] `uv run pytest tests -q` 全过
- [ ] `build\build.ps1`（含 `--selftest`）
- [ ] **冷启动实测**：双击 exe，窗口应在 ~1 秒内出现且可点。`--selftest` 不经过 GUI，测不出启动期的坑
- [ ] 打 zip，记下 **SHA256**
- [ ] 建 GitHub Release（tag `vX.Y.Z`），上传 zip，把 SHA256 写进 Release 描述
- [ ] 删掉上一版有问题/过期的资产（别让坏包留在页面上）
- [ ] 检查仓库 description + topics 是否还在（见下）
- [ ] 用 GitHub 搜索验证能搜到（搜 `去AI味`、`ai-humanizer`）

## 已验证（2026-12-03，本机实测）

| 项目 | 结果 |
|---|---|
| pytest 回归 | 18 项全过 |
| 打包自检 `--selftest` | 6 步全 PASS |
| 打包后 GUI | 窗口 **1.1 s** 出现，15 s 后仍响应，CPU 1 s / 146 MB |
| 体积 | 33.2 MB（zip 14.36 MB） |
| 实验报告样本 | 9 段改写，CV 0.359 → 0.418，连接词 20.1 → 7.44 |
| 课程论文样本 | 10 段改写，CV 0.496 → 0.676，连接词 12.3 → 6.64 |
| PDF 兜底 | 文本完整（改写句、超链接文字、`E = mc²`） |

## 搜索与发现（仓库级设置，只能网页改）

README 里的关键词只管内容索引；**仓库搜索权重主要来自 description + topics**。

### Description

```
离线清洗 AI 生成的论文 .docx：去AI味 / 降AIGC痕迹 / 格式规范化，输出带 Word 修订标记的文档。纯规则引擎，不联网、不依赖 Word。 | Offline de-AI-flavor cleanup for Chinese academic .docx with track changes.
```

### Topics（Settings → Topics）

```
ai-humanizer  humanizer  de-aigc  ai-text  chinese-nlp  docx  word
academic-writing  text-processing  offline  track-changes  python  writing-tools
```

Topics 比 description 更重要：GitHub 会把仓库列进 `github.com/topics/ai-humanizer` 这类聚合页，那是这个赛道最实在的免费流量入口。

### README 关键词原则

- 自然分布，不堆砌（2026-12 实测：`去AI味` 1 次、`AIGC` 4 次、`修订` 11 次）
- **不写"保证过检测"**——技术上不诚实，平台上也容易被举报
- 用业界说法：句长方差 / 显性连接词 / 万能句式 / 结构标点（比"自然化"搜得到）
- 保留 English 摘要段，吃英文搜索

### 热词快照（2026-12，会过时）

```
去AI味 > 降AIGC率 / 降低AIGC率 > AI痕迹 > AI语病 > 论文降重 > 查重 > 论文格式 > 中文AI检测
英文：de-AI-flavor, ai-humanizer, humanizer, text-rewriting, docx, OOXML
```

## 历史修复（别重犯）

1. **窗口标题乱码**：用 PowerShell 5.1 的 `Get-Content`/`Set-Content` 改 UTF-8 源码会按 GBK 二次编码。改文件统一用 write 工具或 .NET `File.ReadAllText/WriteAllText`。
2. **启动卡死（v0.1.0）**：`api.window = window` 让 pywebview 注入 JS 桥时递归遍历整个 WinForms 窗口对象，几十秒无响应后进程退出。window 必须放模块级变量，`Api` 只暴露纯数据和方法。
3. **断句断在引导语后**："研究结果表明。适度使用…"不是句子。`_LEAD_IN_END` 保护这类词。
4. **断句悬空状语**："通过对…的梳理与对比。确定了…"同理，`_VERB_START` + `_PREP_HEAD` 联合判断。
5. **修订模式下读不到文本**：`paragraph.text` 不含 `w:ins` 里的 run，渲染/统计必须自己遍历 `w:t`。

## 分发注意

1. **zip 而不是裸 exe**：SmartScreen 对未签名 exe 会拦，zip 概率低。
2. **杀软误报**：PyInstaller 产物偶发被报 `Trojan:Win32/Wacatac`，是启发式误报。已关 UPX、用 onedir；README 附源码地址供自查。
3. **素材版权**：默认背景图与图标来自网络，仅作演示。README 已声明，fork 请替换 `assets/bg-default.jpg` 与 `build/icon-src.webp`。
4. **图标缓存**：用户看到旧图标时，让 ta 解压到新目录，或跑 `ie4uinit.exe -show`。

## 已知限制（必须原样告知用户）

1. 含图片 / 公式 / 域代码的段落不改写，只做格式层清理。
2. 不做段落合并或拆分，段落数前后必须一致。
3. 脚注内容不处理，只校验数量。
4. PDF 浏览器兜底会丢页眉页脚、分栏、文本框、复杂表格边框。
5. 规则引擎不引入新信息，改写"稳"但不"活"。
6. 不承诺任何 AIGC 检测结果。

## 版本路线

- **v0.2**：脚注/文本框只读体检；段落合并（带引用与题注硬约束）；框架句拆解。
- **v0.3**：可选本地小模型后端（外挂 GGUF，默认关，逐段 diff + 明确警告）。
- **v0.4**：DSH 插件壳（复用 `cli.py`）。

## 构建复现

```powershell
powershell -ExecutionPolicy Bypass -File build\build.ps1
```

依次执行 `uv sync` → `pytest` → `pyinstaller` → 体积统计 → `--selftest`，任一步失败即中止。
