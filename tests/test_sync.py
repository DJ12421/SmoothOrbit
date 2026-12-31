from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
import json
import os
import threading
import unittest

from smoothorbit import bridge
from smoothorbit.ledger import Ledger

EVENT = dict(title="Check",start=1800000000,end=1800003600,all_day=False)


class LauncherTests(unittest.TestCase):
    def test_data_upgrade_preserves_original_and_existing_destination(self):
        with TemporaryDirectory() as temp:
            legacy = Path(temp) / "legacy"
            legacy.mkdir()
            old_ledger = legacy / "events.sqlite"
            old_ledger.write_bytes(b"previous ledger")
            root = Path(temp) / "SmoothOrbit"

            bridge.prepare_data_dir(root, legacy)
            self.assertEqual((root / old_ledger.name).read_bytes(), old_ledger.read_bytes())

            (root / old_ledger.name).write_bytes(b"new ledger")
            bridge.prepare_data_dir(root, legacy)
            self.assertEqual((root / old_ledger.name).read_bytes(), b"new ledger")
            self.assertEqual(old_ledger.read_bytes(), b"previous ledger")

    def test_installed_launcher_uses_packaged_clients(self):
        root = Path("installed")
        with patch.object(bridge.sys, "frozen", True, create=True), \
             patch.object(bridge.sys, "_MEIPASS", str(root / "_internal"), create=True), \
             patch.object(bridge.sys, "executable", str(root / "SmoothOrbit.exe")), \
             patch("ctypes.windll") as loader, patch.object(bridge.subprocess, "Popen") as start:
            bridge.launch_clients()

        winorbit = root / "clients" / "WinOrbit" / "WinOrbit.exe"
        smooth = root / "clients" / "smooth.exe"
        start.assert_any_call([str(winorbit), "--startup"], cwd=winorbit.parent)
        start.assert_any_call([str(smooth)], cwd=smooth.parent)
        self.assertEqual(start.call_count, 2)
        loader.kernel32.SetDllDirectoryW.assert_called_with(str(root / "_internal"))


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.original = bridge.ROOT
        bridge.ROOT = self.root
        self.addCleanup(setattr, bridge, "ROOT", self.original)
        self.book = Ledger(self.root/"test.sqlite")
        self.addCleanup(self.book.db.close)
        self.wake = threading.Event()

    def test_win_create_smooth_edit_restart_delete(self):
        batch = dict(receipt="first", edits=[dict(id="a",base=0,value=EVENT)])
        bridge.save(self.root/"win.pending", batch)
        bridge.process(self.book,self.wake)
        bridge.process(self.book,self.wake)
        row, = self.book.rows()
        self.assertEqual(json.loads((self.root/"win.ack").read_text()), "first")
        bridge.save(self.root/"smooth.delta", dict(id="a",base=row["rev"],value=dict(row,title="Edited")))
        bridge.process(self.book,self.wake)
        restarted = Ledger(self.root/"test.sqlite")
        try:
            edited, = restarted.rows()
            self.assertEqual(edited["title"], "Edited")
            restarted.apply("delete",[dict(id="a",base=edited["rev"],value=None)])
            bridge.process(restarted,self.wake)
            self.assertEqual(json.loads((self.root/"events.json").read_text()), [])
            self.assertTrue(restarted.get("a")["dirty"])
        finally:
            restarted.db.close()

    def test_conflicting_remote_and_local_updates(self):
        self.book.remote("x", EVENT, "1")
        self.book.apply("update",[dict(id="x",base=1,value=dict(EVENT,title="local"))])
        self.book.remote("x",dict(EVENT,title="remote"),"2")
        self.book.remote("x",dict(EVENT,title="remote"),"2")
        self.assertEqual(sorted(r["title"] for r in self.book.rows()),["local (conflict copy)","remote"])

    def test_retry_insert_after_lost_reply(self):
        api=Mock()
        error=RuntimeError()
        error.status_code=409
        api.insert.return_value.execute.side_effect=error
        body=bridge.as_body(EVENT)
        api.get.return_value.execute.return_value=dict(body,id="a",etag="1")
        api.list.return_value.execute.side_effect=[dict(items=[],nextSyncToken="t"),dict(items=[])]
        self.book.apply("new",[dict(id="a",base=0,value=EVENT)])
        bridge.cloud_cycle(self.book,api)
        self.assertEqual(len(self.book.rows()),1)
        self.assertFalse(self.book.get("a")["dirty"])

    def test_google_delete_during_offline_edit(self):
        self.book.remote("x",EVENT,"1")
        self.book.apply("local",[dict(id="x",base=1,value=dict(EVENT,title="moved"))])
        self.book.remote("x",None,None)
        copy,=self.book.rows()
        self.assertEqual(copy["title"],"moved (conflict copy)")
        self.assertNotEqual(copy["id"],"x")

    def test_primary_cursor_imports_and_deletes_outside_view(self):
        api=Mock()
        item=dict(bridge.as_body(EVENT),id="a",etag="t1")
        api.list.return_value.execute.side_effect=[dict(items=[item],nextSyncToken="c1"),
            dict(items=[dict(id="a",status="cancelled")],nextSyncToken="c2")]
        bridge.pull_single_events(self.book,api)
        self.assertEqual(len(self.book.rows()),1)
        bridge.pull_single_events(self.book,api)
        self.assertEqual(api.list.call_args.kwargs["syncToken"],"c1")
        self.assertEqual(self.book.rows(),[])


if __name__ == "__main__":
    unittest.main()
