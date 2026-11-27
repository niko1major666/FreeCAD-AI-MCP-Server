"""Call Qwen4-Max (DashScope) as an independent architecture reviewer.

The API key is read from the local Cline provider config or from
QWEN_API_KEY. It is never printed. Output is written as UTF-8 to
docs/QWEN_REVIEW_PHASE1_PLAN.md.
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
OUT = ROOT / "docs" / "QWEN_REVIEW_PHASE1_PLAN.md"

BASE_URL = os.environ.get("QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
MODEL = os.environ.get("QWEN_MODEL", "qwen4-max")
EFFORT = os.environ.get("QWEN_REASONING_EFFORT", "xhigh")


def load_key() -> str:
    key = os.environ.get("QWEN_API_KEY")
    if key:
        return key
    data = json.loads(PROVIDERS.read_text(encoding="utf-8"))
    return data["providers"]["alibaba-cn"]["settings"]["apiKey"]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def main() -> None:
    spec = read(ROOT / "docs" / "ARCHITECTURE_PROMPT.md")
    gap = read(ROOT / "docs" / "PHASE_0_GAP_ANALYSIS.md")
    plan = read(ROOT / "docs" / "PHASE_1_PLAN.md")

    system = (
        "You are the independent architecture reviewer for a FreeCAD MCP server project. "
        "Review the Phase 1 plan strictly against the specification. "
        "Be concrete, flag conflicts, and do not write code."
    )
    user = f"""请评审下面的 Phase 1 计划。

任务：
1. 列出 Phase 1 计划中与规格冲突或风险最高的 5 个点。
2. 列出在 Phase 1 验收前必须补齐的遗漏要求。
3. 对文件结构、bridge 契约、MCP 工具契约给出具体修正建议。
4. 指出差距分析中可能错误或遗漏的地方。

请用中文回答，尽量具体，不要写代码。

===== 规格 =====
{spec}

===== 差距分析 =====
{gap}

===== Phase 1 计划 =====
{plan}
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
        headers={
            "Authorization": f"Bearer {load_key()}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        OUT.write_text(f"# Qwen 评审失败\n\nHTTP {exc.code}\n\n```\n{body}\n```\n", encoding="utf-8")
        print("HTTP_ERROR", exc.code)
        return
    except Exception as exc:
        OUT.write_text(f"# Qwen 评审失败\n\n{exc!r}\n", encoding="utf-8")
        print("ERROR", repr(exc))
        return

    message = data["choices"][0]["message"]
    content = message.get("content") or ""
    reasoning = message.get("reasoning_content") or ""
    usage = data.get("usage") or {}
    elapsed = time.time() - started

    body = [
        "# Qwen4-Max 独立评审 — Phase 1 计划",
        "",
        f"- 模型：`{data.get('model', MODEL)}`",
        f"- 推理强度：`{EFFORT}`",
        f"- 用时：{elapsed:.1f}s",
        f"- usage：`{json.dumps(usage, ensure_ascii=False)}`",
        "",
        "## 评审结论",
        "",
        content,
        "",
        "## 推理摘要（前 1500 字）",
        "",
        "```text",
        reasoning[:1500],
        "```",
        "",
    ]
    OUT.write_text("\n".join(body), encoding="utf-8")
    print("QWEN_REVIEW_OK")
    print("model", data.get("model"), "elapsed", round(elapsed, 1), "usage", usage)
    print("content_chars", len(content), "reasoning_chars", len(reasoning))
    try:
        print(content[:800])
    except Exception:
        pass


if __name__ == "__main__":
    main()
