from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

AUTO_REASON_NO_PLAN = "no_plan"
AUTO_REASON_MISSING_PROFILE_DATA = "missing_profile_data"
AUTO_REASON_UNDER_19 = "under_19"
AUTO_REASON_INVALID_PARAMETERS = "invalid_parameters"

NUTRITION_PLAN_DISCLAIMER = (
    "Расчёт является ориентировочным и не является медицинской рекомендацией"
)

MIN_ADULT_AGE = 19

ONE = Decimal("1")
TENTH = Decimal("0.1")
PROTEIN_SHARE = Decimal("0.20")
FAT_SHARE = Decimal("0.30")
CARBS_SHARE = Decimal("0.50")
KCAL_PER_GRAM_PROTEIN = Decimal("4")
KCAL_PER_GRAM_FAT = Decimal("9")
KCAL_PER_GRAM_CARBS = Decimal("4")

GOAL_FACTORS = {
    "maintain": Decimal("1.0"),
    "loss": Decimal("0.9"),
    "gain": Decimal("1.2"),
}

EER_COEFFICIENTS = {
    ("male", "low"): (
        Decimal("753.07"),
        Decimal("-10.83"),
        Decimal("6.50"),
        Decimal("14.10"),
    ),
    ("male", "moderate"): (
        Decimal("581.47"),
        Decimal("-10.83"),
        Decimal("8.30"),
        Decimal("14.94"),
    ),
    ("male", "high"): (
        Decimal("1004.82"),
        Decimal("-10.83"),
        Decimal("6.52"),
        Decimal("15.91"),
    ),
    ("male", "very_high"): (
        Decimal("-517.88"),
        Decimal("-10.83"),
        Decimal("15.61"),
        Decimal("19.11"),
    ),
    ("female", "low"): (
        Decimal("584.90"),
        Decimal("-7.01"),
        Decimal("5.72"),
        Decimal("11.71"),
    ),
    ("female", "moderate"): (
        Decimal("575.77"),
        Decimal("-7.01"),
        Decimal("6.60"),
        Decimal("12.14"),
    ),
    ("female", "high"): (
        Decimal("710.25"),
        Decimal("-7.01"),
        Decimal("6.54"),
        Decimal("12.34"),
    ),
    ("female", "very_high"): (
        Decimal("511.83"),
        Decimal("-7.01"),
        Decimal("9.07"),
        Decimal("12.56"),
    ),
}


@dataclass(frozen=True)
class AutoNorm:
    calories: int
    proteins: Decimal
    fats: Decimal
    carbs: Decimal


@dataclass(frozen=True)
class AutoNormResult:
    auto: AutoNorm | None
    reason: str | None


def _as_decimal(value: Decimal | int | float | str) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def calculate_age(birth_date: date, on_date: date) -> int:
    years = on_date.year - birth_date.year
    if (on_date.month, on_date.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years


def calculate_auto_norm(
    *,
    on_date: date,
    birth_date: date | None,
    sex: str | None,
    height_cm: Decimal | int | float | str | None,
    weight_kg: Decimal | int | float | str | None,
    activity_level: str | None,
    goal_mode: str = "maintain",
) -> AutoNormResult:
    if (
        birth_date is None
        or sex is None
        or height_cm is None
        or weight_kg is None
        or activity_level is None
    ):
        return AutoNormResult(auto=None, reason=AUTO_REASON_MISSING_PROFILE_DATA)

    age = calculate_age(birth_date, on_date)
    if age < MIN_ADULT_AGE:
        return AutoNormResult(auto=None, reason=AUTO_REASON_UNDER_19)

    coefficients = EER_COEFFICIENTS.get((sex, activity_level))
    goal_factor = GOAL_FACTORS.get(goal_mode)
    if coefficients is None or goal_factor is None:
        return AutoNormResult(auto=None, reason=AUTO_REASON_INVALID_PARAMETERS)

    constant, age_coefficient, height_coefficient, weight_coefficient = coefficients
    eer = (
        constant
        + age_coefficient * age
        + height_coefficient * _as_decimal(height_cm)
        + weight_coefficient * _as_decimal(weight_kg)
    )
    if eer <= 0:
        return AutoNormResult(auto=None, reason=AUTO_REASON_INVALID_PARAMETERS)

    calories = int(
        (eer * goal_factor).quantize(ONE, rounding=ROUND_HALF_UP)
    )
    calories_decimal = Decimal(calories)
    proteins = (
        calories_decimal * PROTEIN_SHARE / KCAL_PER_GRAM_PROTEIN
    ).quantize(TENTH, rounding=ROUND_HALF_UP)
    fats = (
        calories_decimal * FAT_SHARE / KCAL_PER_GRAM_FAT
    ).quantize(TENTH, rounding=ROUND_HALF_UP)
    carbs = (
        calories_decimal * CARBS_SHARE / KCAL_PER_GRAM_CARBS
    ).quantize(TENTH, rounding=ROUND_HALF_UP)

    return AutoNormResult(
        auto=AutoNorm(
            calories=calories,
            proteins=proteins,
            fats=fats,
            carbs=carbs,
        ),
        reason=None,
    )
