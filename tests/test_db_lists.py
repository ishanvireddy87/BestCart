"""The saved list store: adding, merging, moving, removing, and keeping people apart."""

import pytest

from accounts_helpers import Clock
from bestcart.db import lists as lists_module
from bestcart.db.lists import MAX_QUANTITY, ListFull, ListStore, Target, open_lists
from bestcart.db.users import AccountStore
from db_helpers import migrate


@pytest.fixture
def world(tmp_path):
    clock = Clock()
    url = migrate(tmp_path)
    return ListStore(url, now=clock), AccountStore(url, now=clock), clock, url


def add(store, user_id=1, product="p1", platform="A", price=2000, quantity=1):
    return store.add(
        user_id,
        product_id=product,
        name=product.upper(),
        size_label="1 kg",
        platform=platform,
        listing_id=f"cat-{platform}-{product}",
        price_paise=price,
        quantity=quantity,
    )


def test_an_added_item_keeps_the_app_and_the_price_it_was_added_with(world) -> None:
    store, _, clock, _ = world
    record = add(store, platform="Zepto", price=2000, quantity=2)
    identity = (record.product_id, record.platform, record.listing_id)
    assert identity == ("p1", "Zepto", "cat-Zepto-p1")
    assert (record.price_paise, record.quantity, record.created_at) == (2000, 2, clock.now)
    assert store.items(1) == [record]


def test_items_come_back_oldest_first(world) -> None:
    store, *_ = world
    add(store, product="p2")
    add(store, product="p1")
    assert [item.product_id for item in store.items(1)] == ["p2", "p1"]


def test_adding_a_product_again_merges_and_follows_the_latest_choice(world) -> None:
    store, *_ = world
    add(store, platform="A", price=2000, quantity=2)
    merged = add(store, platform="B", price=2200, quantity=3)
    assert (merged.platform, merged.listing_id, merged.price_paise) == ("B", "cat-B-p1", 2200)
    assert merged.quantity == 5
    assert len(store.items(1)) == 1
    assert add(store, quantity=MAX_QUANTITY).quantity == MAX_QUANTITY


def test_a_new_item_cannot_pass_the_quantity_limit(world) -> None:
    store, *_ = world
    assert add(store, quantity=MAX_QUANTITY + 7).quantity == MAX_QUANTITY


def test_a_full_list_refuses_new_products_but_still_merges(world, monkeypatch) -> None:
    store, *_ = world
    monkeypatch.setattr(lists_module, "MAX_ITEMS", 2)
    add(store, product="p1")
    add(store, product="p2")
    with pytest.raises(ListFull, match="full"):
        add(store, product="p3")
    assert add(store, product="p1").quantity == 2


def test_people_only_see_their_own_items(world) -> None:
    store, *_ = world
    add(store, user_id=1, product="p1")
    theirs = add(store, user_id=2, product="p9")
    add(store, user_id=2, product="p1")
    assert [item.product_id for item in store.items(1)] == ["p1"]
    assert [item.product_id for item in store.items(2)] == ["p9", "p1"]
    assert store.get(1, theirs.id) is None
    assert store.get(2, theirs.id) == theirs
    assert store.get(2, 9999) is None


def test_update_changes_the_quantity_and_moves_the_item(world) -> None:
    store, *_ = world
    item = add(store, platform="A", price=2000)
    more = store.update(1, item.id, quantity=4)
    assert (more.quantity, more.platform) == (4, "A")
    moved = store.update(1, item.id, target=Target("B", "cat-B-p1", 2200))
    assert (moved.platform, moved.listing_id, moved.price_paise, moved.quantity) == (
        "B",
        "cat-B-p1",
        2200,
        4,
    )
    assert store.update(1, item.id, quantity=MAX_QUANTITY + 5).quantity == MAX_QUANTITY


def test_update_refuses_a_missing_item_or_someone_elses(world) -> None:
    store, *_ = world
    item = add(store, user_id=1)
    with pytest.raises(LookupError):
        store.update(2, item.id, quantity=2)
    with pytest.raises(LookupError):
        store.update(1, 9999, quantity=2)


def test_remove_only_removes_your_own_items(world) -> None:
    store, *_ = world
    item = add(store, user_id=1)
    assert store.remove(2, item.id) is False
    assert store.remove(1, 9999) is False
    assert store.remove(1, item.id) is True
    assert store.items(1) == []
    assert store.remove(1, item.id) is False


def test_a_database_without_the_list_table_is_not_ready(tmp_path) -> None:
    url = "sqlite:///" + (tmp_path / "blank.db").as_posix()
    assert ListStore(url).is_ready() is False
    assert open_lists(url) is None


def test_a_migrated_database_is_ready(world) -> None:
    store, _, _, url = world
    assert store.is_ready() is True
    assert isinstance(open_lists(url), ListStore)


def test_deleting_an_account_removes_its_list_and_nobody_elses(world) -> None:
    store, accounts, _, _ = world
    me = accounts.create_user("me@example.com", "hash", "Me")
    you = accounts.create_user("you@example.com", "hash", "You")
    assert me is not None and you is not None
    add(store, user_id=me.id)
    add(store, user_id=you.id)
    accounts.delete_user(me.id)
    assert store.items(me.id) == []
    assert len(store.items(you.id)) == 1


def test_deleting_an_account_works_before_the_list_table_exists(world) -> None:
    _, accounts, _, _ = world
    me = accounts.create_user("me@example.com", "hash", "Me")
    assert me is not None
    with accounts.engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE list_items")
    accounts.delete_user(me.id)
    assert accounts.credentials("me@example.com") is None
