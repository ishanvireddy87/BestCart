"""Field-level accuracy of an offer extractor against the corpus ground truth."""

from collections.abc import Callable, Sequence

from bestcart.models import DomainModel, Offer
from bestcart.offers.corpus import OfferDoc

FIELDS = (
    "code",
    "kind",
    "percent_bps",
    "flat_paise",
    "max_discount_paise",
    "min_order_paise",
    "valid_from",
    "valid_until",
    "bank",
    "first_order_only",
    "stackable",
    "waives_fees",
)

Extractor = Callable[[str], Offer]
Perturbation = Callable[[str], str]

DISTRACTORS = (
    " Earn 2% reward points on every order. Helpline 1800 123 4567, open 9 am - 9 pm."
    " Valid for 3 uses per user."
)


def _identity(text: str) -> str:
    return text


def _tight_currency(text: str) -> str:
    for old, new in (("Rs. ", "Rs."), ("Rs ", "Rs"), ("\u20b9", "\u20b9 "), ("INR ", "INR")):
        text = text.replace(old, new)
    return text


def _double_spaces(text: str) -> str:
    return text.replace(" ", "  ")


def _add_distractors(text: str) -> str:
    return text + DISTRACTORS


PERTURBATIONS: dict[str, Perturbation] = {
    "none": _identity,
    "tight_currency": _tight_currency,
    "uppercase": str.upper,
    "double_spaces": _double_spaces,
    "distractors": _add_distractors,
}


def _value(offer: Offer, field: str) -> object:
    value = getattr(offer, field)
    return frozenset(value) if field == "waives_fees" else value


def diff_fields(predicted: Offer, truth: Offer) -> list[str]:
    """The fields on which the prediction differs from the truth."""
    return [field for field in FIELDS if _value(predicted, field) != _value(truth, field)]


class ExtractionReport(DomainModel):
    documents: int
    failures: int  # the extractor raised; counts as wrong on every field
    exact_match: float  # share of documents with every field right
    per_field: dict[str, float]


def evaluate_extractor(
    docs: Sequence[OfferDoc], extractor: Extractor, perturb: Perturbation = _identity
) -> ExtractionReport:
    correct = dict.fromkeys(FIELDS, 0)
    exact = failures = 0
    for doc in docs:
        try:
            predicted = extractor(perturb(doc.text))
        except ValueError:
            failures += 1
            continue
        wrong = diff_fields(predicted, doc.offer)
        for field in FIELDS:
            correct[field] += field not in wrong
        exact += not wrong
    n = len(docs)
    return ExtractionReport(
        documents=n,
        failures=failures,
        exact_match=exact / n,
        per_field={field: count / n for field, count in correct.items()},
    )
