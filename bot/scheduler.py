import logging
from datetime import datetime, timedelta
from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from bot.repositories.order import OrderRepository
from bot.database import async_session
from bot.models.models import OrderStatus

logger = logging.getLogger(__name__)

# Инициализируем планировщик (таймзону можно поменять на свою)
scheduler = AsyncIOScheduler(timezone="Europe/Moscow")

async def send_reminder(bot: Bot, order_id: int):
    """Функция, которая отправляет напоминание."""
    async with async_session() as session:
        order = await OrderRepository.get_by_id(session, order_id)
        
        # Проверяем, что заказ не отменен и не завершен
        if not order or order.status not in [OrderStatus.COOKING, OrderStatus.READY]:
            logger.info(f"Напоминание для заказа {order_id} отменено (статус изменился).")
            return

        text = (
            f"🔔 <b>Напоминание о заказе №{order.id}</b>\n\n"
            f"Ваш заказ на сумму {int(order.total_price)} руб. ожидается "
            f"<b>{order.desired_date.strftime('%d.%m.%Y')}</b>.\n"
            f"🔑 Код выдачи: <b>{order.pickup_code}</b>\n\n"
            f"Ждем вас!"
        )
        try:
            await bot.send_message(order.user.tg_id, text, parse_mode="HTML")
            logger.info(f"Напоминание для заказа {order_id} успешно отправлено.")
        except Exception as e:
            logger.error(f"Ошибка при отправке напоминания для заказа {order_id}: {e}")

def schedule_order_reminder(bot: Bot, order_id: int, desired_date: datetime):
    """Планирует напоминание за 1 день до даты заказа."""
    reminder_time = desired_date - timedelta(days=1)
    
    # Если заказ сделан меньше чем за день, напоминание не планируем
    if reminder_time <= datetime.now():
        logger.info(f"Заказ {order_id} создан слишком поздно, напоминание не планируется.")
        return

    scheduler.add_job(
        send_reminder,
        trigger="date",
        run_date=reminder_time,
        args=[bot, order_id],
        id=f"reminder_{order_id}",
        replace_existing=True
    )
    logger.info(f"Запланировано напоминание для заказа {order_id} на {reminder_time}")

def remove_order_reminder(order_id: int):
    """Удаляет запланированное напоминание (если заказ отменен/выдан)."""
    job_id = f"reminder_{order_id}"
    if scheduler.get_job(job_id):
        scheduler.remove_job(job_id)
        logger.info(f"Напоминание для заказа {order_id} удалено.")