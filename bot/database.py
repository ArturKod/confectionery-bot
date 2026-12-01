import os
from pathlib import Path
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from dotenv import load_dotenv

# 1. Вычисляем абсолютный путь к файлу .env в корне проекта
env_path = Path(__file__).resolve().parent.parent / ".env"

# 2. Принудительно загружаем его, перезаписывая системные переменные (override=True)
load_dotenv(dotenv_path=env_path, override=False)

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL не найден в .env файле")

# 3. Отладочный вывод: покажет в консоли, куда реально идет подключение
print(f"DEBUG: Бот подключается к БД по адресу: {DATABASE_URL}")

engine = create_async_engine(DATABASE_URL, echo=False)
async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)