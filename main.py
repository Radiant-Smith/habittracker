import asyncio
import logging
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from config import BOT_TOKEN, get_welcome_message, get_help_message, DEFAULT_EXP_PENALTY, BOT_NAME
from database import Database
from models import User
from sqlalchemy import select

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
db = Database()


# КЛАВИАТУРЫ

def get_main_keyboard():
    buttons = [
        [InlineKeyboardButton(text="🎯 Доступные челленджи", callback_data="challenges")],
        [InlineKeyboardButton(text="📊 Мои челленджи", callback_data="my_challenges")],
        [InlineKeyboardButton(text="📈 Статистика", callback_data="stats")],
        [InlineKeyboardButton(text="🏆 Рейтинг", callback_data="rating")],
        [InlineKeyboardButton(text="❓ Помощь", callback_data="help")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_challenges_keyboard(challenges):
    buttons = [[InlineKeyboardButton(
        text=f"{ch['emoji']} {ch['name']}",
        callback_data=f"join_{ch['id']}"
    )] for ch in challenges]
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_checkin_keyboard(challenge_id):
    buttons = [
        [InlineKeyboardButton(text="✅ Отметить сегодня", callback_data=f"checkin_{challenge_id}")],
        [InlineKeyboardButton(text="📊 Прогресс", callback_data=f"progress_{challenge_id}")],
        [InlineKeyboardButton(text="◀️ К списку", callback_data="challenges")],
        [InlineKeyboardButton(text="🏠 В меню", callback_data="back_to_main")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# КОМАНДЫ

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    user = message.from_user
    await db.register_user(user.id, user.first_name, user.last_name)

    text = get_welcome_message(user.first_name)
    await message.answer(text, reply_markup=get_main_keyboard())


@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    text = get_help_message(DEFAULT_EXP_PENALTY)
    await message.answer(text)


@dp.message(Command("notify"))
async def cmd_notify(message: types.Message):
    user_id = message.from_user.id

    async with db.async_session() as session:
        result = await session.execute(
            select(User).where(User.user_id == user_id)
        )
        user = result.scalar_one_or_none()

        if user:
            new_state = not user.notify_enabled
            user.notify_enabled = new_state
            await session.commit()

            state_text = "включены ✅" if new_state else "выключены ❌"
            notify_text = "" if new_state else "не "
            await message.answer(
                f"🔔 Уведомления {state_text}\n\n"
                f"Вы {notify_text}будете получать напоминания в 20:00, если не отметили челлендж за день.\n\n"
                f"Чтобы изменить, снова введите /notify"
            )
        else:
            await message.answer("❌ Пользователь не найден")


@dp.message(Command("progress"))
async def cmd_progress(message: types.Message):
    user_id = message.from_user.id
    stats = await db.get_user_stats(user_id)

    if not stats.get('challenges_progress'):
        await message.answer("📭 У вас нет активных челленджей!\n\nВыберите челлендж в меню 🎯")
        return

    text = "📊 **Прогресс по челленджам:**\n\n"
    for p in stats['challenges_progress']:
        if p['duration_days'] > 0:
            percent = (p['checkins'] / p['duration_days']) * 100
        else:
            percent = 0
        progress_bar = "█" * int(percent / 10) + "░" * (10 - int(percent / 10))

        text += (
            f"{p['emoji']} **{p['name']}**\n"
            f"📅 День: {p['days_passed']}/{p['duration_days']}\n"
            f"✅ Отметок: {p['checkins']} | ❌ Пропущено: {p['missed_days']}\n"
            f"📊 Прогресс: [{progress_bar}] {percent:.0f}%\n"
            f"⭐ +{p['checkins'] * p['exp_reward']} | ⚠️ -{p['penalty_exp']}\n\n"
        )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="back_to_main")]
    ])

    await message.answer(text, parse_mode="Markdown", reply_markup=keyboard)


@dp.callback_query(lambda c: c.data == "help")
async def show_help(callback: types.CallbackQuery):
    text = get_help_message(DEFAULT_EXP_PENALTY)
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
    ])
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@dp.callback_query(lambda c: c.data == "challenges")
async def show_challenges(callback: types.CallbackQuery):
    challenges = await db.get_all_challenges()
    if not challenges:
        await callback.message.edit_text("📭 Нет доступных челленджей")
        return

    text = "🎯 **Выберите челлендж:**\n\n"
    for ch in challenges:
        text += f"{ch['emoji']} **{ch['name']}**\n"
        text += f"📝 {ch['description']}\n"
        text += f"🎯 Цель: {ch['daily_goal']}\n"
        text += f"📅 Длительность: {ch['duration_days']} дней\n"
        text += f"⭐ +{ch['exp_reward']} | ⚠️ -{ch['exp_penalty']}\n\n"

    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=get_challenges_keyboard(challenges))
    await callback.answer()


@dp.callback_query(lambda c: c.data.startswith("join_"))
async def join_challenge(callback: types.CallbackQuery):
    challenge_id = int(callback.data.split("_")[1])
    user_id = callback.from_user.id

    challenge = await db.get_challenge(challenge_id)
    if not challenge:
        await callback.answer("❌ Челлендж не найден", show_alert=True)
        return

    success = await db.join_challenge(user_id, challenge_id)

    if success:
        text = (
            f"✅ **Вы присоединились к челленджу!**\n\n"
            f"{challenge['emoji']} **{challenge['name']}**\n"
            f"🎯 Цель: {challenge['daily_goal']}\n"
            f"📅 Длительность: {challenge['duration_days']} дней\n"
            f"⭐ Награда: +{challenge['exp_reward']} опыта/день\n"
            f"⚠️ Штраф за пропуск: -{challenge['exp_penalty']} опыта\n\n"
            f"Нажмите кнопку ниже, чтобы отметить выполнение:"
        )
    else:
        text = (
            f"❌ **Вы уже участвуете в этом челлендже!**\n\n"
            f"{challenge['emoji']} **{challenge['name']}**\n\n"
            f"Нажмите кнопку ниже, чтобы отметить выполнение:"
        )

    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=get_checkin_keyboard(challenge_id))
    await callback.answer()


@dp.callback_query(lambda c: c.data.startswith("checkin_"))
async def do_checkin(callback: types.CallbackQuery):
    challenge_id = int(callback.data.split("_")[1])
    user_id = callback.from_user.id

    challenge = await db.get_challenge(challenge_id)
    if not challenge:
        await callback.answer("❌ Челлендж не найден", show_alert=True)
        return

    is_participating = await db.is_participating(user_id, challenge_id)
    if not is_participating:
        await callback.answer("❌ Вы не участвуете в этом челлендже", show_alert=True)
        return

    result = await db.checkin(user_id, challenge_id)

    if result["success"]:
        progress = await db.get_challenge_progress(user_id, challenge_id)
        stats = await db.get_user_stats(user_id)

        if progress.get('is_completed'):
            text = (
                f"🎉 **ПОЗДРАВЛЯЕМ!** 🎉\n\n"
                f"{progress['emoji']} **{progress['name']}**\n"
                f"✅ Вы успешно завершили челлендж!\n\n"
                f"📊 Итоги:\n"
                f"📅 Дней: {progress['days_passed']}/{progress['duration_days']}\n"
                f"✅ Отметок: {progress['checkins']}\n"
                f"⭐ Получено: +{progress['checkins'] * progress['exp_reward']}\n"
                f"⚠️ Штраф: -{progress['penalty_exp']}\n"
                f"🏆 Итого: +{progress['checkins'] * progress['exp_reward'] - progress['penalty_exp']} опыта\n\n"
                f"Выберите новый челлендж! 💪"
            )
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🎯 Новый челлендж", callback_data="challenges")],
                [InlineKeyboardButton(text="🏠 В меню", callback_data="back_to_main")]
            ])
        else:
            days_left = progress.get('days_left', 0)
            percent = (progress['checkins'] / progress['duration_days']) * 100 if progress['duration_days'] > 0 else 0
            progress_bar = "█" * int(percent / 10) + "░" * (10 - int(percent / 10))

            text = (
                f"{result['message']}\n\n"
                f"{progress['emoji']} **{progress['name']}**\n"
                f"📅 Прогресс: [{progress_bar}] {percent:.0f}%\n"
                f"📅 Осталось дней: {days_left}\n"
                f"✅ Отметок: {progress['checkins']}\n"
                f"⭐ Всего опыта: {stats['total_exp']}\n"
                f"🔥 Серия: {stats['streak']} дней"
            )
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Отметить завтра", callback_data=f"checkin_{challenge_id}")],
                [InlineKeyboardButton(text="📊 Прогресс", callback_data=f"progress_{challenge_id}")],
                [InlineKeyboardButton(text="🎯 К челленджам", callback_data="challenges")],
                [InlineKeyboardButton(text="🏠 В меню", callback_data="back_to_main")]
            ])

        await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=keyboard)
    else:
        await callback.answer(result["message"], show_alert=True)
    await callback.answer()

@dp.callback_query(lambda c: c.data == "progress_all")
async def show_all_progress(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    stats = await db.get_user_stats(user_id)

    if not stats.get('challenges_progress'):
        await callback.answer("Нет активных челленджей", show_alert=True)
        return

    text = "📊 **Прогресс по всем челленджам:**\n\n"
    for p in stats['challenges_progress']:
        percent = (p['checkins'] / p['duration_days']) * 100 if p['duration_days'] > 0 else 0
        progress_bar = "█" * int(percent / 10) + "░" * (10 - int(percent / 10))

        text += (
            f"{p['emoji']} **{p['name']}**\n"
            f"📊 [{progress_bar}] {percent:.0f}%\n"
            f"✅ {p['checkins']}/{p['duration_days']} дней\n"
            f"⭐ +{p['checkins'] * p['exp_reward']} | ⚠️ -{p['penalty_exp']}\n\n"
        )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад", callback_data="stats")],
        [InlineKeyboardButton(text="🏠 В меню", callback_data="back_to_main")]
    ])

    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=keyboard)
    await callback.answer()

@dp.callback_query(lambda c: c.data.startswith("progress_"))
async def show_challenge_progress(callback: types.CallbackQuery):
    if callback.data == "progress_all":
        return

    try:
        challenge_id = int(callback.data.split("_")[1])
    except (IndexError, ValueError):
        await callback.answer("❌ Неверный формат", show_alert=True)
        return

    user_id = callback.from_user.id

    progress = await db.get_challenge_progress(user_id, challenge_id)

    if not progress:
        await callback.answer("❌ Челлендж не найден", show_alert=True)
        return

    percent = (progress['checkins'] / progress['duration_days']) * 100 if progress['duration_days'] > 0 else 0
    progress_bar = "█" * int(percent / 10) + "░" * (10 - int(percent / 10))

    if progress.get('is_completed'):
        text = (
            f"📊 **Завершенный челлендж**\n\n"
            f"{progress['emoji']} **{progress['name']}**\n\n"
            f"📅 Длительность: {progress['duration_days']} дней\n"
            f"📅 Начало: {progress['start_date_str']}\n\n"
            f"✅ Отметок: {progress['checkins']}\n"
            f"❌ Пропущено: {progress['missed_days']}\n"
            f"📊 Прогресс: [{progress_bar}] {percent:.0f}%\n\n"
            f"🏆 Получено опыта: +{progress['checkins'] * progress['exp_reward']}\n"
            f"⚠️ Штрафов: -{progress['penalty_exp']}\n"
            f"📈 Итого: +{progress['checkins'] * progress['exp_reward'] - progress['penalty_exp']} опыта"
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🎯 Новый челлендж", callback_data="challenges")],
            [InlineKeyboardButton(text="◀️ К моим челленджам", callback_data="my_challenges")],
            [InlineKeyboardButton(text="🏠 В меню", callback_data="back_to_main")]
        ])
    else:
        text = (
            f"📊 **Прогресс челленджа**\n\n"
            f"{progress['emoji']} **{progress['name']}**\n\n"
            f"📅 Длительность: {progress['duration_days']} дней\n"
            f"📅 Начало: {progress['start_date_str']}\n"
            f"📅 Осталось дней: {progress['days_left']}\n\n"
            f"✅ Отметок: {progress['checkins']}\n"
            f"❌ Пропущено: {progress['missed_days']}\n"
            f"📊 Прогресс: [{progress_bar}] {percent:.0f}%\n\n"
            f"⭐ Награда за день: +{progress['exp_reward']}\n"
            f"⚠️ Штраф за пропуск: -{progress['exp_penalty']}\n\n"
            f"🏆 Получено опыта: +{progress['checkins'] * progress['exp_reward']}\n"
            f"⚠️ Штрафов: -{progress['penalty_exp']}\n"
            f"📈 Итого: +{progress['checkins'] * progress['exp_reward'] - progress['penalty_exp']} опыта"
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Отметить сегодня", callback_data=f"checkin_{challenge_id}")],
            [InlineKeyboardButton(text="◀️ К моим челленджам", callback_data="my_challenges")],
            [InlineKeyboardButton(text="🏠 В меню", callback_data="back_to_main")]
        ])

    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=keyboard)
    await callback.answer()


@dp.callback_query(lambda c: c.data == "my_challenges")
async def show_my_challenges(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    challenges = await db.get_user_challenges(user_id)

    if not challenges:
        text = "📭 У вас нет активных челленджей\n\nНажмите кнопку ниже, чтобы выбрать!"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🎯 Выбрать челлендж", callback_data="challenges")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
        ])
    else:
        text = "📊 **Мои челленджи:**\n\n"
        today_checkins = await db.get_today_checkins(user_id)
        today_ids = {c['challenge_id'] for c in today_checkins}

        buttons = []
        for ch in challenges:
            if ch.get('is_completed'):
                status = "✅ ЗАВЕРШЕН"
                button_text = f"{ch['emoji']} {ch['name']} - {status}"
                buttons.append([InlineKeyboardButton(
                    text=button_text,
                    callback_data=f"progress_{ch['challenge_id']}"
                )])
            else:
                status = "✅" if ch['challenge_id'] in today_ids else "⭕️"
                button_text = f"{ch['emoji']} {ch['name']} {status}"
                buttons.append([InlineKeyboardButton(
                    text=button_text,
                    callback_data=f"checkin_{ch['challenge_id']}"
                )])

            text += (
                f"{ch['emoji']} **{ch['name']}**\n"
                f"📅 Начало: {ch['start_date_str']}\n"
                f"📌 Сегодня: {status}\n\n"
            )

        buttons.append([InlineKeyboardButton(text="🎯 Новый челлендж", callback_data="challenges")])
        buttons.append([InlineKeyboardButton(text="🏠 В меню", callback_data="back_to_main")])

        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=keyboard)
    await callback.answer()


@dp.callback_query(lambda c: c.data == "stats")
async def show_stats(callback: types.CallbackQuery):
    stats = await db.get_user_stats(callback.from_user.id)
    if not stats:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    text = (
        f"📈 **Ваша статистика**\n\n"
        f"👤 Имя: {stats['first_name']}\n"
        f"⭐ Всего опыта: {stats['total_exp']}\n"
        f"🎯 Активных: {stats['active_challenges']}\n"
        f"🏆 Завершено: {stats['completed_challenges']}\n"
        f"✅ Отметок: {stats['total_checkins']}\n"
        f"⚠️ Штрафов: -{stats['total_penalty']}\n"
        f"🔥 Серия: {stats['streak']} дней\n\n"
    )

    if stats.get('challenges_progress'):
        text += "📊 **Активные челленджи:**\n"
        for p in stats['challenges_progress']:
            percent = (p['checkins'] / p['duration_days']) * 100 if p['duration_days'] > 0 else 0
            text += f"{p['emoji']} {p['name']}: {p['checkins']}/{p['duration_days']} ({percent:.0f}%)\n"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Подробный прогресс", callback_data="progress_all")],
        [InlineKeyboardButton(text="🏠 В меню", callback_data="back_to_main")]
    ])

    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=keyboard)
    await callback.answer()


@dp.callback_query(lambda c: c.data == "rating")
async def show_rating(callback: types.CallbackQuery):
    top_users = await db.get_top_users(10)
    user_rank = await db.get_user_rank(callback.from_user.id)
    user_stats = await db.get_user_stats(callback.from_user.id)

    if not top_users:
        await callback.message.edit_text("🏆 Пока нет участников в рейтинге!")
        return

    text = "🏆 **Топ 10 пользователей**\n\n"

    medals = ["🥇", "🥈", "🥉"]
    for i, user in enumerate(top_users, 1):
        medal = medals[i - 1] if i <= 3 else f"{i}."
        name = user['first_name'][:20]
        text += f"{medal} *{name}* — {user['total_exp']} ⭐\n"
        if user.get('active_challenges', 0) > 0:
            text += f"   🎯 {user['active_challenges']} активных\n"

    text += f"\n📊 **Ваше место:** {user_rank}\n"
    text += f"⭐ Ваш опыт: {user_stats['total_exp']}"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 В меню", callback_data="back_to_main")]
    ])

    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=keyboard)
    await callback.answer()


@dp.callback_query(lambda c: c.data == "back_to_main")
async def back_to_main(callback: types.CallbackQuery):
    user = callback.from_user
    text = get_welcome_message(user.first_name)
    await callback.message.edit_text(text, reply_markup=get_main_keyboard())
    await callback.answer()


@dp.message()
async def handle_other(message: types.Message):
    await message.answer(
        "Пожалуйста, используйте кнопки меню 🎯\n\n"
        "Или напишите /help для получения справки",
        reply_markup=get_main_keyboard()
    )


async def main():
    await db.create_tables()
    await db.init_default_challenges()
    await db.check_and_update_challenges()

    logger.info("✅ База данных готова")
    logger.info(f"🤖 {BOT_NAME} запущен")


    asyncio.create_task(send_reminders())
    asyncio.create_task(process_midnight_penalties())

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


# ФОНОВЫЕ ПРОЦЕССЫ

async def send_reminders():
    from datetime import datetime, timedelta

    while True:
        now = datetime.now()
        target_time = now.replace(hour=20, minute=0, second=0, microsecond=0)
        if now > target_time:
            target_time += timedelta(days=1)

        wait_seconds = (target_time - now).total_seconds()
        await asyncio.sleep(wait_seconds)

        users_to_notify = await db.get_users_for_notify()

        for user_data in users_to_notify:
            try:
                text = f"🔔 **Напоминание!** {user_data['first_name']}!\n\n"
                text += "Вы еще не отметили выполнение челленджей сегодня:\n\n"

                for uc in user_data['missed_challenges']:
                    challenge = await db.get_challenge(uc.challenge_id)
                    if challenge:
                        text += f"{challenge['emoji']} {challenge['name']}\n"
                        text += f"🎯 {challenge['daily_goal']}\n\n"

                text += f"⏰ Осталось 4 часа! Не пропустите, иначе будет штраф!\n\n"
                text += "Нажмите кнопку ниже, чтобы отметить:"

                buttons = []
                for uc in user_data['missed_challenges']:
                    challenge = await db.get_challenge(uc.challenge_id)
                    if challenge:
                        buttons.append([InlineKeyboardButton(
                            text=f"✅ {challenge['emoji']} {challenge['name']}",
                            callback_data=f"checkin_{challenge['id']}"
                        )])

                buttons.append([InlineKeyboardButton(
                    text="🏠 В главное меню",
                    callback_data="back_to_main"
                )])

                keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

                await bot.send_message(user_data['user_id'], text, parse_mode="Markdown", reply_markup=keyboard)
                await db.update_last_notify(user_data['user_id'])

            except Exception as e:
                print(f"Ошибка отправки напоминания: {e}")

        print(f"✅ Отправлены напоминания {len(users_to_notify)} пользователям")


async def process_midnight_penalties():
    from datetime import datetime, timedelta

    while True:
        now = datetime.now()
        target_time = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if now > target_time:
            target_time += timedelta(days=1)

        wait_seconds = (target_time - now).total_seconds()
        await asyncio.sleep(wait_seconds)

        penalties = await db.process_midnight_penalties()

        for penalty in penalties:
            try:
                user = await db.get_user(penalty['user_id'])
                if user:
                    text = (
                        f"⚠️ **Штраф!** {user['first_name']}\n\n"
                        f"Вы не отметили выполнение челленджа "
                        f"{penalty['emoji']} {penalty['challenge_name']} вчера.\n\n"
                        f"С вас списано **-{penalty['penalty']}** опыта!\n\n"
                        f"Не забывайте отмечаться сегодня, чтобы не терять опыт! 💪"
                    )

                    keyboard = InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🏠 В меню", callback_data="back_to_main")]
                    ])

                    await bot.send_message(penalty['user_id'], text, parse_mode="Markdown", reply_markup=keyboard)
            except Exception as e:
                print(f"Ошибка отправки штрафа: {e}")

        if penalties:
            print(f"⚠️ Начислены штрафы {len(penalties)} пользователям")

if __name__ == "__main__":
    asyncio.run(main())