import asyncio
import logging
import os
from typing import Any

import ccxt.async_support as ccxt
import numpy as np
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web


logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("trade-pilot")


def require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Environment variable {name} is required")
    return value


BOT_TOKEN = require_env("BOT_TOKEN")
ALLOWED_USER_ID = int(require_env("ALLOWED_USER_ID"))
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").strip()
PORT = int(os.getenv("PORT", "8080"))
SYMBOLS = [
    symbol.strip()
    for symbol in os.getenv("SYMBOLS", "BTC/USDT,ETH/USDT,SOL/USDT").split(",")
    if symbol.strip()
]

bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
dp = Dispatcher()
router = Router()
dp.include_router(router)
exchange = ccxt.okx(
    {
        "enableRateLimit": True,
        "options": {"defaultType": "swap"},
    }
)


def main_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Scan now"), KeyboardButton(text="Settings")],
        ],
        resize_keyboard=True,
    )


def is_allowed(message: Message) -> bool:
    return message.from_user is not None and message.from_user.id == ALLOWED_USER_ID


def ema(values: np.ndarray, period: int) -> np.ndarray:
    if len(values) == 0:
        return values
    alpha = 2 / (period + 1)
    result = np.empty_like(values, dtype=float)
    result[0] = values[0]
    for index in range(1, len(values)):
        result[index] = alpha * values[index] + (1 - alpha) * result[index - 1]
    return result


def rsi(values: np.ndarray, period: int = 14) -> float:
    if len(values) < period + 1:
        return 50.0
    changes = np.diff(values[-period - 1:])
    gains = np.where(changes > 0, changes, 0)
    losses = np.where(changes < 0, -changes, 0)
    average_gain = float(np.mean(gains))
    average_loss = float(np.mean(losses))
    if average_loss == 0:
        return 100.0 if average_gain > 0 else 50.0
    relative_strength = average_gain / average_loss
    return 100 - (100 / (1 + relative_strength))


def atr_percent(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> float:
    if len(close) < 14:
        return 0.0
    previous_close = np.roll(close, 1)
    previous_close[0] = close[0]
    true_range = np.maximum(
        high - low,
        np.maximum(
            np.abs(high - previous_close),
            np.abs(low - previous_close),
        ),
    )
    atr = float(np.mean(true_range[-14:]))
    return atr / float(close[-1]) * 100


def analyse(candles: list[list[Any]]) -> dict[str, float | str]:
    if len(candles) < 30:
        raise ValueError("Not enough candles")

    closes = np.array([float(candle[4]) for candle in candles])
    highs = np.array([float(candle[2]) for candle in candles])
    lows = np.array([float(candle[3]) for candle in candles])
    volumes = np.array([float(candle[5]) for candle in candles])

    ema20 = ema(closes, 20)
    ema50 = ema(closes, 50)
    momentum = rsi(closes)
    volatility = atr_percent(highs, lows, closes)
    volume_ratio = float(np.mean(volumes[-5:]) / max(np.mean(volumes[-20:-5]), 1e-9))

    return {
        "price": float(closes[-1]),
        "ema20": float(ema20[-1]),
        "ema50": float(ema50[-1]),
        "rsi": float(momentum),
        "atr_pct": float(volatility),
        "volume_ratio": float(volume_ratio),
    }


def build_signal(symbol: str, h4: dict[str, float | str], h1: dict[str, float | str]) -> dict[str, Any]:
    score = 0
    reasons: list[str] = []
    h4_long = float(h4["ema20"]) > float(h4["ema50"])
    h4_short = float(h4["ema20"]) < float(h4["ema50"])
    h1_long = float(h1["ema20"]) > float(h1["ema50"])
    h1_short = float(h1["ema20"]) < float(h1["ema50"])
    rsi_h1 = float(h1["rsi"])

    if h4_long and h1_long:
        score += 2
        direction = "LONG"
        reasons.append("4h and 1h bullish trend")
    elif h4_short and h1_short:
        score += 2
        direction = "SHORT"
        reasons.append("4h and 1h bearish trend")
    else:
        direction = "WAIT"

    if direction == "LONG":
        if rsi_h1 >= 50:
            score += 1
            reasons.append("1h RSI is constructive")
        if float(h1["volume_ratio"]) >= 1.1:
            score += 1
            reasons.append("Volume is above average")
        if float(h1["price"]) > float(h1["ema20"]):
            score += 1
            reasons.append("Price is above 1h EMA20")
    elif direction == "SHORT":
        if rsi_h1 <= 50:
            score += 1
            reasons.append("1h RSI is constructive")
        if float(h1["volume_ratio"]) >= 1.1:
            score += 1
            reasons.append("Volume is above average")
        if float(h1["price"]) < float(h1["ema20"]):
            score += 1
            reasons.append("Price is below 1h EMA20")

    entry = float(h1["price"])
    atr = entry * float(h1["atr_pct"]) / 100
    if direction == "LONG":
        stop = entry - 1.5 * atr
        target = entry + 2.5 * atr
    elif direction == "SHORT":
        stop = entry + 1.5 * atr
        target = entry - 2.5 * atr
    else:
        stop = target = entry

    return {
        "symbol": symbol,
        "direction": direction,
        "score": score,
        "entry": entry,
        "stop": stop,
        "target": target,
        "rsi": rsi_h1,
        "atr_pct": float(h1["atr_pct"]),
        "reasons": reasons,
    }


async def fetch_analysis(symbol: str) -> dict[str, Any]:
    h4 = await exchange.fetch_ohlcv(symbol, "4h", limit=100)
    h1 = await exchange.fetch_ohlcv(symbol, "1h", limit=100)
    h4_analysis = analyse(h4)
    h1_analysis = analyse(h1)
    return build_signal(symbol, h4_analysis, h1_analysis)


def format_signal(signal: dict[str, Any]) -> str:
    if signal["direction"] == "WAIT":
        return (
            f"<b>{signal['symbol']}</b> — WAIT\n"
            f"Score: {signal['score']}/5 | RSI: {signal['rsi']:.1f}"
        )
    return (
        f"<b>{signal['symbol']}</b> — <b>{signal['direction']}</b>\n"
        f"Score: {signal['score']}/5\n"
        f"Entry: {signal['entry']:.4f}\n"
        f"Stop: {signal['stop']:.4f}\n"
        f"Target: {signal['target']:.4f}\n"
        f"RSI: {signal['rsi']:.1f} | ATR: {signal['atr_pct']:.2f}%\n"
        + "\n".join(f"• {reason}" for reason in signal["reasons"])
    )


@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    if not is_allowed(message):
        return
    await message.answer(
        "<b>Trade Pilot AI</b>\nРобоча версія бота. Натисніть «Scan now» або надішліть /scan.",
        reply_markup=main_keyboard(),
    )


@router.message(Command("settings"))
@router.message(F.text.lower() == "settings")
async def cmd_settings(message: Message) -> None:
    if not is_allowed(message):
        return
    await message.answer(
        "<b>Settings</b>\n"
        f"Symbols: <code>{', '.join(SYMBOLS)}</code>\n"
        "Timeframes: 4h + 1h",
    )


@router.message(Command("scan"))
@router.message(F.text.lower() == "scan now")
async def cmd_scan(message: Message) -> None:
    if not is_allowed(message):
        return
    await message.answer("Scanning OKX perpetual markets...")
    try:
        await exchange.load_markets()
        results: list[dict[str, Any]] = []
        for symbol in SYMBOLS:
            try:
                results.append(await fetch_analysis(symbol))
            except Exception as error:
                logger.warning("Cannot scan %s: %s", symbol, error)
        if not results:
            await message.answer("No scan results. Check OKX connectivity.")
            return
        text = "\n\n".join(format_signal(result) for result in results)
        await message.answer(
            text
            + "\n\n<b>Informational only — not financial advice.</b>",
        )
    except Exception:
        logger.exception("Scan failed")
        await message.answer("Scan failed due to an exchange or network error.")


async def create_app() -> web.Application:
    app = web.Application()

    async def health(request: web.Request) -> web.Response:
        return web.json_response({"status": "ok"})

    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    setup_application(app, dp, bot=bot)
    if WEBHOOK_URL:
        SimpleRequestHandler(dispatcher=dp, bot=bot).register(app, path="/webhook")
        app.router.freeze()
    return app


async def run_polling() -> None:
    await dp.start_polling(bot, drop_pending_updates=True)


async def main() -> None:
    app = await create_app()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    logger.info("HTTP server started on port %s", PORT)

    if WEBHOOK_URL:
        try:
            await bot.set_webhook(
                f"{WEBHOOK_URL.rstrip('/')}/webhook",
                drop_pending_updates=True,
            )
            logger.info("Webhook server started on port %s", PORT)
        except Exception:
            logger.exception("Could not configure Telegram webhook")
        await asyncio.Event().wait()
    else:
        try:
            await run_polling()
        except Exception:
            logger.exception("Polling stopped")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    finally:
        asyncio.run(exchange.close())
