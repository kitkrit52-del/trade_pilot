# trade_pilot

Trade Pilot is a Telegram bot that scans OKX perpetual markets.

## Deploy to Render

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/kitkrit52-del/trade_pilot)

Before deploying:

1. Create a bot in Telegram with `@BotFather` and copy its token.
2. Get your numeric Telegram user ID.
3. Open the Render deploy link and create a new Blueprint.
4. Set `BOT_TOKEN` and `ALLOWED_USER_ID` in Render's environment settings.
5. Leave `WEBHOOK_URL` empty for the initial deployment. Render will assign a public HTTPS URL.
6. Set `WEBHOOK_URL` to that Render URL, for example `https://trade-pilot.onrender.com`, and redeploy.
7. Open `/health` on the Render URL to confirm the service is running.

Optional: set `SYMBOLS` to a comma-separated list, for example `BTC/USDT,ETH/USDT,SOL/USDT`.

If `WEBHOOK_URL` is omitted, the application uses Telegram polling. Polling is useful locally or on a persistent server.

The `/scan` command checks 4h and 1h trend alignment on OKX and returns entry, stop, and target estimates. This prototype is informational only.
