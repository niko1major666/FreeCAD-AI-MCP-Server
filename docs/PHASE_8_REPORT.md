# Phase 8 Report — 可用性（Prompts / Resources / 错误指南）

## 1. 结论

Phase 8 完成：MCP Server 现在提供 5 个自然语言 Prompt、错误码 Resource、示例 Resource，
并通过真实 MCP stdio 验证。客户端可以不靠猜字段，从 Prompt/Resource 进入建模→修改→装配→出图流程。

- 测试：`python -m pytest` → **218 passed**
- 可用性验收：`scripts/acceptance_phase8.py` → `PHASE_8_USABILITY_OK`（无需 FreeCAD）
- 文档：`docs/ERRORS.md`、`examples/README.md`、`docs/PHASE_8_REPORT.md`

## 2. MCP Prompts

| Prompt | 参数 | 内容 |
|---|---|---|
| `model_plate` | length/width/height/hole_diameter | 生成带中心通孔的板，要求先读 `schema://feature`，再 `model_create`/`model_inspect` |
| `modify_part` | object/change | 读取 `feature_spec`，把高度/长宽/孔径等翻译为 `model_modify` patch |
| `assembly_bracket` | base/top/backend | fixed/plane 装配；native 约束（grounded、offset=0、face）与失败不回退 |
| `drawing_part` | source/template/format | 三视图、ISO 比例、部分尺寸；说明 `GUI_REQUIRED` 与 partial |
| `natural_language_demo` | — | 引导完成建模→修改→装配→出图全流程 |

Prompt 不包含裸 Face/Edge 索引；需要时让客户端读 `schema://*` 或 `examples://readme`。

## 3. Resources

| URI | 内容 |
|---|---|
| `docs://error-codes` | 错误码 → 修复（连接/建模/装配/出图） |
| `examples://readme` | 自然语言示例与工具调用序列 |
| `examples://specs` | 合并后的 JSON 示例（plate/riser/assembly/drawing/bushing/boolean_fuse） |
| `schema://*` | FeatureSpec / AssemblySpec / DrawingSpec |
| `docs://bridge-contract` | wire 协议与错误码 |

`src/freecad_ai_mcp/prompts.py` 注册 Prompts；`resources.py` 增加指南 Resource 与示例规格聚合。
`docs/ERRORS.md` 按域列出 `CONNECTION_FAILED`、`SCHEMA_INVALID`、`ASSEMBLY_NATIVE_*`、
`DRAWING_*`、`GUI_REQUIRED`、`PATCH_*` 等的可操作修复。

## 4. 验收

```powershell
.\\.venv\\Scripts\\python.exe -m pytest
.\\.venv\\Scripts\\python.exe scripts\\acceptance_phase8.py
```

`acceptance_phase8.py` 启动真实 MCP stdio（不需要 bridge），断言：

- `tools/list` 包含建模/修改/装配/出图工具；
- `prompts/list` 含 5 个 Prompt，`get_prompt(model_plate, 120/80/15/10)` 渲染出 schema 引用与参数；
- `drawing_part` 文本包含 `GUI_REQUIRED`；
- `resources/list` 含 `docs://error-codes`、`examples://readme`、`examples://specs`；
- 读取错误指南包含 `GUI_REQUIRED`，示例 specs 可解析为 JSON 且含 plate/assembly/drawing/bushing。

## 5. 已知限制

- MCP Prompts 是客户端模板；是否展示取决于客户端实现，不影响工具调用。
- 错误指南是文档/Resource，不是自动修复逻辑；复杂错误仍需 Agent 按 suggestion 调整。
- `examples://specs` 在仓库运行时读取 `examples/specs/`，安装包使用打包的聚合 JSON。
- PDF/SVG 仍需要 GUI bridge；headless 只输出 DXF 并明确 warning。

## 6. 下一步（建议）

1. 发布工程：wheel/sdist、CI 矩阵、版本化与安装器。
2. 出图深度：孔径/半径/链式/显式尺寸、多图纸。
3. 建模深度：lofted、多轮廓/多孔、链式布尔。
