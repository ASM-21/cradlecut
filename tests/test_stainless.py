import pytest

from cradlecut import estimate
from cradlecut.materials import choose, looks_stainless


@pytest.mark.parametrize("grade", ["304", "304L", "316L", "SS 410", "17-4 PH", "15-5PH", "2205",
                                   "UNS S31603", "1.4404", "A276 TP316", "SUS304", "A182 F316L",
                                   "ASTM A479 316/316L", "stainless", "duplex"])
def test_stainless_grades_are_caught(grade):
    assert looks_stainless(grade)


@pytest.mark.parametrize("grade", ["1018", "1045", "12L14", "4140", "4140HT", "41L40", "8620",
                                   "A36", "A105", "A350 LF2", "A304", "F22", "6061-T6", "",
                                   None])
def test_carbon_and_alloy_grades_are_not(grade):
    assert not looks_stainless(grade)


def test_unknown_scrap_share_is_flagged_with_full_range(reg):
    c = choose({"material": "stainless"}, reg)
    assert c.tier == "default"
    assert (c.value.low, c.value.mode, c.value.high) == (1.95, 3.70, 6.80)
    assert c.warnings[0].startswith("FLAGGED DEFAULT")


def test_scrap_share_interpolates_between_published_points(reg):
    c = choose({"material": "stainless", "scrap_share": 0.6}, reg)
    # 50% scrap 3.70, 75% scrap 2.45: 0.4 of the way gives 3.20
    assert c.value.mode == pytest.approx(3.20)
    assert c.tier == "route"
    c = choose({"material": "stainless", "scrap_share": 0.85}, reg)
    assert c.value.mode == pytest.approx(1.95)
    assert c.provenance["factor_id"] == "stainless/scrap/85pct"


def test_scrap_share_outside_published_span_clamps_with_warning(reg):
    c = choose({"material": "stainless", "scrap_share": 0.95}, reg)
    assert c.value.mode == pytest.approx(1.95)
    assert any("outside the published" in w for w in c.warnings)
    with pytest.raises(ValueError):
        choose({"material": "stainless", "scrap_share": 80}, reg)


def test_stainless_grade_on_steel_moves_to_stainless_ladder(reg):
    c = choose({"material": "steel", "grade": "316L", "mill": "Nucor Steel"}, reg)
    assert c.value.mode == pytest.approx(3.70)
    assert "reads as stainless" in c.warnings[0]


def test_heatnumber_carbon_factor_is_set_aside_for_stainless(reg):
    c = choose({"material": "steel", "grade": "304", "kg_co2e_per_kg": 1.43,
                "tier": "heatnumber:usitc_average"}, reg)
    assert c.value.mode == pytest.approx(3.70)
    assert "set aside" in c.warnings[0]


def test_named_factor_is_kept_but_warned(reg):
    c = choose({"material": "steel", "grade": "304", "factor": "steel/route/scrap_eaf"}, reg)
    assert c.value.mode == pytest.approx(0.71)
    assert "a factor was named" in c.warnings[0]
    c = choose({"material": "steel", "grade": "304", "kg_co2e_per_kg": 2.9,
                "source": "mill EPD"}, reg)
    assert c.value.mode == 2.9


def test_material_aliases(reg):
    assert choose({"material": "Stainless Steel"}, reg).value.mode == pytest.approx(3.70)
    assert choose({"material": "aluminium", "route": "secondary"}, reg).value.mode == \
        pytest.approx(0.526)


def test_stainless_part_end_to_end(reg):
    r = estimate({"part": "V", "material": {"material": "stainless", "scrap_share": 0.75,
                                             "input_mass_kg": 2.0},
                  "grid": {"source": "constant", "kg_co2e_per_kwh": 0.5,
                           "source_title": "test"},
                  "process": [{"name": "lathe", "model": "metered", "kwh": 1.0}]},
                 reg, samples=300)
    assert r.kg_co2e == pytest.approx(2.0 * 2.45 + 0.5)
