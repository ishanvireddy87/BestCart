"""The container files must keep the project's safety promises, checked as plain text."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def test_real_data_sources_are_forced_off_in_compose() -> None:
    text = read("compose.yaml")
    for flag in (
        "BESTCART_ENABLE_SWIGGY_MCP",
        "BESTCART_ENABLE_INSTAMART_MCP",
        "BESTCART_ENABLE_SCREENSHOT_CAPTURE",
    ):
        assert f'{flag}: "false"' in text


def test_the_model_choice_is_passed_into_the_container() -> None:
    assert "BESTCART_MODEL: ${BESTCART_MODEL:-}" in read("compose.yaml")


def test_personal_instamart_settings_are_not_passed_into_the_container() -> None:
    text = read("compose.yaml")
    assert "INSTAMART_ADDRESS_ID" not in text
    assert "INSTAMART_CLIENT_ID" not in text


def test_secrets_and_databases_stay_out_of_the_image() -> None:
    ignored = read(".dockerignore").splitlines()
    for pattern in (".env", ".env.*", "*.db"):
        assert pattern in ignored


def test_compose_publishes_the_port_on_loopback_only() -> None:
    assert '"127.0.0.1:8000:8000"' in read("compose.yaml")


def test_the_image_is_hosted_mode_and_migrates_on_start() -> None:
    text = read("Dockerfile")
    assert "BESTCART_ENV=hosted" in text
    assert "alembic upgrade head" in text


def test_the_container_does_not_run_as_root_and_ships_the_migrations() -> None:
    text = read("Dockerfile")
    assert "USER app" in text
    assert "COPY migrations ./migrations" in text
    assert "COPY alembic.ini ./" in text


def test_the_web_app_is_built_in_a_node_stage_and_only_its_output_is_shipped() -> None:
    text = read("Dockerfile")
    assert "FROM node:22-slim AS web" in text
    assert "RUN npm ci" in text
    assert "RUN npm run build" in text
    assert "COPY --from=web /web/dist ./web/dist" in text
    assert text.count("\nFROM ") == 2


def test_node_modules_and_old_builds_never_enter_the_build_context() -> None:
    ignored = read(".dockerignore").splitlines()
    assert "web/node_modules" in ignored
    assert "web/dist" in ignored


def test_the_image_tells_the_app_where_the_built_web_app_is() -> None:
    assert "BESTCART_WEB_DIR=/app/web/dist" in read("Dockerfile")
