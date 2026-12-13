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

## Install on a Hermes profile

A plugin is active only with **both** the directory in the plugins dir and its name in the profile's
`plugins.enabled`.

```sh
git clone --depth 1 --branch v0.1.0 https://github.com/mapsofmaking/mom-hermes-plugin /tmp/mom-plugin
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
replies, `mom/voice.py` Bernard's wording.
