import asyncio
import json
import unittest

from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.errors import (
    http_exception_handler,
    translate_validation_error,
    validation_exception_handler,
)
from app.schemas import (
    CommentCreate,
    FavoriteCreate,
    MealCreate,
    PostCreate,
    ProfileUpdate,
    RecipeCreate,
    RecipeIngredientIn,
    RecipeStepIn,
    UserCreate,
)


def messages(exc: ValidationError) -> list[str]:
    return [translate_validation_error(error) for error in exc.errors()]


class ValidationMessageTests(unittest.TestCase):
    def test_user_name_too_short(self):
        with self.assertRaises(ValidationError) as ctx:
            UserCreate(name=" ", email="user@example.com", password="password123")
        joined = " | ".join(messages(ctx.exception))
        self.assertIn("Имя", joined)
        self.assertIn("короче", joined)
        self.assertNotIn("String should", joined)

    def test_user_email_invalid(self):
        with self.assertRaises(ValidationError) as ctx:
            UserCreate(name="Иван", email="bad", password="password123")
        joined = " | ".join(messages(ctx.exception))
        self.assertIn("Электронная почта", joined)
        self.assertIn("некорректный", joined)

    def test_password_too_short(self):
        with self.assertRaises(ValidationError) as ctx:
            UserCreate(name="Иван", email="user@example.com", password="short")
        self.assertIn("Пароль", " | ".join(messages(ctx.exception)))

    def test_profile_name_too_short(self):
        with self.assertRaises(ValidationError) as ctx:
            ProfileUpdate(name="a")
        self.assertIn("Имя", messages(ctx.exception)[0])

    def test_missing_field(self):
        with self.assertRaises(ValidationError) as ctx:
            ProfileUpdate()
        self.assertIn("обязательно", messages(ctx.exception)[0])

    def test_meal_product_without_grams(self):
        with self.assertRaises(ValidationError) as ctx:
            MealCreate(type="product", date="2026-01-01", product_id=1)
        self.assertIn("идентификатор продукта", " ".join(messages(ctx.exception)))

    def test_meal_recipe_with_grams(self):
        with self.assertRaises(ValidationError) as ctx:
            MealCreate(
                type="recipe", date="2026-01-01", recipe_id=1, amount_grams=10
            )
        self.assertIn(
            "только идентификатор рецепта", " ".join(messages(ctx.exception))
        )

    def test_meal_grams_zero(self):
        with self.assertRaises(ValidationError) as ctx:
            MealCreate(
                type="product", date="2026-01-01", product_id=1, amount_grams=0
            )
        self.assertIn("больше 0", " ".join(messages(ctx.exception)))

    def test_favorite_requires_single_item(self):
        with self.assertRaises(ValidationError):
            FavoriteCreate()
        with self.assertRaises(ValidationError):
            FavoriteCreate(product_id=1, recipe_id=2)

    def test_post_blank_content(self):
        with self.assertRaises(ValidationError) as ctx:
            PostCreate(content="   ")
        self.assertIn("Текст", messages(ctx.exception)[0])

    def test_comment_too_long(self):
        with self.assertRaises(ValidationError) as ctx:
            CommentCreate(content="x" * 301)
        self.assertIn("длиннее", messages(ctx.exception)[0])

    def test_recipe_duplicate_products(self):
        with self.assertRaises(ValidationError) as ctx:
            RecipeCreate(
                recipe_name="Тест",
                category="balance",
                ingredients=[
                    RecipeIngredientIn(product_id=1, amount_grams=10),
                    RecipeIngredientIn(product_id=1, amount_grams=20),
                ],
                steps=[RecipeStepIn(step_number=1, description="Шаг")],
            )
        self.assertIn("повторяется продукт", " ".join(messages(ctx.exception)))

    def test_recipe_duplicate_steps(self):
        with self.assertRaises(ValidationError) as ctx:
            RecipeCreate(
                recipe_name="Тест",
                category="balance",
                ingredients=[RecipeIngredientIn(product_id=1, amount_grams=10)],
                steps=[
                    RecipeStepIn(step_number=1, description="Шаг"),
                    RecipeStepIn(step_number=1, description="Ещё шаг"),
                ],
            )
        self.assertIn(
            "Номера шагов повторяются", " ".join(messages(ctx.exception))
        )


class ErrorHandlerTests(unittest.TestCase):
    def test_validation_returns_400_with_russian_message(self):
        with self.assertRaises(ValidationError) as ctx:
            UserCreate(name=" ", email="user@example.com", password="password123")
        exc = RequestValidationError(ctx.exception.errors())
        response = asyncio.run(validation_exception_handler(None, exc))
        self.assertEqual(response.status_code, 400)
        payload = json.loads(response.body)
        self.assertIsInstance(payload["detail"], list)
        self.assertIn("Имя", payload["detail"][0]["msg"])

    def test_unknown_route_message_is_russian(self):
        exc = StarletteHTTPException(status_code=404, detail="Not Found")
        response = asyncio.run(http_exception_handler(None, exc))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(json.loads(response.body)["detail"], "Не найдено")


if __name__ == "__main__":
    unittest.main()
