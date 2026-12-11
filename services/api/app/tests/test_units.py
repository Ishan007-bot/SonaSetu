import pytest

from app.domain.units import fine_mg, g


def test_hero_order_a1042_issue():
    # plan.md section 5: 19.907 g at 916 is 18.235 g fine
    assert fine_mg(19907, 916) == 18235


def test_round_half_to_even():
    assert fine_mg(1, 500) == 0      # 0.5 -> 0 (even)
    assert fine_mg(3, 500) == 2      # 1.5 -> 2 (even)
    assert fine_mg(5, 500) == 2      # 2.5 -> 2 (even)
    assert fine_mg(7, 501) == 4      # 3.507 -> 4


def test_pure_gold_is_identity():
    assert fine_mg(620, 1000) == 620


@pytest.mark.parametrize("gross,purity", [(-1, 916), (100, 0), (100, 1001)])
def test_rejects_bad_values(gross, purity):
    with pytest.raises(ValueError):
        fine_mg(gross, purity)


def test_rejects_floats():
    with pytest.raises(TypeError):
        fine_mg(19.907, 916)


def test_display():
    assert g(19907) == "19.907 g"
    assert g(620) == "0.620 g"
    assert g(-565) == "-0.565 g"
