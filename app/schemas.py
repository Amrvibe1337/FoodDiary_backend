import datetime as dt
from decimal import Decimal
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)


RecipeCategory = Literal["mass", "loss", "balance"]
NameStr = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=255),
]
UserNameStr = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=2, max_length=255),
]
PostContent = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=500),
]
CommentContent = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=300),
]
StepText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
]

class UserCreate(BaseModel):
    """
    Модель для регистрации нового пользователя
    """
    name: UserNameStr
    email: EmailStr = Field(..., description="Электронная почта пользователя")
    password: str = Field(..., min_length=8, description="Пароль (минимум 8 символов)")


class User(BaseModel):
    """
    Модель для ответа после создания нового пользователя
    """
    id: int = Field(..., description="Уникальный идентификатор пользователя")
    email: EmailStr = Field(..., description="Электронная почта пользователя")
    role: str = Field(..., description="Роль: 'user'")

    model_config = ConfigDict(from_attributes=True)


class ProfileStats(BaseModel):
    """
    Статистика профиля
    """
    diary_entries_count: int
    diary_days_count: int
    favorites_count: int


class ProfileOut(BaseModel):
    """
    Данные профиля на выход
    """
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    role: str
    created_at: datetime
    stats: ProfileStats


class ProfileUpdate(BaseModel):
    name: UserNameStr


class MealCreate(BaseModel):
    """
    Запись в дневник: для продукта нужны product_id и amount_grams,
    для рецепта — только recipe_id (рецепт добавляется одной порцией).
    """

    type: Literal["product", "recipe"]
    date: dt.date
    product_id: int | None = None
    recipe_id: int | None = None
    amount_grams: Decimal | None = Field(default=None, gt=0, lt=5000)

    @model_validator(mode="after")
    def _validate_combination(self):
        if self.type == "product":
            if (
                self.product_id is None
                or self.amount_grams is None
                or self.recipe_id is not None
            ):
                raise ValueError(
                    "Для продукта нужны идентификатор продукта и количество граммов, а идентификатор рецепта передавать нельзя"
                )
        elif (
            self.recipe_id is None
            or self.product_id is not None
            or self.amount_grams is not None
        ):
            raise ValueError("Для рецепта нужен только идентификатор рецепта")
        return self


class MealOut(BaseModel):
    """
    Запись дневника на выход. Это снапшот: значения берутся из самой записи,
    а не из текущего состояния каталога.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    item_type: str
    item_name: str
    product_id: int | None
    recipe_id: int | None
    amount_grams: float | None
    calories: float
    proteins: float
    fats: float
    carbs: float
    date: dt.date


class FavoriteCreate(BaseModel):
    """
    Добавление в избранное: ровно одно из полей.
    """

    product_id: int | None = None
    recipe_id: int | None = None

    @model_validator(mode="after")
    def _validate_single_item(self):
        if (self.product_id is None) == (self.recipe_id is None):
            raise ValueError(
                "Нужно передать ровно одно поле: продукт или рецепт"
            )
        return self


class FavoriteProductOut(BaseModel):
    """
    Продукт в избранном: КБЖУ на 100 г.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int
    product_name: str
    image_path: str | None
    calories: float
    proteins: float
    fats: float
    carbs: float


class FavoriteRecipeOut(BaseModel):
    """
    Рецепт в избранном: КБЖУ на одну порцию, считается по ингредиентам.
    """

    id: int
    recipe_name: str
    category: str
    description: str | None
    image_path: str | None
    calories: float
    proteins: float
    fats: float
    carbs: float


class FavoriteOut(BaseModel):
    """
    Элемент избранного с вложенными данными каталога.
    Заполнено либо product, либо recipe.
    """

    id: int
    product_id: int | None
    recipe_id: int | None
    product: FavoriteProductOut | None = None
    recipe: FavoriteRecipeOut | None = None


class PostCreate(BaseModel):
    """
    Текст нового поста.
    """

    content: PostContent


class PostOut(BaseModel):
    """
    Пост в ленте: автор, счётчики и признак лайка текущего пользователя.
    """

    id: int
    user_id: int
    author_name: str
    content: str
    created_at: dt.datetime
    likes_count: int
    liked: bool
    comments_count: int


class CommentCreate(BaseModel):
    """
    Текст нового комментария.
    """

    content: CommentContent


class CommentOut(BaseModel):
    """
    Комментарий к посту.
    """

    id: int
    post_id: int
    user_id: int
    author_name: str
    content: str
    created_at: dt.datetime


class LikeOut(BaseModel):
    """
    Состояние лайка после операции.
    """

    liked: bool
    likes_count: int


class RecipeIngredientIn(BaseModel):
    """Ингредиент при создании/редактировании рецепта админом."""
    product_id: int
    # БД: amount_grams > 0 AND < 5000
    amount_grams: Decimal = Field(gt=0, lt=5000)


class RecipeStepIn(BaseModel):
    step_number: int = Field(gt=0)
    description: StepText


class RecipeCreate(BaseModel):
    recipe_name: NameStr
    category: RecipeCategory
    description: str | None = None
    image_path: str | None = None
    ingredients: list[RecipeIngredientIn] = Field(min_length=1)
    steps: list[RecipeStepIn] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_composition(self):
        product_ids = [item.product_id for item in self.ingredients]
        if len(product_ids) != len(set(product_ids)):
            raise ValueError("В ингредиентах повторяется продукт")
        step_numbers = [item.step_number for item in self.steps]
        if len(step_numbers) != len(set(step_numbers)):
            raise ValueError("Номера шагов повторяются")
        return self


class RecipeUpdate(BaseModel):
    recipe_name: NameStr | None = None
    category: RecipeCategory | None = None
    description: str | None = None
    image_path: str | None = None
    ingredients: list[RecipeIngredientIn] | None = Field(default=None, min_length=1)
    steps: list[RecipeStepIn] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _validate_composition(self):
        if self.ingredients is not None:
            product_ids = [item.product_id for item in self.ingredients]
            if len(product_ids) != len(set(product_ids)):
                raise ValueError("В ингредиентах повторяется продукт")
        if self.steps is not None:
            step_numbers = [item.step_number for item in self.steps]
            if len(step_numbers) != len(set(step_numbers)):
                raise ValueError("Номера шагов повторяются")
        return self


class RecipeMacrosOut(BaseModel):
    """КБЖУ на одну порцию. В БД servings_count нет, поэтому = весь рецепт."""
    calories: float
    proteins: float
    fats: float
    carbs: float


class RecipeIngredientOut(BaseModel):
    product_id: int
    product_name: str
    amount_grams: float


class RecipeStepOut(BaseModel):
    step_number: int
    description: str


class RecipeOut(BaseModel):
    id: int
    recipe_name: str
    category: RecipeCategory
    description: str | None
    image_path: str | None
    macros: RecipeMacrosOut
    ingredients: list[RecipeIngredientOut]
    steps: list[RecipeStepOut]
    is_favorite: bool = False


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_name: str
    slug: str


class ProductOut(BaseModel):
    """Продукт в списке/карточке: КБЖУ на 100 г."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int
    product_name: str
    image_path: str | None
    calories: float
    proteins: float
    fats: float
    carbs: float
    is_favorite: bool = False


class ProductCreate(BaseModel):
    product_name: NameStr
    category_id: int
    calories: Decimal = Field(ge=0)
    proteins: Decimal = Field(ge=0)
    fats: Decimal = Field(ge=0)
    carbs: Decimal = Field(ge=0)
    image_path: str | None = None


class ProductUpdate(BaseModel):
    product_name: NameStr | None = None
    category_id: int | None = None
    calories: Decimal | None = Field(default=None, ge=0)
    proteins: Decimal | None = Field(default=None, ge=0)
    fats: Decimal | None = Field(default=None, ge=0)
    carbs: Decimal | None = Field(default=None, ge=0)
    image_path: str | None = None
