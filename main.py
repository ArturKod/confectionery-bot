import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, or_f
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.redis import RedisStorage, DefaultKeyBuilder
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession # <-- ВАЖНЫЙ ИМПОРТ

from bot.config import settings
from bot.database import async_session
from bot.middlewares.db import DbSessionMiddleware
from bot.repositories.user import UserRepository
from bot.repositories.product import ProductRepository
from bot.repositories.order import OrderRepository # <-- ВАЖНЫЙ ИМПОРТ
from bot.keyboards.inline import get_product_keyboard, get_main_inline_menu
from bot.keyboards.reply import get_main_menu
from bot.handlers import order as order_handlers
from bot.handlers import client_orders, admin

logging.basicConfig(level=logging.INFO)

storage = RedisStorage.from_url(
    settings.REDIS_URL,
    key_builder=DefaultKeyBuilder(with_bot_id=True),
    state_ttl=60 * 60 * 24,
    data_ttl=60 * 60 * 24,
)

bot = Bot(token=settings.BOT_TOKEN)
dp = Dispatcher(storage=storage)

dp.update.middleware(DbSessionMiddleware(session_pool=async_session))
dp.include_router(order_handlers.router)
dp.include_router(client_orders.router)
dp.include_router(admin.router)

# Универсальная функция вывода меню
async def send_welcome_menu(message: Message, session: AsyncSession, state: FSMContext):
    await state.clear()
    tg_id = message.from_user.id
    full_name = message.from_user.full_name
    is_admin = (tg_id == settings.ADMIN_ID)
    
    user = await UserRepository.get_by_tg_id(session, tg_id)
    if not user:
        await UserRepository.create(session, tg_id, full_name)
        greeting = f"Привет, {full_name}! 👋\nЯ вас зарегистрировал.\n\n"
    else:
        greeting = f"С возвращением, {full_name}! 👋\n\n"
        
    text = greeting + "Выберите действие в меню ниже или воспользуйтесь кнопками на клавиатуре:"
    
    await message.answer(text, reply_markup=get_main_inline_menu(is_admin))

# Обработка команды /start и кнопки "Главное меню"
@dp.message(or_f(Command("start"), (F.text == "🏠 Главное меню")))
async def cmd_start(message: Message, session: AsyncSession, state: FSMContext):
    is_admin = (message.from_user.id == settings.ADMIN_ID)
    await message.answer("Меню активировано 👇", reply_markup=get_main_menu(is_admin))
    await send_welcome_menu(message, session, state)

# --- ОБРАБОТКА ИНЛАЙН-КНОПОК МЕНЮ ---
@dp.callback_query(F.data == "menu_catalog")
async def menu_catalog(callback: CallbackQuery, session: AsyncSession):
    try:
        await callback.message.delete()
    except Exception:
        pass # Игнорируем, если сообщение нельзя удалить
        
    products = await ProductRepository.get_all_active(session)
    if not products:
        await callback.message.answer("К сожалению, каталог пока пуст.")
        return

    await callback.message.answer("Вот что у нас есть в наличии:")
    is_admin = (callback.from_user.id == settings.ADMIN_ID)
    
    for product in products:
        price_formatted = int(product.price) if product.price % 1 == 0 else product.price
        text = (
            f"*{product.name}*\n\n"
            f"{product.description}\n\n"
            f"💰 Цена: {price_formatted} руб.\n"
            f"⚖️ Вес: {product.weight_grams} г."
        )
        try:
            await callback.message.answer_photo(
                photo=product.image_url,
                caption=text,
                parse_mode="Markdown",
                reply_markup=get_product_keyboard(product.id, is_admin)
            )
        except Exception as e:
            print(f"Ошибка при отправке фото: {e}")
            await callback.message.answer(text, parse_mode="Markdown")
    await callback.answer()

@dp.callback_query(F.data == "menu_my_orders")
async def menu_my_orders(callback: CallbackQuery, session: AsyncSession):
    try:
        await callback.message.delete()
    except Exception:
        pass
    
    user = await UserRepository.get_by_tg_id(session, callback.from_user.id)
    if not user:
        await callback.message.answer("Вы еще не зарегистрированы. Напишите /start")
        return

    orders = await OrderRepository.get_user_orders(session, user.id)
    if not orders:
        await callback.message.answer("У вас пока нет активных заказов.")
        return

    await callback.message.answer("📋 Ваши заказы:")
    for order in orders:
        product_name = order.items[0].product.name if order.items else "Товар"
        text = (
            f"📦 <b>Заказ №{order.id}</b>\n"
            f"🔑 Код выдачи: <b>{order.pickup_code}</b>\n"
            f"Товар: {product_name}\n"
            f"Статус: <b>{order.status.value}</b>\n"
            f"Сумма: {int(order.total_price)} руб.\n"
            f"Дата: {order.desired_date.strftime('%d.%m.%Y') if order.desired_date else 'Не указана'}"
        )
        await callback.message.answer(text, parse_mode="HTML")
    await callback.answer()

@dp.callback_query(F.data == "menu_admin_panel")
async def menu_admin_panel(callback: CallbackQuery, session: AsyncSession):
    if callback.from_user.id != settings.ADMIN_ID:
        await callback.answer("У вас нет прав.", show_alert=True)
        return
        
    try:
        await callback.message.delete()
    except Exception:
        pass
        
    orders = await OrderRepository.get_all_active_orders(session)
    if not orders:
        await callback.message.answer("Активных заказов нет. Можно отдохнуть! ☕")
        return

    await callback.message.answer("📋 <b>Активные заказы:</b>", parse_mode="HTML")
    for order in orders:
        product_name = order.items[0].product.name if order.items else "Товар"
        text = (
            f"<b>Заказ №{order.id}</b> (Код: {order.pickup_code})\n"
            f"Статус: <i>{order.status.value}</i>\n"
            f"Товар: {product_name}\n"
            f"Дата: {order.desired_date.strftime('%d.%m.%Y') if order.desired_date else 'Не указана'}"
        )
        builder = InlineKeyboardBuilder()
        builder.button(text="Управлять ➡️", callback_data=f"admin_manage_{order.id}")
        await callback.message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")
    await callback.answer()

# Обработка обычных команд (текстом или кнопками)
@dp.message(or_f(Command("catalog"), (F.text == "🎂 Каталог")))
async def cmd_catalog_text(message: Message, session: AsyncSession):
    products = await ProductRepository.get_all_active(session)
    if not products:
        await message.answer("К сожалению, каталог пока пуст.")
        return

    await message.answer("Вот что у нас есть в наличии:")
    is_admin = (message.from_user.id == settings.ADMIN_ID)
    
    for product in products:
        price_formatted = int(product.price) if product.price % 1 == 0 else product.price
        text = (
            f"*{product.name}*\n\n"
            f"{product.description}\n\n"
            f"💰 Цена: {price_formatted} руб.\n"
            f"⚖️ Вес: {product.weight_grams} г."
        )
        try:
            await message.answer_photo(
                photo=product.image_url,
                caption=text,
                parse_mode="Markdown",
                reply_markup=get_product_keyboard(product.id, is_admin)
            )
        except Exception as e:
            print(f"Ошибка при отправке фото: {e}")
            await message.answer(text, parse_mode="Markdown")

async def main():
    print("Бот запускается...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())