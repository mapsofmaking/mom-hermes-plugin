# mom-hermes-plugin

The Maps of Making plugin for [Hermes Agent](https://github.com/NousResearch/hermes-agent): Bernard's `!mom` commands.

`/mom <verb>` (typed `!mom <verb>` on Matrix, where Element keeps `/` for itself) answers from the public
Maps of Making SPARQL endpoint, `https://mapsofmaking.org/sparql/query`. A command never reaches the model:
the answer is deterministic and costs no tokens. Design and slices: mapsofmaking/maps_of_making#123.

## Commands (slice 1, read-only)

| Command | Answers |
|---|---|
| `!mom help [verb]` | what Bernard does |
| `!mom find {tag} {city}` | confirmed spaces whose specialty contains *tag*, in a city containing *city* |
| `!mom find open\|closed {city}` | confirmed spaces reporting open (or closed) right now |
| `!mom network {name}` | confirmed spaces in a network (`fabtafel`, `maakbib`, `spaceapi`, …) |

"Confirmed" means the space has registered an endpoint; seeded spaces are only counted.

## Room gate (slice 2)

In a group room Bernard answers only when a collective declares that room, for `!mom` commands and for
free text alike (a `pre_llm_call` hook blocks the turn before any model call). The collective declares it
in its public `collective.ttl`:

```turtle
@prefix sc: <https://w3id.org/solid-collective/vocab#> .

<#my-collective> sc:chatRoom [
    sc:platform "matrix" ;                 # the Hermes platform name: matrix, discord, telegram, ...
    sc:chatId "!roomid"                    # exactly as Hermes reports it, not an alias
] .
```

Copy the chat id from Bernard's refusal line: Matrix room v12 ids have no `:server` part, and the leading
`!` counts. The pair platform + chat id works for every platform Hermes connects, including those whose rooms have no
public URL. Never publish a join secret (a Signal group link) as a chat id.

Rules: no messaging platform (CLI, local) → allowed; DM → allowed (who may DM is the platform allowlist's
job, e.g. `MATRIX_ALLOWED_USERS`); declared room → allowed; anything else, including a pod that cannot be
read → refused. Each collective document is cached 5 minutes. An undeclared room gets one line saying how to
declare it.

Which collectives count (v1: a fixed list; v2 will follow the Maps of Making roster), in the profile's
`config.yaml`:

```yaml
plugins:
  entries:
    mom:
      settings:
        collectives:
          - https://<collective>.pod.mapsofmaking.org/collective.ttl
```

`MOM_GATE_COLLECTIVES` (space or comma separated) is the fallback when the setting is empty.

Matrix counts any room with two joined members as a DM. Test the gate in a room with at least three.

## Install on a Hermes profile

A plugin is active only with **both** the directory in the plugins dir and its name in the profile's
`plugins.enabled`.

```sh
git clone --depth 1 --branch v0.2.0 https://github.com/mapsofmaking/mom-hermes-plugin /tmp/mom-plugin
cp -r /tmp/mom-plugin/mom <plugins dir>/mom
hermes -p <profile> plugins enable mom
hermes gateway restart
```

Install a tag, not `main`. `MOM_SPARQL_QUERY_URL` overrides the endpoint.

## Develop

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
```

`mom/core.py` holds the queries (shared later with agent tools), `mom/commands.py` the parsing and the
replies, `mom/gate.py` the room gate, `mom/voice.py` Bernard's wording.
