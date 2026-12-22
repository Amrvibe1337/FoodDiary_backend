Добро пожаловать в учебный проект **FoodDiary**!  
Это backend-приложение для ведения дневника питания, построенное на современном стеке технологий с упором на асинхронность, безопасность и чёткое разграничение прав доступа.

## Описание
Разработали API дневника питания на **FastAPI**, используя **асинхронную работу** с базой данных **PostgreSQL** через `AsyncSession`, **SQLAlchemy** и драйвер `asyncpg`. При желании можно контейнеризировать проект через Docker.
Проект охватывает ключевые функциональности для управления пользователями и продуктами с рецептами с возможностями постить и комментировать.
Документация:
https://github.com/tenstenet/documens_oop

## Стек технологий

- **FastAPI** — современный, быстрый веб-фреймворк для создания API.
- **PostgreSQL** + драйвер **asyncpg** — асинхронная работа с базой данных.
- **SQLAlchemy 2.0** (с поддержкой `AsyncSession`) — асинхронный ORM для взаимодействия с БД.
- **Alembic** — управление миграциями.
- **JWT** — аутентификация и выдача токенов доступа.
- **Pydantic** — валидация данных и работа со схемами.
- **Docker и docker compose** - для контейнеризации сервисов
- **GitHub Actions** — CI/CD

## Требования

- Python 3.8+
- Virtual environment (рекомендуется)
- OS Linux (Ubuntu)
- Docker engine

## Возможности
- Регистрация, вход и аутентификация пользователей.
- Управление профилями и избранным.
- Каталог продуктов и категорий.
- Создание и просмотр рецептов.
- Ведение дневника питания и управление приёмами пищи.
- Публикации и комментарии.
- Расчёт пищевой ценности и КБЖУ.

## Установка и запуск без Docker

1. Клонируйте репозиторий:
   ```bash
   git clone https://github.com/Amrvibe1337/FoodDiary_backend.git
   cd FoodDiary_backend
   ```
2. Создайте и активируйте виртуальное окружение:
  - `python -m venv .venv`
     
  - Для Linux/Mac:
    ```bash
    source .venv/bin/activate
    ```
  - Для Windows:
    ```bash
    venv\Scripts\Activate.ps1
    ```
3. Установите зависимости:
   ```bash
   pip install -r requirements.txt
   ```
4. Создайте файл .env на основе .env.example и отредактируйте его:
   ```bash
   cp .env.example .env
   ```
   В .env измените DATABASE_URL и SECRET_KEY.
   Для создания своего `SECRET_KEY`:
   ```bash
   openssl rand -hex 32
   ```
5. Примените миграции:
   ```bash
   alembic upgrade head
   ```
6. Запуск через Uvicorn:
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```
   Приложение будет доступно по адресу: http://localhost:8000


## Миграции и тесты

Создание миграции:

```bash
alembic revision --autogenerate -m "migration description"
```

Применение миграций:

```bash
alembic upgrade head
```

Запуск тестов:

```bash
pip install -r requirements-dev.txt
pytest -q
```

## CI/CD

GitHub Actions выполняет проверки backend при push и pull request. После успешных проверок изменения, попавшие в `main`, автоматически разворачиваются на VPS.

## API Документация

FastAPI автоматически генерирует интерактивную документацию:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://0.0.0.0:8000/redoc

## Лицензия

Этот проект предназначен для образовательных и учебных целей.
