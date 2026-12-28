"""
Item search for the invoice screens (cashier and admin).

  * Barcode: an exact barcode match always wins (this is what a scanner sends).
  * Name: matches any part of the name. Several words can be typed in any order,
    so "milk peak" finds "Peak Milk 400g".
  * Keyboard focus never leaves the typing box. Arrow keys move through the
    suggestions, Enter selects, and the mouse works too.
"""

import re


def _like_escape(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def find_by_barcode(db, code):
    code = (code or "").strip()
    if not code:
        return None
    db.connect()
    try:
        db.cursor.execute("SELECT * FROM items WHERE barcode = %s LIMIT 1", (code,))
        return db.cursor.fetchone()
    finally:
        db.close()


def search_items(db, text, limit=10):
    """Return up to `limit` matching items (best matches first)."""
    text = (text or "").strip()
    if not text:
        return []
    words = [w for w in re.split(r"\s+", text) if w]
    where = " AND ".join(["item_name LIKE %s"] * len(words))
    params = [f"%{_like_escape(w)}%" for w in words]

    # Also allow a partly typed barcode
    barcode_clause = ""
    if text.isdigit() and len(text) >= 4:
        barcode_clause = " OR barcode LIKE %s"
        params.append(f"{_like_escape(text)}%")

    sql = (
        "SELECT * FROM items WHERE (" + where + ")" + barcode_clause +
        " ORDER BY (barcode = %s) DESC, (item_name LIKE %s) DESC, item_name LIMIT %s"
    )
    params += [text, f"{_like_escape(text)}%", int(limit)]

    db.connect()
    try:
        db.cursor.execute(sql, params)
        return db.cursor.fetchall()
    finally:
        db.close()


def resolve_item(db, text):
    """Find the one item a cashier means: exact barcode, then exact name, then best match."""
    text = (text or "").strip()
    if not text:
        return None
    item = find_by_barcode(db, text)
    if item:
        return item
    db.connect()
    try:
        db.cursor.execute("SELECT * FROM items WHERE item_name = %s LIMIT 1", (text,))
        item = db.cursor.fetchone()
    finally:
        db.close()
    if item:
        return item
    matches = search_items(db, text, limit=1)
    return matches[0] if matches else None


class ItemSearchBox:
    """Adds live search, arrow keys, Enter and mouse selection to an Entry + Listbox pair."""

    NAV_KEYS = {"Up", "Down", "Return", "KP_Enter", "Escape", "Tab",
                "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R",
                "Left", "Right", "Home", "End", "Caps_Lock"}

    def __init__(self, db, entry, listbox, show, hide, on_select, on_submit, currency, delay_ms=150):
        """
        show()/hide():  put the suggestion list on screen / take it away
        on_select(item): an item was chosen from the suggestions
        on_submit():     Enter pressed with nothing highlighted (barcode scan or typed name)
        """
        self.db, self.entry, self.listbox = db, entry, listbox
        self.show, self.hide = show, hide
        self.on_select, self.on_submit = on_select, on_submit
        self.currency = currency
        self.delay_ms = delay_ms
        self.items = []
        self._after_id = None

        # The list can never take keyboard focus away from the typing box
        listbox.configure(takefocus=0, exportselection=False, activestyle='none')

        entry.bind('<KeyRelease>', self._key_release, add='+')
        entry.bind('<Down>', self._down, add='+')
        entry.bind('<Up>', self._up, add='+')
        entry.bind('<Return>', self._return)
        entry.bind('<KP_Enter>', self._return)
        entry.bind('<Escape>', self._escape, add='+')
        listbox.bind('<ButtonRelease-1>', self._click)

    # -- typing ---------------------------------------------------------
    def _key_release(self, event):
        if event.keysym in self.NAV_KEYS:
            return
        if self._after_id:
            self.entry.after_cancel(self._after_id)
        self._after_id = self.entry.after(self.delay_ms, self.refresh)

    def refresh(self):
        self._after_id = None
        text = self.entry.get().strip()
        self.listbox.delete(0, 'end')
        self.items = []
        if not text:
            self.hide()
            return
        try:
            self.items = search_items(self.db, text, limit=10)
        except Exception:
            self.hide()
            return
        if not self.items:
            self.hide()
            return
        for item in self.items:
            self.listbox.insert(
                'end',
                f"{item['item_name']} - {self.currency}{item['selling_price']:,.2f} ({item['quantity']} available)")
        self.show()

    # -- keyboard -------------------------------------------------------
    def _visible(self):
        return bool(self.items) and self.listbox.winfo_ismapped()

    def _move(self, step):
        if not self._visible():
            return 'break'
        current = self.listbox.curselection()
        index = (current[0] + step) if current else (0 if step > 0 else len(self.items) - 1)
        index = max(0, min(len(self.items) - 1, index))
        self.listbox.selection_clear(0, 'end')
        self.listbox.selection_set(index)
        self.listbox.see(index)
        return 'break'

    def _down(self, event):
        return self._move(1)

    def _up(self, event):
        return self._move(-1)

    def _escape(self, event):
        self.hide()

    def _return(self, event):
        if self._after_id:
            self.entry.after_cancel(self._after_id)
            self._after_id = None
        current = self.listbox.curselection() if self._visible() else ()
        if current:
            self._choose(current[0])
        else:
            self.on_submit()
        return 'break'

    # -- mouse ----------------------------------------------------------
    def _click(self, event):
        index = self.listbox.nearest(event.y)
        if 0 <= index < len(self.items):
            self._choose(index)
        return 'break'

    def _choose(self, index):
        item = self.items[index]
        self.hide()
        self.on_select(item)
