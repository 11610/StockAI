"""
批量统计并转写视频文件。

特性：
1. 自动发现工作区内的视频文件
2. 统计时长并输出清单
3. 调用 Whisper CLI 批量转写到 research/video_transcripts/
4. 跳过已完成的转写文件，便于断点续跑
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
from typing import Optional

import pandas as pd


ROOT_DIR = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT_DIR / "research" / "video_transcripts"
MANIFEST_PATH = OUTPUT_DIR / "video_manifest.csv"
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".m4v", ".wmv"}


def detect_executable(candidates: list[str]) -> Optional[str]:
    for candidate in candidates:
        if not candidate:
            continue
        if os.path.exists(candidate):
            return candidate
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    return None


def discover_videos(root_dir: Path) -> list[Path]:
    videos: list[Path] = []
    for path in root_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in VIDEO_EXTENSIONS:
            continue
        if OUTPUT_DIR in path.parents:
            continue
        videos.append(path)
    return sorted(videos)


def run_command(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, check=False)


def decode_output(payload: bytes) -> str:
    for encoding in ("utf-8", "utf-16", "gbk"):
        try:
            return payload.decode(encoding)
        except UnicodeDecodeError:
            continue
    return payload.decode("utf-8", errors="ignore")


def probe_duration(video_path: Path, ffprobe_cmd: Optional[str]) -> Optional[float]:
    if not ffprobe_cmd:
        return None

    result = run_command(
        [
            ffprobe_cmd,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ]
    )
    if result.returncode != 0:
        return None

    try:
        return float(decode_output(result.stdout).strip())
    except ValueError:
        return None


def build_manifest(videos: list[Path], ffprobe_cmd: Optional[str]) -> pd.DataFrame:
    rows: list[dict] = []
    for video_path in videos:
        transcript_path = OUTPUT_DIR / f"{video_path.stem}.txt"
        duration_seconds = probe_duration(video_path, ffprobe_cmd)
        rows.append(
            {
                "video_path": str(video_path.relative_to(ROOT_DIR)),
                "video_name": video_path.name,
                "transcript_path": str(transcript_path.relative_to(ROOT_DIR)),
                "duration_seconds": duration_seconds,
                "duration_minutes": round(duration_seconds / 60, 2) if duration_seconds else None,
                "transcript_exists": transcript_path.exists(),
            }
        )

    manifest = pd.DataFrame(rows)
    if not manifest.empty:
        manifest = manifest.sort_values(["transcript_exists", "video_path"]).reset_index(drop=True)
    return manifest


def transcribe_video(
    video_path: Path,
    whisper_cmd: str,
    model: str,
    language: str,
) -> dict:
    transcript_path = OUTPUT_DIR / f"{video_path.stem}.txt"
    log_path = OUTPUT_DIR / f"{video_path.stem}.log"

    cmd = [
        whisper_cmd,
        str(video_path),
        "--model",
        model,
        "--language",
        language,
        "--task",
        "transcribe",
        "--output_dir",
        str(OUTPUT_DIR),
        "--output_format",
        "all",
        "--verbose",
        "False",
    ]
    result = run_command(cmd)

    log_text = []
    if result.stdout:
        log_text.append("[stdout]\n" + decode_output(result.stdout))
    if result.stderr:
        log_text.append("[stderr]\n" + decode_output(result.stderr))
    log_path.write_text("\n\n".join(log_text), encoding="utf-8", errors="ignore")

    return {
        "video_path": str(video_path.relative_to(ROOT_DIR)),
        "transcript_path": str(transcript_path.relative_to(ROOT_DIR)),
        "log_path": str(log_path.relative_to(ROOT_DIR)),
        "status": "completed" if result.returncode == 0 and transcript_path.exists() else "failed",
        "return_code": result.returncode,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="批量转写工作区中的投资视频")
    parser.add_argument("--model", default="base", help="Whisper 模型，默认 base")
    parser.add_argument("--language", default="zh", help="转写语言，默认 zh")
    parser.add_argument("--limit", type=int, default=None, help="仅处理前 N 个待转写视频")
    parser.add_argument("--include-existing", action="store_true", help="包含已存在转写文件的视频")
    parser.add_argument("--dry-run", action="store_true", help="仅统计，不执行转写")
    args = parser.parse_args()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    whisper_cmd = detect_executable(
        [
            os.environ.get("WHISPER_CMD", ""),
            r"E:\Users\MSN\anaconda3\Scripts\whisper.exe",
            "whisper",
        ]
    )
    if not whisper_cmd:
        raise FileNotFoundError("未找到 whisper 可执行文件，请配置 WHISPER_CMD 或安装 openai-whisper")

    ffprobe_cmd = detect_executable(
        [
            os.environ.get("FFPROBE_CMD", ""),
            r"E:\Users\MSN\anaconda3\Library\bin\ffprobe.exe",
            "ffprobe",
        ]
    )

    videos = discover_videos(ROOT_DIR)
    manifest = build_manifest(videos, ffprobe_cmd)
    manifest.to_csv(MANIFEST_PATH, index=False, encoding="utf-8-sig")

    pending = manifest if args.include_existing else manifest[~manifest["transcript_exists"]].copy()
    if args.limit is not None:
        pending = pending.head(args.limit)

    print("=" * 70)
    print("视频清单统计")
    print("=" * 70)
    print(f"总视频数: {len(manifest)}")
    print(f"已完成转写: {int(manifest['transcript_exists'].sum())}")
    print(f"待转写: {len(pending)}")
    if manifest["duration_minutes"].notna().any():
        print(f"总时长(分钟): {manifest['duration_minutes'].fillna(0).sum():.2f}")
    print(f"清单文件: {MANIFEST_PATH}")

    if args.dry_run or pending.empty:
        return

    results: list[dict] = []
    for row in pending.itertuples(index=False):
        video_path = ROOT_DIR / row.video_path
        print(f"\n开始转写: {row.video_name}")
        result = transcribe_video(
            video_path=video_path,
            whisper_cmd=whisper_cmd,
            model=args.model,
            language=args.language,
        )
        print(f"状态: {result['status']}")
        results.append(result)

    result_df = pd.DataFrame(results)
    result_path = OUTPUT_DIR / "transcription_results.csv"
    result_df.to_csv(result_path, index=False, encoding="utf-8-sig")
    print(f"\n转写结果: {result_path}")


if __name__ == "__main__":
    main()