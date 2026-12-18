import logging
import re

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

FIELD_LABELS = {
    "name": "Имя",
    "email": "Электронная почта",
    "password": "Пароль",
    "role": "Роль",
    "content": "Текст",
    "amount_grams": "Количество граммов",
    "product_id": "Продукт",
    "recipe_id": "Рецепт",
    "item_type": "Тип записи",
    "date": "Дата",
    "category": "Категория",
    "category_id": "Категория",
    "ingredients": "Ингредиенты",
    "steps": "Шаги",
    "step_number": "Номер шага",
    "description": "Описание",
    "recipe_name": "Название рецепта",
    "product_name": "Название продукта",
    "image_path": "Путь к изображению",
    "calories": "Калории",
    "proteins": "Белки",
    "fats": "Жиры",
    "carbs": "Углеводы",
    "limit": "Лимит",
    "offset": "Смещение",
    "username": "Электронная почта",
    "type": "Тип записи",
    "search": "Поиск",
    "post_id": "Пост",
    "comment_id": "Комментарий",
    "meal_id": "Запись дневника",
    "user_id": "Пользователь",
    "birth_date": "Дата рождения",
    "sex": "Пол",
    "height_cm": "Рост",
    "weight_kg": "Вес",
    "activity_level": "Уровень активности",
    "goal_mode": "Цель",
    "manual": "Ручная норма",
}

DEFAULT_HTTP_DETAILS = {
    "Not Found": "Не найдено",
    "Method Not Allowed": "Метод не поддерживается",
    "Not authenticated": "Требуется авторизация",
    "Internal Server Error": "Внутренняя ошибка сервера",
}

CYRILLIC = re.compile(r"[А-Яа-яЁё]")


def field_label(loc) -> str:
    parts = [
        part
        for part in loc
        if part not in {"body", "query", "path", "header", "cookie"}
        and not isinstance(part, int)
    ]
    if not parts:
        return "Данные"
    return FIELD_LABELS.get(str(parts[-1]), str(parts[-1]))


def _with_label(label: str, message: str) -> str:
    if label == "Данные":
        return message
    return f"Поле «{label}»: {message}"


def translate_validation_error(error: dict) -> str:
    error_type = error.get("type", "")
    ctx = error.get("ctx") or {}
    label = field_label(error.get("loc", ()))

    if error_type == "missing":
        if label == "Данные":
            return "Обязательное поле не заполнено"
        return f"Поле «{label}» обязательно"

    if error_type == "string_too_short":
        return _with_label(label, f"значение короче допустимого (минимум {ctx.get('min_length')})")

    if error_type == "string_too_long":
        return _with_label(label, f"значение длиннее допустимого (максимум {ctx.get('max_length')})")

    if error_type == "too_short":
        return _with_label(
            label, f"слишком мало элементов (минимум {ctx.get('min_length')})"
        )

    if error_type == "too_long":
        return _with_label(
            label, f"слишком много элементов (максимум {ctx.get('max_length')})"
        )

    if error_type == "greater_than":
        return _with_label(label, f"значение должно быть больше {ctx.get('gt')}")

    if error_type == "greater_than_equal":
        return _with_label(label, f"значение должно быть не меньше {ctx.get('ge')}")

    if error_type == "less_than":
        return _with_label(label, f"значение должно быть меньше {ctx.get('lt')}")

    if error_type == "less_than_equal":
        return _with_label(label, f"значение должно быть не больше {ctx.get('le')}")

    if error_type in {"literal_error", "enum"}:
        return _with_label(label, "недопустимое значение")

    if error_type in {"int_parsing", "float_parsing", "decimal_parsing"}:
        return _with_label(label, "ожидается число")

    if error_type in {
        "date_parsing",
        "date_from_datetime_parsing",
        "datetime_parsing",
        "time_parsing",
    }:
        return _with_label(label, "неверный формат даты")

    if error_type == "bool_parsing":
        return _with_label(label, "ожидается true или false")

    if error_type == "json_invalid":
        return "Некорректный JSON"

    if error_type == "string_type":
        return _with_label(label, "ожидается строка")

    if error_type == "list_type":
        return _with_label(label, "ожидается массив")

    if error_type == "dict_type":
        return _with_label(label, "ожидается объект")

    if error_type == "string_pattern_mismatch":
        return _with_label(label, "неверный формат значения")

    if error_type == "value_error":
        message = str(error.get("msg", ""))
        prefix = "Value error, "
        if message.startswith(prefix):
            message = message[len(prefix):]
        if CYRILLIC.search(message):
            return _with_label(label, message)
        if "email" in message.lower():
            return _with_label(label, "некорректный формат")
        return _with_label(label, "некорректное значение")

    return _with_label(label, "некорректное значение")


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    details = [
        {"loc": list(error.get("loc", [])), "msg": translate_validation_error(error)}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=400, content={"detail": details})


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    detail = exc.detail
    if isinstance(detail, str):
        detail = DEFAULT_HTTP_DETAILS.get(detail, detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": detail},
        headers=getattr(exc, "headers", None),
    )


async def unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    logger.exception(
        "Необработанная ошибка при обработке %s %s",
        request.method,
        request.url.path,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Внутренняя ошибка сервера"},
    )


def _replace_validation_response(schema: dict) -> dict:
    for path_item in schema.get("paths", {}).values():
        if not isinstance(path_item, dict):
            continue
        for operation in path_item.values():
            if not isinstance(operation, dict):
                continue
            responses = operation.get("responses")
            if not isinstance(responses, dict) or "422" not in responses:
                continue
            validation_response = responses.pop("422")
            if (
                isinstance(validation_response, dict)
                and validation_response.get("description") == "Validation Error"
            ):
                validation_response["description"] = "Ошибка валидации"
            responses["400"] = validation_response
    return schema


def _install_openapi_validation_400(app: FastAPI) -> None:
    original_openapi = app.openapi

    def custom_openapi():
        return _replace_validation_response(original_openapi())

    app.openapi = custom_openapi


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
    _install_openapi_validation_400(app)
