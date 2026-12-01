"""Презентационный узел: превращает сырые ответы агентов в текст для человека.

Политика зависит от типа результата:

* ``count``   — одна строка, одна счётная метрика → «Завершённых проверок: 5.»;
* ``scalar``  — одна строка без счётной метрики → подписи «поле: значение»;
* ``table``   — несколько строк → заголовок и первые строки списком;
* ``text``    — готовый текст агента (retrieval) без изменений;
* ``report``  — черновик акта без изменений;
* ``investigation`` — вывод координатора без изменений;
* ``memory``  — подтверждение профиля без изменений;
* ``refusal`` / ``error`` — причина отказа/ошибки;
* ``empty``   — данных нет.

Правила: никаких технических имён колонок с подчёркиваниями, условия
вопроса не дублируются, длинные значения не раздувают ответ.

Дополнительно узел собирает ``trace`` — пошаговый путь работы агента для
раскрываемого блока в интерфейсе.
"""

from __future__ import annotations

import time
from typing import Any

from .display import (
    display_label,
    format_value,
    headline_column,
    headline_label,
)
from .i18n import t

_ROUTE_KEYS = {
    "analytics": "route_analytics",
    "retrieval": "route_retrieval",
    "report": "route_report",
    "investigation": "route_investigation",
    "memory": "route_memory",
    "smalltalk": "route_smalltalk",
    "unsafe": "route_unsafe",
    "out_of_domain": "route_out_of_domain",
}

_SMALLTALK_REASON_KEYS = {
    "smalltalk:greeting": "trace_smalltalk_greeting",
    "smalltalk:capabilities": "trace_smalltalk_capabilities",
    "smalltalk:thanks": "trace_smalltalk_thanks",
}

_AGENT_KEYS = {
    "orchestrator": "agent_orchestrator",
    "memory": "agent_memory",
    "guardrail": "agent_guard",
    "guardrails": "agent_guard",
    "analytics_agent": "agent_analytics",
    "retrieval_agent": "agent_retrieval",
    "report_agent": "agent_report",
    "investigation_coordinator": "agent_investigation",
    "investigation_agent": "agent_investigation",
    "inspector": "agent_inspector",
}

_PERFORMATIVE_KEYS = {
    "request": "performative_request",
    "inform": "performative_inform",
    "refuse": "performative_refuse",
    "failure": "performative_failure",
}

_VERDICT_KEYS = {
    "ok": "verdict_ok",
    "rewrite": "verdict_rewrite",
    "revise": "verdict_revise",
}


def _lang(state: dict[str, Any]) -> str:
    """Возвращает язык ответа."""
    return str(state.get("language") or "ru")


def _route_label(lang: str, route: str) -> str:
    """Возвращает подпись маршрута."""
    key = _ROUTE_KEYS.get(str(route or "").strip().lower())
    return t(lang, key) if key else (str(route or "").strip() or "—")


def _reason_label(lang: str, route: str, reason: str) -> str:
    """Убирает технические префиксы служебных маршрутов."""
    key = _SMALLTALK_REASON_KEYS.get(reason.strip().lower())
    if key and str(route).lower() == "smalltalk":
        return t(lang, key)
    return reason


def _agent_label(lang: str, value: str) -> str:
    """Возвращает подпись агента."""
    key = _AGENT_KEYS.get(str(value or "").strip().lower())
    return t(lang, key) if key else str(value or "").strip()


def _performative_label(lang: str, value: str) -> str:
    """Возвращает подпись ACL-перформатива."""
    key = _PERFORMATIVE_KEYS.get(str(value or "").strip().lower())
    return t(lang, key) if key else str(value or "").strip()


def _verdict_label(lang: str, value: str) -> str:
    """Возвращает подпись вердикта Inspector."""
    key = _VERDICT_KEYS.get(str(value or "").strip().lower())
    return t(lang, key) if key else str(value or "").strip()


def _chips(*pairs: tuple[str, Any]) -> list[dict[str, str]]:
    """Компактные пары «подпись — значение» для строки шага."""
    return [
        {"label": label, "value": str(value)}
        for label, value in pairs
        if value is not None and str(value).strip()
    ]


def _content(state: dict[str, Any]) -> dict[str, Any]:
    """Извлекает content из ACL-сообщения."""
    acl = state.get("acl_response") or {}
    content = acl.get("content")
    return content if isinstance(content, dict) else {}


def _acl(state: dict[str, Any]) -> dict[str, Any]:
    """Извлекает ACL-сообщение из состояния."""
    acl = state.get("acl_response")
    return acl if isinstance(acl, dict) else {}


def _truncate(text: str, limit: int = 1200) -> str:
    """Обрезает текст до лимита."""
    clean = " ".join(str(text).split())
    return clean if len(clean) <= limit else clean[: limit - 1].rstrip() + "…"


def _tool_name(call: Any) -> str:
    """Возвращает имя инструмента из dict или Pydantic-модели ToolCall."""
    if isinstance(call, dict):
        return str(call.get("name") or "").strip()
    return str(getattr(call, "name", "") or "").strip()


def _escape_md(value: str) -> str:
    """Экранирует значение для ячейки Markdown-таблицы."""
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def _present_analytics(state: dict[str, Any]) -> dict[str, Any]:
    """Формирует представление Analytics."""
    content = _content(state)
    rows = content.get("rows") or []
    columns = content.get("columns") or []
    answer = str(content.get("answer") or "").strip()
    sql = content.get("sql")
    chart = content.get("chart")

    if isinstance(chart, dict) and chart.get("data"):
        return {
            "kind": "chart",
            "text": answer or t(_lang(state), "chart_ready"),
            "chart": chart,
            "facts": [],
            "sql": sql,
        }

    if rows:
        if len(rows) == 1:
            row = rows[0]
            row_columns = [column for column in columns if column] or list(row)
            metric = str(content.get("metric") or "").strip()
            # Шаблонный ответ мог сохранить техническое имя колонки:
            # детерминированную подпись строим сами. Ответ LLM уже
            # сформулирован по данным, его не переписываем.
            use_answer = bool(answer) and str(
                content.get("answer_source") or ""
            ) != "template"
            headline = headline_column(row, row_columns, metric)
            if headline is not None:
                label = headline_label(headline, metric, _lang(state))
                value = format_value(row[headline], headline, _lang(state))
                return {
                    "kind": "count",
                    "text": answer if use_answer else f"{label}: {value}.",
                    "facts": [{"label": label, "value": value}],
                    "sql": sql,
                }
            if use_answer:
                return {"kind": "text", "text": answer, "facts": [], "sql": sql}
            parts = [
                f"{display_label(column, _lang(state))}: "
                f"{format_value(row[column], column, _lang(state))}"
                for column in row_columns
                if row.get(column) is not None
            ]
            if parts:
                return {
                    "kind": "scalar",
                    "text": t(_lang(state), "result", body=", ".join(parts)),
                    "facts": [],
                    "sql": sql,
                }

        shown_columns = [column for column in columns if column]
        lines: list[str] = []
        if answer:
            lines.extend([answer, ""])
        lines.extend([t(_lang(state), "present_table_title", count=len(rows)), ""])
        if shown_columns:
            headers = [display_label(column, _lang(state)) for column in shown_columns]
            lines.append("| " + " | ".join(_escape_md(item) for item in headers) + " |")
            lines.append("| " + " | ".join("---" for _ in headers) + " |")
            preview_rows = 20
            for row in rows[:preview_rows]:
                cells = [
                    _escape_md(
                        format_value(row.get(column), column, _lang(state))
                    )
                    for column in shown_columns
                ]
                lines.append("| " + " | ".join(cells) + " |")
            if len(rows) > preview_rows:
                lines.append("")
                lines.append(
                    t(
                        _lang(state),
                        "present_table_more",
                        count=len(rows) - preview_rows,
                    )
                )
        return {
            "kind": "table",
            "text": "\n".join(lines),
            "facts": [],
            "sql": sql,
        }

    if answer:
        return {"kind": "text", "text": answer, "facts": [], "sql": sql}
    if sql:
        return {
            "kind": "empty",
            "text": t(_lang(state), "present_empty"),
            "facts": [],
            "sql": sql,
        }
    return {"kind": "empty", "text": t(_lang(state), "present_empty"), "facts": []}


def _present_retrieval(state: dict[str, Any]) -> dict[str, Any]:
    """Формирует представление Retrieval."""
    content = _content(state)
    answer = str(content.get("answer") or "").strip()
    citations = [str(item) for item in content.get("citations") or []]
    if not answer:
        return {
            "kind": "empty",
            "text": t(_lang(state), "empty_retrieval"),
            "facts": [],
            "citations": citations,
        }
    return {
        "kind": "text",
        "text": answer,
        "facts": [{"label": t(_lang(state), "trace_citations"), "value": str(len(citations))}]
        if citations
        else [],
        "citations": citations,
        "search_mode": content.get("search_mode"),
    }


def _present_report(state: dict[str, Any]) -> dict[str, Any]:
    """Формирует представление Report."""
    content = _content(state)
    draft = str(content.get("draft") or "").strip()
    citations = [str(item) for item in content.get("citations") or []]
    if not draft:
        return {
            "kind": "error",
            "text": t(_lang(state), "present_no_answer"),
            "facts": [],
        }
    return {
        "kind": "report",
        "text": draft,
        "facts": [],
        "citations": citations,
    }


def _present_investigation(state: dict[str, Any]) -> dict[str, Any]:
    """Формирует представление Investigation."""
    content = _content(state)
    answer = str(content.get("answer") or "").strip()
    missing = [str(item) for item in content.get("missing") or []]
    if not answer:
        return {
            "kind": "error",
            "text": t(_lang(state), "present_no_answer"),
            "facts": [],
        }
    facts = [
        {"label": t(_lang(state), "trace_rounds"), "value": str(content.get("rounds", 0))}
    ]
    if missing:
        facts.append(
            {"label": t(_lang(state), "trace_missing"), "value": ", ".join(missing[:5])}
        )
    return {"kind": "investigation", "text": answer, "facts": facts}


def build_presentation(state: dict[str, Any]) -> dict[str, Any]:
    """Собирает представление ответа по маршруту и типу данных."""
    acl = _acl(state)
    performative = str(acl.get("performative") or "").lower()
    route = str(state.get("route") or "")

    clarification = state.get("clarification")
    if not isinstance(clarification, dict) or not clarification:
        clarification = _content(state).get("clarification")
    if isinstance(clarification, dict) and str(
        clarification.get("question") or ""
    ).strip():
        options = [
            str(item).strip()
            for item in clarification.get("options") or []
            if str(item).strip()
        ]
        text = str(clarification["question"]).strip()
        if options:
            text = text + "\n\n" + "\n".join(f"- {item}" for item in options)
        return {
            "kind": "clarify",
            "text": text,
            "options": options,
            "facts": [],
        }

    if performative in ("refuse", "failure") or route in ("unsafe", "out_of_domain"):
        text = (
            str(state.get("final_answer") or "").strip()
            or str(_content(state).get("reason") or "").strip()
            or t(_lang(state), "present_no_answer")
        )
        kind = "refusal" if performative == "refuse" or route == "unsafe" else "error"
        if route == "out_of_domain":
            kind = "refusal"
        if performative == "inform" and route not in ("unsafe", "out_of_domain"):
            kind = "text"
        return {"kind": kind, "text": text, "facts": []}

    if route == "memory":
        return {
            "kind": "memory",
            "text": str(state.get("final_answer") or "").strip()
            or t(_lang(state), "present_no_answer"),
            "facts": [],
        }
    if route == "smalltalk":
        return {
            "kind": "text",
            "text": str(state.get("final_answer") or "").strip()
            or t(_lang(state), "present_no_answer"),
            "facts": [],
        }
    if route == "analytics":
        return _present_analytics(state)
    if route == "retrieval":
        return _present_retrieval(state)
    if route == "report":
        return _present_report(state)
    if route == "investigation":
        return _present_investigation(state)

    return {
        "kind": "text",
        "text": str(state.get("final_answer") or "").strip()
        or t(_lang(state), "present_no_answer"),
        "facts": [],
    }


def _memory_facts(profile: dict[str, Any] | None) -> str:
    """Формирует текст фактов памяти."""
    if not profile:
        return "0"
    return str(len(profile))


def build_trace(state: dict[str, Any], presentation: dict[str, Any]) -> list[dict[str, Any]]:
    """Пошаговый путь работы агента для раскрываемого блока в UI.

    Каждый шаг кроме текста получает сведения для визуальной цепочки:
    ``agent`` (кто выполнял), ``kind`` (иконка), ``chips`` (короткие метрики)
    и, для SQL, отдельное поле ``code``.
    """
    lang = _lang(state)
    acl = _acl(state)
    content = _content(state)
    steps: list[dict[str, Any]] = []

    route = str(state.get("route") or "")
    route_label = _route_label(lang, route)

    original_query = str(state.get("user_query") or "").strip()
    resolved_query = str(state.get("resolved_query") or "").strip()
    if resolved_query and resolved_query != original_query:
        steps.append(
            {
                "step": "followup",
                "title": t(lang, "trace_followup"),
                "detail": (
                    f"{_truncate(original_query, 160)} → "
                    f"{_truncate(resolved_query, 220)}"
                ),
                "status": "ok",
                "agent": t(lang, "agent_orchestrator"),
                "kind": "route",
                "chips": _chips(
                    (
                        t(lang, "trace_followup_reason"),
                        _truncate(str(state.get("resolved_reason") or ""), 120),
                    )
                ),
            }
        )

    reason = _truncate(str(state.get("route_reason") or ""), 240)
    reason = _reason_label(lang, route, reason)
    confidence = state.get("route_confidence")
    route_detail = f"{route_label} — {reason}" if reason else route_label
    confidence_chip = None
    if (
        isinstance(confidence, (int, float))
        and not isinstance(confidence, bool)
        and confidence > 0
    ):
        confidence_chip = f"{confidence * 100:.0f}%"
    chips = _chips((t(lang, "trace_confidence"), confidence_chip))
    if route == "analytics":
        mode = str(state.get("analytics_mode") or "").strip()
        if mode:
            chips.append({"label": t(lang, "trace_mode"), "value": mode})
    steps.append(
        {
            "step": "route",
            "title": t(lang, "trace_route"),
            "detail": route_detail,
            "status": "ok",
            "agent": t(lang, "agent_orchestrator"),
            "kind": "route",
            "route": route,
            "route_label": route_label,
            "chips": chips,
        }
    )

    profile = state.get("profile") or {}
    profile_size = len(profile)
    steps.append(
        {
            "step": "memory",
            "title": t(lang, "trace_memory"),
            "detail": t(lang, "trace_memory_detail", count=_memory_facts(profile)),
            "status": "ok",
            "agent": t(lang, "agent_memory"),
            "kind": "memory",
            "chips": _chips((t(lang, "trace_facts"), profile_size)),
        }
    )

    guardrail = state.get("guardrail") or {}
    if guardrail:
        request_safe = bool(guardrail.get("safe", True))
        steps.append(
            {
                "step": "guard_request",
                "title": t(lang, "trace_guard"),
                "detail": t(lang, "trace_safe")
                if request_safe
                else str(
                    guardrail.get("reason") or t(lang, "trace_failed_generic")
                ),
                "status": "ok" if request_safe else "warn",
                "agent": t(lang, "agent_guard"),
                "kind": "shield",
            }
        )

    if route == "analytics":
        sql = content.get("sql")
        if sql:
            steps.append(
                {
                    "step": "sql",
                    "title": t(lang, "trace_sql"),
                    "detail": _truncate(str(sql), 1500),
                    "code": _truncate(str(sql), 1500),
                    "status": "ok",
                    "agent": t(lang, "agent_analytics"),
                    "kind": "database",
                }
            )
        tool_calls = content.get("tool_calls") or []
        tool_names = [_tool_name(call) for call in tool_calls]
        tool_names = [name for name in tool_names if name]
        if tool_names:
            steps.append(
                {
                    "step": "tools",
                    "title": t(lang, "trace_tools"),
                    "detail": " + ".join(tool_names),
                    "status": "ok",
                    "agent": t(lang, "agent_analytics"),
                    "kind": "search",
                    "chips": _chips(
                        (t(lang, "trace_tools_count"), len(tool_names))
                    ),
                }
            )
        rows = content.get("rows") or []
        columns = content.get("columns") or []
        metrics = content.get("metrics") or {}
        detail = t(
            lang,
            "trace_rows_detail",
            rows=len(rows),
            columns=len(columns),
        )
        retries = int(metrics.get("sql_retries") or 0)
        if retries:
            detail += " " + t(lang, "trace_retries", count=retries)
        steps.append(
            {
                "step": "sql_result",
                "title": t(lang, "trace_result"),
                "detail": detail,
                "status": "ok" if rows else "warn",
                "agent": t(lang, "agent_analytics"),
                "kind": "table",
                "chips": _chips(
                    (t(lang, "trace_rows"), len(rows)),
                    (t(lang, "trace_columns"), len(columns)),
                    (t(lang, "trace_retries_short"), retries or None),
                ),
            }
        )
        chart = content.get("chart")
        if isinstance(chart, dict) and chart.get("data"):
            chart_kind = str(chart.get("type") or "bar")
            kind_label = t(lang, f"chart_{chart_kind}")
            steps.append(
                {
                    "step": "chart",
                    "title": t(lang, "trace_chart"),
                    "detail": t(
                        lang,
                        "trace_chart_detail",
                        kind=kind_label,
                        points=len(chart.get("data") or []),
                    ),
                    "status": "ok",
                    "agent": t(lang, "agent_analytics"),
                    "kind": "chart",
                    "chips": _chips(
                        (t(lang, "trace_mode"), kind_label),
                        (
                            t(lang, "trace_rows"),
                            len(chart.get("data") or []),
                        ),
                    ),
                }
            )

    if route == "retrieval":
        citations = content.get("citations") or []
        chunks = int((content.get("metrics") or {}).get("chunks") or 0)
        search_mode = str(content.get("search_mode") or "—")
        steps.append(
            {
                "step": "retrieval",
                "title": t(lang, "trace_retrieval"),
                "detail": t(
                    lang,
                    "trace_retrieval_detail",
                    mode=search_mode,
                    chunks=chunks,
                ),
                "status": "ok",
                "agent": t(lang, "agent_retrieval"),
                "kind": "search",
                "chips": _chips(
                    (t(lang, "trace_mode"), search_mode),
                    (t(lang, "trace_chunks"), chunks),
                ),
            }
        )
        steps.append(
            {
                "step": "citations",
                "title": t(lang, "trace_citations"),
                "detail": t(lang, "trace_citations_detail", count=len(citations)),
                "status": "ok" if citations else "warn",
                "agent": t(lang, "agent_retrieval"),
                "kind": "book",
                "chips": _chips((t(lang, "trace_found"), len(citations))),
            }
        )

    if route == "report":
        citations = content.get("citations") or []
        review = content.get("review") or {}
        iterations = int((content.get("metrics") or {}).get("inspector_iterations") or 0)
        verdict = str(review.get("verdict") or "—")
        verdict_label = _verdict_label(lang, verdict)
        steps.append(
            {
                "step": "report",
                "title": t(lang, "trace_report"),
                "detail": t(lang, "trace_report_detail", count=len(citations)),
                "status": "ok",
                "agent": t(lang, "agent_report"),
                "kind": "file",
                "chips": _chips((t(lang, "trace_links"), len(citations))),
            }
        )
        steps.append(
            {
                "step": "inspector",
                "title": t(lang, "trace_inspector"),
                "detail": t(
                    lang,
                    "trace_inspector_detail",
                    verdict=verdict_label,
                    iterations=iterations,
                ),
                "status": "ok" if verdict == "ok" else "warn",
                "agent": t(lang, "agent_inspector"),
                "kind": "check",
                "chips": _chips(
                    (t(lang, "trace_verdict"), verdict_label),
                    (t(lang, "trace_iterations"), iterations),
                ),
            }
        )

    if route == "investigation":
        content_rounds = int(content.get("rounds") or 0)
        evidence = content.get("evidence") or []
        steps.append(
            {
                "step": "investigation",
                "title": t(lang, "trace_investigation"),
                "detail": t(
                    lang,
                    "trace_investigation_detail",
                    rounds=content_rounds,
                    evidence=len(evidence),
                ),
                "status": "ok",
                "agent": t(lang, "agent_investigation"),
                "kind": "compass",
                "chips": _chips(
                    (t(lang, "trace_rounds"), content_rounds),
                    (t(lang, "trace_evidence"), len(evidence)),
                ),
            }
        )

    sender = str(acl.get("sender") or "")
    performative = str(acl.get("performative") or "")
    if sender or performative:
        sender_label = _agent_label(lang, sender)
        receiver_label = _agent_label(
            lang, str(acl.get("receiver") or "orchestrator")
        )
        detail = " → ".join(
            part for part in (sender_label, receiver_label) if part
        )
        performative_label = _performative_label(lang, performative)
        steps.append(
            {
                "step": "acl",
                "title": t(lang, "trace_acl"),
                "detail": detail or performative_label,
                "status": "ok",
                "agent": sender_label or t(lang, "agent_orchestrator"),
                "kind": "message",
                "chips": _chips(
                    (t(lang, "trace_performative"), performative_label)
                ),
            }
        )

    answer_guard = state.get("answer_guardrail") or guardrail
    if answer_guard:
        answer_safe = bool(answer_guard.get("safe", True))
        steps.append(
            {
                "step": "guard_answer",
                "title": t(lang, "trace_answer"),
                "detail": t(lang, "trace_passed")
                if answer_safe
                else str(
                    answer_guard.get("reason") or t(lang, "trace_not_passed")
                ),
                "status": "ok" if answer_safe else "warn",
                "agent": t(lang, "agent_guard"),
                "kind": "shield",
            }
        )

    metrics = state.get("metrics") or {}
    started = metrics.get("started_at")
    if isinstance(started, (int, float)):
        seconds = max(0.0, time.perf_counter() - float(started))
        steps.append(
            {
                "step": "latency",
                "title": t(lang, "trace_latency"),
                "detail": t(lang, "trace_latency_detail", seconds=f"{seconds:.1f}"),
                "status": "ok",
                "agent": t(lang, "agent_orchestrator"),
                "kind": "clock",
                "duration_s": round(seconds, 1),
            }
        )

    return steps


def present(state: dict[str, Any]) -> dict[str, Any]:
    """Узел графа: финальный текст + представление + путь работы."""
    presentation = build_presentation(state)
    text = str(presentation.get("text") or "").strip()
    if not text:
        text = t(_lang(state), "present_no_answer")
    presentation["text"] = text
    return {
        "presentation": presentation,
        "trace": build_trace(state, presentation),
        "final_answer": text,
    }
