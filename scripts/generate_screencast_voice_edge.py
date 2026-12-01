"""Озвучка сегментов скринкаста через Microsoft Edge TTS.

Читает тексты из docs/screencast_narration.md и сохраняет по файлу на сегмент:

    reports/screencast/audio/01_intro.mp3
    reports/screencast/audio/02_analytics.mp3
    ...

Edge TTS не требует API-ключа, но нужен интернет и пакет edge-tts:

    python -m pip install edge-tts

Запуск:
    .venv\\Scripts\\python.exe scripts\\generate_screencast_voice_edge.py
    .venv\\Scripts\\python.exe scripts\\generate_screencast_voice_edge.py --voice ru-RU-SvetlanaNeural --rate +20%
    .venv\\Scripts\\python.exe scripts\\generate_screencast_voice_edge.py --out-dir reports\\screencast\\audio_test

Выбранный голос проекта: ru-RU-DmitryNeural, rate +15%.
"""

from __future__ import annotations

import argparse
import asyncio
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TEXT = ROOT / "docs" / "screencast_narration.md"
DEFAULT_OUT = ROOT / "reports" / "screencast" / "audio"
DEFAULT_VOICE = "ru-RU-DmitryNeural"
DEFAULT_RATE = "+15%"

SECTION_RE = re.compile(
    r"(?ms)^##\s+(\d{2}_[a-z_]+)\b.*?\r?\n(.*?)(?=^##\s|\Z)"
)


def read_sections(path: Path) -> dict[str, str]:
    """Возвращает текст сегментов без Markdown-разметки и цитат."""
    raw = path.read_text(encoding="utf-8")
    sections: dict[str, str] = {}
    for match in SECTION_RE.finditer(raw):
        lines: list[str] = []
        for line in match.group(2).splitlines():
            line = line.strip()
            if line.startswith(">"):
                line = line[1:].strip()
            line = line.replace("**", "").replace("`", "")
            if line:
                lines.append(line)
        text = " ".join(lines)
        if text:
            sections[match.group(1)] = text
    return sections


async def synthesize(text: str, voice: str, rate: str, path: Path) -> None:
    """Синтезирует один сегмент в MP3."""
    import edge_tts

    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(str(path))


def main() -> int:
    """Генерирует озвучку скринкаста через Edge TTS."""
    parser = argparse.ArgumentParser(description="Edge TTS для скринкаста")
    parser.add_argument("--text", default=str(DEFAULT_TEXT))
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT))
    parser.add_argument("--voice", default=DEFAULT_VOICE)
    parser.add_argument("--rate", default=DEFAULT_RATE)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument(
        "--only",
        default="",
        help="через запятую: только эти сегменты, например 02_analytics,07_report",
    )
    args = parser.parse_args()

    try:
        import edge_tts  # noqa: F401
    except ImportError:
        print(
            "Нет пакета edge-tts. Установите: python -m pip install edge-tts",
            file=sys.stderr,
        )
        return 2

    sections = read_sections(Path(args.text))
    if not sections:
        print("В тексте не найдены сегменты вида '## 01_intro ...'", file=sys.stderr)
        return 2
    if args.only:
        selected = [item.strip() for item in args.only.split(",") if item.strip()]
        missing = [item for item in selected if item not in sections]
        if missing:
            print(f"Нет таких сегментов: {', '.join(missing)}", file=sys.stderr)
            return 2
        sections = {item: sections[item] for item in selected}

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    failed: list[str] = []
    for segment_id, text in sections.items():
        path = out / f"{segment_id}.mp3"
        for attempt in range(1, args.retries + 1):
            try:
                path.unlink(missing_ok=True)
                asyncio.run(synthesize(text, args.voice, args.rate, path))
                if not path.exists() or path.stat().st_size < 1000:
                    raise RuntimeError("пустой файл")
                print(f"[ok] {segment_id} ({path.stat().st_size} bytes)")
                break
            except Exception as exc:  # noqa: BLE001 - сеть/сервис нестабильны
                print(
                    f"[retry {attempt}/{args.retries}] {segment_id}: "
                    f"{type(exc).__name__}: {exc}"
                )
                time.sleep(2)
        else:
            failed.append(segment_id)

    if failed:
        print("Не удалось озвучить: " + ", ".join(failed), file=sys.stderr)
        return 1
    print(f"\nГотово: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
