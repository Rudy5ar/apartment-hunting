import json
import re

from bs4 import BeautifulSoup

from hunter.config import Config
from hunter.http import get_text
from hunter.listing import Listing
from hunter.scrapers.fourzida import fold_city

_STRUCTURES = {
    "0.5": "garsonjera",
    "1.0": "jednosoban",
    "1": "jednosoban",
    "1.5": "jednoiposoban",
    "2.0": "dvosoban",
    "2": "dvosoban",
    "2.5": "dvoiposoban",
    "3.0": "trosoban",
    "3": "trosoban",
}
_FURNISHED = {1: "namesten", 2: "polunamesten", 3: "prazan"}
_AMENITY = {"furaircon": "klima", "furinverter": "klima"}
_PHONE = re.compile(r"\+381[\d\s/\-]{6,16}|06\d[\d\s/\-]{6,14}")


def _result_list(html: str) -> list[dict]:
    match = re.search(
        r'<script id="ng-state" type="application/json">(.*?)</script>', html, re.S
    )
    if not match:
        raise RuntimeError("cityexpert.rs did not include ng-state JSON")
    data = json.loads(match.group(1))
    for value in data.values():
        body = value.get("b") if isinstance(value, dict) else None
        if not isinstance(body, dict) or "result" not in body:
            continue
        result = body.get("result")
        if isinstance(result, list):
            if not result or (isinstance(result[0], dict) and "propId" in result[0]):
                return result
    raise RuntimeError("cityexpert.rs JSON had no listing results")


def _listing_urls(html: str, city: str) -> dict[str, str]:
    pattern = re.compile(
        rf'href="((?:https://cityexpert\.rs)?/izdavanje-nekretnina/{re.escape(city)}/(\d+)/[^"]+)"'
    )
    urls: dict[str, str] = {}
    for raw_url, prop_id in pattern.findall(html):
        if raw_url.startswith("/"):
            raw_url = "https://cityexpert.rs" + raw_url
        urls.setdefault(prop_id, raw_url)
    return urls


def search(cfg: Config) -> list[Listing]:
    city = fold_city(cfg.filters.city)
    max_rent = int(cfg.filters.max_rent_eur)
    html = get_text(
        f"https://cityexpert.rs/izdavanje-nekretnina/{city}?maxPrice={max_rent}"
    )
    urls = _listing_urls(html, city)
    listings: list[Listing] = []
    for item in _result_list(html):
        prop_id = str(item.get("propId"))
        polygons = [str(part) for part in item.get("polygons") or []]
        furnishing = [str(part) for part in item.get("furnishingArray") or []]
        amenity_words = [
            _AMENITY[part.lower()] for part in furnishing if part.lower() in _AMENITY
        ]
        furnished_word = _FURNISHED.get(item.get("furnished"), "")
        street = str(item.get("street") or "")
        structure = _STRUCTURES.get(str(item.get("structure")), "")
        listings.append(
            Listing(
                site="cityexpert",
                id=prop_id,
                url=urls.get(prop_id)
                or f"https://cityexpert.rs/izdavanje-nekretnina/{city}/{prop_id}",
                price_eur=float(item["price"]) if item.get("price") is not None else None,
                structure=structure,
                city=cfg.filters.city,
                text=" ".join(
                    part
                    for part in [
                        cfg.filters.city,
                        street,
                        furnished_word,
                        *polygons,
                        *amenity_words,
                        *furnishing,
                    ]
                    if part
                ),
                address=street,
            )
        )
    return listings


def enrich(listing: Listing) -> Listing:
    html = get_text(listing.url)
    text = BeautifulSoup(html, "html.parser").get_text(" ", strip=True)
    listing.text += "\n" + text[:12000]
    if not listing.phone:
        found = _PHONE.search(text)
        if found:
            listing.phone = re.sub(r"[\s/\-]", "", found.group(0))
    return listing
