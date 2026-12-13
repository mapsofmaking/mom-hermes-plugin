from mom import core

from .conftest import lit


def test_sanitize_strips_injection_chars():
    assert core.sanitize('} DROP GRAPH <x> "a"\\\n') == " DROP GRAPH x a"


def test_find_lists_confirmed_and_counts_seeded(run, fake_sparql):
    fake_sparql["answers"] = [
        [{"name": lit("OpenFab"), "city": lit("Brussels"), "website": lit("https://openfab.be")}],
        [{"count": lit("3")}],
    ]
    spaces, seeded = run(core.find_spaces("fab", "Brussels"))
    assert spaces == [{"name": "OpenFab", "city": "Brussels", "website": "https://openfab.be"}]
    assert seeded == 3
    main, count = fake_sparql["queries"]
    assert "mom:endpointUrl ?e" in main and "SELECT DISTINCT" in main
    assert "FILTER NOT EXISTS { ?s mom:endpointUrl ?e }" in count


def test_find_injection_is_neutralised(run, fake_sparql):
    run(core.find_spaces('fab"} DROP GRAPH <urn:x> {', "Brussels"))
    assert "DROP GRAPH urn:x" in fake_sparql["queries"][0]
    assert '"} DROP' not in fake_sparql["queries"][0]


def test_network_requires_endpoint_url(run, fake_sparql):
    run(core.network_spaces("vow"))
    assert "mom:endpointUrl ?e" in fake_sparql["queries"][0]
    assert 'LCASE("vow")' in fake_sparql["queries"][0]


def test_seeded_count_failure_is_zero(run, fake_sparql):
    fake_sparql["answers"] = [[], core.QueryFailed("down")]
    assert run(core.network_spaces("vow")) == ([], 0)
