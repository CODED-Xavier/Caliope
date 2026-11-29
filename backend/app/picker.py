"""Windows' own file and folder pickers, opened on this PC (the app only runs on this PC, so the dialog appears here)."""
from __future__ import annotations


def _ask(kind: str, what: str, **options) -> str:
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError as exc:  # Python without Tk
        raise ValueError(f"The {what} picker is not available here. Paste the folder's address instead.") from exc
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)  # above the game window
    try:
        return getattr(filedialog, kind)(parent=root, **options) or ""
    finally:
        root.destroy()


def pick_folder(title: str = "Pick a folder") -> str:
    return _ask("askdirectory", "folder", title=title, mustexist=True)


def pick_file(title: str, filetypes: list[tuple[str, str]]) -> str:
    return _ask("askopenfilename", "file", title=title, filetypes=filetypes)
