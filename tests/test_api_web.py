"""The built web app is served at / without ever shadowing an API route."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bestcart.api.app import WEB_DIR_VAR, Deps, create_app, default_web_dir
from bestcart.matching.embed import HashingEmbedder

ROOT = Path(__file__).resolve().parents[1]


def make_client(web_dir: Path | None) -> TestClient:
    deps = Deps(adapters={}, embedder=HashingEmbedder())
    return TestClient(create_app(deps, web_dir=web_dir))


@pytest.fixture
def built_web(tmp_path: Path) -> Path:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>BestCart app</html>", encoding="utf-8")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "health").write_text("not the API", encoding="utf-8")
    return tmp_path


def test_the_built_app_and_its_assets_are_served(built_web: Path) -> None:
    client = make_client(built_web)
    page = client.get("/")
    assert page.status_code == 200
    assert "BestCart app" in page.text
    assert client.get("/assets/app.js").text == "console.log(1)"


def test_api_routes_win_over_a_file_with_the_same_name(built_web: Path) -> None:
    client = make_client(built_web)
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/platforms").json() == []


def test_unknown_paths_are_not_found(built_web: Path) -> None:
    assert make_client(built_web).get("/nope").status_code == 404


def test_without_a_build_the_api_still_starts(tmp_path: Path) -> None:
    for folder in (tmp_path, tmp_path / "missing"):
        client = make_client(folder)
        assert client.get("/").status_code == 404
        assert client.get("/health").json() == {"status": "ok"}


def test_the_default_folder_is_web_dist_unless_the_environment_says_otherwise(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv(WEB_DIR_VAR, raising=False)
    assert default_web_dir() == ROOT / "web" / "dist"
    monkeypatch.setenv(WEB_DIR_VAR, "  ")
    assert default_web_dir() == ROOT / "web" / "dist"
    monkeypatch.setenv(WEB_DIR_VAR, str(tmp_path))
    assert default_web_dir() == tmp_path


def test_the_app_reads_the_folder_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, built_web: Path
) -> None:
    monkeypatch.setenv(WEB_DIR_VAR, str(built_web))
    deps = Deps(adapters={}, embedder=HashingEmbedder())
    assert "BestCart app" in TestClient(create_app(deps)).get("/").text
