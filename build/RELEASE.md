# 发布清单 · 9rain v0.1.0

## 产物

```
build/dist/9rain/                  onedir，约 33.2 MB
└── 9rain.exe                      入口
```

分发方式：把 `build/dist/9rain/` 整个目录压成 `9rain-v0.1.0-win64.zip`；解压后双击 `9rain.exe`。
**不要只发 exe**——onedir 依赖同目录的 `_internal`。

## 已验证（本机实测）

| 项目 | 结果 |
|---|---|
| pytest 回归 | 18 项全过 |
| 打包冷启动自检 `--selftest` | 6 步全 PASS（`Document()` 模板 / pipeline / PDF） |
| 打包后 GUI 启动 | 窗口标题 `9rain · 论文格式清洗与自然化`，背景图与按钮均正常（见 `docs/screenshot.png`） |
| 体积 | 33.2 MB |
| 冷启动 | 11 s 首次（含 Word 探测），之后 **1 s** |
| 地狱样本 | 14 段 → 5 段改写，校验 0 问题 |
| 句长变异系数 | 0.359 → 0.418 |
| 连接词密度 | 20.1 → 7.44 /千字 |
| PDF 兜底 | 文本完整（改写句、超链接文字、`E = mc²`） |

## 本轮修复

1. **窗口标题乱码**：上一轮用 PowerShell 的 `Get-Content`/`Set-Content` 改 `app.py`，PowerShell 5.1 按 GBK 读回 UTF-8 导致中文二次编码。已用 write 工具重写，后续脚本改写统一走 .NET `File.ReadAllText/WriteAllText`。
2. **改名 9rain**：窗口标题、HTML `<title>`、exe 名、dist 目录、README、pyproject description 全部更新；内部 Python 包名保留 `docx_naturalizer`（改名收益为零、成本很高）。
3. **自定义背景**：
   - 默认背景 `assets/bg-default.jpg`（用户提供），随包分发；
   - 界面右上角「更换背景 / 默认 / 无」；
   - 自定义图片走原生文件对话框，转 data URI 注入 CSS，路径记到 `%APPDATA%\9rain\settings.json`，重启保留；
   - 半透明遮罩（`.bg-mask`）保证正文可读，面板本身 90% 白。
4. **DPI**：窗口在 125% 缩放下是 1275×975 物理像素，界面按逻辑像素正常渲染；此前"被裁"的观感是截图工具没做 DPI 感知，不是布局问题。

## 分发前要做的三件事

1. **zip 而不是裸 exe**：SmartScreen 对未签名 exe 会拦，对 zip 的拦截概率低一些；README 里写清"未签名开源工具"。
2. **杀软误报说明**：PyInstaller 产物偶发被报 `Trojan:Win32/Wacatac`，是启发式误报。已关 UPX、用 onedir 降低概率；README 附源码地址供自查。
3. **背景图版权**：默认背景来自网络，仅作演示。README 已写明"版权归原作者，fork 请替换 `assets/bg-default.jpg`"。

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
