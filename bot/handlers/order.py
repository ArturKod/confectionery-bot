import re
from datetime import datetime
from aiogram import Router, F, Bot
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from bot.states import OrderState
from bot.keyboards.inline import get_confirm_keyboard, get_phone_confirm_keyboard
from bot.repositories.user import UserRepository
from bot.repositories.order import OrderRepository
from bot.models.models import Product
from bot.handlers.admin import notify_admin_new_order
from bot.config import settings

router = Router()

# 1. КЛИК ПО КНОПКЕ "ЗАКАЗАТЬ"
@router.callback_query(F.data.startswith("buy_"))
async def start_order(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    product_id = int(callback.data.split("_")[1])
    await state.update_data(product_id=product_id)
    
    # Проверяем, есть ли у пользователя сохраненный телефон
    user = await UserRepository.get_by_tg_id(session, callback.from_user.id)
    
    if user and user.phone:
        await state.update_data(phone=user.phone)
        await state.set_state(OrderState.waiting_for_phone_confirm)
        await callback.message.answer(
            f"Ваш номер телефона: <b>{user.phone}</b>?\nЕсли он не менялся, нажмите «Да».",
            reply_markup=get_phone_confirm_keyboard(),
            parse_mode="HTML"
        )
    else:
        await state.set_state(OrderState.waiting_for_phone)
        await callback.message.answer("Введите ваш номер телефона для связи (например, +7 999 123-45-67):")
    
    await callback.answer()

# 2. ПОДТВЕРЖДЕНИЕ СТАРОГО ТЕЛЕФОНА
@router.callback_query(StateFilter(OrderState.waiting_for_phone_confirm), F.data == "use_saved_phone")
async def use_saved_phone(callback: CallbackQuery, state: FSMContext):
    await state.set_state(OrderState.waiting_for_date)
    await callback.message.edit_text("Отлично. На какую дату вам нужен заказ? (Напишите в формате ДД.ММ.ГГГГ)")
    await callback.answer()

@router.callback_query(StateFilter(OrderState.waiting_for_phone_confirm), F.data == "change_phone")
async def change_phone(callback: CallbackQuery, state: FSMContext):
    await state.set_state(OrderState.waiting_for_phone)
    await callback.message.edit_text("Введите новый номер телефона для связи:")
    await callback.answer()

# 3. ВВОД НОВОГО ТЕЛЕФОНА
@router.message(StateFilter(OrderState.waiting_for_phone))
async def process_phone(message: Message, state: FSMContext):
    phone = message.text.strip()
    pattern = r'^(\+7|7|8)?[\s\-]?\(?[489][0-9]{2}\)?[\s\-]?[0-9]{3}[\s\-]?[0-9]{2}[\s\-]?[0-9]{2}$'
    
    if not re.match(pattern, phone):
        await message.answer("❌ Неверный формат номера. Пожалуйста, введите номер в формате: +7 (999) 123-45-67 или 89991234567")
        return

    await state.update_data(phone=phone)
    await state.set_state(OrderState.waiting_for_date)
    await message.answer("Отлично. На какую дату вам нужен заказ? (Напишите в формате ДД.ММ.ГГГГ)")

# 4. ВВОД ДАТЫ
@router.message(StateFilter(OrderState.waiting_for_date))
async def process_date(message: Message, state: FSMContext, session: AsyncSession):
    try:
        desired_date = datetime.strptime(message.text, "%d.%m.%Y")
    except ValueError:
        await message.answer("❌ Неверный формат даты. Пожалуйста, напишите так: 25.12.2026")
        return

    if desired_date.date() < datetime.now().date():
        await message.answer("❌ Эта дата уже в прошлом. Пожалуйста, выберите будущую дату:")
        return

    await state.update_data(desired_date=desired_date.isoformat())
    data = await state.get_data()
    
    product = await session.get(Product, data['product_id'])
    
    text = (
        f"Проверьте ваш заказ:\n\n"
        f"🎂 Товар: {product.name}\n"
        f"📞 Телефон: {data['phone']}\n"
        f"📅 Дата: {message.text}\n"
        f"💰 Сумма: {int(product.price)} руб.\n\n"
        f"Всё верно?"
    )
    await state.set_state(OrderState.waiting_for_confirm)
    await message.answer(text, reply_markup=get_confirm_keyboard())

# 5. ПОДТВЕРЖДЕНИЕ ЗАКАЗА (ЗАЩИТА ОТ ДВОЙНОГО КЛИКА)
@router.callback_query(StateFilter(OrderState.waiting_for_confirm), F.data == "confirm_order")
async def confirm_order(callback: CallbackQuery, state: FSMContext, session: AsyncSession, bot: Bot):
    # Мгновенно убираем клавиатуру из сообщения, чтобы предотвратить повторные клики
    await callback.message.edit_text("⏳ Оформляем ваш заказ, пожалуйста, подождите...")
    await callback.answer()

    # Проверяем, не обработали ли мы уже этот клик
    data = await state.get_data()
    if not data.get('product_id') or not data.get('phone'):
        return # Состояние уже очищено другим кликом

    user = await UserRepository.get_by_tg_id(session, callback.from_user.id)
    if not user:
        await callback.message.answer("⚠️ Пожалуйста, отправьте /start, чтобы я мог вас зарегистрировать.")
        await state.clear()
        return
    
    product = await session.get(Product, data['product_id'])
    desired_date = datetime.fromisoformat(data['desired_date'])

    # Создаем заказ
    order = await OrderRepository.create_order(
        session, user, product, data['phone'], desired_date
    )
    
    # Очищаем состояние ТОЛЬКО ПОСЛЕ успешного создания
    await state.clear()
    
    await callback.message.edit_text(f"✅ Спасибо! Ваш заказ №{order.id} принят в обработку. Мы свяжемся с вами.")
    
    await notify_admin_new_order(bot, settings.ADMIN_ID, order)

@router.callback_query(StateFilter(OrderState.waiting_for_confirm), F.data == "cancel_order")
async def cancel_order(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("❌ Оформление заказа отменено.")