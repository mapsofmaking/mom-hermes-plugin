# mom-hermes-plugin

The Maps of Making plugin for [Hermes Agent](https://github.com/NousResearch/hermes-agent): Bernard's `!mom` commands.

`/mom <verb>` (typed `!mom <verb>` on Matrix, where Element keeps `/` for itself) answers from the public
Maps of Making SPARQL endpoint, `https://mapsofmaking.org/sparql/query`. A command never reaches the model:
the answer is deterministic and costs no tokens. Design and slices: mapsofmaking/maps_of_making#123.

## Commands (read-only)

| Command | Answers |
|---|---|
| `!mom help [verb]` | what Bernard does |
| `!mom find {tag} {city}` | confirmed spaces whose specialty contains *tag*, in a city containing *city* |
| `!mom find open\|closed {city}` | confirmed spaces reporting open (or closed) right now |
| `!mom network {name}` | confirmed spaces in a network (`fabtafel`, `maakbib`, `spaceapi`, …) |

"Confirmed" means the space has registered an endpoint; seeded spaces are only counted.

## Where Bernard answers

That is Hermes config, not the plugin. In the profile's `config.yaml`:

```yaml
platforms:
  matrix:
    allowed_rooms: '!roomid'        # answer only in these group rooms (DMs exempt)
    group_allowed_chats: '!roomid'  # anyone in these rooms may talk to the bot; DMs stay on MATRIX_ALLOWED_USERS
```

Values are room ids as Hermes reports them (room v12 ids have no `:server`). Free text in a group room still
needs a mention (`MATRIX_REQUIRE_MENTION`); `!mom` commands must start the message.

History: v0.2–v0.3 had a plugin-side room gate reading `sc:chatRoom` / a space's Matrix contact from pods; removed in v0.4 because Hermes does this natively without network reads.

## Install on a Hermes profile

A plugin is active only with **both** the directory in the plugins dir and its name in the profile's
`plugins.enabled`.

```sh
git clone --depth 1 --branch v0.4.0 https://github.com/mapsofmaking/mom-hermes-plugin /tmp/mom-plugin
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
