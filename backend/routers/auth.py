from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.deps import SessionDep, UserDep
from backend.models import User
from backend.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterIn(BaseModel):
    username: str = Field(min_length=2, max_length=30, pattern=r"^[\w\-一-鿿]+$")
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: str
    username: str
    email: str
    elo_human: float
    games_played: int
    is_guest: bool = False


class AuthOut(BaseModel):
    token: str
    user: UserOut


def user_out(u: User) -> UserOut:
    return UserOut(
        id=u.id, username=u.username, email=u.email,
        elo_human=u.elo_human, games_played=u.games_played, is_guest=bool(u.is_guest),
    )


def normalise_email(email: str) -> str:
    return email.strip().lower()


def name_or_email_taken(db: Session, username: str, email: str, but: str | None = None) -> bool:
    """`email` is normalised; accounts from before that may be stored in mixed case."""
    q = select(User.id).where(or_(User.username == username, func.lower(User.email) == email))
    return db.scalar(q.where(User.id != but) if but else q) is not None


def commit_account(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as e:  # the same name or email was registered at the same moment
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "username or email already taken") from e


@router.post("/register", response_model=AuthOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, db: SessionDep) -> AuthOut:
    email = normalise_email(body.email)
    if name_or_email_taken(db, body.username, email):
        raise HTTPException(status.HTTP_409_CONFLICT, "username or email already taken")
    user = User(username=body.username, email=email,
                password_hash=hash_password(body.password))
    db.add(user)
    commit_account(db)
    return AuthOut(token=create_access_token(user.id), user=user_out(user))


@router.post("/login", response_model=AuthOut)
def login(body: LoginIn, db: SessionDep) -> AuthOut:
    # accounts from before addresses were normalised may differ only by case: the one spelled
    # as typed comes first, then whichever the password fits
    rows = db.scalars(select(User).where(or_(
        User.email == body.email, func.lower(User.email) == normalise_email(body.email)))).all()
    user = next((u for u in sorted(rows, key=lambda u: u.email != body.email)
                 if verify_password(body.password, u.password_hash)), None)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "wrong email or password")
    return AuthOut(token=create_access_token(user.id), user=user_out(user))


@router.post("/refresh", response_model=AuthOut)
def refresh(user: UserDep) -> AuthOut:
    """Swap a still valid token for a fresh one, so an active player never expires."""
    return AuthOut(token=create_access_token(user.id, bool(user.is_guest)), user=user_out(user))


@router.get("/me", response_model=UserOut)
def me(user: UserDep) -> UserOut:
    return user_out(user)
