"""
Vision Model Test & Debug

Quickly test the llava-phi3 sight endpoint.

Usage:
    python vision_test.py
    python vision_test.py --image path/to/photo.jpg
    python vision_test.py --prompt "What company logo is in this image?"

Options:
    --screenshot   Capture the screen and send it
    --image FILE   Use an existing image file
    --prompt TEXT  Custom prompt (default: "Describe what you see")
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

from vision_config import vision_generate, VISION_URL, VISION_MODEL

DEBUG_DIR = Path("debugging/vision_test")


def take_screenshot() -> Path:
    """Capture the full screen and save to a temp file."""
    try:
        from PIL import ImageGrab
    except ImportError:
        print("ERROR: Pillow not installed. Run: pip install Pillow")
        sys.exit(1)

    DEBUG_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = DEBUG_DIR / f"screenshot_{timestamp}.png"

    print("  Capturing screen...")
    img = ImageGrab.grab()
    img.save(path)
    print(f"  Screenshot saved: {path}")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="Vision Model Test")
    parser.add_argument("--screenshot", action="store_true", help="Capture screen")
    parser.add_argument("--image", type=Path, help="Path to image file")
    parser.add_argument(
        "--prompt",
        type=str,
        default="Describe what you see in this image in as much detail as possible.",
        help="Prompt to send to the vision model",
    )
    args = parser.parse_args()

    print("=" * 60)
    print("  VISION MODEL TEST")
    print("=" * 60)
    print(f"  Endpoint: {VISION_URL}")
    print(f"  Model:    {VISION_MODEL}")
    print()

    # Determine image source
    image_path: Path | None = None
    if args.screenshot:
        image_path = take_screenshot()
    elif args.image:
        image_path = args.image
        if not image_path.exists():
            print(f"ERROR: File not found: {image_path}")
            return 1
    else:
        # Interactive mode
        print("  Options:")
        print("    [1] Take a screenshot")
        print("    [2] Use an existing image file")
        print()
        choice = input("  Choice (1 or 2): ").strip()
        if choice == "1":
            image_path = take_screenshot()
        elif choice == "2":
            path_str = input("  Image file path: ").strip().strip('"')
            image_path = Path(path_str)
            if not image_path.exists():
                print(f"ERROR: File not found: {image_path}")
                return 1
        else:
            print("  Invalid choice. Exiting.")
            return 1

    # Prompt
    prompt = args.prompt
    if not args.screenshot and not args.image:
        custom = input(f'  Prompt (Enter for default): "{prompt[:50]}..." ').strip()
        if custom:
            prompt = custom

    print()
    print("  Sending to vision model...")
    print("  (this may take 10-60 seconds on CPU)")
    print()

    t0 = time.time()
    try:
        response = vision_generate(
            prompt=prompt,
            image_path=image_path,
            max_tokens=1024,
            temperature=0.2,
        )
    except Exception as e:
        print(f"  ERROR: {e}")
        return 1

    elapsed = time.time() - t0
    print("=" * 60)
    print("  VISION MODEL RESPONSE")
    print("=" * 60)
    print()
    print(response)
    print()
    print("=" * 60)
    print(f"  Time: {elapsed:.1f}s | Tokens: ~{len(response.split())} words")
    print("=" * 60)

    return 0


if __name__ == "__main__":
    sys.exit(main())
