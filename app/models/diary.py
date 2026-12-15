from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from .food import Product, Recipe
    from .user import User


class DiaryEntry(Base):
    __tablename__ = "diary_entries"
    __table_args__ = (
        CheckConstraint("item_type IN ('product', 'recipe')", name="diary_item_type_check"),
        CheckConstraint("calories >= 0", name="diary_calories_check"),
        CheckConstraint("proteins >= 0", name="diary_proteins_check"),
        CheckConstraint("fats >= 0", name="diary_fats_check"),
        CheckConstraint("carbs >= 0", name="diary_carbs_check"),
        CheckConstraint(
            "(item_type = 'product' AND recipe_id IS NULL AND amount_grams > 0 AND amount_grams < 5000) "
            "OR (item_type = 'recipe' AND product_id IS NULL AND amount_grams IS NULL)",
            name="diary_entries_item_consistency_check",
        ),
        Index("diary_entries_user_date_idx", "user_id", "date"),
        Index("diary_entries_product_id_idx", "product_id"),
        Index("diary_entries_recipe_id_idx", "recipe_id"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=False), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", onupdate="NO ACTION", ondelete="CASCADE"),
        nullable=False,
    )
    item_type: Mapped[str] = mapped_column(String(10), nullable=False)
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("products.id", onupdate="NO ACTION", ondelete="SET NULL"),
        nullable=True,
    )
    recipe_id: Mapped[int | None] = mapped_column(
        ForeignKey("recipes.id", onupdate="NO ACTION", ondelete="SET NULL"),
        nullable=True,
    )
    item_name: Mapped[str] = mapped_column(String(255), nullable=False)
    amount_grams: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    calories: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    proteins: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    fats: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    carbs: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    date: Mapped[dt.date] = mapped_column(
        Date, nullable=False, server_default=func.current_date()
    )

    user: Mapped[User] = relationship(back_populates="diary_entries")
    product: Mapped[Product | None] = relationship(back_populates="diary_entries")
    recipe: Mapped[Recipe | None] = relationship(back_populates="diary_entries")


class Favorite(Base):
    __tablename__ = "favorites"
    __table_args__ = (
        UniqueConstraint("user_id", "product_id"),
        UniqueConstraint("user_id", "recipe_id"),
        CheckConstraint(
            "(product_id IS NULL) <> (recipe_id IS NULL)",
            name="favorites_product_xor_recipe_check",
        ),
        Index("favorites_product_id_idx", "product_id"),
        Index("favorites_recipe_id_idx", "recipe_id"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=False), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", onupdate="NO ACTION", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("products.id", onupdate="NO ACTION", ondelete="CASCADE"),
        nullable=True,
    )
    recipe_id: Mapped[int | None] = mapped_column(
        ForeignKey("recipes.id", onupdate="NO ACTION", ondelete="CASCADE"),
        nullable=True,
    )

    user: Mapped[User] = relationship(back_populates="favorites")
    product: Mapped[Product | None] = relationship(back_populates="favorites")
    recipe: Mapped[Recipe | None] = relationship(back_populates="favorites")


class NutritionPlan(Base):
    __tablename__ = "nutrition_plans"
    __table_args__ = (
        CheckConstraint("sex IN ('male', 'female')", name="nutrition_plans_sex_check"),
        CheckConstraint(
            "height_cm BETWEEN 50 AND 250",
            name="nutrition_plans_height_cm_check",
        ),
        CheckConstraint(
            "weight_kg BETWEEN 20 AND 400",
            name="nutrition_plans_weight_kg_check",
        ),
        CheckConstraint(
            "activity_level IN ('low', 'moderate', 'high', 'very_high')",
            name="nutrition_plans_activity_level_check",
        ),
        CheckConstraint(
            "goal_mode IN ('maintain', 'loss', 'gain')",
            name="nutrition_plans_goal_mode_check",
        ),
        CheckConstraint(
            "manual_calories BETWEEN 1 AND 20000",
            name="nutrition_plans_manual_calories_check",
        ),
        CheckConstraint(
            "manual_proteins BETWEEN 0 AND 2000",
            name="nutrition_plans_manual_proteins_check",
        ),
        CheckConstraint(
            "manual_fats BETWEEN 0 AND 2000",
            name="nutrition_plans_manual_fats_check",
        ),
        CheckConstraint(
            "manual_carbs BETWEEN 0 AND 2000",
            name="nutrition_plans_manual_carbs_check",
        ),
        CheckConstraint(
            "(manual_calories IS NULL AND manual_proteins IS NULL "
            "AND manual_fats IS NULL AND manual_carbs IS NULL) "
            "OR (manual_calories IS NOT NULL AND manual_proteins IS NOT NULL "
            "AND manual_fats IS NOT NULL AND manual_carbs IS NOT NULL)",
            name="nutrition_plans_manual_consistency_check",
        ),
        UniqueConstraint("user_id", "effective_from"),
        Index(
            "nutrition_plans_user_id_effective_from_idx",
            "user_id",
            text("effective_from DESC"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(always=False), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", onupdate="NO ACTION", ondelete="CASCADE"),
        nullable=False,
    )
    effective_from: Mapped[dt.date] = mapped_column(Date, nullable=False)
    birth_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    sex: Mapped[str | None] = mapped_column(String(10), nullable=True)
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 1), nullable=True)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    activity_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    goal_mode: Mapped[str] = mapped_column(
        String(20), nullable=False, default="maintain", server_default="maintain"
    )
    manual_calories: Mapped[int | None] = mapped_column(Integer, nullable=True)
    manual_proteins: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    manual_fats: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    manual_carbs: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    user: Mapped[User] = relationship(back_populates="nutrition_plans")
