from fastapi import APIRouter
from sqlalchemy import select

from app.dependencies import CurrentUser, DbSession
from app.models import Category
from app.schemas import CategoryOut


router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("", response_model=list[CategoryOut])
async def list_categories(
    _current_user: CurrentUser,
    db: DbSession,
):
    """Справочник категорий продуктов. Нужен для фильтра и админки."""
    rows = await db.scalars(select(Category).order_by(Category.category_name))
    return list(rows)
