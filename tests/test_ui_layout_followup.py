"""Regression tests for candidate header layout, age editing and 人才库 nav restoring the list."""
from __future__ import annotations

import unittest


class HeaderAndPoolNavFollowupTest(unittest.TestCase):
    def test_profile_head_avatar_size(self):
        from app import ui_v2_css
        css = ui_v2_css._CSS
        self.assertIn("padding:14px 16px!important;gap:14px!important;align-items:flex-start!important;", css)
        self.assertNotIn("gap:14px!important;align-items:center!important", css)
        self.assertIn("width:120px!important;height:120px!important;align-self:flex-start!important;", css)
        self.assertNotIn("width:68px!important;height:68px!important;border-radius:12px!important;flex:none!important;", css)
        self.assertIn(".dhead.profile-head .dhead-act{\n  margin-top:0!important;\n}", css)

    def test_empty_contact_placeholders_are_named_and_sized_like_row(self):
        from app import ui_v2_css, ui_v2_js
        css = ui_v2_css._CSS
        js = ui_v2_js._JS
        self.assertIn("content:attr(data-empty);font-size:inherit;font-weight:inherit;", css)
        self.assertIn(".dhead.profile-head .dmeta .dfacts .edv.empty::after", css)
        self.assertIn("data-empty=\"' + esc(ph + '未填') + '\"", js)
        self.assertIn("edText('edPhone', d.phone === '—' ? '' : d.phone, '电话', 136)", js)
        self.assertIn("edText('edEmail', d.email === '—' ? '' : d.email, '邮箱', 208)", js)

    def test_age_field_is_editable_in_header(self):
        from app import ui_v2_js, ui_v2_css
        js = ui_v2_js._JS
        css = ui_v2_css._CSS
        self.assertIn("function ageEditHtml(d){", js)
        self.assertIn("'<i class=\"fdsep\"></i>' + ageEditHtml(d) +", js)
        self.assertNotIn("class=\"chipl agechip\"", js)
        self.assertIn("['基本信息','edAge','age']", js)
        self.assertIn("var isAge = (el.id === 'edAge');", js)
        self.assertIn("content:attr(data-empty);font-size:inherit;font-weight:inherit;", css)

    def test_clicking_pool_nav_expands_collapsed_candidate_list(self):
        from app import ui_v2_js
        js = ui_v2_js._JS
        self.assertIn("if(v === 'pool' && typeof setPoolListCollapsed === 'function'){", js)
        self.assertIn("setPoolListCollapsed(false);", js)
        self.assertIn("document.body.classList.add('list-open');", js)


if __name__ == "__main__":
    unittest.main()
