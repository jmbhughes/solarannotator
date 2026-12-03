from datetime import datetime

import numpy as np
import pytest
from astropy.io import fits
from goessolarretriever import Satellite

from solarannotator.io import ImageSet
from solarannotator.local_io import SUVI_CHANNELS, find_gong_image, find_suvi_composites


def suvi_name(channel, satellite, start):
    stamp = start.strftime("%Y%m%dT%H%M%S")
    return "dr_suvi-l2-ci{}_g{}_s{}Z_e{}Z_v1-0-2.fits".format(channel.zfill(3), satellite, stamp, stamp)


def write_suvi(directory, channel, satellite, start, value=1.0):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / suvi_name(channel, satellite, start)
    header = fits.Header({"DATE-OBS": start.isoformat(), "DIAM_SUN": 800.0})
    fits.HDUList([fits.PrimaryHDU(), fits.ImageHDU(np.full((8, 8), value, dtype=np.float32), header)]).writeto(path)
    return path


def write_day(directory, satellite, start, mirror_layout=True, value=1.0):
    for channel in SUVI_CHANNELS:
        if mirror_layout:
            target = (directory / "goes{}".format(satellite) / "l2" / "data" / "suvi-l2-ci{}".format(channel.zfill(3))
                      / start.strftime("%Y/%m/%d"))
        else:
            target = directory
        write_suvi(target, channel, satellite, start, value)


def test_finds_nearest_in_mirror_layout(tmp_path):
    write_day(tmp_path, "16", datetime(2023, 6, 1, 11, 0))
    write_day(tmp_path, "16", datetime(2023, 6, 1, 12, 4))
    found = find_suvi_composites(str(tmp_path), Satellite.GOES16, datetime(2023, 6, 1, 12, 0))
    assert set(found) == set(SUVI_CHANNELS)
    assert all("s20230601T120400Z" in path for path in found.values())


def test_finds_files_in_flat_directory_and_ignores_others(tmp_path):
    write_day(tmp_path, "19", datetime(2025, 6, 1, 12, 0), mirror_layout=False)
    (tmp_path / ".DS_Store").write_text("junk")
    (tmp_path / "notes.txt").write_text("junk")
    found = find_suvi_composites(str(tmp_path), "GOES19", datetime(2025, 6, 1, 12, 0))
    assert set(found) == set(SUVI_CHANNELS)


def test_ignores_other_satellites(tmp_path):
    write_day(tmp_path, "16", datetime(2023, 6, 1, 12, 0))
    with pytest.raises(RuntimeError, match="GOES-18"):
        find_suvi_composites(str(tmp_path), Satellite.GOES18, datetime(2023, 6, 1, 12, 0))


def test_missing_channel_is_an_error(tmp_path):
    write_suvi(tmp_path, "195", "16", datetime(2023, 6, 1, 12, 0))
    with pytest.raises(RuntimeError, match="94"):
        find_suvi_composites(str(tmp_path), Satellite.GOES16, datetime(2023, 6, 1, 12, 0))


def test_missing_directory_is_an_error(tmp_path):
    with pytest.raises(RuntimeError, match="does not exist"):
        find_suvi_composites(str(tmp_path / "nope"), Satellite.GOES16, datetime(2023, 6, 1))


def test_find_gong_image(tmp_path):
    (tmp_path / "gong").mkdir()
    (tmp_path / "gong" / "20230601115934Lh.fits.fz").write_bytes(b"")
    (tmp_path / "gong" / "20230601150034Lh.fits.fz").write_bytes(b"")
    assert find_gong_image(str(tmp_path), datetime(2023, 6, 1, 12)).endswith("20230601115934Lh.fits.fz")
    assert find_gong_image(str(tmp_path), datetime(2023, 6, 2, 12)) is None


def test_retrieve_from_local_dir_without_network(tmp_path, monkeypatch):
    write_day(tmp_path, "19", datetime(2025, 6, 1, 12, 0), value=3.0)

    def no_download(*args, **kwargs):
        raise AssertionError("should not download SUVI data")

    def no_gong(date, image):
        raise OSError("offline")

    monkeypatch.setattr(ImageSet, "_load_suvi_composites", staticmethod(no_download))
    monkeypatch.setattr(ImageSet, "_load_gong_image", staticmethod(no_gong))
    with pytest.warns(UserWarning, match="GONG"):
        images = ImageSet.retrieve(datetime(2025, 6, 1, 12, 1), local_dir=str(tmp_path))
    assert images["195"].data.shape == (8, 8)
    assert images["195"].data[0, 0] == 3.0
    assert images["195"].header["DIAM_SUN"] == 800.0
    assert not images["gong"].data.any()


def test_retrieve_uses_local_gong_image(tmp_path, monkeypatch):
    write_day(tmp_path, "16", datetime(2023, 6, 1, 12, 0))
    gong_path = tmp_path / "20230601120034Lh.fits"
    fits.HDUList([fits.PrimaryHDU(np.ones((4, 4), dtype=np.float32))]).writeto(gong_path)
    used = []

    def fake_reproject(data, header, suvi_195_image):
        used.append(data.shape)
        return suvi_195_image

    monkeypatch.setattr(ImageSet, "_reproject_gong_image", staticmethod(fake_reproject))
    monkeypatch.setattr(ImageSet, "_load_gong_image",
                        staticmethod(lambda date, image: pytest.fail("should not download GONG")))
    ImageSet.retrieve(datetime(2023, 6, 1, 12), satellite="GOES16", local_dir=str(tmp_path))
    assert used == [(4, 4)]


def test_date_mismatch_is_an_error_not_a_silent_substitute(tmp_path):
    write_day(tmp_path, "16", datetime(2023, 6, 1, 12, 0))
    with pytest.raises(RuntimeError, match="within 1 hour of 2023-06-03 12:00.*closest file is from 2023-06-01 12:00"):
        find_suvi_composites(str(tmp_path), Satellite.GOES16, datetime(2023, 6, 3, 12, 0))


def test_file_inside_tolerance_is_used(tmp_path):
    write_day(tmp_path, "16", datetime(2023, 6, 1, 12, 50))
    found = find_suvi_composites(str(tmp_path), Satellite.GOES16, datetime(2023, 6, 1, 12, 0))
    assert set(found) == set(SUVI_CHANNELS)


def test_retrieve_with_date_mismatch_does_not_download(tmp_path, monkeypatch):
    write_day(tmp_path, "19", datetime(2025, 6, 1, 12, 0))
    monkeypatch.setattr(ImageSet, "_load_suvi_composites",
                        staticmethod(lambda *args: pytest.fail("should not download SUVI data")))
    with pytest.raises(RuntimeError, match="closest file is from 2025-06-01 12:00"):
        ImageSet.retrieve(datetime(2025, 7, 1, 12, 0), local_dir=str(tmp_path))
