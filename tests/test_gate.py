import mom
from mom import commands, gate as gate_mod
from mom.gate import CHAT_ID, CHAT_ROOM, PLATFORM, Gate, rooms_from_jsonld

ROOM = "!x_YhE6Z9w-2K11SwiSBwZ055VkE8-YUcTf0phGfVLXE"
DOC = "https://test.pod.example/collective.ttl"


def collective_doc(*rooms):
    """Expanded JSON-LD as CSS serves it: blank nodes are separate entries referenced by @id."""
    subject = {"@id": DOC + "#c", "@type": ["https://w3id.org/solid-collective/vocab#Collective"],
               CHAT_ROOM: [{"@id": f"_:b{i}"} for i in range(len(rooms))]}
    blanks = [{"@id": f"_:b{i}", PLATFORM: [{"@value": p}], CHAT_ID: [{"@value": c}]}
              for i, (p, c) in enumerate(rooms)]
    return [subject, *blanks]


class Source:
    def __init__(self, platform="matrix", chat_id=ROOM, chat_type="group"):
        self.platform, self.chat_id, self.chat_type = platform, chat_id, chat_type


def make_gate(rooms=(), fail=False, clock=None):
    calls = []

    def fetch(url):
        calls.append(url)
        if fail:
            raise RuntimeError("pod down")
        return set(rooms)

    g = Gate(collectives=lambda: [DOC], fetch=fetch, clock=clock or (lambda: 0.0))
    return g, calls


def test_parses_blank_node_rooms():
    doc = collective_doc(("matrix", ROOM), ("Discord", "123/456"))
    assert rooms_from_jsonld(doc) == {("matrix", ROOM), ("discord", "123/456")}


def test_parses_inline_rooms_and_ignores_incomplete_ones():
    doc = [{"@id": "#c", CHAT_ROOM: [{PLATFORM: [{"@value": "telegram"}], CHAT_ID: [{"@value": "-100"}]},
                                       {PLATFORM: [{"@value": "matrix"}]}]}]
    assert rooms_from_jsonld(doc) == {("telegram", "-100")}


def test_collective_without_rooms_declares_nothing():
    assert rooms_from_jsonld([{"@id": "#c", "http://xmlns.com/foaf/0.1/name": [{"@value": "x"}]}]) == set()


def test_declared_room_allowed():
    g, _ = make_gate({("matrix", ROOM)})
    assert g.check("matrix", ROOM, "group").reason == "declared"


def test_undeclared_room_refused():
    g, _ = make_gate({("matrix", "!other")})
    assert not g.check("matrix", ROOM, "group").allowed


def test_same_id_on_another_platform_refused():
    g, _ = make_gate({("discord", ROOM)})
    assert not g.check("matrix", ROOM, "group").allowed


def test_dm_and_operator_allowed_without_reading_pods():
    g, calls = make_gate()
    assert g.check("matrix", "!dm", "dm").reason == "dm"
    assert g.check("local", "", "").reason == "operator"
    assert g.check_source(None).reason == "operator"
    assert calls == []


def test_room_without_id_refused():
    g, _ = make_gate({("matrix", ROOM)})
    assert g.check("matrix", "", "group").reason == "no-room"


def test_failed_read_fails_closed():
    g, _ = make_gate({("matrix", ROOM)}, fail=True)
    assert g.check("matrix", ROOM, "group").reason == "undeclared"


def test_cache_holds_until_ttl():
    now = [0.0]
    g, calls = make_gate({("matrix", ROOM)}, clock=lambda: now[0])
    g.check("matrix", ROOM, "group")
    now[0] = gate_mod.TTL_S - 1
    g.check("matrix", ROOM, "group")
    assert len(calls) == 1
    now[0] = gate_mod.TTL_S + 1
    g.check("matrix", ROOM, "group")
    assert len(calls) == 2


def test_enum_platform_values_are_read():
    class Enum:
        def __init__(self, value):
            self.value = value

    g, _ = make_gate({("matrix", ROOM)})
    assert g.check(Enum("matrix"), ROOM, Enum("group")).allowed


def test_command_refused_in_undeclared_room(run, monkeypatch):
    g, _ = make_gate()
    monkeypatch.setattr(commands, "gate", g)
    out = run(commands.handle("help", source=Source()))
    assert "isn't" in out and ROOM in out and 'sc:platform "matrix"' in out


def test_command_answers_in_declared_room(run, monkeypatch):
    g, _ = make_gate({("matrix", ROOM)})
    monkeypatch.setattr(commands, "gate", g)
    assert "!mom find" in run(commands.handle("help", source=Source()))


def test_free_text_blocked_in_undeclared_room(monkeypatch):
    g, _ = make_gate()
    monkeypatch.setattr(gate_mod, "gate", g)
    monkeypatch.setattr(gate_mod, "session_room", lambda hint="": ("matrix", ROOM, "group"))
    result = mom.pre_llm_call(platform="matrix", user_message="hello")
    assert result["action"] == "block" and ROOM in result["message"]


def test_free_text_passes_in_dm(monkeypatch):
    g, _ = make_gate()
    monkeypatch.setattr(gate_mod, "gate", g)
    monkeypatch.setattr(gate_mod, "session_room", lambda hint="": ("matrix", "!dm", "dm"))
    assert mom.pre_llm_call(platform="matrix") is None
