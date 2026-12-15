# trade_pilot

Trade Pilot is a Telegram bot that scans OKX perpetual markets.

## Cloud deployment

The bot can run as a webhook service on Render, Railway, or another Python Docker host.

1. Create a Telegram bot with `@BotFather` and copy its token.
2. Find your numeric Telegram user ID.
3. Deploy this repository using the included Dockerfile.
4. Set `BOT_TOKEN` and `ALLOWED_USER_ID` as secret environment variables.
5. Set `WEBHOOK_URL` to the public HTTPS URL assigned by the hosting provider.
6. Optional: set `SYMBOLS` to a comma-separated list, for example `BTC/USDT,ETH/USDT,SOL/USDT`.

If `WEBHOOK_URL` is omitted, the application uses Telegram polling. Polling is useful locally or on a persistent server.

The `/scan` command checks 4h and 1h trend alignment on OKX and returns entry, stop, and target estimates. This prototype is informational only.