"""Tests for offer extraction: hand-written texts, formats, and corpus-wide accuracy."""

from datetime import date

import pytest

from bestcart.models import Offer
from bestcart.offers.corpus import BANK_NAMES, OfferDoc, build_corpus
from bestcart.offers.extract import BANK_ALIASES, ExtractionError, extract_offer, find_dates
from bestcart.offers.extract_eval import (
    PERTURBATIONS,
    diff_fields,
    evaluate_extractor,
)


@pytest.fixture(scope="module")
def docs() -> list[OfferDoc]:
    return build_corpus()


def test_a_percent_coupon_with_a_cap_and_a_minimum() -> None:
    offer = extract_offer(
        "Use code SAVE10 to get 10% off up to Rs 100 on your Swiggy order. "
        "Minimum order value: Rs 199. Valid till 31 Dec 2026. Offer code: SAVE10."
    )
    assert offer.code == "SAVE10"
    assert offer.kind.value == "coupon"
    assert offer.percent_bps == 1000
    assert offer.max_discount_paise == 10000
    assert offer.min_order_paise == 19900
    assert offer.valid_from is None
    assert offer.valid_until == date(2026, 12, 31)
    assert offer.stackable
    assert not offer.first_order_only
    assert offer.bank is None
    assert offer.waives_fees == ()


def test_a_flat_coupon_that_cannot_be_combined_with_a_validity_window() -> None:
    offer = extract_offer(
        "Apply FLAT50 at checkout for flat \u20b950 discount on Zepto. "
        "Valid on orders of \u20b9149 or more. This offer cannot be combined with any other "
        "coupon. Offer period: 2026-12-20 - 2027-01-31. Offer code: FLAT50."
    )
    assert offer.flat_paise == 5000
    assert offer.percent_bps is None
    assert offer.min_order_paise == 14900
    assert not offer.stackable
    assert offer.valid_from == date(2026, 12, 20)
    assert offer.valid_until == date(2027, 1, 31)


def test_a_bank_offer_for_new_users() -> None:
    offer = extract_offer(
        "Get 20% off on Zomato orders when you pay with a Kotak Mahindra Bank credit or "
        "debit card. Applicable on your first order only. "
        "Valid from Dec 20, 2026 to Jan 31, 2027. Offer code: KOTAK20."
    )
    assert offer.kind.value == "bank"
    assert offer.bank == "kotak"
    assert offer.percent_bps == 2000
    assert offer.max_discount_paise is None
    assert offer.first_order_only
    assert offer.valid_from == date(2026, 12, 20)


def test_a_membership_offer_waives_fees() -> None:
    offer = extract_offer(
        "Zepto members get free delivery and no platform fee. "
        "Valid till 31/03/2027. Offer code: ZEPTOCLUB."
    )
    assert offer.kind.value == "membership"
    assert {fee.value for fee in offer.waives_fees} == {"delivery", "platform"}
    assert offer.percent_bps is None
    assert offer.flat_paise is None
    assert offer.valid_until == date(2027, 3, 31)


def test_every_bank_name_maps_to_its_bank_and_unnamed_banks_are_none() -> None:
    assert set(BANK_ALIASES) == set(BANK_NAMES)
    for key, names in BANK_NAMES.items():
        for name in names:
            offer = extract_offer(
                f"Get 10% off on Swiggy with {name} cards. Valid till 2026-12-31. Offer code: B1."
            )
            assert offer.bank == key
            assert offer.kind.value == "bank"
    plain = extract_offer("Get 10% off on Swiggy. Valid till 2026-12-31. Offer code: B2.")
    assert plain.bank is None


@pytest.mark.parametrize(
    ("written", "paise"),
    [
        ("Rs 100", 10000),
        ("Rs. 100", 10000),
        ("\u20b9100", 10000),
        ("INR 100", 10000),
        ("Rs100", 10000),
        ("\u20b9 100", 10000),
        ("Rs 1,000", 100000),
    ],
)
def test_money_formats(written: str, paise: int) -> None:
    offer = extract_offer(f"Flat {written} discount. Valid till 2026-12-31. Offer code: M1.")
    assert offer.flat_paise == paise


def test_date_styles_and_invalid_dates() -> None:
    target = [date(2026, 12, 31)]
    for written in ("31 Dec 2026", "31/12/2026", "2026-12-31", "Dec 31, 2026", "31 DEC 2026"):
        assert find_dates(f"Valid till {written}.") == target
    assert find_dates("Valid till 31/02/2026.") == []
    assert find_dates("From 2026-12-20 to 31 Jan 2027.") == [date(2026, 12, 20), date(2027, 1, 31)]


def test_text_without_an_offer_code_raises() -> None:
    with pytest.raises(ExtractionError, match="code"):
        extract_offer("Get 10% off on Swiggy. Valid till 2026-12-31.")


def test_reward_points_are_not_read_as_a_discount() -> None:
    text = "Earn 2% reward points on every order. Valid till 2026-12-31. Offer code: X1."
    with pytest.raises(ExtractionError, match="discount"):
        extract_offer(text)
    real = extract_offer(text.replace("Valid till", "Flat Rs 50 discount. Valid till"))
    assert real.percent_bps is None
    assert real.flat_paise == 5000


def test_the_original_corpus_is_extracted_exactly(docs: list[OfferDoc]) -> None:
    report = evaluate_extractor(docs, extract_offer)
    assert report.documents == len(docs)
    assert report.failures == 0
    assert report.exact_match == 1.0
    assert set(report.per_field.values()) == {1.0}


@pytest.mark.parametrize("name", [n for n in PERTURBATIONS if n != "none"])
def test_stress_variants_stay_accurate(docs: list[OfferDoc], name: str) -> None:
    report = evaluate_extractor(docs, extract_offer, PERTURBATIONS[name])
    assert report.exact_match >= 0.95
    assert all(0.0 <= value <= 1.0 for value in report.per_field.values())


def test_stress_variants_really_change_the_text(docs: list[OfferDoc]) -> None:
    for name, perturb in PERTURBATIONS.items():
        changed = any(perturb(doc.text) != doc.text for doc in docs)
        assert changed == (name != "none")


def test_failures_count_as_wrong_on_every_field(docs: list[OfferDoc]) -> None:
    def broken(text: str) -> Offer:
        raise ExtractionError("always fails")

    report = evaluate_extractor(docs[:10], broken)
    assert report.failures == 10
    assert report.exact_match == 0.0
    assert set(report.per_field.values()) == {0.0}


def test_diff_fields_names_the_wrong_fields(docs: list[OfferDoc]) -> None:
    truth = docs[0].offer
    assert diff_fields(truth, truth) == []
    changed = truth.model_copy(update={"min_order_paise": truth.min_order_paise + 100})
    assert diff_fields(changed, truth) == ["min_order_paise"]
