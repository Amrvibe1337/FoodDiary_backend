import datetime as dt

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, distinct, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import CurrentUser, DbSession
from app.models.user import User as UserModel
from app.models.diary import DiaryEntry, Favorite, NutritionPlan
from app.schemas import (
    NormOut,
    NutritionPlanOut,
    NutritionPlanParameters,
    NutritionPlanUpdate,
    ProfileOut,
    ProfileStats,
    ProfileUpdate,
)
from app.utils.nutrition_plan import (
    AUTO_REASON_NO_PLAN,
    NUTRITION_PLAN_DISCLAIMER,
    calculate_auto_norm,
)


# Без prefix: пути /profile и /account — на корне, как в п. 6 ТЗ
router = APIRouter(tags=["profile"])


async def _build_profile(user: UserModel, db: AsyncSession) -> ProfileOut:
    """Собирает профиль + статистику тремя агрегатами."""
    entries_count = await db.scalar(
        select(func.count(DiaryEntry.id)).where(DiaryEntry.user_id == user.id)
    )
    days_count = await db.scalar(
        select(func.count(distinct(DiaryEntry.date))).where(DiaryEntry.user_id == user.id)
    )
    favorites_count = await db.scalar(
        select(func.count(Favorite.id)).where(Favorite.user_id == user.id)
    )
    return ProfileOut(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        created_at=user.created_at,
        stats=ProfileStats(
            diary_entries_count=entries_count or 0,
            diary_days_count=days_count or 0,
            favorites_count=favorites_count or 0,
        ),
    )


@router.get("/profile", response_model=ProfileOut)
async def get_profile(
    current_user: CurrentUser,
    db: DbSession,
):
    """
    UC-03. Возвращает профиль: имя, email, дату регистрации и статистику
    (записи в дневнике, дни с записями, количество избранного).
    """
    return await _build_profile(current_user, db)


@router.post("/profile", response_model=ProfileOut)
async def update_profile(
    payload: ProfileUpdate,
    current_user: CurrentUser,
    db: DbSession,
):
    """
    UC-03. Меняет имя пользователя. Email и роль через профиль не меняются.
    """
    new_name = payload.name

    if new_name != current_user.name:
        current_user.name = new_name
        await db.commit()
        await db.refresh(current_user)

    return await _build_profile(current_user, db)


@router.delete("/account", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    current_user: CurrentUser,
    db: DbSession,
):
    """
    UC-04. Удаляет аккаунт и все связанные данные.
    В схеме БД все FK на users.id объявлены ON DELETE CASCADE
    (diary_entries, favorites, posts, comments, post_likes),
    поэтому достаточно удалить пользователя.
    """
    await db.delete(current_user)
    await db.commit()
    return None


def _resolve_plan_date(plan_date: dt.date | None) -> dt.date:
    today = dt.date.today()
    target = plan_date or today
    if target > today:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Дата не может быть в будущем",
        )
    return target


async def _latest_plan_for_day(
    db: AsyncSession, user_id: int, target_date: dt.date
) -> NutritionPlan | None:
    return await db.scalar(
        select(NutritionPlan)
        .where(
            NutritionPlan.user_id == user_id,
            NutritionPlan.effective_from <= target_date,
        )
        .order_by(NutritionPlan.effective_from.desc())
        .limit(1)
    )


def _build_plan_response(
    plan: NutritionPlan | None, target_date: dt.date
) -> NutritionPlanOut:
    if plan is None:
        return NutritionPlanOut(
            date=target_date,
            plan_since=None,
            parameters=None,
            auto=None,
            manual=None,
            active=None,
            auto_unavailable_reason=AUTO_REASON_NO_PLAN,
            disclaimer=NUTRITION_PLAN_DISCLAIMER,
        )

    auto_result = calculate_auto_norm(
        on_date=target_date,
        birth_date=plan.birth_date,
        sex=plan.sex,
        height_cm=plan.height_cm,
        weight_kg=plan.weight_kg,
        activity_level=plan.activity_level,
        goal_mode=plan.goal_mode,
    )
    auto_out = None
    if auto_result.auto is not None:
        auto_out = NormOut(
            calories=auto_result.auto.calories,
            proteins=float(auto_result.auto.proteins),
            fats=float(auto_result.auto.fats),
            carbs=float(auto_result.auto.carbs),
        )

    manual_out = None
    if (
        plan.manual_calories is not None
        and plan.manual_proteins is not None
        and plan.manual_fats is not None
        and plan.manual_carbs is not None
    ):
        manual_out = NormOut(
            calories=plan.manual_calories,
            proteins=float(plan.manual_proteins),
            fats=float(plan.manual_fats),
            carbs=float(plan.manual_carbs),
        )

    if manual_out is not None:
        active = "manual"
    elif auto_out is not None:
        active = "auto"
    else:
        active = None

    parameters = NutritionPlanParameters(
        birth_date=plan.birth_date,
        sex=plan.sex,
        height_cm=float(plan.height_cm) if plan.height_cm is not None else None,
        weight_kg=float(plan.weight_kg) if plan.weight_kg is not None else None,
        activity_level=plan.activity_level,
        goal_mode=plan.goal_mode,
    )
    return NutritionPlanOut(
        date=target_date,
        plan_since=plan.effective_from,
        parameters=parameters,
        auto=auto_out,
        manual=manual_out,
        active=active,
        auto_unavailable_reason=auto_result.reason,
        disclaimer=NUTRITION_PLAN_DISCLAIMER,
    )


@router.get("/profile/plan", response_model=NutritionPlanOut)
async def get_nutrition_plan(
    current_user: CurrentUser,
    db: DbSession,
    plan_date: dt.date | None = Query(default=None, alias="date"),
):
    target_date = _resolve_plan_date(plan_date)
    plan = await _latest_plan_for_day(db, current_user.id, target_date)
    return _build_plan_response(plan, target_date)


@router.patch("/profile/plan", response_model=NutritionPlanOut)
async def update_nutrition_plan(
    payload: NutritionPlanUpdate,
    current_user: CurrentUser,
    db: DbSession,
):
    today = dt.date.today()
    current_plan = await _latest_plan_for_day(db, current_user.id, today)

    if current_plan is not None and current_plan.effective_from == today:
        plan = current_plan
    else:
        plan = NutritionPlan(
            user_id=current_user.id,
            effective_from=today,
            birth_date=current_plan.birth_date if current_plan else None,
            sex=current_plan.sex if current_plan else None,
            height_cm=current_plan.height_cm if current_plan else None,
            weight_kg=current_plan.weight_kg if current_plan else None,
            activity_level=current_plan.activity_level if current_plan else None,
            goal_mode=current_plan.goal_mode if current_plan else "maintain",
            manual_calories=current_plan.manual_calories if current_plan else None,
            manual_proteins=current_plan.manual_proteins if current_plan else None,
            manual_fats=current_plan.manual_fats if current_plan else None,
            manual_carbs=current_plan.manual_carbs if current_plan else None,
        )
        db.add(plan)

    fields = payload.model_fields_set
    if "birth_date" in fields:
        plan.birth_date = payload.birth_date
    if "sex" in fields:
        plan.sex = payload.sex
    if "height_cm" in fields:
        plan.height_cm = payload.height_cm
    if "weight_kg" in fields:
        plan.weight_kg = payload.weight_kg
    if "activity_level" in fields:
        plan.activity_level = payload.activity_level
    if "goal_mode" in fields:
        plan.goal_mode = payload.goal_mode
    if "manual" in fields:
        if payload.manual is None:
            plan.manual_calories = None
            plan.manual_proteins = None
            plan.manual_fats = None
            plan.manual_carbs = None
        else:
            plan.manual_calories = payload.manual.calories
            plan.manual_proteins = payload.manual.proteins
            plan.manual_fats = payload.manual.fats
            plan.manual_carbs = payload.manual.carbs

    await db.commit()
    await db.refresh(plan)
    return _build_plan_response(plan, today)
