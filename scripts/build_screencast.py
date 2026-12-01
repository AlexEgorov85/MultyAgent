"""Сборка скринкаста из модульных видео- и аудиосегментов.

Каждый сегмент лежит отдельно:

    reports/screencast/video/02_analytics.webm
    reports/screencast/audio/02_analytics.wav

Видео можно заменить/перезаписать независимо от голоса. Если аудио для
сегмента нет, используется тишина. Если озвучка короче видео — добавляется
тишина; если длиннее — последний кадр удерживается, чтобы речь не обрывалась.

Запуск:
    .venv\\Scripts\\python.exe scripts\\build_screencast.py
    .venv\\Scripts\\python.exe scripts\\build_screencast.py --out reports\\screencast\\final.mp4
    .venv\\Scripts\\python.exe scripts\\build_screencast.py --audio-dir my_voice

FFmpeg ищется в PATH, через FFMPEG/--ffmpeg или в пакете imageio-ffmpeg
(полноценная сборка). Урезанный ffmpeg из Playwright не подходит: в нём нет
WAV-демуксера и H.264-энкодера. Если ffmpeg нет, установите его в PATH или
выполните `python -m pip install imageio-ffmpeg`.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = ROOT / "reports" / "screencast"
SEGMENTS: tuple[tuple[str, str], ...] = (
    ("01_intro", "Вступление"),
    ("02_analytics", "Аналитика и SQL"),
    ("03_template", "Готовый SQL-шаблон"),
    ("04_drilldown", "Drill-down и follow-up"),
    ("05_multitool", "Два инструмента в одном вызове"),
    ("06_retrieval", "RAG с цитатами"),
    ("07_report", "Проект акта и Inspector"),
    ("08_investigation", "Расследование и ACL"),
    ("09_memory", "Долговременная память"),
    ("10_guardrails", "Guardrails"),
    ("11_metrics", "Метрики и проверки"),
)
AUDIO_SUFFIXES = (".wav", ".mp3", ".m4a", ".aac", ".flac")

WIDTH = 1440
HEIGHT = 900
FPS = 25


def find_ffmpeg(explicit: str | None = None) -> Path:
    """Находит ffmpeg: аргумент, FFMPEG, PATH или установка Playwright."""
    candidates = [
        Path(explicit) if explicit else None,
        Path(os.environ["FFMPEG"]) if os.environ.get("FFMPEG") else None,
        Path(shutil.which("ffmpeg")) if shutil.which("ffmpeg") else None,
    ]
    try:
        import imageio_ffmpeg

        candidates.append(Path(imageio_ffmpeg.get_ffmpeg_exe()))
    except ImportError:
        pass
    for candidate in candidates:
        if candidate and candidate.exists():
            return candidate
    raise SystemExit(
        "ffmpeg не найден. Установите ffmpeg или задайте FFMPEG=...; "
        "для Playwright он лежит в %LOCALAPPDATA%\\ms-playwright\\ffmpeg-*\\."
    )


def run(command: list[str]) -> None:
    """Запускает команду и показывает stderr при ошибке."""
    result = subprocess.run(
        command, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if result.returncode != 0:
        print(" ".join(command), file=sys.stderr)
        print(result.stderr[-4000:], file=sys.stderr)
        raise SystemExit(f"Команда завершилась с кодом {result.returncode}")


def media_duration(ffmpeg: Path, path: Path) -> float:
    """Длительность медиафайла в секундах через вывод ffmpeg -i."""
    result = subprocess.run(
        [str(ffmpeg), "-hide_banner", "-i", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    match = re.search(
        r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", result.stderr
    )
    if not match:
        raise SystemExit(f"Не удалось определить длительность: {path}")
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def find_audio(audio_dir: Path, segment_id: str) -> Path | None:
    """Ищет озвучку сегмента с любым поддерживаемым расширением."""
    for suffix in AUDIO_SUFFIXES:
        path = audio_dir / f"{segment_id}{suffix}"
        if path.exists() and path.stat().st_size > 1000:
            return path
    return None


def build_segment(
    ffmpeg: Path,
    segment_id: str,
    video: Path,
    audio: Path | None,
    out: Path,
    max_speed: float = 2.2,
) -> float:
    """Нормализует один сегмент: 1440x900, 25 fps, H.264/AAC."""
    video_duration = media_duration(ffmpeg, video)
    audio_duration = media_duration(ffmpeg, audio) if audio else 0.0
    speed = 1.0
    if audio and video_duration > audio_duration > 0:
        # Поджимаем видео под речь, но не быстрее max_speed.
        speed = min(video_duration / audio_duration, max_speed)
        target = video_duration / speed
    else:
        target = max(video_duration, audio_duration)
    target = max(target, audio_duration)
    sped_video = video_duration / speed
    video_pad = max(0.0, target - sped_video)
    audio_pad = max(0.0, target - audio_duration)

    video_filter = (
        f"[0:v]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=#0d1020,"
        f"setpts=PTS/{speed:.6f},fps={FPS},format=yuv420p"
    )
    if video_pad > 0.05:
        video_filter += f",tpad=stop_mode=clone:stop_duration={video_pad:.3f}"
    video_filter += "[v]"

    if audio:
        command = [str(ffmpeg), "-y", "-i", str(video), "-i", str(audio)]
        audio_input = "1:a"
    else:
        command = [
            str(ffmpeg),
            "-y",
            "-i",
            str(video),
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo",
        ]
        audio_input = "1:a"

    audio_filter = (
        f"[{audio_input}]aresample=48000,apad=pad_dur={audio_pad:.3f},"
        f"atrim=0:{target:.3f},asetpts=PTS-STARTPTS,"
        "aformat=sample_fmts=fltp:channel_layouts=stereo[a]"
    )

    command += [
        "-filter_complex",
        f"{video_filter};{audio_filter}",
        "-map",
        "[v]",
        "-map",
        "[a]",
        "-t",
        f"{target:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "21",
        "-r",
        str(FPS),
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-movflags",
        "+faststart",
        str(out),
    ]
    run(command)
    return target


def main() -> int:
    """Собирает скринкаст из сегментов и озвучки."""
    parser = argparse.ArgumentParser(description="Сборка скринкаста")
    parser.add_argument("--dir", default=str(DEFAULT_DIR), help="каталог проекта")
    parser.add_argument("--out", default="", help="итоговый MP4")
    parser.add_argument("--audio-dir", default="", help="каталог с озвучкой")
    parser.add_argument("--ffmpeg", default="", help="путь к ffmpeg")
    parser.add_argument(
        "--max-speed",
        type=float,
        default=2.2,
        help="максимальное ускорение видео под речь (по умолчанию 2.2)",
    )
    parser.add_argument(
        "--allow-missing",
        action="store_true",
        help="пропускать отсутствующие видео (по умолчанию — ошибка)",
    )
    args = parser.parse_args()

    base = Path(args.dir)
    video_dir = base / "video"
    audio_dir = Path(args.audio_dir) if args.audio_dir else base / "audio"
    build_dir = base / "_build"
    out = Path(args.out) if args.out else base / "final.mp4"
    ffmpeg = find_ffmpeg(args.ffmpeg or None)

    if not video_dir.exists():
        raise SystemExit(f"Нет каталога с видео: {video_dir}")
    build_dir.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)

    parts: list[Path] = []
    durations: list[tuple[str, float, bool]] = []
    for segment_id, title in SEGMENTS:
        video = video_dir / f"{segment_id}.webm"
        if not video.exists():
            video = video_dir / f"{segment_id}.mp4"
        if not video.exists():
            message = f"нет видео для {segment_id} ({title})"
            if args.allow_missing:
                print(f"[skip] {message}")
                continue
            raise SystemExit(message)
        audio = find_audio(audio_dir, segment_id)
        part = build_dir / f"{segment_id}.mp4"
        duration = build_segment(
            ffmpeg, segment_id, video, audio, part, args.max_speed
        )
        parts.append(part)
        durations.append((segment_id, duration, audio is not None))
        print(f"[ok] {segment_id}: {duration:6.1f} c, "
              f"{'озвучка' if audio else 'тишина'}")

    if not parts:
        raise SystemExit("Нет сегментов для сборки")

    concat_file = build_dir / "concat.txt"
    concat_file.write_text(
        "\n".join(f"file '{part.as_posix()}'" for part in parts),
        encoding="utf-8",
    )
    run([
        str(ffmpeg),
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_file),
        "-c",
        "copy",
        "-movflags",
        "+faststart",
        str(out),
    ])

    total = sum(duration for _, duration, _ in durations)
    print(f"\nГотово: {out}")
    print(f"Длительность: {total / 60:.1f} мин ({total:.1f} c)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
