# -*- coding: utf-8 -*-
"""证件照抽取优化的回归测试。"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import threading
import unittest
from unittest import mock

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from PIL import Image, ImageDraw  # noqa: E402

from app import avatar, db  # noqa: E402


def _portrait(w: int = 300, h: int = 420) -> Image.Image:
    im = Image.new("RGB", (w, h), (40, 90, 170))
    draw = ImageDraw.Draw(im)
    draw.ellipse((int(w * 0.28), int(h * 0.12), int(w * 0.72), int(h * 0.55)),
                 fill=(230, 180, 150))
    draw.rectangle((int(w * 0.20), int(h * 0.55), int(w * 0.80), h),
                   fill=(30, 45, 80))
    return im


class AvatarExtractOptimizationTest(unittest.TestCase):
    def test_large_embedded_photo_is_not_rejected_by_intrinsic_side(self):
        """300dpi 证件照原始像素常超过旧上限 2000px，但页面占位很小，应能抽出。"""
        import pymupdf
        tmp = tempfile.mkdtemp(prefix="avatar-pdf-")
        pdf_path = os.path.join(tmp, "resume.pdf")
        img_path = os.path.join(tmp, "photo.png")
        _portrait(2600, 3400).save(img_path)
        doc = pymupdf.open()
        page = doc.new_page(width=595, height=842)
        page.insert_text((50, 80), "Resume text", fontsize=12)
        # 实际占位约 0.02 页面面积，远小于整页扫描
        page.insert_image(pymupdf.Rect(450, 40, 550, 172), filename=img_path)
        doc.save(pdf_path)
        doc.close()
        # 测试用椭圆合成"人像"不保证 YuNet 能识别；这里验证的是大图不再被尺寸上限淘汰。
        with mock.patch.object(avatar, "_face_detector", return_value=None):
            data = avatar.extract(pdf_path)
        self.assertIsNotNone(data)
        self.assertGreater(len(data), 1000)

    def test_beige_document_page_not_mistaken_for_skin(self):
        """米色纸张简历整页不能被 YCbCr 肤色规则误判为证件照。"""
        im = Image.new("RGB", (220, 300), (238, 225, 200))
        draw = ImageDraw.Draw(im)
        for y in range(20, 280, 14):
            draw.line((20, y, 200, y), fill=(70, 60, 50), width=2)
        self.assertEqual(avatar._score(im), 0.0)

    def test_backfill_retries_failed_but_skips_manually_cleared(self):
        tmp = tempfile.mkdtemp(prefix="avatar-backfill-")
        db_path = os.path.join(tmp, "t.db")
        conn = db.connect(db_path)
        try:
            c1 = db.insert_candidate(conn, {"identity_key": "av-null", "name": "甲"})
            c2 = db.insert_candidate(conn, {"identity_key": "av-fail", "name": "乙"})
            c3 = db.insert_candidate(conn, {"identity_key": "av-clear", "name": "丙"})
            conn.execute("UPDATE candidates SET avatar_path='-' WHERE id IN (?,?)",
                         (c2, c3))
            conn.commit()
            db.add_audit(conn, "candidate", str(c3), "avatar_clear", "", "去掉证件照",
                         "admin", "admin")
        finally:
            conn.close()

        seen: dict = {}
        done = threading.Event()

        def fake_loop(db_path_, avatars_dir_, ids_, retry_ids_=None, retry_failed_=False):
            seen["ids"] = list(ids_)
            seen["retry"] = set(retry_ids_ or ())
            seen["retry_failed"] = bool(retry_failed_)
            done.set()

        with mock.patch.object(avatar, "_backfill_loop", fake_loop), \
                mock.patch.object(avatar, "_BACKFILL", dict(avatar._BACKFILL)):
            state = avatar.start_backfill(db_path, os.path.join(tmp, "avatars"),
                                          retry_failed=True)
            done.wait(5)
            self.assertEqual(seen["ids"], [c1, c2])
            self.assertEqual(seen["retry"], {c2})
            self.assertNotIn(c3, seen["ids"])
            self.assertEqual(state["total"], 2)
            # 等后台线程收尾，避免影响后续测试
            th = avatar._BACKFILL_THREAD
            if th is not None:
                th.join(5)


if __name__ == "__main__":
    unittest.main()
