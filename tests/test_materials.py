import pytest

from cradlecut import materials


def test_every_factor_has_source_and_checked_date(reg):
    for f in reg.materials.values():
        assert f.source_url.startswith("https://"), f.id
        assert f.checked_on, f.id
        assert f.value.low <= f.value.mode <= f.value.high


def test_published_values_are_pinned(reg):
    m = reg.materials
    assert m["steel/route/bf_bof"].value.mode == 2.66
    assert m["steel/route/scrap_eaf"].value.mode == 0.71
    assert m["steel/epd/nucor-hot-rolled-sheet"].value.mode == 1.24
    assert m["steel/epd/nucor-frostproof-bar"].value.mode == 0.678
    assert m["steel/epd/cliffs-burns-harbor-hrc"].value.mode == 2.04
    assert m["aluminum/epd/na-primary-ingot"].value.mode == 8.51
    assert m["aluminum/epd/na-secondary-ingot"].value.mode == 0.526


def test_sheet_mill_values_bracket_the_average(reg):
    mills = [f.value.mode for f in reg.materials.values() if f.id.startswith("steel/epd/nucor-hrs-")]
    assert len(mills) == 5
    avg = reg.materials["steel/epd/nucor-hot-rolled-sheet"].value
    assert min(mills) == pytest.approx(avg.low) and max(mills) == pytest.approx(avg.high)


def test_ladder_mill_epd_beats_route(reg):
    c = materials.choose({"material": "steel", "mill": "Cleveland-Cliffs Burns Harbor"}, reg)
    assert c.tier == "mill_epd" and c.value.mode == 2.04


def test_ladder_mill_registry_gives_route(reg):
    c = materials.choose({"material": "steel", "mill": "Nucor Steel Marion"}, reg)
    assert c.tier == "route" and c.value.mode == 0.71
    assert any("crude steel" in w for w in c.warnings)


def test_ladder_route_aliases(reg):
    assert materials.choose({"route": "BF-BOF"}, reg).value.mode == 2.66
    with pytest.raises(ValueError):
        materials.norm_route("open hearth")


def test_ladder_default_is_flagged(reg):
    c = materials.choose({"material": "steel", "mill": "Some Unknown Mill"}, reg)
    assert c.tier == "default"
    assert any("FLAGGED DEFAULT" in w for w in c.warnings)


def test_user_factor_wins(reg):
    c = materials.choose({"kg_co2e_per_kg": 0.5, "source": "my EPD", "mill": "Burns Harbor"}, reg)
    assert c.tier == "user" and c.value.mode == 0.5 and not c.warnings


def test_aluminum_blend(reg):
    c = materials.choose({"material": "aluminum", "recycled_content": 0.5}, reg)
    assert c.value.mode == pytest.approx((8.51 + 0.526) / 2)


def test_extra_pack_and_plugin_style_registration(tmp_path):
    from cradlecut import Registry

    p = tmp_path / "pack.yaml"
    p.write_text("pack: mine\nboundary: product_a1_a3\nfactors:\n"
                 "  - {id: steel/epd/my-mill, material: steel, route: scrap_eaf,"
                 " kg_co2e_per_kg: 0.55, mill_match: 'acme', source_url: https://example.org,"
                 " checked_on: 2026-12-01}\n")
    reg = Registry.default(extra_packs=[p], plugins=False)
    c = materials.choose({"mill": "ACME Steel"}, reg)
    assert c.tier == "mill_epd" and c.value.mode == 0.55
