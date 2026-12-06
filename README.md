# CMC Movers Screener

**Build with CMC: API Hackathon — Round 2 · Track: Markets and Trading Tools**

A screening tool that reads the CoinMarketCap top listings and surfaces the
coins where something is actually happening: top gainers, top losers, volume
spikes, and one blended **momentum board** that ranks them together.

Live demo: open `docs/dashboard.html` in a browser (a rendered live run is
committed there). Run evidence: `examples/latest-run.json` holds the API
`status` blocks (including `credit_count`) and every screened row, and
`examples/api-response-sample.json` holds a raw excerpt of the actual API
response.

## Why

Price lists are sorted by market cap, which is exactly the wrong order when
you are looking for movement. A coin up 30% on volume equal to 80% of its
market cap is a different story from a coin up 30% on thin air. This tool
computes a **volume heat** ratio (24h volume / market cap) for every listing
and blends it into a momentum score:

```
score = pct_change_24h + 0.35 * pct_change_7d + min(heat, 2) * 8 * sign(pct_change_24h)
```

The output is a single self-contained HTML dashboard plus a JSON evidence
file of the run.

## Run it

Python 3, standard library only — nothing to install.

```bash
# Live data (key stays in the environment, never on disk)
CMC_API_KEY=<your key> python3 src/screener.py --limit 200 --top 15

# Offline demo with the bundled sample data
python3 src/screener.py --demo
```

Outputs:

- `docs/dashboard.html` — the dashboard (open it in any browser)
- `examples/latest-run.json` — run evidence: endpoints called, the API
  `status` block (including `credit_count`), and every screened row

## CoinMarketCap API endpoints used

| Endpoint | Used for |
| --- | --- |
| `GET /v1/cryptocurrency/listings/latest` | Ranked listings with USD quotes: price, % changes (1h/24h/7d), 24h volume, market cap |
| `GET /v1/global-metrics/quotes/latest` | Market context header: total market cap, total 24h volume, BTC/ETH dominance |

## What the API made possible — and where it got in the way

Made possible: one `listings/latest` call returns everything the screener
needs for 200 coins — price action across three windows plus volume and
market cap — so the whole screen is a single request, and the response
`status.credit_count` makes credit usage auditable per run (it is recorded
in `examples/latest-run.json`).

Got in the way: percent-change fields arrive as `null` for thin or newly
listed coins, so every computation has to be null-safe or the ranking
silently corrupts; and there is no server-side sort by percent change or by
volume/market-cap ratio, so heat ranking has to happen client-side over a
wide listing pull.

## Notes

Screening tool only — not financial advice. Sample data in
`examples/sample-listings.json` is illustrative and used solely for the
offline demo mode; live runs always call the real API.
