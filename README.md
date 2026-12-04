<div align="center">

# 9rain

**去 AI 味 · 降 AIGC 痕迹 · 论文格式清洗 —— 一个离线运行的 `.docx` 工具**

把 AI 生成的论文草稿拖进来，输出格式干净、读起来像人写、且带 Word 修订标记的文档。
**lite** 是纯规则引擎，不联网、零措辞风险；**full** 内置本地小模型，实测把 AI 论文的知网 AIGC 检出压到 **0.0%**。两种都输出 Word 修订稿，改对了点接受，改错了点拒绝。

`去AI味` · `降AIGC率` · `AI痕迹` · `AI语病` · `论文降重` · `论文格式` · `句长方差` · `显性连接词` · `Word 修订模式` · `离线` · `本地模型` · `知网AIGC`

[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%7C%2011-lightgrey.svg)](#)
[![Offline](https://img.shields.io/badge/Network-none-success.svg)](#)

[快速开始](#快速开始) · [它能做什么](#它能做什么) · [常见问题](#常见问题) · [工作流](#工作流) · [已知限制](#已知限制) · [开发](#开发)

</div>

![9rain 界面](docs/screenshot.png)

![处理结果](docs/result.png)

> [!WARNING]
> **请对内容原创性负责。**
> 9rain 只做**格式规范化**与**写作自然度调整**，不承诺、也不试图规避任何查重或 AIGC 检测。
> 改写结果以 Word 修订标记给出，请逐段确认后再接受。请遵守你所在学校与机构的学术规范，自行承担使用后果。

---

## In English

**9rain** is an offline `.docx` cleaner for AI-generated academic papers, in two
editions: **lite** (deterministic rules) and **full** (a bundled 1.7B local model).
Measured **0.0%** on CNKI's AIGC detector for one 2000-character sample.
Drop in a draft and it (1) strips formatting leakage — Markdown residue, zero-width
characters, soft line breaks posing as paragraphs, duplicated punctuation — and
(2) rewrites body prose to break the tells that make text read as machine-written:
near-uniform sentence length, stacked written connectives, formulaic openers
("综上所述", "值得注意的是") and template frames ("not only … but also").

The result is emitted as **Word tracked changes** (`w:ins` / `w:del`), so every edit can be
accepted or rejected one by one in Word or WPS.

- **No network, no API key.** lite is pure Python rules; full ships its model inside the
  package. Either way nothing leaves the machine.
- **Structure-preserving.** Headings, citations, captions, bibliography entries, tables,
  images and OMML formulas are never rewritten. A verification pass compares citation and
  figure numbering before and after, and refuses to write the file if anything drifted.
- **Ships as a Windows package** (PyInstaller onedir, no installer): lite ~14 MB,
  full ~1.1 GB including the model.

Built for Chinese theses and course papers, where the formatting damage from
copy-pasting out of a chat window is as much of a problem as the prose itself.

`Keywords: de-AI-flavor · AI text humanizer · Chinese academic writing · docx cleanup ·
track changes · OOXML · offline · local-llm · llama-cpp · text naturalization`

---

## 为什么不是"同义词替换"

市面上多数"降 AI 味"工具在做同义换词。那会让文本**更假**——因为 AI 味的根源不是词汇，而是结构（有人把它叫"语言指纹 / linguistic fingerprinting"）：

- **句长方差太小**：人写议论文的句子长短起伏大，模型输出往往句句 25–35 字；
- **显性连接词堆叠**：首先 / 其次 / 最后 / 综上所述 / 值得注意的是 / 不难发现；
- **万能句式与框架句**：不仅…而且… / 不是…而是… / 在当今社会 / 随着…的发展；
- **结构标点异常**：冒号、破折号用得比人密（有研究给出的比值是人类的 2.7–3.2 倍）；
- **排版泄漏**：`**`、`###`、`- ` 这些 Markdown 符号，软换行当段落，空段落洪泛，零宽字符。

9rain 对这几类问题做**可解释的结构手术**，每一处改动都能在报告里看到规则名。在自造的两份测试文档上实测：

| 指标 | 实验报告 | 课程论文 |
|---|---|---|
| 句长变异系数 | 0.359 → 0.418 | 0.496 → 0.676 |
| 连接词密度（每千字） | 20.1 → 7.44 | 12.3 → 6.64 |

> 顺带一提：同类项目引用的研究说 AI 文本"冒号/破折号密度是人类 2.7–3.2 倍、句长方差只有 1/3"。9rain 用的是"句长变异系数（CV）"这个指标，说的是同一件事。

---

## 它能做什么

| 层 | 做什么 | 留修订标记？ |
|---|---|---|
| **格式层** | 剥离 Markdown（`**`、`###`、`-`、`[文字](url)`、表格管道符）、删除零宽/不可见字符、合并软换行、归一全角空格与重复标点、清理段首尾空白 | 否（静默修复） |
| **分类层** | 识别 12 类段落：标题 / 正文 / 图注 / 参考文献 / 公式 / 目录域 / 含域代码 / 含图片 / 空段 … | — |
| **内容层** | 删除段首套话、精简冗余连接词、在安全接缝处拆长句、可选合并短句 | **是** |
| **校验层** | 引用编号集合、图表编号、超链接数、图片数、表格数、公式数、段落数、字数（±15%）；任一不符 → **拒绝写出** | — |
| **输出** | 修订模式 / 直接改写 / 只体检 | — |
| **PDF** | 三级降级：Word COM → LibreOffice → Edge headless | — |

### 永远不改写的东西

标题层级、目录（TOC 域）、参考文献条目、图注表注、含 OMML 公式的段落、含图片的段落、含域代码（Zotero / EndNote 交叉引用）的段落、表格内容、页眉页脚、脚注。

这不是保守，是刻意：**改错一个参考文献编号的代价，远大于少改一段。**

---

## 模型增强（仅 full 版）

lite 版只做规则手术——删套话、断长句、去格式残留，**一个词都不换**。full 版额外内置一个 1.7B 的中文改写模型（Qwen3 微调，GGUF 量化），在界面里勾选「模型增强」才会启用。

| | 规则改写（lite） | 模型增强（full） |
|---|---|---|
| 改什么 | 套话、连接词、断句位置 | 整句重写，换词换句式 |
| 确定性 | 同一输入必然同一输出 | 每次略有不同（温度 0.8） |
| 速度 | 约 1 秒/篇 | 约 2–4 秒/段，长篇 5–10 分钟 |
| 速度前提 | 无 | CPU 推理，内存约 2.5 GB |
| 风险 | 极低 | 会改措辞，**必须逐条看修订** |

模型输出之后还有两层兜底：

1. **规则后处理**：补回模型常丢的枚举逗号（「首先，」）、按原文习惯恢复中英文空格；
2. **两道拒绝闸**：引用编号集合变化 → 跳过；改写长度变化 >35% → 跳过（防止模型吞掉整句信息）。

> 模型不是万能的。实测它偶尔会把学术语体写口语（「其性能」→「它的好坏」），也可能漏掉限定语。
> 所以 full 版默认输出**修订模式**，每一处都能单独拒绝。

---

### GPU 加速（full 版）

full 版会**自动检测并使用 GPU**：包里同时带 CPU 和 Vulkan 两个运行时，有 Vulkan 驱动就走 GPU，没有就自动回退 CPU，不需要联网或装任何东西。

| 环境 | 生成速度 | 15 段论文耗时 |
|---|---|---|
| CPU | 24.9 tokens/秒 | 约 30 秒 |
| GPU（Vulkan） | **274 tokens/秒** | **约 4 秒** |

在 RTX 5070 Ti 上实测约 **11 倍**生成加速。强制用 CPU 可以设环境变量 `DN_FORCE_CPU=1`。

---
## 英文支持（lite 版）

英文文档走**单独的规则集**——中文词表和全角标点匹配不到英文，所以切到英文引擎：

| 能做什么 | 例子 |
|---|---|
| 删除套话开场 | `In conclusion,` / `Moreover,` / `It is worth noting that` / `In today's society,` |
| 长句在安全接缝处拆开 | `, but` / `, so` / `, and` / `;` |
| 清格式残留 | Markdown `**`、零宽字符、软换行（这层本来就不挑语言） |
| 缩写保护 | `et al.` / `e.g.` / `Fig.` 不会被误当成句号切开 |

**限制**：模型增强目前只支持中文——内置的 1.7B 是中文降 AIGC 微调模型，英文质量没有验证过。

---
## 快速开始

### 系统要求

| 项目 | 要求 |
|---|---|
| 系统 | Windows 10 1903+ / Windows 11 |
| .NET Framework | **4.8**（Win10 1903+ 与 Win11 系统自带；更老的系统需[手动安装](https://dotnet.microsoft.com/download/dotnet-framework/net48)） |
| WebView2 Runtime | Win11 自带；Win10 需要装过新版 Edge（绝大多数机器都有） |

> **启动失败会自动兜底**：界面组件（pythonnet）加载不了时，程序会自动切换到「兼容模式」
> ——用 Edge 打开同样的界面，不依赖 .NET。如果兼容模式也起不来，才会弹出错误提示。
> 那时通常是 `_internal\pythonnet\runtime\Python.Runtime.dll` 被截断（应为 451,584 字节），
> 把压缩包加白名单后**重新解压**即可；加白名单不会修复已经损坏的文件。

### 下载即用（推荐给普通用户）

两个版本，按需选：

| 版本 | 体积 | 改写方式 | 适合 |
|---|---|---|---|
| **lite** `9rain-v0.2.0-lite-win64.zip` | 14 MB | 规则引擎 | 只想去格式残留、调句式、要快 |
| **full** `9rain-v0.2.0-full-win64.zip` | 1.1 GB | 规则 + 本地小模型 | 想要更彻底的改写，能接受每篇多花 1–7 分钟 |

1. 解压到任意目录（**不要只拷 exe**，它依赖同目录的 `_internal`）
2. 双击 `9rain.exe`
3. full 版在界面里勾选「模型增强」才会调用模型；不勾选时与 lite 相同

> full 版模型跑在 CPU 上：笔记本约 2–4 秒/段，一篇 200 段的论文需要 5–10 分钟。
> 模型改写会动措辞，**务必逐条看修订**，不满意的直接点拒绝。
> 未签名 exe 首次运行可能被 SmartScreen 拦一下 → 「更多信息」→「仍要运行」。
> 杀毒软件偶发误报 `Wacatac` 是 PyInstaller 的启发式误报，可附源码自查。

### 从源码运行

```bash
git clone https://github.com/9rain666/9rain.git
cd 9rain
uv sync --all-extras
uv run python -m docx_naturalizer
```

需要 Python 3.12。用 [uv](https://github.com/astral-sh/uv) 可以免装系统 Python。

---

## 用法

### 图形界面

三种入口：**点击选择文件** / **拖进窗口** / **把 `.docx` 拖到 exe 图标上**。

界面会先给一份**体检报告**（不写文件），再让你决定是否改写。右上角可以**更换背景图**（自定义图片会记住，存在 `%APPDATA%\9rain\settings.json`）。

### 命令行

```bash
# 只体检，不写文件
uv run docx-nat samples/hell.docx --mode report

# 修订模式（默认）
uv run docx-nat samples/hell.docx -o out.docx

# 直接改写，不留标记
uv run docx-nat samples/hell.docx -o clean.docx --mode clean

# 只清格式，不动内容
uv run docx-nat samples/hell.docx --no-rewrite

# 保守 / 激进
uv run docx-nat samples/hell.docx --level conservative
uv run docx-nat samples/hell.docx --level aggressive
```

---

## 工作流

```
拖入 .docx
  ↓ ① 分类层：给每个段落打类型标签
  ↓ ② 格式层：只做零语义风险的字符级清理
  ↓ ③ 内容层：只对"正文段"做结构手术
  ↓ ④ 校验层：引用/图表/公式/字数 一致性 diff，不一致就回滚
  ↓ ⑤ 输出：修订模式 docx（可逐段接受/拒绝）
```

---

## 已知限制

1. **不改写含图片 / 公式 / 域代码的段落**。这些段落只做格式层清理。
2. **不做段落合并或拆分**。段落数前后必须一致（校验层强制）。合并会破坏 `pPr` 语义、图注归属和编号。
3. **脚注内容不处理**，只校验数量（报告里会提示有几条脚注未改写）。
4. **PDF 的浏览器兜底会丢**页眉页脚、分栏、文本框、复杂表格边框；UI 会显示实际使用的引擎。
5. **lite 版不引入新信息**，改写"稳"但不"活"；想更彻底用 full 版的模型增强，代价是速度、体积，以及需要逐条审阅修订。
6. **模型改写会漂移**：可能把学术语体写口语、漏掉限定语。两道闸（引用编号、长度变化）能拦住最严重的，但拦不住全部——这就是为什么 full 版仍然输出修订稿。
7. **模型增强只支持中文**；英文文档只有规则层（删套话、断长句、清格式）。
8. **不承诺任何检测结果。**

---

## 常见问题

**能降低 AIGC 检测率吗？**

不承诺，但有一条实测：一份 2000 字 AI 论文经 full 版强化后，知网个人版 AIGC 检测给出 **AI 特征值 0.0%（0 字符）**，朱雀给出 0% AI 特征 / 26% 疑似。样本只有 1 篇，别当保证。9rain 削的是**可测量的 AI 痕迹特征**：句长太均匀、书面语连接词堆叠、模板化框架句、Markdown 排版泄漏、零宽字符。这些特征确实会被检测器计入，但检测器在迭代、各平台算法也不同。把它当成"让文章更像人写的"，而不是"过检测"。

**会改坏我的公式、图片、参考文献吗？**

不会。含图片、OMML 公式、域代码（Zotero / EndNote）的段落整段冻结；标题、图注表注、参考文献条目一律不碰。改完还会做引用编号 / 图表号 / 字数的一致性校验，不一致就**整体拒绝写出**，不会给你一个半坏的文档。

**需要联网吗？收费吗？**

全离线：不联网、不调用任何 API。lite 版不下载任何模型；full 版的模型随包分发，也不联网。MIT 协议，免费。

**lite 和 full 怎么选？**

只想去掉格式残留、删删套话、调调句式，要快到 1 秒——选 lite。想要整句重写、明显改变措辞——选 full，但要接受每篇多花 1–7 分钟，以及逐条看修订。两个包都自带兼容模式，启动失败会自动用 Edge 打开界面。

**full 版的模型会不会把好句子改坏？**

会，所以默认给修订稿。实测它偶尔把「其性能」写成「它的好坏」、把「显著的成果」写成「很大成就」，也会漏掉「在多个公开数据集上」这类限定语。引用编号和长度变化两道闸能拦住最严重的，剩下靠你逐条拒绝。

**支持英文吗？**

支持规则层：删 `In conclusion,` `Moreover,` 这类套话、把超长句在 `, but` 处拆开、清 Markdown 残留，并且保护 `et al.` / `e.g.` 不被误断句。**模型增强只支持中文**——内置模型是中文微调的，英文改写质量没验证过，所以不做承诺。
**支持 WPS 吗？**

支持。输出是标准 OOXML `.docx`，Word 和 WPS 都能打开、都能逐段接受/拒绝修订。

**三万字的长论文会卡吗？**

规则引擎不会：纯字符串处理，1 400 字文档 1 秒内完成，主要耗时在导出 PDF。**full 版模型是另一回事**——CPU 推理约 2–4 秒/段，200 段的长论文需要 5–10 分钟，期间界面会显示处理中。

**为什么给修订稿，不直接给改好的？**

因为任何改写都会犯错——规则可能把状语当完整句断开，模型可能漂移措辞。修订模式让你逐条看，错了点「拒绝」。想要直接的结果，结果面板里有「生成干净版」按钮。

**和 Humanizer / texthumanizer 那些项目有什么区别？**

它们大多只靠模型改写文本。9rain 是**双层**：lite 走纯规则、结构保真，不生成任何新内容；full 才用本地模型，且模型输出后还有规则后处理和两道拒绝闸，并且始终落在 `.docx` 修订标记里。另外它是少数直接处理 `.docx` 结构（保留标题层级、表格、图片、域代码）而不是把文本抽出来再拼回去的工具。

---

## 开发

```bash
uv sync --all-extras
uv run pytest tests -q
uv run python -m docx_naturalizer        # GUI
uv run python -m docx_naturalizer --selftest
```

打包（Windows）：

```powershell
powershell -ExecutionPolicy Bypass -File build\build.ps1
```

脚本会依次执行 `uv sync` → `pytest` → `pyinstaller` → 体积统计 → `--selftest`，任何一步失败即中止。

> `--collect-data python-docx` 不是玄学：`python-docx` 自带 `templates/default.docx`，缺了它 `Document()` 直接抛异常。spec 里用 `collect_data_files('docx')` 处理，自检里专门调了一次 `Document()` 来证明没漏。

### 项目结构

```
src/docx_naturalizer/
├── core/                # 纯函数，零 GUI 依赖
│   ├── package.py       # OPC/zip：只重写改过的 part，其余字节原样复制
│   ├── model.py         # 段落 → 原子（text/image/hyperlink/math/field）→ 可改写文本块
│   ├── classify.py      # 12 类段落判定
│   ├── format.py        # R 系列清洗规则（幂等）
│   ├── content.py       # C 系列改写规则（确定性）
│   ├── revision.py      # w:ins/w:del 写入
│   ├── verify.py        # 不变量快照与 diff
│   ├── pdf.py           # 三级降级
│   └── html_render.py   # docx → HTML（PDF 兜底 + 预览）
├── cli.py               # 单入口，GUI 与未来插件壳共用
└── ui/                  # pywebview 壳 + 单页 HTML
```

约束：`core` 不 import `ui`，也不 import `webview`。

---

## 素材版权说明

默认背景图（`assets/bg-default.jpg`）与应用图标（`build/icon-src.webp` → `build/icon.ico`）均来自网络，**版权归原作者所有**，仅作界面演示。如果你要 fork 或再分发，请替换为自己的素材（或 CC0 图片），并保留 `LICENSE`。

---

## 贡献

欢迎 issue 和 PR。特别需要：

- **真实论文样本**（脱敏后）用来校准规则——目前只用一份自造样本验证过；
- 学科差异（理工 / 人文 / 法学）的套话词表；
- 中文断句的边界 case。

---

## 许可证

[MIT](LICENSE)。第三方依赖：python-docx（MIT）、lxml（BSD）、pywebview（BSD）、pythonnet（MIT）、PyInstaller（GPL with exception）。
