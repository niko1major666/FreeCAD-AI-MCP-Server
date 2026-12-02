# FreeCAD AI 操作层 MCP Server

[![CI](https://github.com/niko1major666/FreeCAD-AI-MCP-Server/actions/workflows/ci.yml/badge.svg)](https://github.com/niko1major666/FreeCAD-AI-MCP-Server/actions/workflows/ci.yml)
[![GitHub Release](https://img.shields.io/github/v/release/niko1major666/FreeCAD-AI-MCP-Server)](https://github.com/niko1major666/FreeCAD-AI-MCP-Server/releases)

> **Phase 13–21：DXF 多轮廓 / SVG / PDF / 裁剪 / 位图剪影 / 线稿修复（v0.4.0）**；Phase 12 单视图 DXF 已随 v0.3.0 发布。已覆盖桥接/只读、prismatic/revolved/lofted/boolean 建模、model_modify、placement + native 装配、TechDraw 出图（显式尺寸/多页）、Prompts/Resources、示例、一键安装/启动与 wheel/sdist。

![快速开始：安装 → 启动 bridge → 建模 → 修改 → 装配 → 出图](https://raw.githubusercontent.com/niko1major666/FreeCAD-AI-MCP-Server/main/docs/assets/quickstart.gif)

> 上图是实际验收输出的终端演示（`docs/FINAL_AUDIT.md`）；完整命令见 §4。GIF 可用
> `.\.venv\Scripts\python.exe scripts\dev\make_quickstart_gif.py` 重新生成。

### 真实 FreeCAD GUI 录屏

![真实 FreeCAD GUI：MCP 建板、视图切换、增量修改](https://raw.githubusercontent.com/niko1major666/FreeCAD-AI-MCP-Server/main/docs/assets/quickstart-gui.gif)

> 这段是**真实 FreeCAD 1.0 窗口截帧**（非合成画面）：MCP 在 FreeCAD 进程内建板，
> 录制中实际切换俯视/前视、滚动鼠标滚轮，并通过 `model_modify` 把板厚改为 20 mm、
> 孔径改为 Ø12。仅做了裁剪、字幕和 GIF 量化；生成命令见 §4.7。


## 1. 架构

```text
MCP Client (Cline / Claude Desktop)
  │ stdio JSON-RPC
  ▼
freecad-ai-mcp (thin Python package, no FreeCAD import)
  │ TCP + NDJSON JSON-RPC + token
  ▼
FreeCAD bridge
  ├─ headless: freecadcmd + queue + single worker thread  (default)
  └─ GUI:      FreeCAD addon + QTimer main-thread dispatcher
  ▼
FreeCAD Document (Part / PartDesign / Assembly / TechDraw)
```

- MCP server 是瘦客户端，不 import FreeCAD。
- bridge 在 FreeCAD 的 Python 解释器内运行，负责结构化 JSON 返回。
- GUI 模式的所有写操作走主线程队列；headless 模式由 FreeCADCmd 主线程消费队列。
- headless 是默认路径；GUI 通过配置/状态文件切换。

## 2. 工具（Phase 1–12）

| 工具 | 职责 |
|---|---|
| `bridge_ping` | 返回 FreeCAD 版本、backend、GUI 状态、Assembly 可用性、协议版本 |
| `bridge_status` | 返回 pid、文档数、活动文档、队列深度、后端 |
| `document_list` | 列出文档（名称、标签、文件、活动、对象数） |
| `document_inspect` | 返回对象树、对象摘要、形状有效性、拓扑计数、紧凑参数 |
| `model_create` | 编译 FeatureSpec（prismatic / revolved / lofted / boolean）并构建特征/布尔对象；`reuse=true` 复用同名 Body |
| `model_modify` | 对已存 FeatureSpec 做增量 patch（参数/草图/操作）并在原 Body 上重建 |
| `model_inspect` | 返回零件特征树、形状、拓扑计数、可复用语义选择器与 `feature_spec` |
| `model_list` | 列出文档中的 Body/Sketch/Part 特征与角色 |
| `assembly_create` | 编译 AssemblySpec（placement 或 native fixed/plane）并创建装配/原生 joint |
| `assembly_add_joint` | 向已有装配记录一条编译后的 mate；placement 重应用，native 创建 Fixed joint |
| `assembly_solve` | placement 重放校验 / native 调用 AssemblyObject.solve |
| `assembly_inspect` | 返回装配的零件、joint 记录、placement 与 solver 状态 |
| `assembly_list` | 列出文档中的装配容器 |
| `drawing_create` | 编译 DrawingSpec：ISO 比例、视图布局、TechDraw 页面/视图；auto/显式线性+孔径尺寸 |
| `drawing_export` | 导出页面为 PDF/SVG/DXF（PDF/SVG 需 GUI；headless 返回 GUI_REQUIRED） |
| `drawing_inspect` | 返回页面、视图、比例、尺寸、输出文件与最后导出信息 |
| `drawing_analyze` | Phase 12–20：分析 DXF/SVG/PDF/位图；支持 page/clip/color/width、pixels_per_mm、mode、min_area；不写入 FreeCAD |
| `drawing_import` | Phase 12–20：DXF/SVG/PDF/位图剪影/线稿 → 可参数化 Body；多轮廓、逐轮廓高度、过滤、dry_run |

工具 description 已写明输入、前置条件、返回结构、典型失败模式；公共输入不含裸 Face/Edge 索引。
Phase 3 默认 placement-first；`backend=native` 支持 fixed/plane_coincident（offset=0、至少一个
grounded part、两边有 face subelement），失败不静默回退。
Phase 4 的尺寸标注是 best-effort，始终报告 `partial` 覆盖，不伪造“完整出图”。
Phase 6 的 `model_modify` 保留 Body Name/Placement，便于装配/出图引用继续有效；重建在 FreeCAD
构建阶段失败时不是事务性的。

## 3. MCP Resources

| URI | 内容 |
|---|---|
| `docs://architecture-prompt` | 架构规格 |
| `docs://bridge-contract` | bridge 契约 |
| `schema://feature` | `FeatureSpec` Schema（Phase 2 已实现） |
| `schema://assembly` | `AssemblySpec` Schema（Phase 3 已实现） |
| `schema://drawing` | `DrawingSpec` Schema（Phase 4 已实现） |
| `docs://error-codes` | 错误码 → 修复指南（`docs/ERRORS.md`） |
| `examples://readme` | 三条建模/装配/出图 + 增量修改示例 |
| `examples://specs` | 示例 JSON 规格（plate/riser/assembly/drawing/drawing_explicit/bushing/boolean_fuse/loft/plate_two_holes） |

## 3.1 MCP Prompts

| Prompt | 参数 | 用途 |
|---|---|---|
| `model_plate` | `length, width, height, hole_diameter` | 生成带中心孔的板 |
| `modify_part` | `object, change` | 把自然语言改动翻译成 `model_modify` patch |
| `assembly_bracket` | `base, top, backend` | 固定/平面装配（native 或 placement） |
| `drawing_part` | `source, template, format` | 三视图 + ISO 比例 + PDF/SVG/DXF |
| `natural_language_demo` | — | 建模→修改→装配→出图完整演练 |

客户端支持 MCP Prompts 时会直接显示这些模板；也可先读 `examples://readme`、`schema://*` 与
`docs://error-codes` 再调用工具。

## 4. 快速开始（Windows，headless 默认）

### 4.1 安装 MCP Server

```powershell
cd D:\cline桌面端\FreeCAD-AI-MCP-Server
.\scripts\setup.ps1
```

`setup.ps1` 创建 `.venv`、安装 `.[dev]` 并运行 pytest；加 `-InstallBridge` 可同时把 GUI addon
安装到 `%APPDATA%\FreeCAD\Mod`。等价的底层命令：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

发布包安装（wheel，含打包后的 schema/Resources；也可直接从
[GitHub Releases](https://github.com/niko1major666/FreeCAD-AI-MCP-Server/releases) 下载 v0.4.0 资产）：

```powershell
.\scripts\build_release.ps1 -Verify
.\.venv\Scripts\python.exe -m pip install --force-reinstall dist\freecad_ai_mcp-0.4.0-py3-none-any.whl
```

### 4.2 启动 headless bridge

```powershell
.\scripts\start.ps1
# 或打开样例文档：
.\scripts\start.ps1 -Open D:\models\sample.FCStd
```

底层命令是 `freecadcmd bridge\headless_bridge.py`。状态文件写入
`%APPDATA%\FreeCAD\FreeCADMCPBridge\bridge.json`（包含 host/port/token/backend）。

### 4.3 在 Cline 中配置

编辑 `C:\Users\<你>\.cline\data\settings\cline_mcp_settings.json`：

```json
{
  "mcpServers": {
    "freecad-ai": {
      "type": "stdio",
      "command": "D:\\cline桌面端\\FreeCAD-AI-MCP-Server\\.venv\\Scripts\\python.exe",
      "args": ["-m", "freecad_ai_mcp"],
      "disabled": false,
      "autoApprove": []
    }
  }
}
```

重载 MCP 连接后调用 `bridge_ping` / `document_list`。

### 4.4 GUI 模式（PDF/SVG 出图）

直接启动仓库内的 GUI bridge（无需安装 addon）：

```powershell
.\scripts\start_gui.ps1
```

或安装 addon 后从 FreeCAD 工作台启动：

```powershell
.\scripts\setup.ps1 -InstallBridge
# 重启 FreeCAD → 选择 FreeCAD MCP 工作台 → Start MCP Bridge
```

状态文件中的 `backend` 会是 `gui`；MCP server 不需要改配置，只需重新读取状态文件（或调用
`bridge_ping` 触发重连）。PDF/SVG 导出必须使用 GUI backend；headless 返回 `GUI_REQUIRED`。

### 4.5 自然语言示例

`examples/README.md` 提供三条完整示例（建模带孔板、装配立板、A4 三视图 PDF）及自然语言 →
工具映射；JSON 规格在 `examples/specs/`，并由 `tests/test_examples.py` 持续校验。

### 4.6 发布构建

```powershell
.\scripts\build_release.ps1 -Verify
```

生成 `dist\freecad_ai_mcp-0.4.0-py3-none-any.whl` 与 `.tar.gz`，并在干净 venv 安装 wheel、
验证打包的 `resources_data`。CI 在 Python 3.11/3.12/3.13 上跑测试，并有独立 build job。
详见 `docs/RELEASING.md`。

### 4.7 重新生成真实 GUI 录屏

真实 GUI GIF 使用 **FreeCAD 窗口实时截帧**，不是合成动画。要求交互式 Windows 桌面、FreeCAD
1.0 默认安装路径 `D:\freecad\bin\freecad.exe`，以及 2560×1600 桌面；录制时 FreeCAD 需最大化且不要遮挡：

```powershell
# 终端 1：带 demo.view/demo.frame 的 GUI bridge（仅开发录制用，不进入 MCP 工具面）
D:\freecad\bin\freecad.exe scripts\dev\gui_demo_bridge.py

# 终端 2：自动建板、切视图、真实鼠标滚轮、model_modify，并生成 GIF
.\.venv\Scripts\python.exe scripts\dev\record_freecad_gui_demo.py
```

输出：

- `docs/assets/quickstart-gui.gif`：1200×750、97 帧、约 15.5 s、约 1.3 MB
- `docs/assets/quickstart-gui.png`：修改完成后的海报帧

脚本只对真实窗口帧做裁剪/缩放、字幕和 GIF 量化；若分辨率不同，调整
`CAPTURE_BOX`（默认 `(0, 0, 2280, 1425)`）。`pyproject.toml` 的 dev extra 已包含 Pillow。

### 4.8 DXF / SVG / PDF / 位图·线稿图纸导入（Phase 12–21）

安装可选依赖：

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dxf]"
# SVG / PDF：
.\.venv\Scripts\python.exe -m pip install -e ".[vector]"
# 位图剪影：
.\.venv\Scripts\python.exe -m pip install -e ".[image]"
```

先分析，不写 FreeCAD：

```text
drawing_analyze(path="D:\\...\\examples\\dxf\\plate_with_holes.dxf")
drawing_analyze(path="D:\\...\\examples\\svg\\plate_with_hole.svg")
drawing_analyze(path="D:\\...\\drawing.pdf", page=1, color="000000", min_width=0.5)
drawing_analyze(path="D:\\...\\scan.png", pixels_per_mm=10, threshold=200)
drawing_analyze(path="D:\\...\\line.png", pixels_per_mm=10, mode="line", gap_close=6)
```

干跑并检查生成的 FeatureSpec：

```text
drawing_import(
  path="D:\\...\\examples\\dxf\\plate_with_holes.dxf",
  height=10,
  profiles="all",
  heights=None,            # 可选：按 profiles[] 顺序指定 [10, 5, ...]
  dry_run=true
)
```

确认后正式导入：

```text
drawing_import(path="D:\\...\\examples\\dxf\\plate_with_holes.dxf", height=10)
```

`profiles="all"` 会为每个独立外轮廓创建一个 Body（`_01`、`_02` 后缀）；`profiles="first"`
只取第一个。`heights=[...]` 可为每个 profile 指定独立厚度；不传时使用统一 `height`。
当前支持 DXF、SVG、矢量 PDF、位图剪影/线稿单视图、多个独立外轮廓；SVG/PDF Bezier 会折线化；
位图必须提供 `pixels_per_mm`；`mode="line"` 处理白底黑线，`gap_close` 修复断线（过大可能填孔），
但仍不识别尺寸/OCR。

PDF 可用 `color`（6 位 hex）、`min_width`/`max_width` 过滤图框/尺寸线；
`clip=[xmin,ymin,xmax,ymax]`（mm）只导入框内完整 drawing；SVG 可用 `layer`
按 path id 选取外轮廓。过滤后没有匹配几何会返回结构化错误，建议先 `dry_run`。
完整契约和错误码见 `docs/drawing_import.md` / `docs://drawing-import`。

## 5. 验收

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase1.py
```

脚本会：

1. 用 `freecadcmd` 生成 `Phase1Sample.FCStd`（Box + MountHole）；
2. 以环境变量启动 headless bridge（独立 state dir）；
3. 作为**真实 MCP stdio 客户端**完成 `initialize → tools/list → tools/call → resources/list → resources/read`；
4. 断言 Phase 1 工具子集、5 个 Resources、FreeCAD 1.0、文档存在、Box/MountHole 有效；
5. 停止 bridge。

预期最后一行：`PHASE1_ACCEPTANCE_OK`。

Phase 2：

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase2.py
```

用真实 MCP stdio 客户端 + headless bridge 编译 100×60×12 板 + 中心 Ø8.5 通孔，`model_inspect` 校验有效 B-Rep；预期最后一行 `PHASE_2_ACCEPTANCE_OK`。详见 `docs/PHASE_2_REPORT.md`。

Phase 3：

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase3.py
```

用 `model_create` 生成两个 prismatic 零件，再通过 `assembly_create`（fixed mate）、`assembly_inspect`、
`assembly_solve`、`assembly_add_joint`（plane_coincident offset=5）与 `assembly_list` 验证 placement
装配；同时覆盖非法选择器与 native offset 拒绝路径。预期最后一行 `PHASE_3_ACCEPTANCE_OK`。
详见 `docs/PHASE_3_REPORT.md`。

Phase 3.5（原生 Assembly joint）：

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase3_native.py
```

创建两个零件并以 `backend=native` 装配；断言 Riser 从 z=0 移动到板顶 z=10、GroundedJoint/Fixed joint
存在、`AssemblyObject.solve()` 返回 0。预期最后一行 `PHASE_3_5_ACCEPTANCE_OK`。
详见 `docs/PHASE_3_5_REPORT.md`。

Phase 4：

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase4.py
```

先用 headless bridge 验证页面/视图创建、DXF 导出与 PDF/SVG 的 `GUI_REQUIRED`，再用
`freecad.exe` + `QT_QPA_PLATFORM=offscreen` 的 GUI bridge 验证真实视图投影、尺寸标注与
PDF/SVG/DXF 文件；预期最后一行 `PHASE_4_ACCEPTANCE_OK`。详见 `docs/PHASE_4_REPORT.md`。

Phase 6：

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase6.py
```

对 100×60×12 板执行 `model_modify`（height=20、hole_diameter=12），再用 `model_create(reuse=true)`
验证 Body 身份保持、bbox/体积更新；同时创建第二个 Body 并修改它。预期最后一行
`PHASE_6_ACCEPTANCE_OK`。详见 `docs/PHASE_6_REPORT.md`。

Phase 7：

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase7.py
```

创建 revolved 轴套（体积 ≈5026.55 mm³）以及两个 block 的 fuse/common/cut 布尔结果
（8000/1000/7000 mm³），并覆盖未知 boolean source 与跨轴 revolved 负路径。预期最后一行
`PHASE_7_ACCEPTANCE_OK`。详见 `docs/PHASE_7_REPORT.md`。

Phase 8（可用性）：

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase8.py
```

无需 FreeCAD，仅通过真实 MCP stdio 验证 5 个 Prompts、`docs://error-codes`、
`examples://readme` 与 `examples://specs`。预期最后一行 `PHASE_8_USABILITY_OK`。
详见 `docs/PHASE_8_REPORT.md`。

Phase 9（建模深度）：

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase9.py
```

验证 lofted 过渡体（体积 18666.67）、双孔板 `model_modify` 同步两孔、以及
`fuse -> cut` 链式 boolean（最终体积 7875），并覆盖混合平面/前向引用负路径。预期最后一行
`PHASE_9_ACCEPTANCE_OK`。详见 `docs/PHASE_9_REPORT.md`。

Phase 10（出图深度）：

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase10.py
```

GUI/offscreen bridge 下对双孔板施加 front length/width + top diameter 尺寸，导出 PDF
（约 259 KB）；再创建 A4 portrait 第二页并导出 DXF，`drawing_inspect` 返回两页。预期最后一行
`PHASE_10_ACCEPTANCE_OK`。详见 `docs/PHASE_10_REPORT.md`。

Phase 12（DXF 图纸导入）：

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase12.py
```

创建 100×60 mm 外轮廓 + 两个 Ø10 孔，走 `drawing_analyze → drawing_import → model_inspect`，
验证体积 58429.203673 mm³，再 `model_modify(height=20)` 验证可参数化；开口轮廓走
`DXF_OPEN_PROFILE`。预期最后一行 `PHASE_12_ACCEPTANCE_OK`。详见 `docs/PHASE_12_REPORT.md`。

Phase 13（DXF 多外轮廓 / 多 Body）：

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase13.py
```

同一张 DXF 中 100×60 板 + Ø10 孔、40×20 小件 + Ø6 孔；`drawing_import(profiles="all")`
生成两个 Body，体积分别为 59214.601837 / 7717.256661 mm³；`profiles="first"` 保持单 Body
兼容；`heights=[10,5]` 验证逐轮廓高度（第二个体积 3858.628330 mm³）。预期最后一行
`PHASE_13_ACCEPTANCE_OK`，并输出 `PHASE_14_HEIGHTS_OK`。详见 `docs/PHASE_13_REPORT.md` /
`docs/PHASE_14_REPORT.md`。



Phase 15（SVG 矢量图纸）：

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase15.py
```

`examples/svg/plate_with_hole.svg` 经 `drawing_analyze → drawing_import` 生成 100×60×10 板 +
Ø10 孔，体积 59214.601837 mm³；PDF 明确返回 `PDF_IMPORT_NOT_IMPLEMENTED`。预期最后一行
`PHASE_15_ACCEPTANCE_OK`。详见 `docs/PHASE_15_REPORT.md`。


Phase 16（PDF 矢量图纸）：

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase16.py
```

100×60 mm 矢量 PDF + Ø10 孔，`drawing_import` 生成 59214.601837 mm³ 的 Body；扫描件
返回 `PDF_NO_VECTOR_GEOMETRY`。预期最后一行 `PHASE_16_ACCEPTANCE_OK`。详见
`docs/PHASE_16_REPORT.md`。


Phase 19（位图剪影）：

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase19.py
```

120×80 px 位图 + 10 px/mm，生成 10×6×10 mm 实体（带孔），输出
`PHASE_19_ACCEPTANCE_OK`；线稿/OCR 不在本阶段范围。详见 `docs/PHASE_19_REPORT.md`。


Phase 20（位图线稿）：

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase20.py
```

白底 2px 黑框 + 2px 圆孔，`mode="line"`、10 px/mm → 10×6×10 mm 带孔实体，
输出 `PHASE_20_ACCEPTANCE_OK`。仍不含 OCR/尺寸识别；详见 `docs/PHASE_20_REPORT.md`。


Phase 21（线稿断线修复）：

```powershell
.\.venv\Scripts\python.exe scripts\acceptance_phase21.py
```

12 px 缺口白底线稿，`mode="line", gap_close=6` 恢复外框 + 孔，输出
`PHASE_21_ACCEPTANCE_OK`。过大 `gap_close` 会填孔；详见 `docs/PHASE_21_REPORT.md`。


Release（wheel/sdist）：

```powershell
.\scripts\build_release.ps1 -Verify
```

预期最后一行 `RELEASE_VERIFY_OK 0.4.0`；artifacts 在 `dist/`。详见 `docs/RELEASING.md`。

全链路审计：

```powershell
.\scripts\acceptance_all.ps1
```

串行运行 Phase 1/2/3/3.5/4/6/7/8/9/10 的 acceptance，预期最后一行 `ALL_ACCEPTANCE_OK`；
详见 `docs/FINAL_AUDIT.md`。

## 6. 仓库结构

```text
src/freecad_ai_mcp/       MCP server（stdio）+ 桥接客户端 + 只读工具 + Resources
bridge/FreeCADMCPBridge/  FreeCAD 侧 bridge（GUI addon + 共享操作）
bridge/headless_bridge.py headless 入口（freecadcmd）
docs/                     规格、差距分析、Phase 计划/报告、schema、bridge 契约
examples/                 自然语言示例与可校验的 JSON 规格
tests/                    pytest（协议/配置/工具转发/编译器/示例）
scripts/                  安装、headless/GUI 启动、Phase 1–4 验收
prototype/                规格之前的原型（仅参考，不是交付物）
```

## 7. 路线图

| Phase | 内容 | 状态 |
|---|---|---|
| 1 | 桥接 + 只读 | 已完成 |
| 2 | `FeatureSpec` + 编译器（prismatic） | 已完成 |
| 3 | `AssemblySpec` + 原生 Assembly joint / placement fallback | 已完成（placement + native fixed/plane） |
| 3.5 | 原生 Assembly `setJointConnectors` + movement assertion | 已完成 |
| 4 | `DrawingSpec` + TechDraw + ISO 比例 + PDF | 已完成（尺寸 partial；PDF/SVG 需 GUI） |
| 5 | 打包、示例、一条命令启动 | 已完成 |
| 6 | `model_modify` + PartDesign Body 复用 | 已完成 |
| 7 | `FeatureSpec` revolved + boolean（fuse/common/cut） | 已完成 |
| 8 | Prompts / Resources / 错误码 / 可用性 | 已完成 |
| 9 | lofted / 多孔 / 链式 boolean | 已完成 |
| 10 | 显式尺寸（线性/孔径）+ 多页出图 | 已完成 |
| 11 | 发布工程：wheel/sdist、v0.2.0、CI 矩阵 | 已完成 |
| 12 | DXF 图纸导入：闭合轮廓 → 参数化 2.5D Body | 已完成（v0.3.0，单视图） |
| 13 | DXF 多外轮廓 / 多 Body | 已完成（单视图） |
| 14 | 逐轮廓独立拉伸高度 | 已完成（`heights=[...]`） |
| 15 | SVG 矢量图纸导入 | 已完成（单视图） |
| 16 | PDF 矢量图纸导入 | 已完成（单页矢量） |
| 17 | PDF/SVG 颜色/线宽/id 过滤 | 已完成 |
| 18 | PDF 裁剪区域 | 已完成 |
| 19 | 位图剪影导入 | 已完成（非线稿/OCR） |
| 20 | 位图线稿模式 | 已完成（无 OCR/尺寸识别） |
| 21 | 线稿断线修复 | 已完成（`gap_close`） |
| Final | 最终全链路审计（acceptance + wheel） | 已完成 |

## 8. 本机探测结论

- FreeCAD `1.0.0`（Rev 39109）。
- `Assembly` 模块可用；`Assembly::AssemblyObject`、`Assembly::JointGroup` 可创建。
- `GroundedJoint / PlaneCoincident / Axial` 不是可直接 `addObject` 的类型；原生 joint 是 `JointGroup` 内的 `App::FeaturePython`，通过 `JointObject.Joint` 设置 `JointType`。Phase 3 会按真实 API 映射，不假设同名类型。
- 本机 TechDraw/PDF：headless 可创建页面/对象并导出 DXF，但视图投影为 0 边且无 TechDrawGui；
  offscreen GUI（`freecad.exe` + `QT_QPA_PLATFORM=offscreen`）可投影视图并导出 PDF/SVG。

## 9. 多 Agent 协作

`scripts/dev/qwen_review.py` 使用本机 Cline 配置的 `alibaba-cn / qwen4-max / xhigh` 对架构与 Phase 计划做独立评审；评审结果写入 `docs/QWEN_REVIEW_*.md`。API key 只在运行时读取，不打印、不提交。

## 10. 原型说明

`prototype/` 是在收到架构规格之前完成的 MVP（45 个低层工具）。它不参与安装与测试，只作为桥接/FreeCAD API 的参考资产。

## License

MIT © 2026 niko1major666
