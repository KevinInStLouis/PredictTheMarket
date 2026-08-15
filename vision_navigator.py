"""
Vision Navigator Launcher

Python orchestrator that drives the C vn_core.dll (screenshots, input, hotkeys)
and uses vision_config.py for LLM communication.
"""
from __future__ import annotations

import ctypes
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

# Load the C DLL
DLL_PATH = Path("vn_core.dll")
_core = None

def _ensure_dll():
    global _core
    if _core is not None:
        return
    if not DLL_PATH.exists():
        raise FileNotFoundError(f"{DLL_PATH} not found. Run src\\build.bat")
    _core = ctypes.CDLL(str(DLL_PATH.absolute()))

    # Set argtypes / restypes for safety
    _core.vn_screenshot.argtypes = [ctypes.c_char_p, ctypes.c_int]
    _core.vn_screenshot.restype = ctypes.c_int

    _core.vn_crop_screenshot.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
    _core.vn_crop_screenshot.restype = ctypes.c_int

    _core.vn_get_screen_size.argtypes = [ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]

    _core.vn_cell_center.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]

    _core.vn_click.argtypes = [ctypes.c_int, ctypes.c_int]
    _core.vn_drag.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    _core.vn_key_combo.argtypes = [ctypes.c_int, ctypes.c_int]
    _core.vn_triple_click.argtypes = [ctypes.c_int, ctypes.c_int]
    _core.vn_emergency_release.restype = ctypes.c_int

    _core.vn_start_hotkeys.restype = ctypes.c_int
    _core.vn_stop_hotkeys.restype = None
    _core.vn_is_paused.restype = ctypes.c_int
    _core.vn_should_abort.restype = ctypes.c_int
    _core.vn_resume.restype = None

    _core.vn_log_init.argtypes = [ctypes.c_char_p]
    _core.vn_log_init.restype = ctypes.c_int
    _core.vn_log_close.restype = None


def _log_path() -> Path:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return Path(f"debugging/vision_navigator/log_{ts}.txt")


def _ss_path(tag: str) -> Path:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    p = Path(f"debugging/vision_navigator/ss_{ts}_{tag}.png")
    return p


def _screen_size() -> tuple[int, int]:
    _ensure_dll()
    w = ctypes.c_int()
    h = ctypes.c_int()
    _core.vn_get_screen_size(ctypes.byref(w), ctypes.byref(h))
    return w.value, h.value


def _screenshot(path: Path, grid: bool = False) -> None:
    _ensure_dll()
    rc = _core.vn_screenshot(str(path).encode("utf-8"), 1 if grid else 0)
    if rc != 0:
        raise RuntimeError(f"Screenshot failed: {path}")


def _crop_screenshot(path: Path, bounds: list[int]) -> None:
    _ensure_dll()
    arr = (ctypes.c_int * 4)(*bounds)
    rc = _core.vn_crop_screenshot(str(path).encode("utf-8"), arr)
    if rc != 0:
        raise RuntimeError(f"Crop screenshot failed: {path}")


def _cell_center(cell: int, bounds: list[int]) -> tuple[int, int]:
    _ensure_dll()
    arr = (ctypes.c_int * 4)(*bounds)
    x = ctypes.c_int()
    y = ctypes.c_int()
    _core.vn_cell_center(cell, arr, ctypes.byref(x), ctypes.byref(y))
    return x.value, y.value


def _click(x: int, y: int) -> None:
    _ensure_dll()
    _core.vn_click(x, y)


def _drag(x1: int, y1: int, x2: int, y2: int) -> None:
    _ensure_dll()
    _core.vn_drag(x1, y1, x2, y2)


def _key_combo(mod_vk: int, key_vk: int) -> None:
    _ensure_dll()
    _core.vn_key_combo(mod_vk, key_vk)


def _triple_click(x: int, y: int) -> None:
    _ensure_dll()
    _core.vn_triple_click(x, y)


def _emergency_release() -> None:
    _ensure_dll()
    _core.vn_emergency_release()


def _start_hotkeys() -> None:
    _ensure_dll()
    rc = _core.vn_start_hotkeys()
    if rc != 0:
        print("  WARNING: Hotkeys not available.")


def _stop_hotkeys() -> None:
    _ensure_dll()
    _core.vn_stop_hotkeys()


def _check_abort() -> bool:
    _ensure_dll()
    if _core.vn_should_abort():
        print("\n  ABORTED by user.")
        return True
    if _core.vn_is_paused():
        print("\n  PAUSED. Waiting...")
        while _core.vn_is_paused() and not _core.vn_should_abort():
            time.sleep(0.1)
        if _core.vn_should_abort():
            print("\n  ABORTED while paused.")
            return True
        print("  Resumed.")
    return False


# ---------------------------------------------------------------------------
# LLM helpers (Python side)
# ---------------------------------------------------------------------------

def _encode_image(path: Path) -> str:
    import base64
    return base64.b64encode(path.read_bytes()).decode("utf-8")


def _ask_llm(prompt: str, image_path: Path | None = None, max_tokens: int = 512) -> str:
    from vision_config import vision_generate
    b64 = _encode_image(image_path) if image_path else None
    return vision_generate(
        prompt=prompt,
        image_b64=b64,
        max_tokens=max_tokens,
        temperature=0.2,
        timeout=300,
    )


def _extract_first_int(text: str) -> int:
    import re
    m = re.search(r"\d+", text)
    return int(m.group()) if m else 0


# ---------------------------------------------------------------------------
# Modes
# ---------------------------------------------------------------------------

def mode_describe() -> int:
    print("\n  [DESCRIBE] Capturing screen...")
    if _check_abort():
        return 1
    path = _ss_path("describe")
    _screenshot(path, grid=False)
    print(f"  Screenshot saved: {path}")
    print("  Asking LLM to describe... (this may take 10-60s)")
    try:
        resp = _ask_llm(
            "Describe what you see in this screenshot in as much detail as possible.",
            image_path=path,
            max_tokens=1024,
        )
    except Exception as e:
        print(f"  ERROR: {e}")
        return 1
    print(f"\n  === LLM DESCRIPTION ===\n\n{resp}\n")
    return 0


def mode_read() -> int:
    print("\n  [READ] Capturing screen...")
    if _check_abort():
        return 1
    path = _ss_path("read")
    _screenshot(path, grid=False)
    print(f"  Screenshot saved: {path}")
    print("  Asking LLM to transcribe... (this may take 10-60s)")
    try:
        resp = _ask_llm(
            "Read and transcribe all the readable text in this screenshot.",
            image_path=path,
            max_tokens=2048,
        )
    except Exception as e:
        print(f"  ERROR: {e}")
        return 1
    print(f"\n  === TRANSCRIBED TEXT ===\n\n{resp}\n")
    return 0


def mode_navigate() -> int:
    target = input("  Describe the target (e.g. 'Chrome icon'): ").strip()
    if not target:
        print("  Cancelled.")
        return 0
    depth_str = input("  Zoom depth (default 2): ").strip() or "2"
    depth = int(depth_str)

    print(f"\n  [NAVIGATE] Target: {target}")
    sw, sh = _screen_size()
    bounds = [0, 0, sw, sh]
    cx, cy = 0, 0

    for level in range(depth):
        if _check_abort():
            return 1
        tag = f"nav_L{level}"
        path = _ss_path(tag)
        if level == 0:
            _screenshot(path, grid=True)
        else:
            _crop_screenshot(path, bounds)
        print(f"  Zoom level {level + 1}/{depth}: {path}")

        prompt = (
            "The screen is divided into a 3x3 grid numbered 1-9 "
            "(top-left to bottom-right, left-to-right, top-to-bottom). "
            f"Which region contains: {target}? "
            "Reply with ONLY the single digit number 1-9. No explanation."
        )
        print("  Asking LLM for region...")
        try:
            resp = _ask_llm(prompt, image_path=path, max_tokens=32)
        except Exception as e:
            print(f"  ERROR: {e}")
            return 1

        region = _extract_first_int(resp)
        print(f"  LLM said: '{resp.strip()}' -> region {region}")
        if not (1 <= region <= 9):
            print("  ERROR: LLM did not return a valid region.")
            return 1

        cx, cy = _cell_center(region, bounds)
        print(f"  -> screen coordinates ({cx}, {cy})")

        if level < depth - 1:
            cell_w = (bounds[2] - bounds[0]) // 3
            cell_h = (bounds[3] - bounds[1]) // 3
            idx = region - 1
            col = idx % 3
            row = idx // 3
            new_l = bounds[0] + col * cell_w
            new_t = bounds[1] + row * cell_h
            new_r = new_l + cell_w
            new_b = new_t + cell_h
            bounds = [new_l, new_t, new_r, new_b]

    print(f"\n  Final click at ({cx}, {cy})")
    _click(cx, cy)
    print("  Done.")
    return 0


def mode_highlight() -> int:
    target = input("  Describe the text (e.g. 'paragraph about inflation'): ").strip()
    if not target:
        print("  Cancelled.")
        return 0
    depth_str = input("  Zoom depth (default 2): ").strip() or "2"
    depth = int(depth_str)

    print(f"\n  [HIGHLIGHT] Target: {target}")
    sw, sh = _screen_size()
    bounds = [0, 0, sw, sh]
    cx, cy = 0, 0

    for level in range(depth):
        if _check_abort():
            return 1
        tag = f"hl_L{level}"
        path = _ss_path(tag)
        if level == 0:
            _screenshot(path, grid=True)
        else:
            _crop_screenshot(path, bounds)
        print(f"  Zoom level {level + 1}/{depth}: {path}")

        prompt = (
            "The screen is divided into a 3x3 grid numbered 1-9 "
            f"Which region contains the text: {target}? "
            "Reply with ONLY the single digit number 1-9. No explanation."
        )
        print("  Asking LLM for region...")
        try:
            resp = _ask_llm(prompt, image_path=path, max_tokens=32)
        except Exception as e:
            print(f"  ERROR: {e}")
            return 1

        region = _extract_first_int(resp)
        print(f"  LLM said: '{resp.strip()}' -> region {region}")
        if not (1 <= region <= 9):
            print("  ERROR: Invalid region.")
            return 1

        cx, cy = _cell_center(region, bounds)
        if level < depth - 1:
            cell_w = (bounds[2] - bounds[0]) // 3
            cell_h = (bounds[3] - bounds[1]) // 3
            idx = region - 1
            col = idx % 3
            row = idx // 3
            bounds = [
                bounds[0] + col * cell_w,
                bounds[1] + row * cell_h,
                bounds[0] + col * cell_w + cell_w,
                bounds[1] + row * cell_h + cell_h,
            ]

    print(f"\n  Clicking target at ({cx}, {cy})")
    _click(cx, cy)
    time.sleep(0.3)
    if _check_abort():
        return 1

    # Default to triple-click for reliability
    print("  Selecting text with triple-click...")
    _triple_click(cx, cy)
    time.sleep(0.3)
    if _check_abort():
        return 1

    print("  Copying to clipboard (Ctrl+C)...")
    _key_combo(0x11, 0x43)  # VK_CONTROL, 'C'
    print("  Done. Text copied to clipboard.")
    return 0


# ---------------------------------------------------------------------------
# Main menu
# ---------------------------------------------------------------------------

def main() -> int:
    try:
        _ensure_dll()
    except FileNotFoundError as e:
        print(f"ERROR: {e}")
        print("  Build the DLL first:  src\\build.bat")
        return 1

    log = _log_path()
    _core.vn_log_init(str(log).encode("utf-8"))
    _start_hotkeys()

    print("=" * 60)
    print("  Vision Navigator")
    print("  (C DLL + Python + llava-phi3 + Win32 input + global hotkeys)")
    print("=" * 60)
    print()
    print("  HOTKEYS (global, work from any window):")
    print("    Ctrl+Alt+P = Pause   Ctrl+Alt+R = Resume")
    print("    Ctrl+Alt+Q = Abort   Ctrl+Alt+C = Emergency release")
    print()

    try:
        while True:
            print()
            print("  [1] Describe  - screenshot -> LLM describes what it sees")
            print("  [2] Read      - screenshot -> LLM transcribes all text")
            print("  [3] Navigate  - find element via 3x3 grid + click")
            print("  [4] Highlight - find text via grid + select + Ctrl+C")
            print("  [0] Back to main menu")
            print()
            choice = input("  Choice: ").strip()

            if choice == "0":
                print("  Returning to main menu.")
                break
            elif choice == "1":
                mode_describe()
            elif choice == "2":
                mode_read()
            elif choice == "3":
                mode_navigate()
            elif choice == "4":
                mode_highlight()
            else:
                print("  Invalid choice.")

            try:
                input("\n  Press Enter to continue...")
            except (EOFError, KeyboardInterrupt):
                print("\n  Goodbye!")
                break
    finally:
        _stop_hotkeys()
        _core.vn_log_close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
