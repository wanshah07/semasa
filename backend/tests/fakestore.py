"""An in-memory stand-in for the supabase-py query builder: just the calls the runners make."""

from __future__ import annotations

import copy
import uuid
from types import SimpleNamespace


class _Not:
    def __init__(self, q):
        self.q = q

    def is_(self, col, val):
        self.q.filters.append(lambda r: r.get(col) is not None if val == "null" else r.get(col) != val)
        return self.q


def _path(row, col):
    """The value at a jsonb path. `->>` reads as text, so True is "true", the way the database answers it."""
    value = row
    for part in col.replace("->>", "->").split("->"):
        value = value.get(part) if isinstance(value, dict) else None
    if "->>" in col:
        if isinstance(value, bool):
            return "true" if value else "false"
        return None if value is None else (value if isinstance(value, str) else str(value))
    return value


class Query:
    def __init__(self, store, table):
        self.store, self.table, self.filters = store, table, []
        self.op, self.payload, self._order, self._limit, self._range = "select", None, [], None, None

    # verbs
    def select(self, *_a, **_k):
        self.op = "select"
        return self

    def insert(self, payload):
        self.op, self.payload = "insert", payload
        return self

    def upsert(self, payload, on_conflict=None, ignore_duplicates=False):
        self.op, self.payload, self._conflict, self._ignore = "upsert", payload, on_conflict, ignore_duplicates
        return self

    def update(self, payload):
        self.op, self.payload = "update", payload
        return self

    def delete(self, **_k):                      # returning="minimal" is accepted and ignored
        self.op = "delete"
        return self

    # filters
    def eq(self, c, v):
        if "->" in c:                             # a jsonb path, as PostgREST takes it: meta->>design, meta->comic->>series
            self.filters.append(lambda r: _path(r, c) == v)
            return self
        self.filters.append(lambda r: r.get(c) == v)
        return self

    def neq(self, c, v):
        self.filters.append(lambda r: r.get(c) != v)
        return self

    def lt(self, c, v):
        self.filters.append(lambda r: r.get(c) is not None and str(r.get(c)) < str(v))
        return self

    def gt(self, c, v):
        def after(r):
            x = r.get(c)
            if x is None:
                return False
            if isinstance(x, (int, float)) and isinstance(v, (int, float)):
                return x > v
            return str(x) > str(v)
        self.filters.append(after)
        return self

    def gte(self, c, v):
        self.filters.append(lambda r: r.get(c) is not None and str(r.get(c)) >= str(v))
        return self

    def is_(self, c, v):
        self.filters.append(lambda r: r.get(c) is None if v == "null" else r.get(c) == v)
        return self

    def like(self, c, pattern):
        import re as _re
        rx = _re.compile("^" + ".*".join(_re.escape(p) for p in str(pattern).split("%")) + "$", _re.S)
        self.filters.append(lambda r: r.get(c) is not None and bool(rx.match(str(r.get(c)))))
        return self

    def contains(self, c, vals):
        if isinstance(vals, dict):               # jsonb @> {...}: every key given, with that value
            self.filters.append(lambda r: isinstance(r.get(c), dict) and all(r[c].get(k) == v for k, v in vals.items()))
            return self
        vals = list(vals)
        self.filters.append(lambda r: isinstance(r.get(c), list) and all(v in r.get(c) for v in vals))
        return self

    def in_(self, c, vals):
        vals = list(vals)
        self.filters.append(lambda r: r.get(c) in vals)
        return self

    @property
    def not_(self):
        return _Not(self)

    def order(self, col, desc=False):
        self._order.append((col, desc))
        return self

    def limit(self, n):
        self._limit = n
        return self

    def range(self, start, end):
        self._range = (start, end)
        return self

    def execute(self):
        rows = self.store.tables.setdefault(self.table, [])
        if self.op == "insert":
            items = self.payload if isinstance(self.payload, list) else [self.payload]
            out = []
            for it in items:
                row = {"id": str(uuid.uuid4()), "status": None, **copy.deepcopy(it)}
                row.setdefault("updated_at", self.store.now)
                rows.append(row)
                out.append(copy.deepcopy(row))
            return SimpleNamespace(data=out)
        if self.op == "upsert":
            items = self.payload if isinstance(self.payload, list) else [self.payload]
            out = []
            for it in items:
                cols = [c.strip() for c in str(self._conflict or "").split(",") if c.strip()]   # "a" or "a,b"
                key = tuple(it.get(c) for c in cols) if cols else None
                old = next((r for r in rows if key is not None and tuple(r.get(c) for c in cols) == key), None)
                if old is not None:
                    if not self._ignore:
                        old.update(copy.deepcopy(it))
                        out.append(copy.deepcopy(old))
                    continue
                row = {"id": str(uuid.uuid4()), **copy.deepcopy(it)}
                rows.append(row)
                out.append(copy.deepcopy(row))
            return SimpleNamespace(data=out)
        hit = [r for r in rows if all(f(r) for f in self.filters)]
        if self.op == "update":
            for r in hit:
                r.update(copy.deepcopy(self.payload))
            return SimpleNamespace(data=copy.deepcopy(hit))
        if self.op == "delete":
            self.store.tables[self.table] = [r for r in rows if r not in hit]
            return SimpleNamespace(data=hit)
        for col, desc in reversed(self._order):
            hit.sort(key=lambda r, c=col: (r.get(c) is None, str(r.get(c))), reverse=desc)
        if self._range is not None:
            hit = hit[self._range[0]: self._range[1] + 1]
        if self._limit is not None:
            hit = hit[: self._limit]
        if self.store.max_rows is not None:          # like PostgREST's max_rows (Supabase: 1000)
            hit = hit[: self.store.max_rows]
        return SimpleNamespace(data=copy.deepcopy(hit))


class FakeStore:
    def __init__(self, **tables):
        self.tables = {k: copy.deepcopy(v) for k, v in tables.items()}
        self.now = "2026-09-24T00:00:00+00:00"
        self.max_rows = None
        self.removed: list[tuple[str, list[str]]] = []
        self.listing: dict[str, list[str]] = {}          # folder -> file names, what storage.list() answers
        self.remove_error: Exception | None = None       # raised by storage.remove() when set
        self.uploaded: dict[str, bytes] = {}             # path -> bytes, what storage.upload() was handed
        store = self

        class _Bucket:
            def __init__(self, name):
                self.name = name

            def remove(self, paths):
                if store.remove_error:
                    raise store.remove_error
                store.removed.append((self.name, list(paths)))

            def upload(self, path, data, options=None):
                store.uploaded[path] = data

            def create_signed_url(self, path, seconds):
                return {"signedURL": f"https://x.supabase.co/storage/v1/object/sign/{self.name}/{path}?token=t"}

            def get_public_url(self, path):
                return f"https://x.supabase.co/storage/v1/object/public/{self.name}/{path}"

            def list(self, folder, options=None):
                # a name is a bare entry; a dict is passed through (a file carries id/created_at/metadata, a folder id None)
                return [n if isinstance(n, dict) else {"name": n} for n in store.listing.get(folder, [])]

        self.storage = SimpleNamespace(from_=_Bucket)

    def table(self, name):
        return Query(self, name)
