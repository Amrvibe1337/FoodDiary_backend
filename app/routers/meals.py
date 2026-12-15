import datetime as dt
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, DbSession
from app.models import DiaryEntry, Product, Recipe
from app.models.user import User as UserModel
from app.utils.nutrition import recipes_nutrition, round_nutrition
from app.schemas import MealCreate, MealOut

router = APIRouter(prefix="/meals", tags=["meals"])

HUNDRED = Decimal("100")


@router.get("", response_model=list[MealOut])
async def list_meals(
    current_user: CurrentUser,
    db: DbSession,
    entry_date: dt.date | None = Query(default=None, alias="date"),
):
    """
    Возвращает записи дневника текущего пользователя за указанный день.
    Без параметра date отдаёт записи за сегодня.
    """
    target_date = entry_date or dt.date.today()
    meals = await db.scalars(
        select(DiaryEntry)
        .where(
            DiaryEntry.user_id == current_user.id,
            DiaryEntry.date == target_date,
        )
        .order_by(DiaryEntry.id)
    )
    return meals.all()


@router.post("", response_model=MealOut, status_code=status.HTTP_201_CREATED)
async def create_meal(
    payload: MealCreate,
    current_user: CurrentUser,
    db: DbSession,
):
    """
    Добавляет запись в дневник. Название и КБЖУ считаются по каталогу,
    значения из запроса игнорируются: запись должна быть снапшотом.
    """
    if payload.date > dt.date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Дата не может быть в будущем",
        )

    if payload.type == "product":
        meal = await _product_meal(payload, current_user, db)
    else:
        meal = await _recipe_meal(payload, current_user, db)

    db.add(meal)
    await db.commit()
    return meal


@router.delete("/{meal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_meal(
    meal_id: int,
    current_user: CurrentUser,
    db: DbSession,
):
    """
    Удаляет запись дневника текущего пользователя.
    Чужая или несуществующая запись — 404.
    """
    meal = await db.scalar(
        select(DiaryEntry).where(
            DiaryEntry.id == meal_id,
            DiaryEntry.user_id == current_user.id,
        )
    )
    if meal is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Запись дневника не найдена",
        )

    await db.delete(meal)
    await db.commit()
    return None


async def _product_meal(
    payload: MealCreate, user: UserModel, db: AsyncSession
) -> DiaryEntry:
    product = await db.get(Product, payload.product_id)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Продукт не найден",
        )

    factor = payload.amount_grams / HUNDRED
    return DiaryEntry(
        user_id=user.id,
        item_type="product",
        product_id=product.id,
        recipe_id=None,
        item_name=product.product_name,
        amount_grams=payload.amount_grams,
        calories=round_nutrition(product.calories * factor),
        proteins=round_nutrition(product.proteins * factor),
        fats=round_nutrition(product.fats * factor),
        carbs=round_nutrition(product.carbs * factor),
        date=payload.date,
    )


async def _recipe_meal(
    payload: MealCreate, user: UserModel, db: AsyncSession
) -> DiaryEntry:
    recipe = await db.get(Recipe, payload.recipe_id)
    if recipe is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Рецепт не найден",
        )

    nutrition = await recipes_nutrition(db, [recipe.id])
    values = nutrition.get(recipe.id)
    if values is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="В рецепте нет ингредиентов",
        )

    calories, proteins, fats, carbs = values
    return DiaryEntry(
        user_id=user.id,
        item_type="recipe",
        product_id=None,
        recipe_id=recipe.id,
        item_name=recipe.recipe_name,
        amount_grams=None,
        calories=calories,
        proteins=proteins,
        fats=fats,
        carbs=carbs,
        date=payload.date,
    )
