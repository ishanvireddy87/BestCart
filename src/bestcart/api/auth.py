"""Sign-up, sign-in and settings routes, and the helpers that find the signed-in person."""

import os
from collections.abc import Mapping
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request, Response

from bestcart.accounts.security import (
    hash_password,
    hash_token,
    new_token,
    spend_time_like_a_check,
    verify_password,
)
from bestcart.accounts.validation import (
    check_password,
    clean_bank,
    clean_memberships,
    clean_name,
    normalise_email,
)
from bestcart.api.schemas import (
    DeleteAccountRequest,
    LoginRequest,
    MeOut,
    SettingsRequest,
    SignupRequest,
    UserOut,
)
from bestcart.db.records import UserRecord
from bestcart.db.users import AccountStore

COOKIE = "bestcart_session"
SECURE_VAR = "BESTCART_COOKIE_SECURE"
SESSION_LIFETIME = timedelta(days=14)
MAX_ATTEMPTS = 5
LOCK_FOR = timedelta(minutes=15)
NOT_SET_UP = "accounts are not set up; run: alembic upgrade head"
WRONG_LOGIN = "wrong email or password"
SIGN_IN_FIRST = "sign in to continue"


def cookie_secure(env: Mapping[str, str] | None = None) -> bool:
    """Send the cookie only over HTTPS when BESTCART_COOKIE_SECURE is on."""
    source = os.environ if env is None else env
    return source.get(SECURE_VAR, "").strip().lower() in {"1", "true", "yes", "on"}


def to_user_out(user: UserRecord) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        theme=user.theme,
        bank=user.bank,
        memberships=user.memberships,
        first_order=user.first_order,
    )


class Auth:
    """Finds the signed-in person from the session cookie. No store means accounts are off."""

    def __init__(self, store: AccountStore | None, secure: bool = False) -> None:
        self.store = store
        self.secure = secure

    @property
    def enabled(self) -> bool:
        return self.store is not None

    def require_store(self) -> AccountStore:
        if self.store is None:
            raise HTTPException(status_code=503, detail=NOT_SET_UP)
        return self.store

    def user(self, request: Request) -> UserRecord | None:
        token = request.cookies.get(COOKIE)
        if self.store is None or not token:
            return None
        return self.store.user_for_session(hash_token(token))

    def require(self, request: Request) -> UserRecord:
        user = self.user(request)
        if user is None:
            raise HTTPException(status_code=401, detail=SIGN_IN_FIRST)
        return user

    def history_owner(self, request: Request) -> int | None:
        """Whose history to show. With accounts off it is everyone's, as before accounts existed."""
        if self.store is None:
            return None
        return self.require(request).id

    def start_session(self, response: Response, user_id: int) -> None:
        token = new_token()
        self.require_store().create_session(user_id, hash_token(token), SESSION_LIFETIME)
        response.set_cookie(
            COOKIE,
            token,
            max_age=int(SESSION_LIFETIME.total_seconds()),
            httponly=True,
            samesite="lax",
            secure=self.secure,
            path="/",
        )


def auth_routes(auth: Auth) -> APIRouter:
    router = APIRouter(prefix="/auth", tags=["auth"])

    @router.post("/signup", status_code=201)
    def signup(body: SignupRequest, response: Response) -> UserOut:
        store = auth.require_store()
        try:
            email = normalise_email(body.email)
            check_password(body.password, email)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        user = store.create_user(email, hash_password(body.password), clean_name(body.display_name))
        if user is None:
            raise HTTPException(status_code=409, detail="an account with this email already exists")
        auth.start_session(response, user.id)
        return to_user_out(user)

    @router.post("/login")
    def login(body: LoginRequest, response: Response) -> UserOut:
        store = auth.require_store()
        found = store.credentials(body.email.strip().lower())
        if found is None:
            spend_time_like_a_check(body.password)
            raise HTTPException(status_code=401, detail=WRONG_LOGIN)
        if found.locked:
            minutes = int(LOCK_FOR.total_seconds() // 60)
            raise HTTPException(
                status_code=429, detail=f"too many attempts; try again in {minutes} minutes"
            )
        if not verify_password(body.password, found.password_hash):
            store.record_failed_login(found.user.id, MAX_ATTEMPTS, LOCK_FOR)
            raise HTTPException(status_code=401, detail=WRONG_LOGIN)
        store.clear_failed_logins(found.user.id)
        auth.start_session(response, found.user.id)
        return to_user_out(found.user)

    @router.post("/logout")
    def logout(request: Request, response: Response) -> dict[str, str]:
        token = request.cookies.get(COOKIE)
        if token and auth.store is not None:
            auth.store.end_session(hash_token(token))
        response.delete_cookie(COOKIE, path="/")
        return {"status": "ok"}

    @router.get("/me")
    def me(request: Request) -> MeOut:
        user = auth.user(request)
        return MeOut(enabled=auth.enabled, user=None if user is None else to_user_out(user))

    @router.put("/settings")
    def settings(body: SettingsRequest, request: Request) -> UserOut:
        store = auth.require_store()
        user = auth.require(request)
        try:
            memberships = clean_memberships(body.memberships)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        updated = store.update_settings(
            user.id,
            display_name=clean_name(body.display_name),
            theme=body.theme,
            bank=clean_bank(body.bank),
            memberships=memberships,
            first_order=body.first_order,
        )
        if updated is None:
            raise HTTPException(status_code=401, detail=SIGN_IN_FIRST)
        return to_user_out(updated)

    @router.post("/delete-account")
    def delete_account(
        body: DeleteAccountRequest, request: Request, response: Response
    ) -> dict[str, str]:
        store = auth.require_store()
        user = auth.require(request)
        found = store.credentials(user.email)
        if found is None or not verify_password(body.password, found.password_hash):
            raise HTTPException(status_code=403, detail="wrong password")
        store.delete_user(user.id)
        response.delete_cookie(COOKIE, path="/")
        return {"status": "deleted"}

    return router
