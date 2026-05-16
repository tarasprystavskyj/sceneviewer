from __future__ import annotations

import argparse
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from playwright.async_api import async_playwright


DEFAULT_OUT = Path("data/raw/olx_probe_items.jsonl")


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def compact_text(text: str) -> str:
    return " ".join(text.split())


def extract_items(html: str, source_url: str, limit: int) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "lxml")
    cards = soup.select('[data-cy="l-card"], div[data-testid="listing-grid"] > div')
    items: list[dict[str, Any]] = []

    for rank, card in enumerate(cards[:limit]):
        link = card.select_one("a[href]")
        title_node = card.select_one("h4, h6, [data-cy='ad-card-title']")
        price_node = card.select_one("[data-testid='ad-price'], p[data-testid='ad-price']")
        location_node = card.select_one("[data-testid='location-date']")
        image_node = card.select_one("img[src]")

        raw_text = compact_text(card.get_text(" ", strip=True))
        href = link.get("href") if link else None
        image_src = image_node.get("src") if image_node else None

        items.append(
            {
                "schema": "olx.listing_observation.v0",
                "captured_at_utc": utc_now(),
                "source_url": source_url,
                "rank_on_page": rank,
                "title": compact_text(title_node.get_text(" ", strip=True)) if title_node else None,
                "price_text": compact_text(price_node.get_text(" ", strip=True)) if price_node else None,
                "location_text": compact_text(location_node.get_text(" ", strip=True)) if location_node else None,
                "listing_url": urljoin(source_url, href) if href else None,
                "image_url": urljoin(source_url, image_src) if image_src else None,
                "raw_text": raw_text,
            }
        )

    if not items:
        items.append(
            {
                "schema": "olx.probe_diagnostic.v0",
                "captured_at_utc": utc_now(),
                "source_url": source_url,
                "message": "No listing cards matched current selectors.",
                "html_length": len(html),
            }
        )

    return items


async def fetch_html(url: str, timeout_ms: int, headless: bool) -> str:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless)
        page = await browser.new_page(locale="uk-UA")
        await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        await page.wait_for_timeout(2500)
        html = await page.content()
        await browser.close()
        return html


async def main() -> None:
    parser = argparse.ArgumentParser(description="Conservative OLX public listing probe.")
    parser.add_argument("--url", required=True, help="Public OLX listing/search URL.")
    parser.add_argument("--limit", type=int, default=10, help="Maximum cards to record.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--timeout-ms", type=int, default=30000)
    parser.add_argument("--headed", action="store_true", help="Show browser window.")
    args = parser.parse_args()

    html = await fetch_html(args.url, args.timeout_ms, headless=not args.headed)
    items = extract_items(html, args.url, args.limit)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("a", encoding="utf-8") as f:
        for item in items:
            f.write(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n")

    print(f"wrote {len(items)} records to {args.out}")


if __name__ == "__main__":
    asyncio.run(main())

