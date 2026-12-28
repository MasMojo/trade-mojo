# Trade Mojo

Mobile-first trading dashboard for GitHub Pages, installable with Add to Home Screen.

Sections:
- Gold and silver spot, live in the browser from Gold API, with bid, ask and day change from Standard Bullion. Refreshes on load, every 60 seconds, and on Refresh.
- MNQ 2-minute candlestick chart with 20 SMA and 200 SMA, from data/market.json.
- Roth IRA swing trigger statuses (TRIGGERED, NEAR, WATCH) for the plan watchlist, from data/market.json.

data/market.json is rebuilt by scripts/update_data.py in the "Update market data" GitHub Actions workflow, every 5 minutes while CME futures trade, and on manual run.

No account data and no API keys are used. Facts and levels only, not financial advice. All times are Central Time.
