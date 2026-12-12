"""12 Dec 2026: autofill wrote nothing for 58 empty ws.regulab slots. The name-weighted "same story" rule (made for the news)
read every FSA recall as one recall, every Bayan Linnas as one fatwa and most of Wan's OneDrive questions as already written,
and dropped 105 of the 106 unused items in his four domains. An official item is judged by its title and its address."""
from __future__ import annotations

from semasa import autofill


def row(url, title, summary="", section="regulatory", domain="makanan"):
    return {"url": url, "title": title, "summary": summary, "section": section, "domain": domain}


USED_RECALL = autofill.story_profile(
    "Pladis recalls 2 varieties of McVities Penguin Bites Bars because of undeclared peanut",
    "The FSA says Pladis is recalling the product because it contains peanut, which is not mentioned on the label. Allergy "
    "advice: people with an allergy to peanuts should not eat it.")


def test_two_different_recalls_from_one_regulator_are_two_stories_not_one():
    rows = [row("https://alerts.food.gov.uk/a/fsa-aa-59-2026",
                "COOK recalls Beef & Red Wine Bolognese Sauce because of undeclared celery",
                "The FSA says COOK is recalling the product because it contains celery, not mentioned on the label. Allergy "
                "advice: people with an allergy should not eat it.")]
    assert autofill.one_per_story(rows, set(), [USED_RECALL]) == rows


def test_two_bayan_linnas_on_different_subjects_are_both_kept():
    used = autofill.story_profile("BAYAN LINNAS SIRI KE-348: IHSAN TERHADAP ANJING MENURUT PERSPEKTIF ISLAM", "")
    rows = [row("https://muftiwp.gov.my/a/6623", "BAYAN LINNAS SIRI KE-357: PEMILIKAN TANAH MENURUT PERSPEKTIF SIYASAH",
                domain="fatwa"),
            row("https://muftiwp.gov.my/a/6602", "BAYAN LINNAS SIRI KE-356: MENONTON PERLAWANAN BOLA SEPAK MENURUT ISLAM",
                domain="fatwa")]
    assert len(autofill.one_per_story(rows, set(), [used])) == 2


def test_the_updates_of_one_alert_are_one_story():
    base = "https://alerts.food.gov.uk/news-alerts/alert/fsa-aa-54-2026"
    rows = [row(base + "-update-2", "Update 2 - Healthy Fit recalls Protein Bars because of undeclared peanut"),
            row(base + "-update-1", "Update 1 - Healthy Fit recalls Vegan Protein Bar Hazelnut Nougat"),
            row(base, "Healthy Fit recalls Vegan Protein Bar Hazelnut Nougat because of undeclared peanut")]
    assert len(autofill.one_per_story(rows)) == 1
    assert autofill.one_per_story(rows, spent_urls={base}) == [], "an update of an alert already written is not written again"


def test_the_same_headline_twice_is_still_one_story_for_an_official_item():
    rows = [row("https://a/1", "Healthy Fit recalls Protein Peanut Butter bars because of undeclared almond"),
            row("https://b/2", "Healthy Fit recalls Protein Peanut Butter bars because of undeclared almond and cashew")]
    assert len(autofill.one_per_story(rows)) == 1


def test_a_news_headline_still_uses_the_name_weighted_rule():
    used = autofill.story_profile("JAKIM siasat konsert The Weeknd di Bukit Jalil",
                                  "JAKIM menyiasat aduan berkenaan konsert The Weeknd di Bukit Jalil minggu ini")
    rows = [row("https://news/x", "Konsert The Weeknd: aduan diterima, siasatan bermula",
                "JAKIM menyiasat aduan konsert The Weeknd di Bukit Jalil", section="news")]
    assert autofill.one_per_story(rows, set(), [used]) == []
