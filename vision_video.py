"""
Vision Video Analyzer

Extracts frames from a video file and sends each one to the llava-phi3
vision model for description.  The model sees each frame as a single
image — there is no "motion memory" between frames.

Usage:
    python vision_video.py
    python vision_video.py --video "C:\\Users\\Kevin\\Downloads\\videos\\file.mkv"
    python vision_video.py --interval 10 --max-frames 5
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Optional

import cv2

from vision_config import vision_generate

VIDEOS_DIR = Path(r"C:\Users\Kevin\Downloads\videos")
FRAME_DIR = Path("debugging/vision_video_frames")


def list_videos() -> list[Path]:
    """List all video files in the default videos directory."""
    if not VIDEOS_DIR.exists():
        return []
    exts = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv"}
    return sorted([f for f in VIDEOS_DIR.iterdir() if f.suffix.lower() in exts])


def extract_frame(video_path: Path, timestamp_sec: float) -> Optional[Path]:
    """Extract a single frame at the given timestamp. Returns saved path or None."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return None

    fps = cap.get(cv2.CAP_PROP_FPS)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if fps <= 0 or frame_count <= 0:
        cap.release()
        return None

    frame_number = int(timestamp_sec * fps)
    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_number)
    ret, frame = cap.read()
    cap.release()

    if not ret:
        return None

    FRAME_DIR.mkdir(parents=True, exist_ok=True)
    out_path = FRAME_DIR / f"{video_path.stem}_frame_{int(timestamp_sec)}s.png"
    cv2.imwrite(str(out_path), frame)
    return out_path


def analyze_video(video_path: Path, interval_sec: int, max_frames: Optional[int], prompt: str) -> None:
    """Extract frames and send each to the vision model."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        print(f"ERROR: Cannot open video: {video_path}")
        return

    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration_sec = total_frames / fps if fps > 0 else 0
    cap.release()

    print(f"  Video:   {video_path.name}")
    print(f"  FPS:     {fps:.1f}")
    print(f"  Frames:  {total_frames}")
    print(f"  Duration: {duration_sec:.1f}s")
    print(f"  Interval: {interval_sec}s")
    print()

    timestamps = list(range(0, int(duration_sec), interval_sec))
    if max_frames:
        timestamps = timestamps[:max_frames]

    print(f"  Will analyze {len(timestamps)} frame(s)...")
    print()

    for i, ts in enumerate(timestamps, 1):
        print(f"  [{i}/{len(timestamps)}] Extracting frame at {ts}s...")
        frame_path = extract_frame(video_path, ts)
        if not frame_path:
            print(f"    ✗ Failed to extract frame at {ts}s")
            continue

        print(f"    → {frame_path.name}")
        print(f"    Prompt: {prompt[:60]}{'...' if len(prompt) > 60 else ''}")
        print(f"    Sending to vision model...")

        t0 = time.time()
        try:
            response = vision_generate(
                prompt=prompt,
                image_path=frame_path,
                max_tokens=512,
                temperature=0.2,
            )
        except Exception as e:
            print(f"    ✗ Vision error: {e}")
            continue

        elapsed = time.time() - t0
        print()
        print("    " + "-" * 56)
        print(f"    Frame {i} @ {ts}s ({elapsed:.1f}s):")
        print("    " + "-" * 56)
        for line in response.splitlines():
            print(f"    {line}")
        print("    " + "-" * 56)
        print()

        # After each frame (except the last), offer prompt refinement
        if i < len(timestamps):
            print("  " + "-" * 56)
            print(f"  Current prompt: {prompt[:50]}{'...' if len(prompt) > 50 else ''}")
            print("  Options for next frame:")
            print("    [Enter] Keep same prompt")
            print("    [text]  Append to prompt")
            print("    [r]     Replace entire prompt")
            print("    [q]     Quit early")
            print("  " + "-" * 56)

            try:
                refine = input("  > ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n  Quitting...")
                return

            if refine.lower() == "q":
                print("  Quitting early.")
                return
            elif refine.lower() == "r":
                new_prompt = input("  New prompt: ").strip()
                if new_prompt:
                    prompt = new_prompt
                    print(f"  → Prompt replaced.")
            elif refine:
                prompt = prompt + " " + refine
                print(f"  → Prompt appended.")
            print()


def main() -> int:
    parser = argparse.ArgumentParser(description="Vision Video Analyzer")
    parser.add_argument("--video", type=Path, help="Path to video file")
    parser.add_argument("--interval", type=int, default=5, help="Seconds between frames (default: 5)")
    parser.add_argument("--max-frames", type=int, default=None, help="Max frames to analyze")
    parser.add_argument(
        "--prompt",
        type=str,
        default="Describe what you see in this image in detail.",
        help="Prompt for each frame",
    )
    args = parser.parse_args()

    print("=" * 60)
    print("  VISION VIDEO ANALYZER")
    print("=" * 60)
    print()

    video_path = args.video
    if not video_path:
        videos = list_videos()
        if not videos:
            print(f"No videos found in: {VIDEOS_DIR}")
            print("Use --video to specify a file.")
            return 1

        print(f"  Found {len(videos)} video(s) in {VIDEOS_DIR}")
        print()
        for i, v in enumerate(videos, 1):
            size_mb = v.stat().st_size / (1024 * 1024)
            print(f"    [{i}] {v.name} ({size_mb:.1f} MB)")
        print()

        choice = input("  Select video number: ").strip()
        try:
            video_path = videos[int(choice) - 1]
        except (ValueError, IndexError):
            print("  Invalid selection.")
            return 1

    if not video_path.exists():
        print(f"ERROR: Video not found: {video_path}")
        return 1

    # Prompt customization
    prompt = args.prompt
    if not args.video:
        print()
        print(f"  Default prompt: \"{prompt}\"")
        custom = input("  Enter custom prompt (or press Enter for default): ").strip()
        if custom:
            prompt = custom

    analyze_video(video_path, args.interval, args.max_frames, prompt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
