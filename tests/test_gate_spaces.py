"""Slice 2b: rooms declared on a space's card (space.ttl contactPoint), and Matrix alias resolution."""
import pytest

from mom import gate as gate_mod
from mom.gate import CHAT_ID, CHAT_ROOM, PLATFORM, Gate, document_urls, matrix_room_from_url, rooms_from_jsonld

ROOM = "!x_YhE6Z9w-2K11SwiSBwZ055VkE8-YUcTf0phGfVLXE"
ALIAS = "#mothersand:mapsofmaking.org"
HS = "https://matrix.mapsofmaking.org"
SPACE = "https://mother-sand.pod.mapsofmaking.org/space.ttl"
COLLECTIVE = "https://test.pod.example/collective.ttl"
S = "https://schema.org/"


def space_doc(url="https://matrix.to/#/%23mothersand:mapsofmaking.org", contact_type="Matrix"):
    """Shape of what CSS returns for mother-sand's space.ttl (Accept: application/ld+json), trimmed."""
    return [
        {
            "@id": SPACE + "#space",
            "@type": ["https://mapsofmaking.org/ns/mom#Space", S + "Place"],
            S + "name": [{"@value": "Mother Sand"}],
            S + "address": [{"@id": "_:b13695_b13672_n3-857"}],
            # The space's own website: a schema:url that is not a contact point, never a room.
            S + "url": [{"@id": "https://mothersand.mapsofmaking.org/"}],
            S + "contactPoint": [{"@id": "_:b13695_b13672_n3-859"}],
            "https://mapsofmaking.org/ns/mom#memberOf": [{"@id": "urn:mak:network/canary"}],
        },
        {
            "@id": "_:b13695_b13672_n3-857",
            "@type": [S + "PostalAddress"],
            S + "streetAddress": [{"@value": "Maunsell Fort"}],
        },
        {
            "@id": "_:b13695_b13672_n3-859",
            "@type": [S + "ContactPoint"],
            S + "url": [{"@id": url}],
            S + "contactType": [{"@value": contact_type}],
        },
    ]


@pytest.mark.parametrize("url, expected", [
    ("https://matrix.to/#/%23mothersand:mapsofmaking.org", ALIAS),
    ("https://matrix.to/#/#mothersand:mapsofmaking.org", ALIAS),
    ("https://matrix.to/#/%23mothersand%3Amapsofmaking.org", ALIAS),
    ("https://matrix.to/#/%23mothersand:mapsofmaking.org?via=mapsofmaking.org&via=matrix.org", ALIAS),
    ("https://matrix.to/#/" + ROOM, ROOM),
    ("https://matrix.to/#/!abc:example.org?via=example.org", "!abc:example.org"),
    ("https://matrix.to/#/!abc:example.org/$event:example.org", "!abc:example.org"),
    ("https://matrix.to/#/@bernard:mapsofmaking.org", ""),
    ("https://matrix.to/#/%40bernard:mapsofmaking.org", ""),
    ("https://matrix.to/#/%23nosever", ""),
    ("https://example.org/#/%23mothersand:mapsofmaking.org", ""),
    ("https://mothersand.mapsofmaking.org/", ""),
    ("matrix:r/mothersand:mapsofmaking.org", ALIAS),
    ("matrix:r/mothersand:mapsofmaking.org?via=matrix.org", ALIAS),
    ("matrix:roomid/abc:example.org?via=example.org", "!abc:example.org"),
    ("matrix:roomid/abc:example.org/e/event", "!abc:example.org"),
    ("matrix:u/bernard:mapsofmaking.org", ""),
    ("", ""),
])
def test_matrix_room_from_url(url, expected):
    assert matrix_room_from_url(url) == expected


def test_space_doc_declares_its_matrix_room_alias():
    assert rooms_from_jsonld(space_doc()) == {("matrix", ALIAS)}


def test_space_doc_with_room_id_link():
    assert rooms_from_jsonld(space_doc(url="https://matrix.to/#/" + ROOM)) == {("matrix", ROOM)}


def test_contact_type_is_case_insensitive():
    assert rooms_from_jsonld(space_doc(contact_type="matrix")) == {("matrix", ALIAS)}
    assert rooms_from_jsonld(space_doc(contact_type=" MATRIX ")) == {("matrix", ALIAS)}


def test_other_contact_types_ignored():
    assert rooms_from_jsonld(space_doc(contact_type="Discord")) == set()
    assert rooms_from_jsonld(space_doc(contact_type="customer support")) == set()


def test_contact_point_with_literal_url_and_inline_node():
    doc = [{"@id": "#space", S + "contactPoint": [
        {S + "url": [{"@value": "matrix:r/a:example.org"}], S + "contactType": [{"@value": "Matrix"}]},
        {S + "url": [{"@id": "https://matrix.to/#/!b:example.org"}], S + "contactType": [{"@value": "Matrix"}]},
    ]}]
    assert rooms_from_jsonld(doc) == {("matrix", "#a:example.org"), ("matrix", "!b:example.org")}


def test_http_schema_namespace_accepted():
    h = "http://schema.org/"
    doc = [{"@id": "#space", h + "contactPoint": [{"@id": "_:c"}]},
           {"@id": "_:c", h + "url": [{"@id": "https://matrix.to/#/%23x:example.org"}],
            h + "contactType": [{"@value": "Matrix"}]}]
    assert rooms_from_jsonld(doc) == {("matrix", "#x:example.org")}


def test_one_document_with_chat_room_and_contact_point_is_a_union():
    doc = space_doc() + [{"@id": SPACE + "#c", CHAT_ROOM: [{"@id": "_:r"}]},
                         {"@id": "_:r", PLATFORM: [{"@value": "matrix"}], CHAT_ID: [{"@value": "!other"}]}]
    assert rooms_from_jsonld(doc) == {("matrix", ALIAS), ("matrix", "!other")}


def make_gate(docs, resolved=None, fail=False, homeserver=HS, clock=None):
    """docs: url -> set of rooms. resolved: alias -> room id (missing = 404)."""
    calls = {"fetch": [], "resolve": []}
    resolved = resolved or {}

    def fetch(url):
        calls["fetch"].append(url)
        return set(docs.get(url, set()))

    def resolve(hs, alias):
        calls["resolve"].append((hs, alias))
        if fail:
            raise RuntimeError("homeserver down")
        if alias not in resolved:
            raise RuntimeError("404 M_NOT_FOUND")
        return resolved[alias]

    g = Gate(collectives=lambda: list(docs), fetch=fetch, clock=clock or (lambda: 0.0), resolve=resolve,
             homeserver=lambda: homeserver)
    return g, calls


def test_alias_resolved_allows_room():
    g, calls = make_gate({SPACE: {("matrix", ALIAS)}}, {ALIAS: ROOM})
    assert g.check("matrix", ROOM, "group").reason == "declared"
    assert calls["resolve"] == [(HS, ALIAS)]


def test_alias_resolved_to_another_room_refuses():
    g, _ = make_gate({SPACE: {("matrix", ALIAS)}}, {ALIAS: "!elsewhere"})
    assert g.check("matrix", ROOM, "group").reason == "undeclared"


def test_alias_unresolvable_refuses():
    g, _ = make_gate({SPACE: {("matrix", ALIAS)}})
    assert not g.check("matrix", ROOM, "group").allowed


def test_homeserver_down_refuses():
    g, _ = make_gate({SPACE: {("matrix", ALIAS)}}, {ALIAS: ROOM}, fail=True)
    assert not g.check("matrix", ROOM, "group").allowed


def test_no_homeserver_refuses_without_calling_resolver():
    g, calls = make_gate({SPACE: {("matrix", ALIAS)}}, {ALIAS: ROOM}, homeserver="")
    assert not g.check("matrix", ROOM, "group").allowed
    assert calls["resolve"] == []


def test_alias_from_chat_room_node_resolves_too():
    g, _ = make_gate({COLLECTIVE: {("matrix", ALIAS)}}, {ALIAS: ROOM})
    assert g.check("matrix", ROOM, "group").allowed


def test_alias_only_on_matrix():
    g, calls = make_gate({SPACE: {("matrix", ALIAS)}}, {ALIAS: ROOM})
    assert not g.check("discord", ROOM, "group").allowed
    assert calls["resolve"] == []


def test_room_declared_by_id_needs_no_resolution():
    g, calls = make_gate({SPACE: {("matrix", ALIAS)}, COLLECTIVE: {("matrix", ROOM)}}, {ALIAS: ROOM})
    assert g.check("matrix", ROOM, "group").allowed
    assert calls["resolve"] == []


def test_resolution_cached_within_ttl():
    now = [0.0]
    g, calls = make_gate({SPACE: {("matrix", ALIAS)}}, {ALIAS: ROOM}, clock=lambda: now[0])
    g.check("matrix", ROOM, "group")
    now[0] = gate_mod.TTL_S - 1
    g.check("matrix", ROOM, "group")
    assert len(calls["resolve"]) == 1
    now[0] = gate_mod.TTL_S + 1
    g.check("matrix", ROOM, "group")
    assert len(calls["resolve"]) == 2


def test_failed_resolution_cached_for_failure_ttl():
    now = [0.0]
    g, calls = make_gate({SPACE: {("matrix", ALIAS)}}, clock=lambda: now[0])
    g.check("matrix", ROOM, "group")
    g.check("matrix", ROOM, "group")
    assert len(calls["resolve"]) == 1
    now[0] = gate_mod.FAILURE_TTL_S + 1
    g.check("matrix", ROOM, "group")
    assert len(calls["resolve"]) == 2


def test_dm_and_operator_never_resolve():
    g, calls = make_gate({SPACE: {("matrix", ALIAS)}}, {ALIAS: ROOM})
    assert g.check("matrix", ROOM, "dm").reason == "dm"
    assert g.check("cli", "", "").reason == "operator"
    assert calls == {"fetch": [], "resolve": []}


def test_same_room_declared_by_two_documents():
    g, _ = make_gate({SPACE: {("matrix", ALIAS)}, COLLECTIVE: {("matrix", ROOM), ("matrix", "!b")}},
                     {ALIAS: ROOM})
    assert g.check("matrix", ROOM, "group").allowed
    assert g.check("matrix", "!b", "group").allowed


def test_document_urls_merges_collectives_and_spaces(monkeypatch):
    monkeypatch.delenv("MOM_GATE_COLLECTIVES", raising=False)
    monkeypatch.delenv("MOM_GATE_SPACES", raising=False)
    config = {"collectives": [COLLECTIVE, SPACE], "spaces": [SPACE, "https://b.example/space.ttl"]}
    assert document_urls(config.get) == [COLLECTIVE, SPACE, "https://b.example/space.ttl"]


def test_document_urls_collectives_only_unchanged(monkeypatch):
    monkeypatch.delenv("MOM_GATE_SPACES", raising=False)
    monkeypatch.setenv("MOM_GATE_COLLECTIVES", "https://ignored.example/collective.ttl")
    assert document_urls({"collectives": [COLLECTIVE]}.get) == [COLLECTIVE]


def test_document_urls_env_fallbacks(monkeypatch):
    monkeypatch.setenv("MOM_GATE_COLLECTIVES", COLLECTIVE)
    monkeypatch.setenv("MOM_GATE_SPACES", f"{SPACE}, {COLLECTIVE}")
    assert document_urls(lambda key: None) == [COLLECTIVE, SPACE]
    assert document_urls({"spaces": SPACE}.get) == [COLLECTIVE, SPACE]


def test_register_wires_config(monkeypatch):
    import mom

    class Ctx:
        config = {"spaces": [SPACE], "matrix_homeserver": HS + "/"}

        def get_config(self, key, default=None):
            return self.config.get(key, default)

        def register_command(self, *a, **k):
            pass

        def register_hook(self, *a, **k):
            pass

    monkeypatch.delenv("MOM_GATE_COLLECTIVES", raising=False)
    monkeypatch.setattr(gate_mod, "gate", Gate())
    mom.register(Ctx())
    assert list(gate_mod.gate._collectives()) == [SPACE]
    assert gate_mod.gate._homeserver() == HS + "/"


def test_homeserver_env_fallback(monkeypatch):
    import mom

    class Ctx:
        def get_config(self, key, default=None):
            return default

        def register_command(self, *a, **k):
            pass

        def register_hook(self, *a, **k):
            pass

    monkeypatch.setenv("MATRIX_HOMESERVER", HS)
    monkeypatch.setattr(gate_mod, "gate", Gate())
    mom.register(Ctx())
    assert gate_mod.gate._homeserver() == HS


def test_resolve_alias_builds_directory_url(monkeypatch):
    import httpx

    seen = {}

    class Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"room_id": ROOM, "servers": ["mapsofmaking.org"]}

    def get(url, **kwargs):
        seen["url"] = url
        return Resp()

    monkeypatch.setattr(httpx, "get", get)
    assert gate_mod.resolve_alias(HS + "/", ALIAS) == ROOM
    assert seen["url"] == HS + "/_matrix/client/v3/directory/room/%23mothersand%3Amapsofmaking.org"
