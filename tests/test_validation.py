import asyncio
import json
import unittest
from datetime import date
from decimal import Decimal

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
from app.utils.nutrition_plan import calculate_auto_norm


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


class NutritionPlanCalculationTests(unittest.TestCase):
    def _base_kwargs(self, **overrides):
        data = {
            "on_date": date(2026, 1, 1),
            "birth_date": date(1996, 1, 1),
            "sex": "male",
            "height_cm": Decimal("180"),
            "weight_kg": Decimal("80"),
            "activity_level": "moderate",
            "goal_mode": "maintain",
        }
        data.update(overrides)
        return data

    def test_eer_all_sex_activity_combinations(self):
        expected = {
            ("male", "low"): (2726, "136.3", "90.9", "340.8"),
            ("male", "moderate"): (2946, "147.3", "98.2", "368.3"),
            ("male", "high"): (3126, "156.3", "104.2", "390.8"),
            ("male", "very_high"): (3496, "174.8", "116.5", "437.0"),
            ("female", "low"): (2341, "117.1", "78.0", "292.6"),
            ("female", "moderate"): (2525, "126.3", "84.2", "315.6"),
            ("female", "high"): (2664, "133.2", "88.8", "333.0"),
            ("female", "very_high"): (2939, "147.0", "98.0", "367.4"),
        }
        for (sex, activity), values in expected.items():
            with self.subTest(sex=sex, activity=activity):
                result = calculate_auto_norm(
                    **self._base_kwargs(sex=sex, activity_level=activity)
                )
                self.assertIsNone(result.reason)
                self.assertIsNotNone(result.auto)
                auto = result.auto
                self.assertEqual(auto.calories, values[0])
                self.assertEqual(auto.proteins, Decimal(values[1]))
                self.assertEqual(auto.fats, Decimal(values[2]))
                self.assertEqual(auto.carbs, Decimal(values[3]))

    def test_goal_modes(self):
        expected = {
            "maintain": (2946, "147.3", "98.2", "368.3"),
            "loss": (2651, "132.6", "88.4", "331.4"),
            "gain": (3535, "176.8", "117.8", "441.9"),
        }
        for goal_mode, values in expected.items():
            with self.subTest(goal_mode=goal_mode):
                result = calculate_auto_norm(
                    **self._base_kwargs(goal_mode=goal_mode)
                )
                self.assertIsNone(result.reason)
                auto = result.auto
                self.assertEqual(auto.calories, values[0])
                self.assertEqual(auto.proteins, Decimal(values[1]))
                self.assertEqual(auto.fats, Decimal(values[2]))
                self.assertEqual(auto.carbs, Decimal(values[3]))


if __name__ == "__main__":
    unittest.main()
