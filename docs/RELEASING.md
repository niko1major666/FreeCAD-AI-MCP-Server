# 发布指南

## 1. 版本

- `pyproject.toml`：`version = "0.4.0"`
- `src/freecad_ai_mcp/__init__.py`：`__version__ = "0.4.0"`、`__phase__ = 21`
- `CHANGELOG.md` 记录变更。

版本采用 SemVer；在 1.0 前仍可能调整 API/CLI。

## 2. 构建

```powershell
.\scripts\build_release.ps1          # build only
.\scripts\build_release.ps1 -Verify  # build + clean venv wheel install/resource check
```

产物：

```text
dist\freecad_ai_mcp-0.4.0-py3-none-any.whl
dist\freecad_ai_mcp-0.4.0.tar.gz
```

`-Verify` 会创建临时 venv、安装 wheel，并从临时 cwd 读取打包的
`resources_data/{feature,assembly,drawing}_spec.json`、`examples_specs.json`、`error_codes.md`，
最后输出 `RELEASE_VERIFY_OK 0.4.0`。

`dist/`、`build/` 已在 `.gitignore`，不提交二进制产物。

## 3. CI

`.github/workflows/ci.yml`：

- `test`：Windows + Python 3.11/3.12/3.13 矩阵，执行 `pip install -e ".[dev]"` + `pytest -q`。
- `build`：Python 3.12，`python -m build`，安装 wheel 并断言 `resources_data` 已打包。

## 4. 手工安装 wheel

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install dist\freecad_ai_mcp-0.4.0-py3-none-any.whl
```

MCP 客户端配置仍使用：

```json
{
  "command": "D:\\cline桌面端\\FreeCAD-AI-MCP-Server\\.venv\\Scripts\\python.exe",
  "args": ["-m", "freecad_ai_mcp"]
}
```

FreeCAD bridge 不在 wheel 内；用 `.\scripts\start.ps1`（headless）或
`.\scripts\start_gui.ps1` / `setup.ps1 -InstallBridge`（GUI addon）。

## 5. 发布前检查

1. `python -m pytest -q` → 全绿。
2. `.\scripts\build_release.ps1 -Verify` → `RELEASE_VERIFY_OK`。
3. CI `test` 矩阵与 `build` job 全绿。
4. 更新 `CHANGELOG.md`、README phase/roadmap、`docs/PROGRESS.md`。
5. 确认 `dist/`、bridge state/token、`*.FCStd` 未被提交。

## 6. 未发布的后续

- PyPI 发布（`twine upload dist/*`）与代码签名尚未执行。
- 暂无 Linux/macOS CI；当前以 Windows + FreeCAD 1.0 为主要环境。
