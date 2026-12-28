"""
Remembers table column widths on each computer.

Users drag a column edge to resize it. The widths are saved to a small file in
the user's home folder and restored the next time the program opens.
"""

import json
import os

_PATH = os.path.join(os.path.expanduser("~"), ".inarius_pos_columns.json")
MIN_WIDTH = 60


def _load():
    try:
        with open(_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save(data):
    try:
        with open(_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception:
        pass  # Never let a settings problem stop the program


def apply_saved_widths(tree, key, min_width=MIN_WIDTH):
    """Set a minimum width on every column and restore any saved widths."""
    data = _load()
    for col in tree['columns']:
        try:
            tree.column(col, minwidth=min_width)
            saved = data.get(f"{key}|{col}")
            if isinstance(saved, int) and saved >= min_width:
                tree.column(col, width=saved)
        except Exception:
            pass


def remember_columns(tree, key, min_width=MIN_WIDTH):
    """Restore saved widths now and save new widths after the user drags a column."""
    apply_saved_widths(tree, key, min_width)
    if getattr(tree, "_colmem_key", None) is not None:
        tree._colmem_key = key
        return
    tree._colmem_key = key

    def note_press(event):
        # Only a press on a column edge can be a resize
        tree._colmem_resizing = tree.identify_region(event.x, event.y) == 'separator'

    def save_widths(event=None):
        if not getattr(tree, "_colmem_resizing", False):
            return
        tree._colmem_resizing = False
        try:
            data = _load()
            changed = False
            for col in tree['columns']:
                width = int(tree.column(col, 'width'))
                if width >= min_width and data.get(f"{tree._colmem_key}|{col}") != width:
                    data[f"{tree._colmem_key}|{col}"] = width
                    changed = True
            if changed:
                _save(data)
        except Exception:
            pass

    tree.bind('<ButtonPress-1>', note_press, add='+')
    tree.bind('<ButtonRelease-1>', save_widths, add='+')
