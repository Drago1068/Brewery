from decimal import Decimal

import pytest
from calculations import compare_measurement


def test_variance_is_deterministic_and_tolerance_is_inclusive():
    result = compare_measurement(Decimal("5.300"), Decimal("5.350"), Decimal("0.050"))
    assert result.variance == Decimal("0.050")
    assert result.outside_tolerance is False


def test_variance_outside_tolerance():
    result = compare_measurement(Decimal("1.050"), Decimal("1.046"), Decimal("0.003"))
    assert result.variance == Decimal("-0.004")
    assert result.outside_tolerance is True


def test_negative_tolerance_is_rejected():
    with pytest.raises(ValueError, match="cannot be negative"):
        compare_measurement(Decimal("1"), Decimal("1"), Decimal("-0.1"))


def test_hop_addition_ibu_matches_beersmith_examples():
    """Per-addition IBUs BeerSmith 3 saved for a 11.5 gal, 1.072 NEIPA and a
    1.059 pale ale (20-minute whirlpool, pellets)."""
    from calculations import hop_addition_ibu

    liters = Decimal("11.5") * Decimal("3.785411784")
    oz = Decimal("28.349523125")
    citra_whirlpool = hop_addition_ibu(
        4 * oz,
        Decimal("12"),
        "WHIRLPOOL",
        Decimal("30"),
        Decimal("1.072"),
        liters,
        whirlpool_minutes=Decimal("20"),
        whirlpool_temperature_c=Decimal("90.24"),
    )
    assert abs(citra_whirlpool - Decimal("25.33")) < Decimal("2.0")
    flameout = hop_addition_ibu(
        Decimal("1.375") * oz,
        Decimal("14"),
        "BOIL",
        Decimal("0"),
        Decimal("1.059"),
        liters,
        whirlpool_minutes=Decimal("20"),
    )
    assert abs(flameout - Decimal("12.06")) < Decimal("2.0")
    assert (
        hop_addition_ibu(oz, Decimal("14"), "DRY_HOP", Decimal("0"), Decimal("1.059"), liters) == 0
    )
    leaf = hop_addition_ibu(
        oz, Decimal("10"), "BOIL", Decimal("60"), Decimal("1.050"), liters, pellet=False
    )
    pellet = hop_addition_ibu(oz, Decimal("10"), "BOIL", Decimal("60"), Decimal("1.050"), liters)
    assert pellet / leaf == Decimal("1.10")
