from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import InlineKeyboardBuilder

import database as db
from config import ADMIN_ID, SAFETY_NOTICE
from handlers.menu_button import app_keyboard, is_app_allowed, use_default_menu_button

router = Router()


@router.message(Command("myid"))
async def show_my_id(message: Message):
    user_id = message.from_user.id
    role = "администратор" if user_id == ADMIN_ID else "пользователь"
    access = "есть" if is_app_allowed(user_id) else "нет"
    await message.answer(
        f"Твой Telegram ID: {user_id}\n"
        f"Статус: {role}\n"
        f"Доступ к приложению: {access}."
    )


class Registration(StatesGroup):
    waiting_gender = State()
    waiting_age = State()


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, bot: Bot):
    if message.from_user.id != ADMIN_ID and await db.is_banned(message.from_user.id):
        await message.answer("Доступ к чату ограничен модератором.")
        return
    await db.upsert_user(message.from_user.id, message.from_user.username)
    await use_default_menu_button(bot, message.chat.id)
    user = await db.get_user(message.from_user.id)

    if user and user["gender"] and user["age"]:
        # уже зарегистрирован — сразу в главное меню
        await show_main_menu(message, bot)
        return

    await message.answer(SAFETY_NOTICE, reply_markup=app_keyboard(message.chat.id))
    await show_gender_selection(message, state)


async def show_gender_selection(message: Message, state: FSMContext):
    kb = InlineKeyboardBuilder()
    kb.button(text="👨 Мужской", callback_data="gender_male")
    kb.button(text="👩 Женский", callback_data="gender_female")
    kb.adjust(2)

    await message.answer("Укажи свой пол:", reply_markup=kb.as_markup())
    await state.set_state(Registration.waiting_gender)


@router.callback_query(Registration.waiting_gender, F.data.startswith("gender_"))
async def process_gender(callback: CallbackQuery, state: FSMContext):
    gender = "male" if callback.data == "gender_male" else "female"
    await db.set_gender(callback.from_user.id, gender)

    await callback.message.edit_text("Сколько тебе лет? (введи число)")
    await state.set_state(Registration.waiting_age)
    await callback.answer()


@router.message(Registration.waiting_age)
async def process_age(message: Message, state: FSMContext, bot: Bot):
    if not message.text or not message.text.isdigit():
        await message.answer("Пожалуйста, введи возраст числом, например: 21")
        return

    age = int(message.text)
    if age < 13 or age > 99:
        await message.answer("Возраст должен быть от 13 до 99. Попробуй ещё раз.")
        return

    await db.set_age(message.from_user.id, age)
    await state.clear()

    await message.answer("Отлично, регистрация завершена! 🎉")
    await show_main_menu(message, bot)


async def show_main_menu(message: Message, bot: Bot):
    await use_default_menu_button(bot, message.chat.id)
    await message.answer(
        "Главное меню.",
        reply_markup=app_keyboard(message.chat.id),
    )
    kb = InlineKeyboardBuilder()
    kb.button(text="🔍 Найти собеседника", callback_data="find_partner")
    await message.answer("Или начни поиск прямо здесь:", reply_markup=kb.as_markup())

