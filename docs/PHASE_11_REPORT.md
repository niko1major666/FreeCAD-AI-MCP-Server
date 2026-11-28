# Phase 11 Report — 发布工程 0.2.0

## 1. 结论

Phase 11 完成：版本提升为 **0.2.0**，提供 wheel/sdist 构建、MIT LICENSE、CHANGELOG、
Python 3.11/3.12/3.13 CI 矩阵与独立 build job，并在干净 venv 中安装 wheel 验证打包资源。

- 测试：`python -m pytest` → **232 passed**
- 构建：`python -m build` 成功
  - wheel 108,124 bytes
  - sdist 109,998 bytes
- 干净安装验证：`RELEASE_VERIFY_OK 0.2.0`
- CI：matrix + build job（待本次 push 结果）

## 2. 发布配置

| 项 | 内容 |
|---|---|
| 版本 | `pyproject.toml` / `__init__.py` → 0.2.0 |
| License | MIT（`LICENSE`） |
| 变更日志 | `CHANGELOG.md`（Phase 1–10 摘要 + 限制） |
| 构建 | `.\scripts\build_release.ps1 [-Verify]` |
| 产物 | `dist/freecad_ai_mcp-0.2.0-py3-none-any.whl`、`.tar.gz` |
| 打包资源 | `resources_data/*.md`、`*.json`（schemas/bridge/error/examples） |
| 入口 | `freecad-ai-mcp = freecad_ai_mcp.__main__:main` |

## 3. CI

`.github/workflows/ci.yml`：

- `test`：Windows + Python 3.11/3.12/3.13，`pip install -e ".[dev]"` + `pytest -q`。
- `build`：Python 3.12，`python -m build`，安装 wheel，并断言
  `feature_spec.json` / `drawing_spec.json` / `examples_specs.json` 在 wheel 内。

## 4. 干净安装验证

`scripts/build_release.ps1 -Verify`：

1. 删除旧 `dist/`；
2. `python -m build`；
3. 创建临时 venv；
4. 安装 wheel；
5. 从临时 cwd 读取打包资源；
6. 输出 `RELEASE_VERIFY_OK 0.2.0`。

说明：FreeCAD bridge 不包含在 wheel 内；用户仍需 `scripts/start.ps1` 或 GUI addon。
wheel 只包含 MCP server 与声明式资源，避免把 FreeCAD Python 库打进包。

## 5. 已知限制

- 仅在 Windows + FreeCAD 1.0 环境验证；Linux/macOS 未纳入 CI。
- 未上传 PyPI，未做代码签名；`dist/` 不提交 Git。
- Wheel 不含 `bridge/`、`scripts/`、`examples/` 的原始文件（bridge 通过仓库/安装脚本部署）。
- PDF/SVG 需要 GUI FreeCAD；wheel 安装本身不改变该限制。

## 6. 下一步

1. 最终全链路审计：所有 acceptance + 干净环境 + 文档一致性。
2. 可选：PyPI 发布、Linux/macOS 矩阵、原生 axial/distance、尺寸链。
