#!/usr/bin/env python3
"""CMC Movers Screener — Build with CMC: API Hackathon (Round 2).

Screens the CoinMarketCap listings for extreme, trade-relevant movement:
top gainers, top losers, and volume spikes, blended into one momentum board.

Endpoints used (CoinMarketCap Pro API):
  GET /v1/cryptocurrency/listings/latest   — ranked listings with quotes
  GET /v1/global-metrics/quotes/latest     — market-wide totals for context

The API key is read from the CMC_API_KEY environment variable only.
It is never written to disk, logged, or embedded in any output file.

Usage:
  CMC_API_KEY=<key> python3 src/screener.py [--limit 200] [--top 15]
  python3 src/screener.py --demo          # render from bundled sample data

Outputs:
  docs/dashboard.html        — self-contained dashboard (open in a browser)
  examples/latest-run.json   — evidence of the run: request, API status
                               (incl. credit_count), and the screened rows
"""
import argparse
import html
import json
import os
import sys
import urllib.request
import urllib.error
from datetime import datetime, timezone

API_BASE = os.environ.get("CMC_API_BASE", "https://pro-api.coinmarketcap.com")
LISTINGS_EP = "/v1/cryptocurrency/listings/latest"
GLOBAL_EP = "/v1/global-metrics/quotes/latest"


def fetch(path, params, api_key):
    qs = "&".join(f"{k}={v}" for k, v in params.items())
    url = f"{API_BASE}{path}?{qs}"
    req = urllib.request.Request(url, headers={
        "X-CMC_PRO_API_KEY": api_key,
        "Accept": "application/json",
    })
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def momentum_score(coin):
    """Blend 24h move, 7d move and volume heat into one comparable score.

    heat = volume_24h / market_cap. A coin moving +20% on thin volume is a
    different animal from one moving +20% with volume at 80% of its cap.
    """
    q = coin["quote"]["USD"]
    pct24 = q.get("percent_change_24h") or 0.0
    pct7 = q.get("percent_change_7d") or 0.0
    mcap = q.get("market_cap") or 0.0
    vol = q.get("volume_24h") or 0.0
    heat = (vol / mcap) if mcap > 0 else 0.0
    score = pct24 * 1.0 + pct7 * 0.35 + min(heat, 2.0) * 8.0 * (1 if pct24 >= 0 else -1)
    return round(score, 2), round(heat, 3)


def screen(listings, top):
    rows = []
    for c in listings:
        q = c["quote"]["USD"]
        if not q.get("price") or not q.get("market_cap"):
            continue
        score, heat = momentum_score(c)
        rows.append({
            "rank": c["cmc_rank"],
            "name": c["name"],
            "symbol": c["symbol"],
            "price": q["price"],
            "pct_1h": q.get("percent_change_1h"),
            "pct_24h": q.get("percent_change_24h"),
            "pct_7d": q.get("percent_change_7d"),
            "volume_24h": q.get("volume_24h"),
            "market_cap": q.get("market_cap"),
            "heat": heat,
            "score": score,
        })
    gainers = sorted(rows, key=lambda r: r["pct_24h"] or -1e9, reverse=True)[:top]
    losers = sorted(rows, key=lambda r: r["pct_24h"] if r["pct_24h"] is not None else 1e9)[:top]
    spikes = sorted(rows, key=lambda r: r["heat"], reverse=True)[:top]
    board = sorted(rows, key=lambda r: abs(r["score"]), reverse=True)[:top]
    return {"gainers": gainers, "losers": losers, "spikes": spikes, "board": board}


def fmt_money(v):
    if v is None:
        return "—"
    if v >= 1e9:
        return f"${v/1e9:,.2f}B"
    if v >= 1e6:
        return f"${v/1e6:,.2f}M"
    if v >= 1:
        return f"${v:,.2f}"
    return f"${v:,.6f}"


def fmt_pct(v):
    if v is None:
        return "—"
    return f"{v:+.2f}%"


def table(title, rows, note):
    body = []
    for r in rows:
        cls = "pos" if (r["pct_24h"] or 0) >= 0 else "neg"
        body.append(
            "<tr>"
            f"<td>{r['rank']}</td>"
            f"<td><b>{html.escape(r['name'])}</b> <span class='sym'>{html.escape(r['symbol'])}</span></td>"
            f"<td>{fmt_money(r['price'])}</td>"
            f"<td class='{cls}'>{fmt_pct(r['pct_24h'])}</td>"
            f"<td>{fmt_pct(r['pct_7d'])}</td>"
            f"<td>{fmt_money(r['volume_24h'])}</td>"
            f"<td>{r['heat']:.2f}x</td>"
            f"<td><b>{r['score']:+.1f}</b></td>"
            "</tr>"
        )
    return (
        f"<section><h2>{title}</h2><p class='note'>{note}</p><table>"
        "<thead><tr><th>#</th><th>Coin</th><th>Price</th><th>24h</th><th>7d</th>"
        "<th>Volume 24h</th><th>Vol/MCap</th><th>Score</th></tr></thead>"
        f"<tbody>{''.join(body)}</tbody></table></section>"
    )


def render(result, global_quote, generated_at, source_label):
    g = (global_quote or {}).get("quote", {}).get("USD", {}) if global_quote else {}
    overview = ""
    if g:
        overview = (
            "<div class='cards'>"
            f"<div class='card'><span>Total market cap</span><b>{fmt_money(g.get('total_market_cap'))}</b></div>"
            f"<div class='card'><span>Volume 24h</span><b>{fmt_money(g.get('total_volume_24h'))}</b></div>"
            f"<div class='card'><span>BTC dominance</span><b>{(global_quote.get('btc_dominance') or 0):.1f}%</b></div>"
            f"<div class='card'><span>ETH dominance</span><b>{(global_quote.get('eth_dominance') or 0):.1f}%</b></div>"
            "</div>"
        )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CMC Movers Screener</title>
<style>
  body {{ background:#0a0e17; color:#e6edf3; font-family:system-ui, sans-serif; margin:0; padding:24px; }}
  h1 {{ color:#00d4ff; margin:0 0 4px; }} h2 {{ color:#00d4ff; margin-top:32px; }}
  .sub {{ color:#8b98a9; margin:0 0 16px; }} .note {{ color:#8b98a9; margin:4px 0 8px; }}
  .cards {{ display:flex; gap:12px; flex-wrap:wrap; }}
  .card {{ background:#111826; border:1px solid #1f2a3a; border-radius:10px; padding:12px 16px; min-width:160px; }}
  .card span {{ display:block; color:#8b98a9; font-size:12px; }} .card b {{ font-size:18px; }}
  table {{ width:100%; border-collapse:collapse; background:#111826; }}
  th, td {{ padding:8px 10px; border-bottom:1px solid #1f2a3a; text-align:right; font-size:14px; }}
  th:nth-child(2), td:nth-child(2) {{ text-align:left; }}
  .pos {{ color:#3fb950; }} .neg {{ color:#f85149; }} .sym {{ color:#8b98a9; }}
  footer {{ color:#8b98a9; margin-top:32px; font-size:13px; }}
</style></head><body>
<h1>CMC Movers Screener</h1>
<p class="sub">Extreme movers across the CoinMarketCap top listings — screened {html.escape(generated_at)} · Source: {html.escape(source_label)}</p>
{overview}
{table("Momentum board", result["board"], "Ranked by blended momentum score: 24h move + 7d confirmation, weighted by volume heat (Vol/MCap).")}
{table("Top gainers (24h)", result["gainers"], "Largest positive 24h percent change in the screened set.")}
{table("Top losers (24h)", result["losers"], "Largest negative 24h percent change in the screened set.")}
{table("Volume spikes", result["spikes"], "Highest volume-to-market-cap ratios — where the money is actually moving.")}
<footer>Built with the CoinMarketCap Pro API — endpoints: /v1/cryptocurrency/listings/latest, /v1/global-metrics/quotes/latest. Screening tool only, not financial advice.</footer>
</body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--top", type=int, default=15)
    ap.add_argument("--demo", action="store_true", help="render from examples/sample-listings.json")
    ap.add_argument("--from-files", action="store_true",
                    help="render from examples/live-listings.json + examples/live-global.json (fetched via the CMC connector)")
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    evidence = {"generated_at": generated_at, "endpoints": [LISTINGS_EP, GLOBAL_EP]}

    if args.demo:
        with open(os.path.join(root, "examples", "sample-listings.json")) as f:
            payload = json.load(f)
        listings = payload["data"]
        global_quote = None
        evidence["mode"] = "demo (bundled sample data, no API call)"
        source_label = "sample data (demo mode)"
    elif args.from_files:
        with open(os.path.join(root, "examples", "live-listings.json")) as f:
            listings_resp = json.load(f)
        with open(os.path.join(root, "examples", "live-global.json")) as f:
            global_resp = json.load(f)
        listings = listings_resp["data"]
        global_quote = global_resp["data"]
        evidence["mode"] = "live API call (fetched via the CoinMarketCap connector)"
        evidence["listings_status"] = listings_resp.get("status")
        evidence["global_status"] = global_resp.get("status")
        source_label = "CoinMarketCap Pro API (live)"
    else:
        api_key = os.environ.get("CMC_API_KEY")
        if not api_key:
            print("ERROR: set CMC_API_KEY in the environment (never commit it).", file=sys.stderr)
            return 2
        listings_resp = fetch(LISTINGS_EP, {
            "start": 1, "limit": args.limit, "convert": "USD",
            "sort": "market_cap", "sort_dir": "desc", "cryptocurrency_type": "coins",
        }, api_key)
        global_resp = fetch(GLOBAL_EP, {"convert": "USD"}, api_key)
        listings = listings_resp["data"]
        global_quote = global_resp["data"]
        evidence["mode"] = "live API call"
        evidence["listings_status"] = listings_resp.get("status")
        evidence["global_status"] = global_resp.get("status")
        source_label = "CoinMarketCap Pro API (live)"

    result = screen(listings, args.top)
    evidence["screened"] = result

    docs_dir = os.path.join(root, "docs")
    os.makedirs(docs_dir, exist_ok=True)
    with open(os.path.join(docs_dir, "dashboard.html"), "w") as f:
        f.write(render(result, global_quote, generated_at, source_label))
    with open(os.path.join(root, "examples", "latest-run.json"), "w") as f:
        json.dump(evidence, f, indent=2)
    print(f"OK: screened {len(listings)} listings -> docs/dashboard.html, examples/latest-run.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
