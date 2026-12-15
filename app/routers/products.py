from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.dependencies import AdminUser, CurrentUser, DbSession
from app.errors import field_label
from app.models import Category, Product, RecipeIngredient
from app.schemas import ProductOut, ProductCreate, ProductUpdate

from app.utils.products_func import _favorite_ids, _ensure_category_exists

router = APIRouter(prefix="/products", tags=["products"])


# ---------- Чтение (user + admin) ----------

@router.get("", response_model=list[ProductOut])
async def list_products(
    current_user: CurrentUser,
    db: DbSession,
    search: str | None = None,
    category: str | None = None,
):
    """UC-08. Список продуктов с КБЖУ на 100 г, поиск по названию, фильтр по slug категории."""
    stmt = select(Product)
    if search:
        pattern = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        stmt = stmt.where(Product.product_name.ilike(f"%{pattern}%", escape="\\"))
    if category:
        stmt = stmt.join(Category, Category.id == Product.category_id).where(Category.slug == category)
    stmt = stmt.order_by(Product.product_name)

    products = list(await db.scalars(stmt))
    if not products:
        return []

    fav = await _favorite_ids(db, current_user.id, [p.id for p in products])
    return [
        ProductOut.model_validate(p).model_copy(update={"is_favorite": p.id in fav})
        for p in products
    ]


@router.get("/{product_id}", response_model=ProductOut)
async def get_product(
    product_id: int,
    current_user: CurrentUser,
    db: DbSession,
):
    """Карточка продукта — пригодится для страницы добавления в дневник."""
    product = await db.get(Product, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Продукт не найден")

    fav = await _favorite_ids(db, current_user.id, [product.id])
    return ProductOut.model_validate(product).model_copy(
        update={"is_favorite": product.id in fav}
    )


# ---------- CRUD (только admin) ----------

@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductCreate,
    current_admin: AdminUser,
    db: DbSession,
):
    """UC-21. Создание продукта в справочнике."""
    await _ensure_category_exists(db, payload.category_id)

    product = Product(
        product_name=payload.product_name,
        category_id=payload.category_id,
        image_path=payload.image_path,
        calories=payload.calories,
        proteins=payload.proteins,
        fats=payload.fats,
        carbs=payload.carbs,
    )
    db.add(product)
    await db.commit()
    await db.refresh(product)
    return ProductOut.model_validate(product)


@router.patch("/{product_id}", response_model=ProductOut)
async def update_product(
    product_id: int,
    payload: ProductUpdate,
    current_admin: AdminUser,
    db: DbSession,
):
    """
    UC-21. Изменение продукта. Прошлые записи дневника не меняются (БП-2):
    в diary_entries хранится snapshot КБЖУ и item_name.
    Изменения автоматически пересчитают КБЖУ рецептов, в которых участвует продукт
    (recipes_nutrition считает по текущим значениям product).
    """
    product = await db.get(Product, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Продукт не найден")

    if payload.category_id is not None:
        await _ensure_category_exists(db, payload.category_id)

    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        if value is None and field != "image_path":
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Поле «{field_label([field])}» не может быть пустым",
            )

    for field, value in data.items():
        setattr(product, field, value)

    await db.commit()
    await db.refresh(product)

    fav = await _favorite_ids(db, current_admin.id, [product.id])
    return ProductOut.model_validate(product).model_copy(
        update={"is_favorite": product.id in fav}
    )


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(
    product_id: int,
    current_admin: AdminUser,
    db: DbSession,
):
    """
    UC-21. Удаление продукта из справочника.

    БД: favorites.product_id — ON DELETE CASCADE (удалятся),
    diary_entries.product_id — ON DELETE SET NULL (snapshot сохраняется),
    recipe_ingredients.product_id — ON DELETE RESTRICT. Если продукт используется
    в рецептах, возвращаем 409, пока не решено, каскадно чистить ингредиенты
    или блокировать удаление.
    """
    product = await db.get(Product, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Продукт не найден")

    used_in_recipes = await db.scalar(
        select(func.count(RecipeIngredient.id))
        .where(RecipeIngredient.product_id == product_id)
    )
    if used_in_recipes:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Продукт используется в рецептах: {used_in_recipes}. Сначала уберите его из рецептов",
        )

    await db.delete(product)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Продукт используется в рецептах. Сначала уберите его из рецептов",
        )
    return None
