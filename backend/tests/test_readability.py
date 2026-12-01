"""Plain enough for a shopkeeper (Wan, 1 Dec 2026: "jangan bagi post terlampau teknikal dan tak faham untuk orang baca untuk
ws regulab", "buat 1 hari 1 ilmu berfaedah tapi jangan terlampau teknikal atau tak menarik")."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_hook_bank import GOOD, Seq, _write, no_turn  # noqa: E402, F401  # no_turn: the rotation assigns nothing here

from semasa import ideas, readability  # noqa: E402

HOOK = "Ni apa sebenarnya jadi bila kau hantar notifikasi"

TECHNICAL = (HOOK + ".\n\nJawapan ringkas: tidak.\n\n"
             "1. Menurut Peraturan 29(1) dan Perenggan 4 Jadual Kedua Kawalan Dadah dan Kosmetik 1984, setiap pemegang "
             "notifikasi "
             "kosmetik yang menjual produk di pasaran Malaysia hendaklah memastikan bahawa setiap kelompok produk yang dikilang "
             "mematuhi spesifikasi yang dikemukakan semasa pemfailan notifikasi dan Klausa 17 Garis Panduan itu.\n"
             "2. PBKD, PIF, CPNP, ACD dan NOTIF memerlukan penyerahan semula dokumen apabila formulasi berubah, dan Seksyen 3 "
             "menyatakan tempoh pematuhan.\n"
             "3. Kegagalan mematuhi Peraturan 12 boleh mengakibatkan pembatalan notifikasi oleh Pihak Berkuasa Kawalan Dadah.")

PLAIN = (HOOK + ".\n\nJawapan ringkas: tak, notifikasi bukan kelulusan.\n\nBayangkan kau hantar borang untuk buka kedai. "
         "Pejabat terima borang tu, tapi mereka tak periksa kedai kau dulu. Macam tulah notifikasi kosmetik.\n\n"
         "1. Kau hantar maklumat produk kepada NPRA sebelum jual.\n"
         "2. NPRA terima dan rekod maklumat tu, tapi tak ujian produk kau satu per satu.\n"
         "3. Selepas produk ada di kedai, NPRA boleh periksa bila-bila masa.\n"
         "4. Kalau ada bahan terlarang, produk boleh ditarik balik dan notifikasi dibatalkan.\n"
         "5. Jadi kau yang kena pastikan formula dan label betul sebelum hantar.\n\n"
         "Nasihat mudah: semak bahan dan label dulu, baru hantar. Lebih senang daripada tarik balik stok yang dah sampai.\n\n"
         "Definisi: NPRA = pihak berkuasa kawalan ubat dan kosmetik di Malaysia.\n#kosmetik #notifikasi")


def _answer(caption, **more):
    return {**GOOD, "hook": HOOK, "hook_shape": 4, "text": {"bm": {"instagram": caption}}, **more}


# ---------------------------------------------------------------------------------------------------------- the measure
def test_a_technical_caption_is_measured_over_every_limit_and_a_plain_one_is_not():
    t, p = readability.measure(TECHNICAL), readability.measure(PLAIN)
    assert readability.too_technical(t) and not readability.too_technical(p)
    assert t["refs"] >= 3 and {"PBKD", "PIF", "CPNP", "ACD", "NOTIF"} <= set(t["acronyms"]) and t["longest_point"] > 40
    assert p["acronyms"] == [] and p["refs"] == 0 and p["longest_point"] <= 20
    assert readability.score(t) > readability.score(p) == 0.0


def test_the_hook_the_definition_line_the_source_and_the_hashtags_are_not_counted():
    cap = ("PBKD PIF CPNP ACD NOTIF Peraturan 29 Klausa 17 Seksyen 3 ada dalam hook.\n\nKau hantar borang dulu.\n"
           "Definisi: PBKD = a; PIF = b; CPNP = c; ACD = d\nSumber: Peraturan 29(1), Klausa 17, Seksyen 3\n#PBKD #PIF")
    m = readability.measure(cap)
    assert m["acronyms"] == [] and m["refs"] == 0 and not readability.too_technical(m)


def test_the_acronyms_a_shopkeeper_in_these_trades_knows_are_not_counted():
    m = readability.measure("hook\n\nNPRA, KKM, JAKIM, BKKM, FSQD, KPDN dan SSM semua kerajaan.")
    assert m["acronyms"] == []


# --------------------------------------------------------------------------------------------------------- the writer
def test_a_technical_caption_is_asked_again_in_plain_words_and_the_plainer_one_is_stored(monkeypatch):
    llm = Seq(_answer(TECHNICAL), _answer(PLAIN))
    store, pid = _write(llm, monkeypatch)
    assert len(llm.seen) == 2 and "TOO TECHNICAL FOR A SHOPKEEPER" in llm.seen[1][1] and "TOO TECHNICAL" not in llm.seen[0][1]
    post = next(p for p in store.tables["semasa_posts"] if p["id"] == pid)
    assert "Bayangkan kau hantar borang" in post["text"]["bm"]["instagram"]
    note = store.tables["semasa_ideas"][0]["brief"]["readability"]
    assert note["asked"] is True and note["used"] is True and note["after"]["acronyms"] == []
    assert readability.too_technical(note["before"])


def test_a_plain_caption_costs_no_second_ask_and_says_it_was_checked(monkeypatch):
    llm = Seq(_answer(PLAIN))
    store, pid = _write(llm, monkeypatch)
    assert len(llm.seen) == 1
    note = store.tables["semasa_ideas"][0]["brief"]["readability"]
    assert note["checked"] is True and note["asked"] is False


def test_an_answer_that_is_not_plainer_or_has_lost_its_shape_or_is_too_short_does_not_replace_the_first(monkeypatch):
    worse = TECHNICAL + "\n4. Seksyen 9, Klausa 8 dan Perenggan 7 juga terpakai bagi PBKD, PIF, CPNP."
    store, pid = _write(Seq(_answer(TECHNICAL), _answer(worse)), monkeypatch)
    assert "Peraturan 29(1)" in next(p for p in store.tables["semasa_posts"])["text"]["bm"]["instagram"]
    assert store.tables["semasa_ideas"][0]["brief"]["readability"]["used"] is False
    store, pid = _write(Seq(_answer(TECHNICAL), _answer(PLAIN, hook_shape=None)), monkeypatch)
    assert "Peraturan 29(1)" in next(p for p in store.tables["semasa_posts"])["text"]["bm"]["instagram"], "a lost shape"
    tiny = HOOK + ".\n\nTak. Hantar dulu."
    store, pid = _write(Seq(_answer(TECHNICAL), _answer(tiny)), monkeypatch)
    assert "Peraturan 29(1)" in next(p for p in store.tables["semasa_posts"])["text"]["bm"]["instagram"], "too short to be a post"


def test_the_ws_regulab_prompt_asks_for_a_post_worth_reading_not_for_more_facts():
    system, _ = ideas.build_request({"stream": "regulab", "source_title": "T"}, {"ok": False}, {})
    assert "WORTH READING, NOT A BRIEFING" in system and "at most 20 words" in system and "3 to 5 numbered points" in system
    assert "Give MORE facts, not fewer" not in system and "5 to 8 numbered points" not in system


def test_each_limit_trips_on_its_own():
    base = "hook\n\nKau hantar borang dulu. Lepas tu tunggu.\n"
    assert not readability.too_technical(readability.measure(base))
    assert readability.too_technical(readability.measure(base + "PBKD, PIF, CPNP dan ACD semua perlu."))    # acronyms alone
    assert readability.too_technical(readability.measure(base + "Lihat Klausa 17, Seksyen 3 dan Peraturan 29."))  # refs alone
    long_ones = "hook\n\n" + "\n".join(" ".join(["kata"] * 25) + "." for _ in range(3))
    assert readability.too_technical(readability.measure(long_ones))                                # sentences that run long
    assert readability.too_technical(readability.measure(base + "1. " + " ".join(["kata"] * 41) + "."))      # one long point
