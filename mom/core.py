"""Read queries against the Maps of Making graph. Shared by commands and (later) agent tools.

Only confirmed spaces (with `mom:endpointUrl`) are listed; seeded ones are counted.
"""
from __future__ import annotations

import logging
import os
import re

log = logging.getLogger(__name__)

SPARQL_QUERY_URL = os.environ.get("MOM_SPARQL_QUERY_URL", "https://mapsofmaking.org/sparql/query")
TIMEOUT_S = 10.0

PREFIX = """\
PREFIX mom: <https://mapsofmaking.org/ns/mom#>
PREFIX schema: <https://schema.org/>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
"""

FIND_LIMIT = 10
NETWORK_LIMIT = 20


class QueryFailed(Exception):
    """The endpoint could not answer."""


def sanitize(value: str) -> str:
    """Strip characters that could break out of a SPARQL string literal."""
    return re.sub(r'[{}<>"\\' + r"\n\r\x00-\x1f]", "", value)


async def run_select(query: str) -> list[dict]:
    import httpx

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
            resp = await client.post(
                SPARQL_QUERY_URL,
                content=query.encode("utf-8"),
                headers={
                    "Content-Type": "application/sparql-query",
                    "Accept": "application/sparql-results+json",
                },
            )
            resp.raise_for_status()
            return resp.json()["results"]["bindings"]
    except Exception as exc:
        log.warning("mom: SPARQL query failed: %s", exc)
        raise QueryFailed(str(exc)) from exc


def _value(binding: dict, key: str, default: str = "") -> str:
    return binding.get(key, {}).get("value", default)


def spaces_from(bindings: list[dict]) -> list[dict]:
    return [
        {"name": _value(b, "name", "Unknown"), "city": _value(b, "city"), "website": _value(b, "website")}
        for b in bindings
    ]


async def _count(query: str) -> int:
    try:
        bindings = await run_select(query)
        return int(_value(bindings[0], "count", "0")) if bindings else 0
    except (QueryFailed, ValueError):
        return 0


def _find_query(tag_s: str, city_s: str) -> str:
    return PREFIX + f"""
SELECT DISTINCT ?name ?city ?website WHERE {{
  GRAPH ?g {{
    ?s a mom:Space ;
       schema:name ?name ;
       schema:knowsAbout ?specialty ;
       mom:endpointUrl ?e .
    OPTIONAL {{ ?s schema:addressLocality ?city }}
    OPTIONAL {{ ?s schema:url ?website }}
    FILTER(STRSTARTS(STR(?g), "urn:mak:space/"))
    FILTER(CONTAINS(LCASE(STR(?specialty)), LCASE("{tag_s}")))
    FILTER(CONTAINS(LCASE(STR(?city)), LCASE("{city_s}")))
  }}
}} ORDER BY ?name LIMIT {FIND_LIMIT}
"""


def _find_seeded_query(tag_s: str, city_s: str) -> str:
    return PREFIX + f"""
SELECT (COUNT(DISTINCT ?s) AS ?count) WHERE {{
  GRAPH ?g {{
    ?s a mom:Space ;
       schema:knowsAbout ?specialty .
    OPTIONAL {{ ?s schema:addressLocality ?city }}
    FILTER(STRSTARTS(STR(?g), "urn:mak:space/"))
    FILTER(CONTAINS(LCASE(STR(?specialty)), LCASE("{tag_s}")))
    FILTER(CONTAINS(LCASE(STR(?city)), LCASE("{city_s}")))
    FILTER NOT EXISTS {{ ?s mom:endpointUrl ?e }}
  }}
}}
"""


def _open_query(state: str, city_s: str) -> str:
    return PREFIX + f"""
SELECT DISTINCT ?name ?city ?website WHERE {{
  GRAPH ?g {{
    ?s a mom:Space ;
       schema:name ?name ;
       mom:openNow "{state}"^^xsd:boolean ;
       mom:endpointUrl ?e .
    OPTIONAL {{ ?s schema:addressLocality ?city }}
    OPTIONAL {{ ?s schema:url ?website }}
    FILTER(STRSTARTS(STR(?g), "urn:mak:space/"))
    FILTER(CONTAINS(LCASE(STR(?city)), LCASE("{city_s}")))
  }}
}} ORDER BY ?name LIMIT {FIND_LIMIT}
"""


def _network_query(net_s: str) -> str:
    return PREFIX + f"""
SELECT DISTINCT ?name ?city ?website WHERE {{
  GRAPH ?g {{
    ?s a mom:Space ;
       schema:name ?name ;
       mom:memberOf ?net ;
       mom:endpointUrl ?e .
    OPTIONAL {{ ?s schema:addressLocality ?city }}
    OPTIONAL {{ ?s schema:url ?website }}
    FILTER(STRSTARTS(STR(?g), "urn:mak:space/"))
    FILTER(CONTAINS(LCASE(STR(?net)), LCASE("{net_s}")))
  }}
}} ORDER BY ?name LIMIT {NETWORK_LIMIT}
"""


def _network_seeded_query(net_s: str) -> str:
    return PREFIX + f"""
SELECT (COUNT(DISTINCT ?s) AS ?count) WHERE {{
  GRAPH ?g {{
    ?s a mom:Space ;
       mom:memberOf ?net .
    FILTER(STRSTARTS(STR(?g), "urn:mak:space/"))
    FILTER(CONTAINS(LCASE(STR(?net)), LCASE("{net_s}")))
    FILTER NOT EXISTS {{ ?s mom:endpointUrl ?e }}
  }}
}}
"""


async def find_spaces(tag: str, city: str) -> tuple[list[dict], int]:
    """Confirmed spaces whose specialty contains `tag` in a city containing `city`, plus the seeded count."""
    tag_s, city_s = sanitize(tag), sanitize(city)
    spaces = spaces_from(await run_select(_find_query(tag_s, city_s)))
    return spaces, await _count(_find_seeded_query(tag_s, city_s))


async def find_open(open_now: bool, city: str) -> list[dict]:
    """Confirmed spaces reporting open (or closed) right now in a city."""
    return spaces_from(await run_select(_open_query("true" if open_now else "false", sanitize(city))))


async def network_spaces(network: str) -> tuple[list[dict], int]:
    """Confirmed spaces in a network whose IRI contains `network`, plus the seeded count."""
    net_s = sanitize(network)
    spaces = spaces_from(await run_select(_network_query(net_s)))
    return spaces, await _count(_network_seeded_query(net_s))
