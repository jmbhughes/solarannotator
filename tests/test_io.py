from datetime import datetime

import numpy as np
import pytest
from goessolarretriever import Satellite

from solarannotator.io import ImageSet, ThematicMap, satellite_candidates

THEMES = {1: 'outer_space', 3: 'bright_region', 4: 'filament', 5: 'prominence', 6: 'coronal_hole',
          7: 'quiet_sun', 8: 'limb', 9: 'flare'}


def test_get_solar_radius_unrefined(fake_image_set):
    assert fake_image_set.get_solar_radius(refine=False) == 400


def test_get_solar_radius_refined_returns_scalar_near_limb(fake_image_set):
    radius = fake_image_set.get_solar_radius()
    assert np.ndim(radius) == 0
    assert 400 <= radius <= 450


def test_get_solar_radius_requires_known_channel(fake_image_set):
    with pytest.raises(RuntimeError):
        fake_image_set.get_solar_radius(channel="not-a-channel")


def test_get_solar_radius_requires_header():
    with pytest.raises(RuntimeError):
        ImageSet.create_empty().get_solar_radius()


def test_thematic_map_round_trip(tmp_path):
    data = np.zeros((64, 64), dtype=np.uint8)
    data[10:20, 10:20] = 4
    thmap = ThematicMap(data, {'DATE-OBS': '2023-06-01T12:00:00'}, THEMES)
    path = tmp_path / "thmap.fits"
    thmap.save(path)

    loaded = ThematicMap.load(path)
    np.testing.assert_array_equal(loaded.data, data)
    assert loaded.date_obs == datetime(2023, 6, 1, 12)
    assert loaded.complies_with_mapping(THEMES)


def test_complies_with_mapping_detects_differences():
    thmap = ThematicMap(np.zeros((4, 4)), {'DATE-OBS': '2023-06-01'}, {1: 'outer_space'})
    assert not thmap.complies_with_mapping({1: 'outer_space', 2: 'extra'})
    assert not thmap.complies_with_mapping({1: 'something_else'})


@pytest.mark.parametrize("date, expected_first", [
    (datetime(2020, 1, 1), Satellite.GOES16),
    (datetime(2025, 4, 6, 23), Satellite.GOES16),
    (datetime(2025, 4, 7), Satellite.GOES19),
    (datetime(2026, 11, 1), Satellite.GOES19),
])
def test_satellite_candidates_auto(date, expected_first):
    candidates = satellite_candidates(date)
    assert candidates[0] == expected_first
    assert len(candidates) == len(set(candidates)) == 3


@pytest.mark.parametrize("name", ["GOES18", "goes-18", "GOES-18"])
def test_satellite_candidates_explicit(name):
    assert satellite_candidates(datetime(2026, 1, 1), name) == [Satellite.GOES18]


def test_satellite_candidates_unknown():
    with pytest.raises(ValueError):
        satellite_candidates(datetime(2026, 1, 1), "GOES99")


def test_retrieve_falls_back_to_next_satellite(monkeypatch, fake_image_set):
    tried = []

    def fake_load(date, satellite):
        tried.append(satellite)
        if satellite == Satellite.GOES19:
            raise RuntimeError("no data")
        return dict(fake_image_set.images)

    monkeypatch.setattr(ImageSet, "_load_suvi_composites", staticmethod(fake_load))
    monkeypatch.setattr(ImageSet, "_load_gong_image",
                        staticmethod(lambda date, image: fake_image_set['gong']))
    result = ImageSet.retrieve(datetime(2026, 1, 1))
    assert tried == [Satellite.GOES19, Satellite.GOES18]
    assert set(result.channels()) == {"94", "131", "171", "195", "284", "304", "gong"}


def test_retrieve_survives_missing_gong(monkeypatch, fake_image_set):
    def no_gong(date, image):
        raise RuntimeError("GONG unavailable")

    monkeypatch.setattr(ImageSet, "_load_suvi_composites",
                        staticmethod(lambda date, satellite: dict(fake_image_set.images)))
    monkeypatch.setattr(ImageSet, "_load_gong_image", staticmethod(no_gong))
    with pytest.warns(UserWarning, match="GONG"):
        result = ImageSet.retrieve(datetime(2023, 6, 1))
    assert not result['gong'].data.any()
