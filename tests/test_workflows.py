"""The CI and deploy workflows must keep the project's promises, checked as plain text."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(name: str) -> str:
    return (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")


def test_ci_builds_the_image_without_pushing_it() -> None:
    text = read("ci.yml")
    assert "docker/build-push-action" in text
    assert "push: false" in text


def test_deploy_uses_oidc_and_stores_no_credentials() -> None:
    text = read("deploy.yml")
    assert "id-token: write" in text
    assert "role-to-assume" in text
    for forbidden in ("secrets.", "aws-access-key-id", "AWS_ACCESS_KEY_ID", "AWS_SECRET"):
        assert forbidden not in text


def test_deploy_is_off_unless_enabled() -> None:
    assert "vars.DEPLOY_ENABLED == 'true'" in read("deploy.yml")


def test_deploy_only_follows_a_green_ci_run_on_main() -> None:
    text = read("deploy.yml")
    assert "workflows: [CI]" in text
    assert "branches: [main]" in text
    assert "conclusion == 'success'" in text
