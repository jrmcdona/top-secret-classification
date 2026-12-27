"""The System logs page: how Azure is asked, and what is left out."""
import asyncio

import httpx
import pytest
from dragnet.db import Memory
from dragnet.logs import QUERY, Analytics, Here, Logs, NoLogs, hide, rows
from dragnet.settings import Settings
from run import Server


def test_an_answer_from_azure():
    got = rows({"tables": [{"columns": [{"name": n} for n in ("t_at", "t_app", "t_source", "t_kind", "t_text")],
                            "rows": [["2026-12-26T10:00:01Z", "dragnet-intake", "app", "stderr", "INFO: awake\n"], ["2026-12-26T10:00:00Z", "dragnet-api", "azure", "Warning", None]]}]})
    assert [(r["app"], r["source"], r["level"], r["text"]) for r in got] == [("intake", "app", "info", "INFO: awake"), ("api", "azure", "warning", "")]


def test_many_people_ask_azure_once():
    class Counted(Logs):
        n = 0

        async def ask(self):
            self.n += 1
            await asyncio.sleep(0.01)
            return []

    async def go():
        logs = Counted()
        await asyncio.gather(*(logs.latest() for _ in range(50)))
        return logs.n
    assert asyncio.run(go()) == 1


def test_a_failure_says_nothing_about_azure_and_is_not_repeated_at_once():
    class Broken(Logs):
        n = 0

        async def ask(self):
            self.n += 1
            raise RuntimeError("secret-host.example")

    async def go():
        logs = Broken()
        for _ in range(3):
            with pytest.raises(NoLogs) as e:
                await logs.latest()
            assert "secret-host" not in str(e.value)
        return logs.n
    assert asyncio.run(go()) == 1


def test_where_they_come_from():
    assert isinstance(Settings(cosmos_url="https://x", logs_workspace="w").logs(), Analytics)
    assert Settings(cosmos_url="https://x").logs() is None  # switched off
    assert isinstance(Settings().logs(), Here)


def test_on_one_machine():
    with Server(Memory(), run_worker=False) as s, httpx.Client(base_url=s.url) as http:
        http.get("/api/cases")
        http.get("/healthz")
        got = http.get("/api/logs").json()["logs"]
        assert not any("/healthz" in x["text"] for x in got)


def test_the_question_leaves_the_noise_out():
    assert all(f"t_text !contains '{n}'" in QUERY for n in ("/healthz", "/readyz", "/api/logs"))


@pytest.mark.parametrize("text", ["itm_5e665e66dbad01681073f131 failed, try 2", "fast-oss: status 429", "the key to it all", "line 12:30:59.120 +00:00"])
def test_ordinary_words_stay(text):
    assert hide(text) == text
