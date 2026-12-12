"""Pin the rupees-versus-paise rule, using the first real Instamart search result."""

import pytest

from bestcart.realdata.instamart import InstamartError, PriceUnit, to_paise

OTHER_UNITS = [unit for unit in PriceUnit if unit is not PriceUnit.RUPEES]


def test_a_live_milk_price_of_34_in_rupees_is_3400_paise() -> None:
    # Heritage Daily Health Toned Milk, 500 ml: offerPrice 34, unitLevelPrice 6.8/100 ml.
    assert to_paise(34, PriceUnit.RUPEES) == 3400
    assert round(34 / 500 * 100, 1) == 6.8


@pytest.mark.parametrize("unit", OTHER_UNITS)
def test_any_other_unit_leaves_the_number_as_paise(unit: PriceUnit) -> None:
    assert to_paise(34, unit) == 34


def test_fractional_rupees_are_exact_and_sub_paisa_values_are_refused() -> None:
    assert to_paise(34.5, PriceUnit.RUPEES) == 3450
    assert to_paise("Rs 34.50", PriceUnit.RUPEES) == 3450
    with pytest.raises(InstamartError, match="whole number of paise"):
        to_paise(34.567, PriceUnit.RUPEES)
