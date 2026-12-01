from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

def get_product_keyboard(product_id: int, is_admin: bool = False) -> InlineKeyboardMarkup | None:
    if is_admin:
        return None
    builder = InlineKeyboardBuilder()
    builder.button(text="🛒 Заказать", callback_data=f"buy_{product_id}")
    return builder.as_markup()

def get_confirm_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Подтвердить", callback_data="confirm_order")
    builder.button(text="❌ Отмена", callback_data="cancel_order")
    builder.adjust(1)
    return builder.as_markup()

# --- НОВЫЕ КЛАВИАТУРЫ ---

def get_phone_confirm_keyboard() -> InlineKeyboardMarkup:
    """Кнопки для подтверждения сохраненного номера."""
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Да, всё верно", callback_data="use_saved_phone")
    builder.button(text="✏️ Нет, изменить", callback_data="change_phone")
    builder.adjust(2)
    return builder.as_markup()

def get_main_inline_menu(is_admin: bool = False) -> InlineKeyboardMarkup:
    """Инлайн-меню под приветственным сообщением."""
    builder = InlineKeyboardBuilder()
    builder.button(text="🎂 Каталог", callback_data="menu_catalog")
    
    if is_admin:
        builder.button(text="⚙️ Панель админа", callback_data="menu_admin_panel")
    else:
        builder.button(text="📋 Мои заказы", callback_data="menu_my_orders")
        
    builder.adjust(2)
    return builder.as_markup()