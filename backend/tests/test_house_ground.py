"""A ws.regulab house carousel with no photograph chosen stands on its topic's own (Wan, 25 Dec 2026: "Match cover photos")."""

import pytest

from semasa import cards_library
from semasa import media_generator as mg


def used(**meta):
    return mg.slide_ground(None, {"id": "m1", "meta": {"stream": "regulab", "look": "teal", "bg": "none", **meta}})


@pytest.mark.parametrize("domain", list(cards_library.catalogue()["ground_by_domain"]))
@pytest.mark.parametrize("look", ["teal", "green", "black"])
def test_every_topic_has_its_photograph(domain, look):
    data, token = used(domain=domain, look=look)
    assert data and token == "lib:" + cards_library.catalogue()["ground_by_domain"][domain]


@pytest.mark.parametrize("bg", ["none", "", None])
def test_no_domain_takes_the_neutral_one(bg):
    data, token = used(domain=None, bg=bg)
    assert data and token == "lib:g_dokumen01"


def test_a_chosen_photograph_is_kept():
    assert used(domain="makanan", bg="lib:g_rak01")[1] == "lib:g_rak01"


@pytest.mark.parametrize("meta", [{"stream": "linkedin"}, {"look": "journal"}, {"look": "threads", "design": "threads"},
                                  {"design": "comic"}, {"design": "poster"}, {"design_pack": {"look": "teal"}}])
def test_every_other_picture_is_left_as_it_was(meta):
    assert used(domain="makanan", **meta) == (None, None)
