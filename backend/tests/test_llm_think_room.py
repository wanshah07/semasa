"""13 Dec 2026: rootsys's thinking model spent all 5000 tokens of every idea thinking and answered nothing; with every other
writer out of credit, 43 auto-fill ideas failed "the writer did not answer". An empty answer cut by length is asked ONCE more
with room to think on top of the answer."""
from semasa import llm as llm_mod
from semasa.config import LLMSettings
from semasa.llm import LLM


class Cut:
    def __init__(self, content, finish):
        self.status_code, self.text, self._c, self._f = 200, "", content, finish

    def json(self):
        return {"choices": [{"message": {"content": self._c}, "finish_reason": self._f}]}

    def raise_for_status(self):
        return None


def _llm():
    return LLM(LLMSettings(provider="openai", api_key="k", base_url="https://rootsys.cloud/v1", model="admingay", timeout=5))


def test_an_answer_eaten_by_thinking_is_asked_once_more_with_room(monkeypatch):
    asked = []

    def post(url, headers, json, timeout):
        asked.append((json["max_tokens"], timeout))
        return Cut("", "length") if len(asked) == 1 else Cut('{"ok": 1}', "stop")
    monkeypatch.setattr(llm_mod.requests, "post", post)
    assert _llm()._openai("sys", "user", 5000, "admingay", "https://rootsys.cloud/v1", "k") == '{"ok": 1}'
    assert [a[0] for a in asked] == [5000, 5000 + llm_mod.OPENAI_THINK_ROOM]
    assert asked[1][1] >= llm_mod.OPENAI_THINK_TIMEOUT


def test_the_retry_happens_once_and_never_past_the_cap(monkeypatch):
    asked = []

    def post(url, headers, json, timeout):
        asked.append(json["max_tokens"])
        return Cut("", "length")
    monkeypatch.setattr(llm_mod.requests, "post", post)
    assert _llm()._openai("sys", "user", 12000, "admingay", "https://rootsys.cloud/v1", "k") == ""
    assert asked == [12000, llm_mod.OPENAI_THINK_MAX]
    asked.clear()
    _llm()._openai("sys", "user", llm_mod.OPENAI_THINK_MAX, "admingay", "https://rootsys.cloud/v1", "k")
    assert asked == [llm_mod.OPENAI_THINK_MAX], "already at the cap: not asked again"


def test_an_empty_answer_that_was_not_cut_is_not_asked_again(monkeypatch):
    asked = []

    def post(url, headers, json, timeout):
        asked.append(1)
        return Cut("", "stop")
    monkeypatch.setattr(llm_mod.requests, "post", post)
    _llm()._openai("sys", "user", 5000, "admingay", "https://rootsys.cloud/v1", "k")
    assert len(asked) == 1
