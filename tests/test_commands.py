from mom import commands, core

from .conftest import lit


def test_bare_mom_is_help(run):
    out = run(commands.handle(""))
    assert "!mom find" in out and "!mom network" in out


def test_help_for_one_verb(run):
    assert run(commands.handle("help network")).startswith("`!mom network")


def test_find_formats_results(run, fake_sparql):
    fake_sparql["answers"] = [
        [{"name": lit("OpenFab"), "city": lit("Brussels"), "website": lit("https://openfab.be")}],
        [{"count": lit("0")}],
    ]
    out = run(commands.handle("find laser Brussels"))
    assert "Found 1 confirmed space(s) matching 'laser' in Brussels" in out
    assert "• OpenFab — Brussels (https://openfab.be)" in out
    assert "seeded" not in out


def test_find_multiword_city(run, fake_sparql):
    run(commands.handle("find wood Sint-Niklaas Waas"))
    assert 'LCASE("Sint-Niklaas Waas")' in fake_sparql["queries"][0]


def test_find_empty_mentions_seeded(run, fake_sparql):
    fake_sparql["answers"] = [[], [{"count": lit("4")}]]
    out = run(commands.handle("find laser Ghent"))
    assert "No confirmed spaces match 'laser' in Ghent." in out
    assert "4 seeded space(s)" in out


def test_find_open_uses_open_now(run, fake_sparql):
    out = run(commands.handle("find open Brussels"))
    assert 'mom:openNow "true"' in fake_sparql["queries"][0]
    assert "open right now in Brussels" in out


def test_find_missing_city_gives_usage(run, fake_sparql):
    assert "Usage" in run(commands.handle("find laser"))
    assert fake_sparql["queries"] == []


def test_network_missing_name_gives_usage(run):
    assert "Usage" in run(commands.handle("network"))


def test_query_failure_is_a_plain_reply(run, fake_sparql):
    fake_sparql["answers"] = [core.QueryFailed("down")]
    assert run(commands.handle("network vow")).startswith("Couldn't reach the directory")


def test_unknown_verb_suggests(run):
    assert "Did you mean `!mom find`?" in run(commands.handle("fnd laser Brussels"))


def test_unknown_verb_without_match_shows_help(run):
    out = run(commands.handle("teleport"))
    assert "I don't know `teleport`" in out and "!mom find" in out


def test_register_adds_the_command():
    import mom

    seen = {}

    class Ctx:
        def register_command(self, name, handler, **kw):
            seen.update(name=name, handler=handler, **kw)

        def register_hook(self, name, callback):
            seen.update(hook=name, callback=callback)

        def get_config(self, key, default=None):
            return default

    mom.register(Ctx())
    assert seen["name"] == "mom" and seen["handler"] is commands.handle
    assert seen["hook"] == "pre_llm_call" and seen["callback"] is mom.pre_llm_call
