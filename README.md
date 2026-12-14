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

## Room gate (slices 2 and 2b)

In a group room Bernard answers only when a space or a collective declares that room, for `!mom` commands
and for free text alike (a `pre_llm_call` hook blocks the turn before any model call). There are two ways
to declare a room.

**1. On the space's card (Matrix).** In mom-home, fill the space's "Matrix room" field. mom-home writes it
into the space's public `space.ttl` as a contact point:

```turtle
<#space> schema:contactPoint _:b1 .
_:b1 a schema:ContactPoint ;
    schema:url <https://matrix.to/#/%23yourspace:mapsofmaking.org> ;
    schema:contactType "Matrix" .                # any case
```

The link may hold a room alias (`#yourspace:server`) or a room id (`!roomid`); a `?via=` part is ignored,
and a `matrix:r/...` or `matrix:roomid/...` URI works too. A link to a user (`@...`) declares nothing.

**2. In a collective's `collective.ttl` (any platform):**

```turtle
@prefix sc: <https://w3id.org/solid-collective/vocab#> .

<#my-collective> sc:chatRoom [
    sc:platform "matrix" ;                 # the Hermes platform name: matrix, discord, telegram, ...
    sc:chatId "!roomid"                    # as Hermes reports it; on Matrix an alias works too
] .
```

Copy the chat id from Bernard's refusal line: Matrix room v12 ids have no `:server` part, and the leading
`!` counts. The pair platform + chat id works for every platform Hermes connects, including those whose rooms have no
public URL. Never publish a join secret (a Signal group link) as a chat id.

**Aliases.** Hermes reports Matrix rooms by room id, so the gate resolves a declared alias (`#name:server`)
to its room id with the Matrix directory API (`GET /_matrix/client/v3/directory/room/{alias}`, no login) on
the bot's homeserver. A resolution is cached 5 minutes; an alias that does not resolve (404, homeserver down,
no homeserver configured) declares nothing for 30 seconds and is logged. Aliases are resolved only for a
group room that is not declared by id: DMs and the CLI never wait on the network.

A room's address belongs to the server of its domain: `#yourspace:mapsofmaking.org` can only be created by
an account on mapsofmaking.org. A self-hosted collective creates aliases with an account on its own server
(`#room:collective.example`), or declares the room id.

**Union.** A room is allowed if any configured document declares it, by id or by alias. A space or a
collective may declare several rooms, and one room may be declared by several documents. The gate only
allows or denies; which collective's context a shared room uses is an open question for later slices.

Rules: no messaging platform (CLI, local) → allowed; DM → allowed (who may DM is the platform allowlist's
job, e.g. `MATRIX_ALLOWED_USERS`); declared room → allowed; anything else, including a pod that cannot be
read → refused. Each document is cached 5 minutes. An undeclared room gets one line saying how to declare it.

Which documents count (v1: a fixed list; v2 will follow the Maps of Making roster), in the profile's
`config.yaml`:

```yaml
plugins:
  entries:
    mom:
      settings:
        collectives:
          - https://<collective>.pod.mapsofmaking.org/collective.ttl
        spaces:
          - https://<space>.pod.mapsofmaking.org/space.ttl
        matrix_homeserver: https://matrix.mapsofmaking.org   # for alias resolution
```

| Setting | Fallback env | Holds |
|---|---|---|
| `collectives` | `MOM_GATE_COLLECTIVES` | document URLs |
| `spaces` | `MOM_GATE_SPACES` | document URLs |
| `matrix_homeserver` | `MATRIX_HOMESERVER` | the homeserver that resolves aliases |

Both lists take either kind of document (the parser reads `sc:chatRoom` and Matrix contact points in every
one); they are merged and de-duplicated. The env variables (space or comma separated) count only when their
setting is empty. Keep the lists short: a cold check reads every document and resolves aliases one after the
other (5 s timeout each), and Hermes skips a hook that runs over 30 s, which lets the turn through.

Matrix counts any room with two joined members as a DM. Test the gate in a room with at least three.

## Install on a Hermes profile

A plugin is active only with **both** the directory in the plugins dir and its name in the profile's
`plugins.enabled`.

```sh
git clone --depth 1 --branch v0.3.0 https://github.com/mapsofmaking/mom-hermes-plugin /tmp/mom-plugin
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
