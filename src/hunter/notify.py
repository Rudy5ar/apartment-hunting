import time

import httpx

from hunter.filters import matched_neighborhood
from hunter.listing import Listing


def send(token: str, chat_id: str, text: str) -> None:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for attempt in range(4):
        response = httpx.post(
            url,
            json={"chat_id": chat_id, "text": text},
            timeout=20,
        )
        if response.status_code == 429 and attempt < 3:
            retry_after = response.json().get("parameters", {}).get("retry_after", 3)
            time.sleep(min(int(retry_after) + 1, 15))
            continue
        response.raise_for_status()
        return


def format_listing(listing: Listing, neighborhoods: list[str]) -> str:
    area = matched_neighborhood(listing.text + " " + listing.url, neighborhoods) or ""
    tip = listing.structure.capitalize() if listing.structure else "Stan"
    lines = [f"Tip: {tip}"]
    if listing.price_eur is not None:
        lines.append(f"Cena: {int(listing.price_eur)} EUR")
    place = " — ".join(part for part in (area.capitalize() if area else "", listing.address) if part)
    if place:
        lines.append(f"Lokacija: {place}")
    if listing.phone:
        lines.append(f"Tel: {listing.phone}")
    lines.append(listing.url)
    return "\n".join(lines)
