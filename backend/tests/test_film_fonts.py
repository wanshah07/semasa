"""Every film and every burned caption is set in Lora and Open Sans (Wan, 23 Dec 2026: "MAKE SURE ALL SINGLE CARD,
MOTION, VIDEO ALSO APPLY SAME FONTS")."""

import re

from PIL import ImageFont

from semasa import film_fonts, motion, motion_templates, video


def test_the_files_are_in_the_checkout_and_are_the_families_the_pages_name():
    names = {f: ImageFont.truetype(str(film_fonts.FONTS / f), 20).getname()[0] for f in film_fonts.FILES}
    assert names["Lora-Bold.ttf"] == "Lora" and names["OpenSans-Bold.ttf"] == names["OpenSans-Regular.ttf"] == "Open Sans"


def test_a_written_project_carries_the_files_and_names_no_other_font(tmp_path):
    page = ('<!doctype html><html><head><meta charset="utf-8"><style>body{font-family:"Inter",sans-serif;color:#111}'
            "h1{font-family:Georgia,serif}.q{font-family:'Amiri Quran'}</style></head>"
            '<body><p style="color:red;font-family:Arial,sans-serif">x</p></body></html>')
    motion.write_project(tmp_path, page, "regulab")
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert all((tmp_path / "assets" / "fonts" / f).stat().st_size > 50_000 for f in film_fonts.FILES)
    assert html.count("@font-face") == 4 and "Inter" not in html and "Arial" not in html and "Georgia,serif}.q" in html
    assert f"body{{font-family:{film_fonts.SANS};" in html and f"h1{{font-family:{film_fonts.TITLE}}}" in html
    assert "Amiri Quran" in html and f'font-family:{film_fonts.SANS}">x' in html
    assert film_fonts.with_faces(html) == html, "a second pass changes nothing"


def test_the_fixed_films_put_their_titles_in_lora():
    sb = {"title": "T", "subtitle": "S", "hook": "H", "accent": "#123456",
          "scenes": [{"caption": "Satu", "accent": "#123456", "prompt": "x"}] * motion_templates.STORY_SCENES}
    html, _ = motion_templates.compose_story(sb, [], lang="bm", footer="")
    assert re.search(r"\.et\{[^}]*font-family:Lora", html) and f"body{{font-family:{film_fonts.SANS}" in html


def test_the_captions_burned_on_a_clip_name_the_two_families_in_the_folder(tmp_path):
    ass = video.build_ass([{"s": 0, "e": 2, "t": "x"}], 0, 2, "Hook")
    assert "Style: Cap,Open Sans," in ass and "Style: Hook,Lora," in ass
    assert {f.name for f in video.caption_fonts(tmp_path).iterdir()} == {"Lora-Bold.ttf", "OpenSans-Bold.ttf"}
