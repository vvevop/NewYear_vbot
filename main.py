from aiogram import Bot, Dispatcher, types, F
from aiogram.filters.command import Command
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import (
    InlineQuery, InlineQueryResultArticle, InputTextMessageContent,
    ChosenInlineResult
)
from aiogram.filters import Command
from aiogram import Router
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext

import logging, asyncio
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo
import pymorphy3
import aiohttp

from config import BOT_TOKEN, ADMIN_IDS, MY_ID, BOT_VERSION, HEARTBEAT_URL

logging.basicConfig(level=logging.INFO)

bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(
        parse_mode='HTML'
    )
)

dp = Dispatcher()
router = Router()

INTERFACE = {
    "ru": {
        "denied": "Недостаточно прав для доступа к боту 😇 \n\n"
                  "<blockquote>Разработчик: @beaitch</blockquote>",
        "version": "🤖 Я работаю на версии <b>{version}</b>",
        "countdown": "До нового года:",
        "units": ("день", "час", "минута", "секунда"),
        "refresh": "Обновить",
        "inline_title": "🎄 Сколько осталось до нового года?",
        "inline_description": "Нажми сюда, чтобы узнать",
        "refreshed": "Время обновлено!",
        "refresh_failed": "Не удалось обновить время.",
    },
    "en": {
        "denied": "You don't have permission to access this bot 😇\n\n"
                  "<blockquote>Developer: @beaitch</blockquote>",
        "version": "🤖 I'm running version <b>{version}</b>",
        "countdown": "Time until New Year:",
        "units": ("day", "hour", "minute", "second"),
        "refresh": "Refresh",
        "inline_title": "🎄 How long until New Year?",
        "inline_description": "Tap to find out",
        "refreshed": "Countdown updated!",
        "refresh_failed": "Couldn't update the countdown.",
    },
}


def get_language(user: Optional[types.User]) -> str:
    code = user.language_code if user else None
    primary = (code or "").lower().split("-", 1)[0]
    return "ru" if primary == "ru" else "en"


@dp.message(Command("---"))
async def plug(message: types.Message):
    chat_id = message.chat.id
    username = message.chat.username

    if chat_id not in ADMIN_IDS:
        await message.answer(INTERFACE[get_language(message.from_user)]["denied"])
        await bot.send_message(chat_id = MY_ID, text = f"@{username} <code>{chat_id}</code> пытался получить доступ к боту\n" "#новый")
        return


morph = pymorphy3.MorphAnalyzer()

def format_time(number, unit, language):
    if language == "ru":
        agreed = morph.parse(unit)[0].make_agree_with_number(number).word
    else:
        agreed = unit if number == 1 else f"{unit}s"
    return f"{number} {agreed}"

def get_time_to_new_yearr():
    
    msk_tz = ZoneInfo("Europe/Moscow")
    current_datetime = datetime.now(msk_tz)
    new_year = datetime(current_datetime.year + 1, 1, 1, 0, 0, 0, tzinfo=msk_tz)
    
    time_difference = new_year - current_datetime
    total_s_left = time_difference.total_seconds()

    d = total_s_left // 86400; total_s_left %= 86400

    h = total_s_left // 3600; total_s_left %= 3600

    m = total_s_left // 60; total_s_left %= 60

    s = total_s_left

    d = int(d); h = int(h); m = int(m); s = int(s)

    return d, h, m, s

PREMIUM_TREE_EMOJI_ID = "4958563601775330153"

def get_update_keyboard(language):
    kb = InlineKeyboardBuilder()
    kb.button(text=INTERFACE[language]["refresh"], callback_data=f"update_time:{language}")
    return kb.as_markup()

def get_new_year_text(language):
    interface = INTERFACE[language]
    countdown = " ".join(
        format_time(number, unit, language)
        for number, unit in zip(get_time_to_new_yearr(), interface["units"])
    )
    return (
        f'<tg-emoji emoji-id="{PREMIUM_TREE_EMOJI_ID}">🎄</tg-emoji> {interface["countdown"]} \n'
        f"<blockquote><b>{countdown}</b></blockquote>"
    )

@dp.message(Command("start"))
async def start(message: types.Message):
    language = get_language(message.from_user)
    await message.answer(get_new_year_text(language), reply_markup=get_update_keyboard(language))

@dp.message(Command("version"))
async def version(message: types.Message):
    chat_id = message.chat.id
    username = message.chat.username

    if chat_id not in ADMIN_IDS:
        return
    
    interface = INTERFACE[get_language(message.from_user)]
    await message.answer(interface["version"].format(version=BOT_VERSION))

@router.inline_query()
async def query_handler(inline_query: InlineQuery):
    language = get_language(inline_query.from_user)
    interface = INTERFACE[language]
    kb = InlineKeyboardBuilder()
    kb.button(text="ㅤ", callback_data="ㅤ")

    results = [ 
        InlineQueryResultArticle(
            id=f"trea:{language}",
            title=interface["inline_title"],
            description=interface["inline_description"],
            input_message_content=InputTextMessageContent(
                message_text = "⁡",
                parse_mode="HTML"
            ),
            reply_markup=kb.as_markup()
        )
    ]
    
    await inline_query.answer(results=results, cache_time=0)

@router.chosen_inline_result()
async def inline_resulter(call: ChosenInlineResult, state: FSMContext):
    await state.clear()

    if not call.inline_message_id or call.result_id not in {"trea", "trea:ru", "trea:en"}:
        return

    language = call.result_id.partition(":")[2] or get_language(call.from_user)
    try:
        await call.bot.edit_message_text(
            inline_message_id=call.inline_message_id,
            text=get_new_year_text(language),
            parse_mode="HTML",
            reply_markup=get_update_keyboard(language)
        )
    except Exception as e:
        print(f"Ошибка редактирования: {e}")


@dp.callback_query(F.data.in_({"update_time", "update_time:ru", "update_time:en"}))
async def update_time_callback_handler(callback_query: types.CallbackQuery):
    """
    Обрабатывает нажатие на кнопку "Обновить", обновляя время в сообщении.
    """
    user_language = get_language(callback_query.from_user)
    message_language = callback_query.data.partition(":")[2] or user_language
    interface = INTERFACE[user_language]
    new_text = get_new_year_text(message_language)
    keyboard = get_update_keyboard(message_language)
    
    try:
        if callback_query.inline_message_id:
            # Если это инлайн-сообщение
            await bot.edit_message_text(
                inline_message_id=callback_query.inline_message_id,
                text=new_text,
                reply_markup=keyboard
            )
        elif callback_query.message:
            # Если это обычное сообщение
            await callback_query.message.edit_text(
                text=new_text,
                reply_markup=keyboard
            )
        
        # Отправляем подтверждение, что колбэк обработан
        await callback_query.answer(interface["refreshed"])

    except Exception as e:
        # В случае ошибки (например, сообщение слишком старое)
        logging.error(f"Ошибка при обновлении времени: {e}")
        await callback_query.answer(interface["refresh_failed"], show_alert=True)

async def heartbeat_task(url: str, interval: int = 60):
    """Асинхронная функция для пинга Better Stack"""
    print(f"[Heartbeat] Фоновая задача запущена. Интервал: {interval}с")
    
    # Создаем одну сессию для всех запросов (эффективнее)
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                async with session.get(url, timeout=10) as response:
                    if response.status == 200:
                        logging.info(f"Heartbeat отправлен! Статус: {response.status}")
                    else:
                        logging.warning(f"Ошибка Heartbeat! Статус: {response.status}")
            except Exception as e:
                logging.error(f"Ошибка при пинге Heartbeat: {e}")
            
            # Важно: используем асинхронный сон, который не блокирует бота
            await asyncio.sleep(interval)
    
async def on_startup(bot: Bot):
    """Эта функция выполнится при запуске бота"""
    # Запускаем фоновую задачу
    asyncio.create_task(heartbeat_task(HEARTBEAT_URL, 60))

async def main():
    dp.include_router(router)

    # Регистрируем функцию, которая запустится при старте
    dp.startup.register(on_startup)

    await bot.delete_webhook(drop_pending_updates=True)
    
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
