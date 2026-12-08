"""旧程序备份保留策略：每类只留最新 2 份。"""
from __future__ import annotations

import os
import tempfile
import time
import unittest
from unittest import mock

import webapp_launcher


class BackupCleanupTest(unittest.TestCase):
    def test_keeps_two_newest_per_group(self):
        base = tempfile.mkdtemp(prefix="hra-base-")
        local = tempfile.mkdtemp(prefix="hra-local-")
        upd = os.path.join(local, "HRAgentUpdates", "backups")
        os.makedirs(upd)
        paths = []
        for i in range(5):
            p = os.path.join(base, f"_program_6.0.{i}_replaced")
            os.makedirs(p)
            with open(os.path.join(p, "x.bin"), "wb") as fh:
                fh.write(b"x" * 100)
            os.utime(p, (time.time() - i * 100, time.time() - i * 100))
            paths.append(p)
        upaths = []
        for i in range(4):
            p = os.path.join(upd, f"6.0.{i}")
            os.makedirs(p)
            with open(os.path.join(p, "y.bin"), "wb") as fh:
                fh.write(b"y" * 100)
            os.utime(p, (time.time() - i * 100, time.time() - i * 100))
            upaths.append(p)
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": local}):
            out = webapp_launcher._cleanup_old_program_backups(base, keep=2, log=lambda *a: None)
        self.assertEqual(out["removed"], 5)       # 3 个 base + 2 个 updater
        self.assertEqual(len([p for p in paths if os.path.isdir(p)]), 2)
        self.assertEqual(len([p for p in upaths if os.path.isdir(p)]), 2)
        self.assertTrue(os.path.isdir(os.path.join(base, "_program_6.0.0_replaced")))


if __name__ == "__main__":
    unittest.main()
