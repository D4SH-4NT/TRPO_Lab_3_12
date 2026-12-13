# Музыкальный каталог: серверная часть (ЛР №4)

Серверная часть клиент-серверного приложения «Музыкальный каталог»: исполнители, альбомы, песни, оценки альбомов,
избранное, реклама, учётные записи четырёх групп (Гость, Пользователь, Оператор, Администратор).
Стек: Python, Flask, PostgreSQL. В этом же проекте остаётся задача ЛР №3 (`routes/dates.py`, `client.py`).

## Структура

| Путь | Назначение |
|---|---|
| `app.py` | создание приложения, подключение middleware и методов |
| `middleware.py` | два middleware: 429 TOO MANY REQUESTS и 401/403 (вход и права доступа) |
| `routes/` | методы API по разделам |
| `sql/01_create_database.sql` | создание базы данных |
| `sql/02_schema.sql` | схемы, таблицы, ограничения, триггеры |
| `sql/03_seed.sql` | тестовые данные |
| `openapi.yaml` | описание всех методов (OpenAPI 3) |
| `tests/test_api.py` | автоматические тесты на настоящей PostgreSQL |
| `client.py` | консольный клиент ЛР №3 |

## Запуск

1. Развернуть базу данных (psql входит в состав PostgreSQL; пароль пользователя `postgres` вы задавали при установке):

```bash
export PATH="$PATH:/c/Program Files/PostgreSQL/18/bin"
export PGCLIENTENCODING=UTF8
psql -U postgres -f sql/01_create_database.sql
psql -U postgres -d music_catalog -f sql/02_schema.sql
psql -U postgres -d music_catalog -f sql/03_seed.sql
```

2. Установить зависимости и запустить сервер:

```bash
python -m venv .venv
source .venv/Scripts/activate        
pip install -r requirements.txt
export DATABASE_URL="postgresql://postgres:ПАРОЛЬ@127.0.0.1:5432/music_catalog"
python app.py                        # http://127.0.0.1:5000
```

Если `DATABASE_URL` не задана, используется `postgresql://postgres:postgres@127.0.0.1:5432/music_catalog`.
Лимит запросов (по умолчанию 60 в минуту с одного IP) меняется переменной `RATE_LIMIT_PER_MINUTE`.

3. Документация: `http://127.0.0.1:5000/docs` (Swagger UI) и `http://127.0.0.1:5000/openapi.yaml`.

## Учётные записи для проверки

| Роль | Email | Пароль |
|---|---|---|
| Администратор | admin@music.example | Admin12345! |
| Оператор | operator@music.example | Operator123! |
| Пользователь | ivanov@music.example | User12345! |

После входа (`POST /api/v1/auth/login`) полученный `id` передаётся в заголовке `X-User-Id`.
У учётных записей admin, operator и ivanov вход уже включён, поэтому примеры из документации работают сразу.

## Тесты

Нужна запущенная PostgreSQL. Тесты сами создают базу `music_catalog_test`:

```bash
export TEST_PG_URL="postgresql://postgres:ПАРОЛЬ@127.0.0.1:5432"
python -m unittest -v tests.test_api
```

Если пароль пользователя `postgres` не `postgres`, задайте `TEST_PG_URL`, например
`export TEST_PG_URL="postgresql://postgres:ВАШ_ПАРОЛЬ@127.0.0.1:5432"`.
