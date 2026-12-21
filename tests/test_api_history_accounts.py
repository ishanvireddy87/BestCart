"""History and paused runs belong to the person who made them."""

from accounts_helpers import ICE, make_world, parser_for, sign_up
from agent_fakes import fake_adapter, listing


def waiting_world(tmp_path):
    adapters = {"A": fake_adapter("A", [listing("A", "a1", ICE, "1 L", 20000)], fee_paise=3000)}
    return make_world(tmp_path, adapters, parser_for("Amul Milk"))


def test_a_guest_can_compare_but_nothing_is_kept(tmp_path) -> None:
    client = make_world(tmp_path).client()
    body = client.post("/compare", json={"request_text": "ice cream"}).json()
    assert body["status"] == "done"
    assert body["history_id"] is None
    assert client.get("/history").status_code == 401
    assert client.get("/history/1").status_code == 401


def test_a_signed_in_comparison_is_saved_for_that_person_only(tmp_path) -> None:
    world = make_world(tmp_path)
    asha, ravi = world.client(), world.client()
    sign_up(asha)
    sign_up(ravi, email="ravi@example.com", name="Ravi")
    saved = asha.post("/compare", json={"request_text": "ice cream"}).json()
    assert saved["history_id"] == 1
    assert [item["request_text"] for item in asha.get("/history").json()] == ["ice cream"]
    assert asha.get("/history/1").status_code == 200
    assert ravi.get("/history").json() == []
    assert ravi.get("/history/1").status_code == 404


def test_only_the_person_who_started_a_run_can_answer_its_question(tmp_path) -> None:
    world = waiting_world(tmp_path)
    asha, ravi, guest = world.client(), world.client(), world.client()
    sign_up(asha)
    sign_up(ravi, email="ravi@example.com", name="Ravi")
    first = asha.post("/compare", json={"request_text": "amul milk"}).json()
    assert first["status"] == "needs_clarification"
    path = f"/compare/{first['thread_id']}/answer"
    assert ravi.post(path, json={"answer": ICE}).status_code == 404
    assert guest.post(path, json={"answer": ICE}).status_code == 404
    done = asha.post(path, json={"answer": ICE}).json()
    assert done["status"] == "done"
    assert done["history_id"] == 1


def test_a_guest_can_finish_their_own_question_but_it_is_not_kept(tmp_path) -> None:
    guest = waiting_world(tmp_path).client()
    first = guest.post("/compare", json={"request_text": "amul milk"}).json()
    done = guest.post(f"/compare/{first['thread_id']}/answer", json={"answer": ICE}).json()
    assert done["status"] == "done"
    assert done["history_id"] is None
