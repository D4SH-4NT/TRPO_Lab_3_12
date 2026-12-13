"""Настройки сервера. Значения берутся из переменных окружения, иначе используются значения по умолчанию."""
import os

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1:5432/music_catalog")
# Лимит запросов с одного IP-адреса в минуту (middleware 429 TOO MANY REQUESTS)
RATE_LIMIT_PER_MINUTE = int(os.environ.get("RATE_LIMIT_PER_MINUTE", "60"))
