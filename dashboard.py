"""
dashboard.py — Reusable tkinter status windows for LMAgent pipelines.

Provides live-updating status pop-ups that show:
  • Source file / path
  • Destination file / path
  • Current counts & status labels
  • A scrollable log area

Usage (fire-and-forget with live updates):
    from dashboard import StatusWindow
    win = StatusWindow("Gmail Downloader")
    win.set_field("Source", "Gmail IMAP (imap.gmail.com)")
    win.set_field("Destination", str(OUTPUT_DIR))
    win.set_status("Existing emails", "42")
    win.log("Connecting...")
    # ... do work ...
    win.log("Done.")
    win.wait_for_close()

Usage (simple info popup, auto-close):
    from dashboard import info_popup
    info_popup(
        "Question Workshop",
        source="questions.py",
        destination="Scoring Engine → results/",
        extras={"Active questions": "3", "Inactive": "2"}
    )
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk, scrolledtext
import threading
import queue
from pathlib import Path
from typing import Dict, Optional


class StatusWindow:
    """
    A live-updating status window that runs in a background thread.
    All widget updates are marshalled through an internal queue so
    they happen on the tkinter thread.
    """

    def __init__(self, title: str = "LMAgent Status", width: int = 680, height: int = 480):
        self._queue: queue.Queue = queue.Queue()
        self._closed = threading.Event()
        self._fields: Dict[str, tk.StringVar] = {}
        self._thread = threading.Thread(target=self._run_ui, args=(title, width, height), daemon=True)
        self._thread.start()

    # ------------------------------------------------------------------
    # Internal — tkinter thread
    # ------------------------------------------------------------------
    def _run_ui(self, title: str, width: int, height: int):
        self.root = tk.Tk()
        self.root.title(title)
        self.root.geometry(f"{width}x{height}")
        self.root.minsize(520, 320)

        # Top frame for fields
        self.fields_frame = ttk.LabelFrame(self.root, text="Dashboard", padding=10)
        self.fields_frame.pack(fill=tk.X, padx=10, pady=(10, 5))

        # Source / Destination get prominent placement
        self._add_field_row("Source", 0, bold=True)
        self._add_field_row("Destination", 1, bold=True)

        # Status sub-frame
        self.status_frame = ttk.LabelFrame(self.root, text="Status", padding=10)
        self.status_frame.pack(fill=tk.X, padx=10, pady=5)

        # Log area
        self.log_frame = ttk.LabelFrame(self.root, text="Log", padding=(5, 5))
        self.log_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        self.log_box = scrolledtext.ScrolledText(
            self.log_frame, wrap=tk.WORD, state=tk.DISABLED, height=10
        )
        self.log_box.pack(fill=tk.BOTH, expand=True)

        # Close button
        self.btn_frame = ttk.Frame(self.root)
        self.btn_frame.pack(fill=tk.X, padx=10, pady=(0, 10))
        ttk.Button(self.btn_frame, text="Close", command=self._on_close).pack(side=tk.RIGHT)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._process_queue()
        self.root.mainloop()

    def _add_field_row(self, label: str, row: int, bold: bool = False):
        var = tk.StringVar(value="—")
        self._fields[label] = var
        lbl = ttk.Label(self.fields_frame if row < 2 else self.status_frame, text=f"{label}:")
        lbl.grid(row=row % 2, column=0, sticky=tk.W, padx=(0, 8))
        val = ttk.Label(
            self.fields_frame if row < 2 else self.status_frame,
            textvariable=var,
            font=("Segoe UI", 9, "bold") if bold else ("Segoe UI", 9),
        )
        val.grid(row=row % 2, column=1, sticky=tk.W)

    def _on_close(self):
        self._closed.set()
        try:
            self.root.destroy()
        except Exception:
            pass

    def _process_queue(self):
        try:
            while True:
                msg = self._queue.get_nowait()
                self._handle_msg(msg)
        except queue.Empty:
            pass
        if not self._closed.is_set():
            self.root.after(100, self._process_queue)

    def _handle_msg(self, msg):
        if not msg:
            return
        kind = msg[0]
        if kind == "log":
            self._append_log(msg[1])
        elif kind == "field":
            key, val = msg[1], msg[2]
            if key not in self._fields:
                # Dynamically add new field
                row = len(self._fields)
                self._add_field_row(key, row)
            self._fields[key].set(val)
        elif kind == "close":
            self._on_close()

    def _append_log(self, text: str):
        self.log_box.configure(state=tk.NORMAL)
        self.log_box.insert(tk.END, text + "\n")
        self.log_box.see(tk.END)
        self.log_box.configure(state=tk.DISABLED)

    # ------------------------------------------------------------------
    # Public API — safe to call from any thread
    # ------------------------------------------------------------------
    def log(self, text: str):
        """Append a line to the log area."""
        self._queue.put(("log", str(text)))

    def set_field(self, key: str, value: str):
        """Set a labeled field (Source, Destination, or any custom key)."""
        self._queue.put(("field", key, str(value)))

    def set_status(self, key: str, value: str):
        """Alias for set_field, placed in the Status section."""
        self.set_field(key, value)

    def close(self):
        """Close the window."""
        self._queue.put(("close",))

    def wait_for_close(self, timeout: Optional[float] = None):
        """Block until the user closes the window (or timeout expires)."""
        self._closed.wait(timeout=timeout)

    def is_closed(self) -> bool:
        """Check whether the window has been closed."""
        return self._closed.is_set()


# ----------------------------------------------------------------------
# Convenience one-shot popup
# ----------------------------------------------------------------------

def info_popup(
    title: str,
    source: str,
    destination: str,
    extras: Optional[Dict[str, str]] = None,
    auto_close_ms: int = 0,
) -> StatusWindow:
    """
    Open a simple info window showing source, destination, and extra stats.
    Returns the StatusWindow instance so the caller can close it later.

    If auto_close_ms > 0, the window will close itself after that many
    milliseconds (useful for brief "Running..." notifications).
    """
    win = StatusWindow(title)
    win.set_field("Source", source)
    win.set_field("Destination", destination)
    if extras:
        for k, v in extras.items():
            win.set_field(k, v)

    if auto_close_ms > 0:
        def _delayed_close():
            import time
            time.sleep(auto_close_ms / 1000.0)
            win.close()
        threading.Thread(target=_delayed_close, daemon=True).start()

    return win


# ----------------------------------------------------------------------
# Helpers for building dashboard data from project paths
# ----------------------------------------------------------------------

def file_summary(path: Path) -> str:
    """Return a human-friendly string for a path."""
    if not path.exists():
        return f"{path} (not yet created)"
    if path.is_dir():
        count = len(list(path.glob("*")))
        return f"{path} ({count} items)"
    size = path.stat().st_size
    size_str = f"{size / 1024:.1f} KB" if size < 1024 * 1024 else f"{size / (1024 * 1024):.1f} MB"
    return f"{path} ({size_str})"


# ----------------------------------------------------------------------
# Paste dialog for article capture
# ----------------------------------------------------------------------

def text_paste_dialog(title: str, headline: str, url: str = "") -> tuple[Optional[str], str]:
    """
    Open a modal tkinter dialog with a multi-line text box.

    Returns:
        (text, action) where action is one of:
        - "continue": save the text and move to the next article
        - "skip": skip this article
        - "quit": save the text (if any) and quit capture
    """
    import tkinter as tk
    from tkinter import ttk, scrolledtext

    result: list[tuple[Optional[str], str]] = [(None, "skip")]

    root = tk.Tk()
    root.title(title)
    root.geometry("720x520")
    root.minsize(500, 300)

    # Bring to front briefly so the user notices it
    root.attributes("-topmost", True)
    root.after(100, lambda: root.attributes("-topmost", False))

    # Info frame
    info = ttk.Frame(root, padding=10)
    info.pack(fill=tk.X)
    ttk.Label(info, text="Headline:", font=("Segoe UI", 9, "bold")).pack(anchor=tk.W)
    ttk.Label(info, text=headline, wraplength=680).pack(anchor=tk.W, pady=(0, 5))
    if url:
        ttk.Label(info, text="URL:", font=("Segoe UI", 9, "bold")).pack(anchor=tk.W)
        ttk.Label(info, text=url, foreground="blue", wraplength=680).pack(anchor=tk.W, pady=(0, 5))

    # Text box
    text_box = scrolledtext.ScrolledText(root, wrap=tk.WORD, height=20)
    text_box.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
    text_box.focus_set()

    # Buttons
    btn_frame = ttk.Frame(root, padding=10)
    btn_frame.pack(fill=tk.X)

    def get_text() -> Optional[str]:
        raw = text_box.get("1.0", tk.END).strip()
        return raw if raw else None

    def on_continue():
        result[0] = (get_text(), "continue")
        root.destroy()

    def on_skip():
        result[0] = (None, "skip")
        root.destroy()

    def on_save_and_quit():
        result[0] = (get_text(), "quit")
        root.destroy()

    ttk.Button(btn_frame, text="Save & Quit (Ctrl+Q)", command=on_save_and_quit).pack(side=tk.RIGHT, padx=(5, 0))
    ttk.Button(btn_frame, text="Skip (Ctrl+S)", command=on_skip).pack(side=tk.RIGHT, padx=(5, 0))
    ttk.Button(btn_frame, text="Continue (Ctrl+Enter)", command=on_continue).pack(side=tk.RIGHT)

    root.bind("<Control-Return>", lambda _e: on_continue())
    root.bind("<Control-s>", lambda _e: on_skip())
    root.bind("<Control-S>", lambda _e: on_skip())
    root.bind("<Control-q>", lambda _e: on_save_and_quit())
    root.bind("<Control-Q>", lambda _e: on_save_and_quit())
    root.protocol("WM_DELETE_WINDOW", on_skip)
    root.mainloop()

    return result[0]
