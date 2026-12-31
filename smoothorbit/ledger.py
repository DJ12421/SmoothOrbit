"""Durable event revisions, pending Google writes, and idempotent client receipts."""
import json
import sqlite3
import uuid

FIELDS = ("title", "start", "end", "all_day")


def content(row):
    return None if row is None else {key: row[key] for key in FIELDS}


class Ledger:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=15)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            pragma journal_mode=WAL;
            create table if not exists events (
                id text primary key, data text, rev integer not null,
                etag text, dirty integer not null);
            create table if not exists receipts (id text primary key);
        """)

    def get(self, key):
        return self.db.execute("select * from events where id=?", (key,)).fetchone()

    def put(self, key, value, tag, dirty):
        data = json.dumps(content(value)) if value is not None else None
        self.db.execute("""insert into events values (?,?,1,?,?)
            on conflict(id) do update set data=excluded.data, rev=rev+1,
            etag=excluded.etag, dirty=excluded.dirty""", (key, data, tag, dirty))

    def copy_conflict(self, value):
        if value:
            self.put(uuid.uuid4().hex, dict(value, title=value["title"]+" (conflict copy)"), None, True)

    def apply(self, receipt, edits):
        with self.db:
            if not self.db.execute("insert or ignore into receipts values (?)", (receipt,)).rowcount:
                return
            for edit in edits:
                key, value = edit["id"], content(edit.get("value"))
                old = self.get(key)
                before = json.loads(old["data"]) if old and old["data"] else None
                if before == value:
                    continue
                if old and old["rev"] != edit["base"]:
                    self.copy_conflict(value)
                    continue
                self.put(key, value, old["etag"] if old else None, True)

    def rows(self):
        return [dict(json.loads(r["data"]), id=r["id"], rev=r["rev"])
                for r in self.db.execute("select * from events where data is not null order by id")]

    def remote(self, key, value, tag):
        value = content(value)
        with self.db:
            self.db.execute("begin immediate")
            old = self.get(key)
            before = json.loads(old["data"]) if old and old["data"] else None
            if old and old["dirty"]:
                if old["etag"] == tag and before != value:
                    return
                if before != value:
                    self.copy_conflict(before)
            elif old and before == value and old["etag"] == tag:
                return
            self.put(key, value, tag, False)
