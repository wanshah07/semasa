"""Valorith's Instagram from a saved Wangian design (Wan, 1 Dec 2026: "buatkan untuk wangian", "Bahasa Malaysia santai",
"Wan pilih tarikh dan masa semasa Approve"): the caption is written for a `writing` row, only an approved row whose moment
has come is sent, once, and a failed send waits for Wan."""

from datetime import UTC, datetime, timedelta

from fakestore import FakeStore

from semasa import db, valorith
from semasa.senders import SendError

NOW = datetime(2026, 12, 2, 6, 0, tzinfo=UTC)
PERFUME = {"id": "f1", "brand": "Valorith", "name": "Noir Rush", "concentration": "Extrait de Parfum", "size": "30ml",
           "notes": "bergamot, oud, vanila", "mood": "gelap dan hangat", "claims": [], "footnote": ""}
ZERNIO = {"enabled": True, "extra": {"valorith_instagram": {"id": "ig-valorith", "key": "4", "platform": "instagram",
                                                            "brand": "valorith"}}}


def _row(i, status="approved", due=NOW - timedelta(minutes=5), **kw):
    return {"id": f"v{i}", "fragrance_id": "f1", "picture_url": "https://x/design.jpg", "alt": "Noir Rush",
            "caption": "Wangi malam.", "platform": "instagram", "status": status, "due_at": due.isoformat() if due else None,
            "zernio_id": None, "published": {}, "error": None, "created_at": f"2026-12-01T0{i}:00:00+00:00", **kw}


def _store(rows, publishing=True, zernio=ZERNIO):
    settings = [{"key": "publishing", "value": {"enabled": publishing}}, {"key": "channels", "value": {"zernio": zernio}}]
    return FakeStore(**{valorith.TABLE: list(rows), "semasa_fragrances": [PERFUME], db.SETTINGS: settings, db.LOG: []})


class Hub:
    """A Zernio stand-in: remembers what it was handed."""

    def __init__(self, outcome="sent", refuse=False, held=("ig-valorith",)):
        self.by_account = {a: object() for a in held}
        self.outcome, self.refuse, self.created, self.asked = outcome, refuse, [], []

    def create(self, channel_id, service, text, pictures, alt, due_at):
        if self.refuse:
            raise SendError("refused", "Zernio refused")
        self.created.append((channel_id, service, text, pictures, alt, due_at))
        return {"id": "z-1", "status": "sending"}

    def confirm(self, post_id, account_id="", **kw):
        return {"id": post_id, "status": self.outcome}

    def get(self, post_id, account_id=""):
        self.asked.append(post_id)
        return {"id": post_id, "status": self.outcome}


class Writer:
    def __init__(self, answer):
        self.answer, self.seen = answer, []

    def chat_json(self, system, user, **kw):
        self.seen.append((system, user))
        return self.answer


def _writing(i=1):
    return _row(i, status="writing", caption="", due=None)


# ------------------------------------------------------------------------------------------------------ the caption
def test_a_writing_row_gets_its_caption_and_becomes_a_draft_and_the_writer_is_told_only_what_the_perfume_says():
    store = _store([_writing()])
    llm = Writer({"caption": "Malam yang hangat. Oud dan vanila yang tenang.\n#valorith #wangian #noirrush"})
    assert valorith.write_captions(store, llm) == 1
    row = store.tables[valorith.TABLE][0]
    assert row["status"] == "draft" and row["caption"].startswith("Malam yang hangat") and row["error"] is None
    system, user = llm.seen[0]
    assert "Bahasa Malaysia" in system and "never Bahasa Indonesia" in system and "no \"beli sekarang\"" in system
    assert "NAME: Noir Rush" in user and "SCENT NOTES: bergamot, oud, vanila" in user
    assert "APPROVED CLAIMS: none: make no claim at all" in user


def test_a_caption_that_is_empty_too_long_or_indonesian_is_not_kept_and_the_row_says_why():
    indo = {"caption": "Parfum ini bisa tahan lama dan nggak bikin pusing"}
    for answer in ({"caption": ""}, {"caption": "x" * 2000}, indo, None):
        store = _store([_writing()])
        assert valorith.write_captions(store, Writer(answer)) == 0
        row = store.tables[valorith.TABLE][0]
        assert row["status"] == "draft" and row["caption"] == "" and "kapsyen tidak dapat ditulis" in row["error"]


def test_an_approved_claim_is_given_to_the_writer_and_nothing_else_is():
    store = _store([_writing()])
    store.tables["semasa_fragrances"][0] = {**PERFUME, "claims": ["Tahan lama lebih 8 jam*"],
                                            "footnote": "*Berdasarkan ujian dalaman"}
    llm = Writer({"caption": "Wangi."})
    valorith.write_captions(store, llm)
    user = llm.seen[0][1]
    assert "APPROVED CLAIMS: Tahan lama lebih 8 jam*" in user and "FOOTNOTE: *Berdasarkan ujian dalaman" in user


# ---------------------------------------------------------------------------------------------------------- the send
def test_an_approved_row_whose_moment_has_come_is_sent_once_to_valorith_instagram_and_recorded_posted():
    store, hub = _store([_row(1)]), Hub()
    counts = valorith.run(store, None, NOW, hub)
    assert counts["sent"] == 1 and len(hub.created) == 1
    channel, service, text, pictures, alt, due = hub.created[0]
    assert (channel, service, text, pictures, alt, due) == (
        "ig-valorith", "instagram", "Wangi malam.", ["https://x/design.jpg"], "Noir Rush", None)
    row = store.tables[valorith.TABLE][0]
    assert row["status"] == "posted" and row["zernio_id"] == "z-1" and row["published"]["id"] == "z-1"
    again = valorith.run(store, None, NOW + timedelta(minutes=5), hub)
    assert again["sent"] == 0 and len(hub.created) == 1, "never sent twice"


def test_a_row_that_already_reached_zernio_is_never_sent_again_and_says_so_instead_of_sitting_there():
    store, hub = _store([_row(1, zernio_id="z-old")]), Hub()
    counts = valorith.run(store, None, NOW, hub)
    row = store.tables[valorith.TABLE][0]
    assert hub.created == [] and counts["sent"] == 0 and counts["failed"] == 1
    assert row["status"] == "failed" and "z-old" in row["error"] and "semak" in row["error"]


def test_a_row_whose_moment_has_not_come_or_that_is_a_draft_is_left_alone():
    rows = [_row(1, due=NOW + timedelta(hours=2)), _row(2, status="draft"), _row(3, status="cancelled")]
    store, hub = _store(rows), Hub()
    assert valorith.run(store, None, NOW, hub)["sent"] == 0 and hub.created == []
    assert [r["status"] for r in store.tables[valorith.TABLE]] == ["approved", "draft", "cancelled"]


def test_nothing_is_sent_while_publishing_is_shut_or_paused_or_there_is_no_account_or_no_key():
    hub = Hub()
    shut = _store([_row(1)], publishing=False)
    assert valorith.run(shut, None, NOW, hub)["sent"] == 0
    paused = _store([_row(1)])
    paused.tables[db.SETTINGS][0]["value"] = {"enabled": True, "paused": True}
    assert valorith.run(paused, None, NOW, hub)["sent"] == 0
    none = _store([_row(1)], zernio={"enabled": True, "extra": {}})
    assert valorith.run(none, None, NOW, hub)["sent"] == 0
    nokey = _store([_row(1)])
    assert valorith.run(nokey, None, NOW, Hub(held=("someone-else",)))["sent"] == 0
    assert hub.created == []
    for s in (shut, paused, none, nokey):
        assert s.tables[valorith.TABLE][0]["status"] == "approved"


def test_a_refused_send_is_failed_with_its_reason_and_never_retried_on_its_own():
    store, hub = _store([_row(1)]), Hub(refuse=True)
    assert valorith.run(store, None, NOW, hub)["failed"] == 1
    row = store.tables[valorith.TABLE][0]
    assert row["status"] == "failed" and "Zernio refused" in row["error"] and row["zernio_id"] is None
    assert valorith.run(store, None, NOW + timedelta(minutes=5), hub)["sent"] == 0 and hub.created == []


def test_an_unconfirmed_send_is_scheduled_and_the_next_run_settles_it_without_sending_again():
    store, hub = _store([_row(1)]), Hub(outcome="sending")
    valorith.run(store, None, NOW, hub)
    assert store.tables[valorith.TABLE][0]["status"] == "scheduled" and len(hub.created) == 1
    hub.outcome = "sent"
    counts = valorith.run(store, None, NOW + timedelta(minutes=10), hub)
    assert counts["settled"] == 1 and len(hub.created) == 1 and hub.asked == ["z-1"]
    assert store.tables[valorith.TABLE][0]["status"] == "posted"
    hub.outcome = "error"
    store2 = _store([_row(1, status="scheduled", zernio_id="z-9")])
    valorith.run(store2, None, NOW, hub)
    assert store2.tables[valorith.TABLE][0]["status"] == "failed"


class TakenBack(FakeStore):
    """After the run's first read of the table, Wan takes the row back to draft: the per-row re-read must see it."""
    reads = 0

    def table(self, name):
        if name == valorith.TABLE:
            self.reads += 1
            if self.reads == 2:
                for r in self.tables[valorith.TABLE]:
                    r["status"] = "draft"
        return super().table(name)


def test_a_row_taken_back_to_draft_between_the_read_and_the_send_is_not_sent():
    base = _store([_row(1)])
    store = TakenBack(**base.tables)
    hub = Hub()
    valorith.run(store, None, NOW, hub)
    assert hub.created == [] and store.tables[valorith.TABLE][0]["status"] == "draft"
