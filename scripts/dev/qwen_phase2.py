"""Qwen4-Max Phase 2 design review + selector-parser draft.

Writes the full response to docs/qwen/PHASE2_DESIGN.md and prints only a
short summary, so the main agent's context stays small.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROVIDERS = Path.home() / ".cline" / "data" / "settings" / "providers.json"
OUT = ROOT / "docs" / "qwen" / "PHASE2_DESIGN.md"
BASE_URL = os.environ.get("QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
MODEL = os.environ.get("QWEN_MODEL", "qwen4-max")
EFFORT = os.environ.get("QWEN_REASONING_EFFORT", "xhigh")


def load_key() -> str:
    key = os.environ.get("QWEN_API_KEY")
    if key:
        return key
    data = json.loads(PROVIDERS.read_text(encoding="utf-8"))
    return data["providers"]["alibaba-cn"]["settings"]["apiKey"]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def main() -> None:
    spec = read("docs/ARCHITECTURE_PROMPT.md")
    schema = read("docs/schemas/feature_spec.md")
    phase1 = read("docs/PHASE_1_REPORT.md")
    progress = read("docs/PROGRESS.md")
    taskbook = read("docs/taskbooks/phase2.md")

    system = (
        "You are the independent Phase 2 design reviewer and draft author for a FreeCAD MCP server. "
        "Be concrete, respect the phase boundaries, and do not expand into Phase 3/4. "
        "The main implementation agent will read your full response from a file."
    )
    user = f"""请为 Phase 2 做设计评审，并给出可直接落地的设计草案。

约束：
- 只做 FeatureSpec + prismatic 编译器（pad/pocket/可选 fillet/chamfer）+ model_create/model_inspect/model_list。
- 不做 assembly/drawing/script_execute；不做 GUI 自动化；公共输入不得出现裸 Face/Edge 索引。
- 现有 Phase 1 的只读契约、统一信封、Resources、headless 验收不能回归。

请输出：
1. 设计评审：列出 Phase 2 计划/FeatureSpec 中最高风险的 5 个问题，尤其是 `sketches` 扩展、语义选择器语法、几何校验、PartDesign 构建、model_modify 是否应纳入。
2. 推荐模块结构与编译流水线（文件级别即可）。
3. 语义选择器语法与一个纯 Python 解析器骨架（不 import FreeCAD），放在一个 ```python 代码块中；附 8–12 个边界测试用例。
4. 100×60×12 板 + 中心 Ø8.5 通孔的完整 FeatureSpec 示例，以及 model_create/model_inspect 的期望返回字段。
5. 需要主 Agent 停下来询问用户的关键分叉（如果有）；否则写“无”。

不要贴大段 FreeCAD API 代码；重点是接口、校验顺序、测试与风险。

===== 规格 =====
{spec}

===== FeatureSpec Schema =====
{schema}

===== Phase 1 Report =====
{phase1}

===== Progress =====
{progress}

===== Phase 2 Taskbook =====
{taskbook}
"""

    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "max_tokens": 48000,
        "temperature": 0.2,
        "reasoning_effort": EFFORT,
    }
    request = urllib.request.Request(
        f"{BASE_URL.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {load_key()}", "Content-Type": "application/json"},
        method="POST",
    )
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=900) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        OUT.write_text(f"# Qwen Phase 2 设计评审失败\n\nHTTP {exc.code}\n", encoding="utf-8")
        print("HTTP_ERROR", exc.code)
        return
    except Exception as exc:
        OUT.write_text(f"# Qwen Phase 2 设计评审失败\n\n{exc!r}\n", encoding="utf-8")
        print("ERROR", repr(exc))
        return

    message = data["choices"][0]["message"]
    content = message.get("content") or ""
    reasoning = message.get("reasoning_content") or ""
    usage = data.get("usage") or {}
    elapsed = time.time() - started
    OUT.write_text(
        "\n".join(
            [
                "# Qwen4-Max 设计评审 — Phase 2",
                "",
                f"- 模型：`{data.get('model', MODEL)}`",
                f"- 推理强度：`{EFFORT}`",
                f"- 用时：{elapsed:.1f}s",
                f"- usage：`{json.dumps(usage, ensure_ascii=False)}`",
                "",
                "## 评审",
                "",
                content,
                "",
                "## 推理摘要（前 1000 字）",
                "",
                "```text",
                reasoning[:1000],
                "```",
                "",
            ]
        ),
        encoding="utf-8",
    )
    print("QWEN_PHASE2_OK")
    print("model", data.get("model"), "elapsed", round(elapsed, 1), "usage", usage)
    print("content_chars", len(content), "reasoning_chars", len(reasoning))
    try:
        print(content[:1200])
    except Exception:
        pass


if __name__ == "__main__":
    main()
