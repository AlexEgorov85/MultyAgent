"""CLI-запуск Report-агента с Inspector.

Пример:
    .venv\\Scripts\\python.exe scripts\\run_report.py ^
        --question "Сформируй раздел акта по AUD-2026-MORTGAGE-03"
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import db_runtime  # noqa: E402
from src.acl import make_acl_message  # noqa: E402
from src.graph.report_graph import build_report_graph  # noqa: E402
from src.llm import LLMError, OpenAILLM  # noqa: E402


def main() -> int:
    """Запускает CLI-сценарий."""
    parser = argparse.ArgumentParser(description="Запуск Report-агента")
    parser.add_argument("--question", required=True)
    parser.add_argument("--auditor-id", default="AUD-001")
    parser.add_argument("--conversation-id", default="conv-report-cli-001")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()

    try:
        llm = OpenAILLM()
    except LLMError as exc:
        print(f"[error] {exc}. Задайте OPENAI_API_KEY.", file=sys.stderr)
        return 2

    request = make_acl_message(
        performative="request",
        sender="orchestrator",
        receiver="report_agent",
        content={"question": args.question, "auditor_id": args.auditor_id},
        conversation_id=args.conversation_id,
    )

    server = db_runtime.start_server()
    try:
        graph = build_report_graph(server, llm)
        result = graph.invoke({"acl_request": request.model_dump()})
    finally:
        server.cleanup()

    response = result.get("acl_response", {})
    content = response.get("content", {})
    print(f"\nperformative: {response.get('performative')}")
    print(content.get("draft", result.get("error", "")))
    if content.get("citations"):
        print("\ncitations:", ", ".join(content["citations"]))
    if content.get("metrics"):
        print("metrics:", content["metrics"])

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(
            json.dumps(result, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        print(f"JSON: {args.json}")
    return 0 if result.get("status") == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
