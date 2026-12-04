"""The film fallback's Generate click behind a full-page upsell (4 Dec 2026: "Skip the cooldown" swallowed the click in all five
fallback runs of a day). The modal is closed by its own "don't remind me" or its X, a button that buys something is never
pressed, and a modal that offers nothing but a purchase is left alone and reported. A real browser, as the other Nexabot
browser tests: set SEMASA_CHROME to run it."""
from __future__ import annotations

import os

import pytest

from semasa import nexabot_check as chk
from semasa import nexabot_i2v as i2v

browser = pytest.mark.skipif(not os.environ.get("SEMASA_CHROME"), reason="set SEMASA_CHROME to run a real browser")

PAGE = """<html><body>
<button id="gen" onclick="window.clicked=(window.clicked||0)+1">Generate</button>
%s
<script>window.bought = 0; window.closedBy = '';
function shut(how){ window.closedBy = how; var m = document.getElementById('m'); if (m) m.remove(); }</script>
</body></html>"""
MODAL = """<div id="m" role="presentation" class="fixed inset-0 z-[100]" style="position:fixed;inset:0;background:#000c;z-index:100">
  <div><h2>Skip the cooldown</h2>%s</div></div>"""
X = '<button aria-label="" onclick="shut(\'x\')"><svg width="10" height="10"></svg></button>'
BUY = '<button onclick="window.bought++">ADD BOOSTER · RP 6,000</button>'
LATER = '<button onclick="shut(\'later\')">DON\'T REMIND ME FOR 3 HOURS</button>'


def _open(pw, body):
    b = chk.launch_browser(pw)
    page = b.new_page(viewport={"width": 1000, "height": 700})
    page.set_content(PAGE % body)
    return b, page


@browser
def test_the_upsell_is_closed_by_its_own_dont_remind_button_and_the_purchase_is_never_pressed():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b, page = _open(pw, MODAL % (X + BUY + LATER))
        report: dict = {}
        assert i2v.dismiss_overlay(page, report, "o") is True
        assert page.evaluate("window.bought") == 0 and page.evaluate("window.closedBy") == "later"
        assert "Skip the cooldown" in report["o_seen"] and "remind me" in report["o_closed_by"]
        page.get_by_role("button", name="Generate", exact=True).first.click(timeout=3000)
        assert page.evaluate("window.clicked") == 1
        b.close()


@browser
def test_with_no_dont_remind_button_the_x_closes_it_and_still_nothing_is_bought():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b, page = _open(pw, MODAL % (BUY + X))
        report: dict = {}
        assert i2v.dismiss_overlay(page, report, "o") is True
        assert page.evaluate("window.bought") == 0 and page.evaluate("window.closedBy") == "x" and report["o_closed_by"] == "x"
        b.close()
        # a purchase button whose label also holds a dismiss word ("close") is still a purchase
        sly = '<button onclick="window.bought++">BUY NOW AND CLOSE</button>'
        b, page = _open(pw, MODAL % (sly + X))
        assert i2v.dismiss_overlay(page, {}, "o") is True
        assert page.evaluate("window.bought") == 0 and page.evaluate("window.closedBy") == "x"
        b.close()


@browser
def test_a_modal_that_only_sells_is_left_alone_and_reported_and_a_page_with_none_is_untouched():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b, page = _open(pw, MODAL % BUY)
        report: dict = {}
        assert i2v.dismiss_overlay(page, report, "o") is False
        assert page.evaluate("window.bought") == 0 and report["o_left"] is True and report["o_closed_by"] == "escape"
        b.close()
        b, page = _open(pw, "")
        report = {}
        assert i2v.dismiss_overlay(page, report, "o") is True and report == {}
        b.close()


def test_every_word_that_buys_is_refused_before_any_word_that_dismisses():
    # "Add booster" must lose even to a label that also holds a dismiss word
    assert any(b in "add booster · rp 6,000" for b in i2v.BUYS)
    assert not any(b in "don't remind me for 3 hours" for b in i2v.BUYS)
    assert any(d in "don't remind me for 3 hours" for d in i2v.DISMISS)
