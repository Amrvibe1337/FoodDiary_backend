from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from fastapi.security import OAuth2PasswordRequestForm

from app.dependencies import DbSession
from app.models.user import User as UserModel
from app.schemas import UserCreate, User as UserSchema
from app.auth import hash_password, verify_password, create_access_token, create_refresh_token

import jwt
from app.config import (
    ALGORITHM,
    COOKIE_PATH,
    COOKIE_SAMESITE,
    COOKIE_SECURE,
    REFRESH_COOKIE_NAME,
    REFRESH_TOKEN_EXPIRE_DAYS,
    SECRET_KEY,
)


router = APIRouter(prefix="/users", tags=["users"])


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=token,
        max_age=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        path=COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=COOKIE_PATH,
        secure=COOKIE_SECURE,
        httponly=True,
        samesite=COOKIE_SAMESITE,
    )


def _refresh_email(request: Request) -> str:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Не удалось проверить токен обновления",
        headers={"WWW-Authenticate": "Bearer"},
    )

    token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not token:
        raise credentials_exception

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception

    email: str | None = payload.get("sub")
    if email is None or payload.get("token_type") != "refresh":
        raise credentials_exception
    return email


@router.post("/register", response_model=UserSchema, status_code=status.HTTP_201_CREATED)
async def create_user(user: UserCreate, db: DbSession):
    """
    Регистрирует нового пользователя с ролью 'user'.
    """
    # Проверка уникальности email
    result = await db.scalars(select(UserModel).where(UserModel.email == user.email))
    if result.first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="Пользователь с такой электронной почтой уже зарегистрирован")
    
    # Создание объекта пользователя с хешированным паролем
    db_user = UserModel(
        name=user.name,
        email=user.email,
        password_hash=hash_password(user.password),
        role="user"
    )

    # Добавление в сессию и сохранение в базе
    db.add(db_user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Пользователь с такой электронной почтой уже зарегистрирован",
        ) from None
    return db_user


@router.post("/token")
async def login(
    response: Response,
    db: DbSession,
    form_data: OAuth2PasswordRequestForm = Depends(),
):
    """
    Аутентифицирует пользователя: access-token возвращается в теле,
    refresh-token ставится в HttpOnly-куки.
    """
    result = await db.scalars(
        select(UserModel).where(UserModel.email == form_data.username)
    )
    user = result.first()   # Нашли чела в таблице UserModel по почте из формы
    # Если нет чела с такой почтой или введенный пароль не совпадает, то ошибка.
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверная электронная почта или пароль",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(data={"sub": user.email, "role": user.role, "id": user.id})
    refresh_token = create_refresh_token(data={"sub": user.email, "role": user.role, "id": user.id})
    _set_refresh_cookie(response, refresh_token)

    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/refresh-token")
async def refresh_token(
    request: Request,
    response: Response,
    db: DbSession,
):
    """
    Ротирует refresh-куки и возвращает новый access-token.
    """
    email = _refresh_email(request)

    result = await db.scalars(select(UserModel).where(UserModel.email == email))
    user = result.first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Не удалось проверить токен обновления",
            headers={"WWW-Authenticate": "Bearer"},
        )

    new_refresh_token = create_refresh_token(
        data={"sub": user.email, "role": user.role, "id": user.id}
    )
    _set_refresh_cookie(response, new_refresh_token)

    new_access = create_access_token(
        data={"sub": user.email, "role": user.role, "id": user.id}
    )
    return {"access_token": new_access, "token_type": "bearer"}


@router.post("/access-token")
async def new_access_token(
    request: Request,
    db: DbSession,
):
    """
    Возвращает новый access-token по refresh-куки.
    """
    email = _refresh_email(request)

    result = await db.scalars(select(UserModel).where(UserModel.email == email))
    user = result.first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Не удалось проверить токен обновления",
            headers={"WWW-Authenticate": "Bearer"},
        )

    new_access = create_access_token(
        data={"sub": user.email, "role": user.role, "id": user.id}
    )
    return {"access_token": new_access, "token_type": "bearer"}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response):
    """
    Удаляет refresh-куки. Access-token остаётся действительным до истечения срока.
    """
    _clear_refresh_cookie(response)
    return None
