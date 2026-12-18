# -*- coding: utf-8 -*-
"""提案实时性回归：阶段推进后旧提案可安全继续推进、重发刷新快照、UI 即时刷新档案。"""
from __future__ import annotations

import os
import tempfile
import unittest

from app import actions, db


class ProposalFreshnessTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="prop-fresh-")
        self.dbp = os.path.join(self.tmp, "t.db")
        conn = db.connect(self.dbp)
        try:
            self.cid = db.insert_candidate(conn, {
                "identity_key": "pf-1", "name": "张砺银", "edu_level": "博士",
                "school": "西安交通大学"})
            self.aid = db.insert_application(conn, {
                "candidate_id": self.cid, "stage": "新投递", "channel": "邮箱"})
        finally:
            conn.close()

    def _conn(self):
        return db.connect(self.dbp)

    def test_stale_forward_stage_proposal_still_executes(self):
        conn = self._conn()
        try:
            pid = db.create_proposal(
                conn, "copilot-1", "set_stage",
                {"application_id": self.aid, "stage": "待面试"},
                "把 张砺银 的投递 #%d 从「新投递」推进到「待面试」" % self.aid)
            # HR 在确认提案前手工把阶段改成了「初筛通过」
            db.set_application_stage(conn, self.aid, "初筛通过",
                                     operator="hr", role="hr")
            card = db.card_for_proposal(conn, pid)
            self.assertIn("从「初筛通过」推进到「待面试」", card["summary"])
        finally:
            conn.close()
        r = actions.apply_proposal(self.dbp, pid, "approve", operator="hr", role="hr")
        self.assertTrue(r.get("ok"), r)
        self.assertEqual(r.get("stale_stage_updated", {}).get("current"), "初筛通过")
        self.assertIn("按当前阶段继续推进", r.get("message") or "")
        conn = self._conn()
        try:
            self.assertEqual(db.get_application(conn, self.aid).get("stage"), "待面试")
            self.assertEqual(db.get_proposal(conn, pid).get("status"), "已执行")
        finally:
            conn.close()

    def test_stale_backward_stage_proposal_still_blocked(self):
        conn = self._conn()
        try:
            pid = db.create_proposal(
                conn, "copilot-2", "set_stage",
                {"application_id": self.aid, "stage": "初筛通过"},
                "把 张砺银 推进到初筛通过")
            db.set_application_stage(conn, self.aid, "待面试",
                                     operator="hr", role="hr")
        finally:
            conn.close()
        r = actions.apply_proposal(self.dbp, pid, "approve", operator="hr", role="hr")
        self.assertFalse(r.get("ok"), r)
        self.assertIn("刷新", r.get("error") or "")
        conn = self._conn()
        try:
            self.assertEqual(db.get_application(conn, self.aid).get("stage"), "待面试")
        finally:
            conn.close()

    def test_resending_same_action_refreshes_existing_pending_proposal(self):
        conn = self._conn()
        try:
            key = "agent:stage-dedup"
            pid1 = db.create_proposal(
                conn, "copilot-3", "set_stage",
                {"application_id": self.aid, "stage": "待面试"},
                "把 张砺银 的投递 #%d 从「新投递」推进到「待面试」" % self.aid,
                dedup_key=key)
            db.set_application_stage(conn, self.aid, "初筛通过",
                                     operator="hr", role="hr")
            pid2 = db.create_proposal(
                conn, "copilot-3", "set_stage",
                {"application_id": self.aid, "stage": "待面试"},
                "把 张砺银 的投递 #%d 从「初筛通过」推进到「待面试」" % self.aid,
                dedup_key=key)
            self.assertEqual(pid1, pid2, "同一逻辑动作复用提案，不堆重复行")
            row = db.get_proposal(conn, pid1)
            args = row.get("args") or {}
            self.assertEqual(args.get("expected_stage"), "初筛通过",
                             "复用提案必须刷新 expected_stage 快照")
            self.assertIn("从「初筛通过」推进到", row.get("summary") or "")
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM proposals WHERE status='待确认'").fetchone()[0], 1)
        finally:
            conn.close()

    def test_proposal_live_summary_tracks_current_stage(self):
        conn = self._conn()
        try:
            pid = db.create_proposal(
                conn, "copilot-4", "set_stage",
                {"application_id": self.aid, "stage": "待面试"},
                "把 张砺银 的投递 #%d 从「新投递」推进到「待面试」" % self.aid)
            db.set_application_stage(conn, self.aid, "初筛通过",
                                     operator="hr", role="hr")
            p = db.get_proposal(conn, pid)
            s = db.proposal_live_summary(conn, p)
            self.assertIn("从「初筛通过」推进到「待面试」", s)
        finally:
            conn.close()

    def test_ui_refreshes_profile_and_copilot_context_after_proposal(self):
        from app import ui_v2_js
        js = ui_v2_js._JS
        self.assertIn("function refreshAfterProposal()", js)
        self.assertIn("refreshDetailKeepCockpit({force: true})", js)
        self.assertIn("refreshAfterProposal();", js)
        self.assertIn("ev.type === 'tool_result'", js)


if __name__ == "__main__":
    unittest.main()
