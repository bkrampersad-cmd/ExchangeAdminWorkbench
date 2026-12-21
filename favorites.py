"""Favorites: the tools you use most, one list per account (or one shared list, Settings).

Stored with the account (profile["favorites"]) or, when Settings › "Same favorites for every account" is on,
in cfg["favorites_all"]. Shape:

    {"groups": ["Daily", "Leavers"],                       # headings, in order ("" = no heading, always first)
     "items": [{"id", "key", "label", "values", "group"}]} # key = a sub-tab key ("tool:trace", "mailboxes")

"values" (optional) are saved inputs: opening the favorite fills the tool's form with them, and a read-only
tool can run straight away. Passwords are never saved.

Last-run times live in cfg["tool_last_run"][account id][key] (ISO time).
"""

import uuid
from datetime import datetime

SUGGESTED = ["tool:e_whysignin", "tool:mail_why", "tool:e_password", "tool:folder_sizes", "tool:trace", "tool:quarantine"]


def new_item(key, label=None, values=None, group=""):
    return {"id": uuid.uuid4().hex[:10], "key": key, "label": label or None, "values": values or None, "group": group or ""}


def suggested(valid=None):
    return {"groups": [], "items": [new_item(k) for k in SUGGESTED if valid is None or k in valid]}


class Favorites:
    """Reads and writes the current favorites list through the app (so it follows account switches)."""

    def __init__(self, app, valid_keys):
        self.app = app
        self.valid = set(valid_keys)

    # ------------------------------------------------------------- storage
    @property
    def shared(self):
        return bool(self.app.cfg.get("favorites_shared"))

    def _clean(self, data):
        data = dict(data or {})
        data["groups"] = [g for g in (data.get("groups") or []) if g]
        items = []
        for it in data.get("items") or []:
            if isinstance(it, dict) and it.get("key") in self.valid:
                it = dict(it)
                it.setdefault("id", uuid.uuid4().hex[:10])
                if it.get("group") and it["group"] not in data["groups"]:
                    data["groups"].append(it["group"])
                items.append(it)
        data["items"] = items
        return data

    def get(self):
        if self.shared:
            data = self.app.cfg.get("favorites_all")
            if data is None:
                prof = self.app.profile or {}
                data = prof.get("favorites") or suggested(self.valid)
                self.app.cfg["favorites_all"] = data
            return self._clean(data)
        prof = self.app.profile
        if not prof:
            data = self.app.cfg.get("favorites_noaccount")
            return self._clean(data if data is not None else suggested(self.valid))
        data = prof.get("favorites")
        if data is None:                       # a new account starts with the suggested set
            data = suggested(self.valid)
        return self._clean(data)

    def save(self, data):
        data = self._clean(data)
        if self.shared:
            self.app.cfg["favorites_all"] = data
            self.app.save_config_soon()
        elif self.app.profile:
            prof = dict(self.app.profile)
            prof["favorites"] = data
            self.app.update_profile(prof)
        else:
            self.app.cfg["favorites_noaccount"] = data
            self.app.save_config_soon()
        self.app.favorites_changed()

    def for_profile(self, pid):
        """Another account's list (for Copy favorites from…)."""
        p = next((p for p in self.app.profiles() if p["id"] == pid), None)
        return self._clean((p or {}).get("favorites") or suggested(self.valid))

    # ------------------------------------------------------------- queries
    def items(self):
        return self.get()["items"]

    def is_fav(self, key):
        """True if the tool is a favorite without saved inputs (the star on its page)."""
        return any(i["key"] == key and not i.get("values") for i in self.items())

    def count(self):
        return len(self.items())

    # ------------------------------------------------------------- changes
    def toggle(self, key):
        d = self.get()
        plain = [i for i in d["items"] if i["key"] == key and not i.get("values")]
        if plain:
            d["items"] = [i for i in d["items"] if i not in plain]
        else:
            d["items"].append(new_item(key))
        self.save(d)
        return not plain

    def add(self, key, label=None, values=None, group=""):
        d = self.get()
        d["items"].append(new_item(key, label, values, group))
        self.save(d)

    def remove(self, iid):
        d = self.get()
        d["items"] = [i for i in d["items"] if i["id"] != iid]
        self.save(d)

    def update(self, iid, **changes):
        d = self.get()
        for i in d["items"]:
            if i["id"] == iid:
                i.update(changes)
        self.save(d)

    def move(self, iid, before_iid=None, group=None):
        """Move an item in front of another (or to the end of a group)."""
        d = self.get()
        it = next((i for i in d["items"] if i["id"] == iid), None)
        if not it:
            return
        d["items"].remove(it)
        if group is not None:
            it["group"] = group
        idx = next((n for n, i in enumerate(d["items"]) if i["id"] == before_iid), None)
        if idx is None:
            # end of its group: after the last item in that group, else at the end
            last = max((n for n, i in enumerate(d["items"]) if i.get("group", "") == it["group"]), default=len(d["items"]) - 1)
            d["items"].insert(last + 1, it)
        else:
            if group is None:
                it["group"] = d["items"][idx].get("group", "")
            d["items"].insert(idx, it)
        self.save(d)

    def add_group(self, name):
        d = self.get()
        name = (name or "").strip()
        if name and name not in d["groups"]:
            d["groups"].append(name)
            self.save(d)

    def rename_group(self, old, new):
        d = self.get()
        new = (new or "").strip()
        if not new or new == old:
            return
        d["groups"] = [new if g == old else g for g in d["groups"]]
        for i in d["items"]:
            if i.get("group") == old:
                i["group"] = new
        self.save(d)

    def delete_group(self, name):
        d = self.get()
        d["groups"] = [g for g in d["groups"] if g != name]
        for i in d["items"]:
            if i.get("group") == name:
                i["group"] = ""
        self.save(d)

    def move_group(self, name, step):
        d = self.get()
        g = d["groups"]
        if name in g:
            n = g.index(name)
            m = max(0, min(len(g) - 1, n + step))
            g.insert(m, g.pop(n))
            self.save(d)

    def replace(self, data):
        self.save(data)

    # ------------------------------------------------------------- last run
    def record_run(self, key):
        pid = (self.app.profile or {}).get("id") or "none"
        lr = dict(self.app.cfg.get("tool_last_run") or {})
        mine = dict(lr.get(pid) or {})
        mine[key] = datetime.now().isoformat(timespec="seconds")
        lr[pid] = mine
        self.app.cfg["tool_last_run"] = lr

    def last_run(self, key):
        pid = (self.app.profile or {}).get("id") or "none"
        return ((self.app.cfg.get("tool_last_run") or {}).get(pid) or {}).get(key)
