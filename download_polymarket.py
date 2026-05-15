#!/usr/bin/env python3
"""
Download active markets from PolyMarket's public Gamma API.
Outputs: polymarket_markets.csv and polymarket_markets.json
"""

import json
import csv
import time
import sys
import urllib.request
import urllib.error
from datetime import datetime, timezone

GAMMA_BASE = "https://gamma-api.polymarket.com"
PAGE_SIZE = 100
OUTPUT_CSV = "polymarket_markets.csv"
OUTPUT_JSON = "polymarket_markets.json"

CSV_FIELDS = [
    "id", "question", "slug", "start_date_iso", "end_date_iso",
    "active", "closed", "volume", "liquidity",
    "yes_price", "no_price", "outcome_count",
    "category", "created_at",
]


def fetch_page(offset: int, active: bool = True) -> list:
    params = f"limit={PAGE_SIZE}&offset={offset}&active={'true' if active else 'false'}"
    url = f"{GAMMA_BASE}/markets?{params}"
    req = urllib.request.Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:124.0) Gecko/20100101 Firefox/124.0",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        if e.code == 403:
            print(
                "\n[!] 403 Forbidden — PolyMarket may be geo-blocking or rate-limiting this IP.\n"
                "    Try running this script from your local machine instead.",
                file=sys.stderr,
            )
        else:
            print(f"  HTTP {e.code} at offset={offset}", file=sys.stderr)
        return []
    except urllib.error.URLError as e:
        print(f"  Network error: {e.reason}", file=sys.stderr)
        return []
    except Exception as e:
        print(f"  Unexpected error at offset={offset}: {e}", file=sys.stderr)
        return []


def extract_price(market: dict, outcome: str) -> float | None:
    """Return best price for YES or NO outcome from outcomePrices."""
    prices_raw = market.get("outcomePrices")
    outcomes_raw = market.get("outcomes")
    if not prices_raw or not outcomes_raw:
        return None
    try:
        prices = json.loads(prices_raw) if isinstance(prices_raw, str) else prices_raw
        outcomes = json.loads(outcomes_raw) if isinstance(outcomes_raw, str) else outcomes_raw
        idx = next((i for i, o in enumerate(outcomes) if o.upper() == outcome.upper()), None)
        if idx is not None and idx < len(prices):
            return round(float(prices[idx]), 4)
    except Exception:
        pass
    return None


def flatten(market: dict) -> dict:
    return {
        "id": market.get("id", ""),
        "question": market.get("question", ""),
        "slug": market.get("slug", ""),
        "start_date_iso": market.get("startDateIso", ""),
        "end_date_iso": market.get("endDateIso", ""),
        "active": market.get("active", ""),
        "closed": market.get("closed", ""),
        "volume": market.get("volume", ""),
        "liquidity": market.get("liquidity", ""),
        "yes_price": extract_price(market, "Yes"),
        "no_price": extract_price(market, "No"),
        "outcome_count": len(json.loads(market["outcomes"])) if market.get("outcomes") else "",
        "category": (market.get("tags") or [{}])[0].get("label", "") if market.get("tags") else "",
        "created_at": market.get("createdAt", ""),
    }


def download_all(active_only: bool = True) -> list:
    all_markets = []
    offset = 0
    print(f"Fetching {'active' if active_only else 'all'} markets from PolyMarket...")
    while True:
        page = fetch_page(offset, active=active_only)
        if not page:
            break
        all_markets.extend(page)
        print(f"  Fetched {len(all_markets)} markets so far...")
        if len(page) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
        time.sleep(0.3)   # polite rate limit
    return all_markets


def save_csv(rows: list, path: str):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved CSV  → {path}  ({len(rows)} rows)")


def save_json(data: list, path: str):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({
            "downloaded_at": datetime.now(timezone.utc).isoformat(),
            "count": len(data),
            "markets": data,
        }, f, ensure_ascii=False, indent=2)
    print(f"Saved JSON → {path}  ({len(data)} records)")


def main():
    markets_raw = download_all(active_only=True)
    if not markets_raw:
        print("No data received. Check network or API availability.", file=sys.stderr)
        sys.exit(1)

    rows = [flatten(m) for m in markets_raw]
    save_csv(rows, OUTPUT_CSV)
    save_json(rows, OUTPUT_JSON)

    print(f"\nDone. {len(rows)} active markets downloaded.")
    if rows:
        vols = [float(r["volume"]) for r in rows if r["volume"] not in ("", None)]
        if vols:
            print(f"Total volume: ${sum(vols):,.0f}")
            print(f"Avg volume:   ${sum(vols)/len(vols):,.0f}")


if __name__ == "__main__":
    main()
