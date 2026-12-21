"""Sign-up, sign-in, sessions, settings and account deletion through the API."""

from fastapi.testclient import TestClient

from accounts_helpers import EMAIL, PASSWORD, make_world, sign_up
from bestcart.api import app as api
from bestcart.api.auth import COOKIE, cookie_secure
from bestcart.matching.embed import HashingEmbedder

SETTINGS = {
    "display_name": "  Asha   K ",
    "theme": "dark",
    "bank": " HDFC ",
    "memberships": ["Swiggy", "swiggy", " Zepto "],
    "first_order": True,
}


def login(client, password: str = PASSWORD, email: str = EMAIL):
    return client.post("/auth/login", json={"email": email, "password": password})


def accounts_off_client() -> TestClient:
    return TestClient(api.create_app(api.Deps(adapters={}, embedder=HashingEmbedder())))


def test_signing_up_signs_the_person_in(tmp_path) -> None:
    client = make_world(tmp_path).client()
    response = sign_up(client)
    assert response.status_code == 201
    assert response.json() == {
        "id": 1,
        "email": EMAIL,
        "display_name": "Asha",
        "theme": "system",
        "bank": None,
        "memberships": [],
        "first_order": False,
    }
    me = client.get("/auth/me").json()
    assert me["enabled"] is True
    assert me["user"]["email"] == EMAIL


def test_the_cookie_is_http_only_and_same_site_and_not_secure_by_default(tmp_path) -> None:
    header = sign_up(make_world(tmp_path).client()).headers["set-cookie"].lower()
    assert header.startswith(f"{COOKIE}=")
    assert "httponly" in header
    assert "samesite=lax" in header
    assert "secure" not in header


def test_the_cookie_can_be_made_secure(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("BESTCART_COOKIE_SECURE", "true")
    header = sign_up(make_world(tmp_path).client()).headers["set-cookie"].lower()
    assert "secure" in header


def test_cookie_secure_reads_the_environment() -> None:
    assert cookie_secure({"BESTCART_COOKIE_SECURE": "True"}) is True
    assert cookie_secure({"BESTCART_COOKIE_SECURE": "no"}) is False
    assert cookie_secure({}) is False


def test_emails_are_case_insensitive_and_unique(tmp_path) -> None:
    world = make_world(tmp_path)
    assert sign_up(world.client(), email="  Asha@Example.COM ").json()["email"] == EMAIL
    duplicate = sign_up(world.client(), email=EMAIL.upper())
    assert duplicate.status_code == 409


def test_weak_passwords_and_bad_emails_are_refused_with_a_readable_message(tmp_path) -> None:
    client = make_world(tmp_path).client()
    short = sign_up(client, password="short")
    assert (short.status_code, short.json()["detail"]) == (422, "use at least 10 characters")
    assert "valid email" in sign_up(client, email="nope").json()["detail"]
    assert sign_up(client, password=EMAIL).status_code == 422


def test_signing_in_again_works_and_wrong_credentials_look_identical(tmp_path) -> None:
    world = make_world(tmp_path)
    sign_up(world.client())
    again = world.client()
    assert login(again).status_code == 200
    assert again.get("/auth/me").json()["user"]["email"] == EMAIL
    wrong_password = login(world.client(), password="not the password")
    unknown_email = login(world.client(), email="nobody@example.com")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_repeated_wrong_passwords_lock_the_account_for_a_while(tmp_path) -> None:
    world = make_world(tmp_path)
    sign_up(world.client())
    attacker = world.client()
    for _ in range(5):
        assert login(attacker, password="wrong password").status_code == 401
    locked = login(attacker)
    assert locked.status_code == 429
    assert "15 minutes" in locked.json()["detail"]
    world.clock.advance(minutes=16)
    assert login(attacker).status_code == 200


def test_logging_out_ends_the_session_on_the_server(tmp_path) -> None:
    world = make_world(tmp_path)
    client = world.client()
    sign_up(client)
    token = client.cookies.get(COOKIE)
    assert client.post("/auth/logout").json() == {"status": "ok"}
    assert client.get("/auth/me").json()["user"] is None
    replay = world.client()
    replay.cookies.set(COOKIE, token)
    assert replay.get("/auth/me").json()["user"] is None


def test_logging_out_without_a_session_is_fine(tmp_path) -> None:
    assert make_world(tmp_path).client().post("/auth/logout").status_code == 200


def test_sessions_expire_after_two_weeks(tmp_path) -> None:
    world = make_world(tmp_path)
    client = world.client()
    sign_up(client)
    world.clock.advance(days=13)
    assert client.get("/auth/me").json()["user"] is not None
    world.clock.advance(days=2)
    assert client.get("/auth/me").json()["user"] is None


def test_a_made_up_cookie_is_a_guest(tmp_path) -> None:
    client = make_world(tmp_path).client()
    client.cookies.set(COOKIE, "not-a-real-token")
    assert client.get("/auth/me").json() == {"enabled": True, "user": None}


def test_settings_are_saved_and_tidied(tmp_path) -> None:
    client = make_world(tmp_path).client()
    sign_up(client)
    response = client.put("/auth/settings", json=SETTINGS)
    assert response.json() == {
        "id": 1,
        "email": EMAIL,
        "display_name": "Asha K",
        "theme": "dark",
        "bank": "hdfc",
        "memberships": ["swiggy", "zepto"],
        "first_order": True,
    }
    assert client.get("/auth/me").json()["user"]["theme"] == "dark"


def test_settings_refuse_a_bad_theme_and_too_many_memberships(tmp_path) -> None:
    client = make_world(tmp_path).client()
    sign_up(client)
    assert client.put("/auth/settings", json={**SETTINGS, "theme": "neon"}).status_code == 422
    many = client.put(
        "/auth/settings", json={**SETTINGS, "memberships": [f"plan{n}" for n in range(11)]}
    )
    assert many.status_code == 422
    assert "at most 10" in many.json()["detail"]


def test_settings_need_a_signed_in_person(tmp_path) -> None:
    assert make_world(tmp_path).client().put("/auth/settings", json=SETTINGS).status_code == 401


def test_settings_report_a_person_who_vanished_mid_request(tmp_path, monkeypatch) -> None:
    world = make_world(tmp_path)
    client = world.client()
    sign_up(client)
    monkeypatch.setattr(world.accounts, "update_settings", lambda *args, **kwargs: None)
    assert client.put("/auth/settings", json=SETTINGS).status_code == 401


def test_deleting_the_account_needs_the_password_and_removes_everything(tmp_path) -> None:
    world = make_world(tmp_path)
    client = world.client()
    sign_up(client)
    client.post("/compare", json={"request_text": "ice cream"})
    assert len(world.history.recent(10)) == 1
    refused = client.post("/auth/delete-account", json={"password": "not my password"})
    assert refused.status_code == 403
    assert client.get("/auth/me").json()["user"] is not None
    deleted = client.post("/auth/delete-account", json={"password": PASSWORD})
    assert deleted.json() == {"status": "deleted"}
    assert client.get("/auth/me").json()["user"] is None
    assert login(world.client()).status_code == 401
    assert world.history.recent(10) == []


def test_without_accounts_the_auth_routes_say_so_and_me_reports_it() -> None:
    client = accounts_off_client()
    assert client.get("/auth/me").json() == {"enabled": False, "user": None}
    assert sign_up(client).status_code == 503
    assert login(client).status_code == 503
    assert client.put("/auth/settings", json=SETTINGS).status_code == 503
    assert client.post("/auth/delete-account", json={"password": PASSWORD}).status_code == 503
    client.cookies.set(COOKIE, "left-over")
    assert client.post("/auth/logout").status_code == 200


def test_the_default_app_opens_the_accounts(tmp_path, monkeypatch) -> None:
    world = make_world(tmp_path)
    deps = api.Deps(adapters={}, embedder=HashingEmbedder())
    monkeypatch.setattr(api, "default_deps", lambda: deps)
    monkeypatch.setattr(api, "open_history", lambda: world.history)
    monkeypatch.setattr(api, "open_accounts", lambda: world.accounts)
    client = TestClient(api.create_app())
    assert client.get("/auth/me").json()["enabled"] is True
