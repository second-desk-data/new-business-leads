# New Business Leads

The newest Secretary of State filings in nine states, sliced by state, by industry, and by what the business is likely to need next.

New businesses are the warmest leads there are: they just filed, they are setting up, and they are buying insurance, banking, bookkeeping, a website, phones, and signage. The filings dataset behind this server holds 5,827,957 records across AK, CO, CT, FL, IA, LA, NY, OR, PA, generated 2026-11-26 and refreshed from the state sources. This server is a thin wrapper over the hosted New Business Filings API. It holds no data of its own, and every tool call is one API call under your own key.

Coverage by state: PA 2,386,129; CT 1,310,099; NY 750,671; CO 536,338; IA 351,617; OR 203,815; LA 126,710; AK 103,655; FL 58,923.

## Tools

| Tool | What it returns |
|---|---|
| `newest_businesses` | The newest filings in one state, or all nine. `days` counts back from the newest filing in the dataset, not from today. |
| `businesses_by_industry` | New filings in one industry category: every new restaurant, trucking company, or salon in a state. Category slugs come from the filings API taxonomy. |
| `businesses_by_need` | New filings in one likely need segment: businesses likely to need a website, bookkeeping, CDL drivers, and the like. |
| `new_business_count` | How many filings match, in one light call, so a lead pool can be sized before quota is spent on the list. |

Every result is a real filing record: business name, entity type, filing date, city and region (parish or county), industry category, likely need segments, and the state charter number that identifies it.

## Setup

1. Clone this repo.
2. Install the one dependency, the MCP SDK: `pip install -r requirements.txt`
3. Set your filings API key: `export FILINGS_API_KEY=<your filings API key>`. A free key covers all states at 50 searches a day and is self serve from the API site. Without a key the server still boots and lists its tools; tool calls report the missing key instead of failing to start.
4. Run it: `python3 mcp_server.py` for stdio, or `python3 mcp_server.py --transport streamable-http --port 8795` for HTTP, where the key travels in the `X-API-Key` header. The HTTP transport also answers `GET /health`. `FILINGS_API_BASE` overrides the API address if you run your own filings API.

Run the tests with `python3 -m unittest discover -s tests -v`.

## Example

Request, `new_business_count` with `{"state": "LA", "days": 7}`. The answer is one count: the Louisiana filings dated within the last 7 days of the dataset. Size the week's lead pool with that, then pull the list itself with `newest_businesses` under the same filters. Each record in the list carries the fields named above, including its charter number.

## Limits

- Industry is inferred from the business name by the API classifier. A filing lands in a category when its name signals it; generic names land in an unclassified bucket. Treat a category as a strong signal, not a registry fact.
- Need segments are likely need inferences from the filing: a reason to call, labeled as such, never a verified requirement of the business.
- `days` is anchored to the dataset, not to today. The dataset is refreshed from the state sources on a cycle. This is a current lead list, not a real time filing wire.
- Coverage is the nine states listed. A state outside the list is rejected with the valid list, never silently answered with another state's data.
- Your key's scope and daily quota apply exactly as they do for a direct API call. A free key sees all states at 50 searches a day.

## Pricing (Ladder B)

Pricing (Ladder B): Free tier 50 requests per day. City Heavy $129 per month, 5,000 requests per month included, overage $0.025 per request. Full State Heavy $349 per month, 20,000 requests per month included, overage $0.020 per request. National Pro $899 per month, 60,000 requests per month included, overage $0.012 per request. Enterprise from $12,000 per year, sold directly, with custom volume, bulk delivery, multi key, and invoice billing. Annual billing costs ten months. Founding subscribers from the first year keep their locked rate for life while their plan stays active; these prices apply to new buyers and new keys only.

## License

MIT. See LICENSE. The filings data is compiled from public Secretary of State records served by the New Business Filings API.
