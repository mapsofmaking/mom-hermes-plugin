import asyncio

import pytest


@pytest.fixture
def run():
    return asyncio.run


@pytest.fixture
def fake_sparql(monkeypatch):
    """Replace the endpoint: answers come from a list of binding lists, queries are recorded."""
    from mom import core

    calls = {"queries": [], "answers": []}

    async def fake(query):
        calls["queries"].append(query)
        if calls["answers"]:
            answer = calls["answers"].pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        return []

    monkeypatch.setattr(core, "run_select", fake)
    return calls


def lit(value):
    return {"type": "literal", "value": value}
