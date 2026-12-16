"""Telegram-бот: отвечает на вопросы по PDF-инструкциям и присылает фото страницы-источника.

Запуск: python bot.py   (токен — переменная окружения TG_DOCS_BOT_TOKEN, ключ ИИ — OPENROUTER_KEY)
"""
import asyncio
import logging
import time

import pymupdf
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, Update
from telegram.constants import ChatAction
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from common import CFG, ROOT, env
from rag import Assistant

logging.basicConfig(filename=ROOT / "bot.log", level=logging.INFO, encoding="utf-8",
                    format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("bot")

EXAMPLES = [
    "Oberon: горит красный индикатор, что делать?",
    "Яке має бути тиск у котлі Immergas CB 24?",
    "Как почистить фильтр кондиционера Neoclima?",
    "Termaxi: колонка не зажигается",
]
assistant = Assistant()
last_ask: dict[int, float] = {}


def render_page(file: str, page: int) -> bytes:
    doc = pymupdf.open(ROOT / CFG["docs_dir"] / file)
    return doc[page - 1].get_pixmap(dpi=110).tobytes("png")


async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    titles = assistant.index.titles()
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(q, callback_data=f"q:{i}")] for i, q in enumerate(EXAMPLES)])
    await update.message.reply_text(
        f"Здравствуйте! Я {CFG['bot_name']}.\n\n"
        f"Задайте вопрос обычными словами — найду ответ в инструкциях ({len(titles)} шт.) "
        "и покажу страницу, откуда он взят.\n\nСписок инструкций: /docs\n\nНапример:",
        reply_markup=kb)


async def docs(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Инструкции в базе:\n• " + "\n• ".join(assistant.index.titles()))


async def answer(update: Update, ctx: ContextTypes.DEFAULT_TYPE, q: str):
    chat = update.effective_chat
    now = time.time()
    if now - last_ask.get(chat.id, 0) < 3:
        return
    last_ask[chat.id] = now
    await chat.send_action(ChatAction.TYPING)
    try:
        r = await asyncio.to_thread(assistant.ask, q)
    except Exception:
        log.exception("ошибка ответа на %r", q)
        await chat.send_message("Не получилось ответить, попробуйте ещё раз через минуту.")
        return
    srcs = r["sources"]
    used = [srcs[i] for i in r["cited"]]
    text = r["answer"]
    if r["cited"]:
        text += "\n\n📄 Источник:\n" + "\n".join(
            f"[{i + 1}] {srcs[i]['title']}, стр. {srcs[i]['page']}" for i in r["cited"])
    await chat.send_message(text[:4000])
    log.info("chat=%s q=%r cited=%s", chat.id, q, [(s["file"], s["page"]) for s in used])
    if used:
        await chat.send_action(ChatAction.UPLOAD_PHOTO)
        pages = used[:3]
        imgs = await asyncio.to_thread(lambda: [render_page(s["file"], s["page"]) for s in pages])
        media = [InputMediaPhoto(img, caption=f"{s['title']}, стр. {s['page']}") for img, s in zip(imgs, pages)]
        await chat.send_media_group(media)


async def on_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await answer(update, ctx, update.message.text.strip())


async def on_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.answer()
    q = EXAMPLES[int(update.callback_query.data.split(":")[1])]
    await update.effective_chat.send_message(f"❓ {q}")
    await answer(update, ctx, q)


def main():
    token = env("TG_DOCS_BOT_TOKEN")
    if not token:
        raise SystemExit("Нет токена: задайте переменную окружения TG_DOCS_BOT_TOKEN (токен от @BotFather)")
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("docs", docs))
    app.add_handler(CallbackQueryHandler(on_button, pattern=r"^q:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    print("Бот запущен. Остановить: Ctrl+C")
    app.run_polling()


if __name__ == "__main__":
    main()
