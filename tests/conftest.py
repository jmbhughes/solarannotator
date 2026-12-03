import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from solarannotator.io import Image, ImageSet  # noqa: E402

COPIED_195_KEYS = ['YAW_FLIP', 'ECLIPSE', 'WCSNAME', 'CTYPE1', 'CTYPE2', 'CUNIT1', 'CUNIT2',
                   'PC1_1', 'PC1_2', 'PC2_1', 'PC2_2', 'CDELT1', 'CDELT2', 'CRVAL1', 'CRVAL2',
                   'CRPIX1', 'CRPIX2', 'LONPOLE', 'CROTA', 'SOLAR_B0', 'ORIENT', 'DSUN_OBS']


def make_fake_image_set(size=1280, radius=400, seed=0):
    """Build a synthetic SUVI-like ImageSet: a bright disk of the given radius with a dim corona"""
    yy, xx = np.mgrid[:size, :size]
    r = np.hypot(xx - (size / 2 - 0.5), yy - (size / 2 - 0.5))
    rng = np.random.default_rng(seed)
    images = {}
    for scale, channel in enumerate(["94", "131", "171", "195", "284", "304", "gong"], start=1):
        data = np.where(r < radius, 1.0, 0.05 * np.exp(-(r - radius) / 30)) * scale
        data += rng.random((size, size)) * 0.01 * scale
        header = {key: 0 for key in COPIED_195_KEYS}
        header.update({"DATE-OBS": "2023-06-01T12:00:00", "DIAM_SUN": 2.0 * radius})
        images[channel] = Image(data.astype(np.float32), header)
    return ImageSet(images)


@pytest.fixture
def fake_image_set():
    return make_fake_image_set()
