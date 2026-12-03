"""Smoke tests that drive the GUI offscreen with synthetic data instead of downloads"""
from urllib.error import URLError

import numpy as np
import pytest
from matplotlib.backend_bases import MouseEvent

pytest.importorskip("pytestqt")

import solarannotator.gui as gui  # noqa: E402
from solarannotator.io import ImageSet, ThematicMap  # noqa: E402
from solarannotator.main import default_config_path  # noqa: E402


@pytest.fixture
def window(qtbot, monkeypatch, fake_image_set):
    monkeypatch.setattr(ImageSet, "retrieve", staticmethod(lambda date, satellite="auto", local_dir=None: fake_image_set))
    monkeypatch.setattr(gui.QMessageBox, "information", lambda *args, **kwargs: gui.QMessageBox.Ok)
    monkeypatch.setattr(gui.QMessageBox, "critical", lambda *args, **kwargs: gui.QMessageBox.Close)
    w = gui.ApplicationWindow(default_config_path())
    # closing the window normally asks to save and calls sys.exit, which would block or kill the test run
    monkeypatch.setattr(w, "exit", lambda: None)
    qtbot.addWidget(w)
    w.resize(1200, 800)
    w.show()
    return w


def click(annotator, x, y, button):
    ax = annotator.axs[1]
    disp_x, disp_y = ax.transData.transform((x, y))
    annotator.onclick(MouseEvent("button_press_event", annotator.fig.canvas, disp_x, disp_y, button=button))


def new_map(window, template=True):
    window.new_file()
    window.new_file_popup.template_option.setChecked(template)
    window.new_file_popup.onSubmit()


def test_new_file_with_template(window):
    new_map(window, template=True)
    labels = set(np.unique(window.annotator.thmap_data))
    assert labels == {1, 7, 8}  # outer space, quiet sun, limb
    assert window.initialized


def test_annotate_relabel_boundary_undo(window):
    new_map(window, template=False)
    annotator = window.annotator

    annotator.current_theme_index = 4
    annotator.onlasso([(600, 600), (700, 600), (700, 700), (600, 700)])
    assert annotator.thmap_data[650, 650] == 4

    annotator.current_theme_index = 6
    click(annotator, 650, 650, button=1)
    assert annotator.thmap_data[650, 650] == 6

    click(annotator, 650, 650, button=3)
    assert len(annotator.region_patches) == 1
    annotator.clearBoundaries()
    assert annotator.region_patches == []

    annotator.undo_action()
    assert annotator.thmap_data[650, 650] == 4


def test_previews(window):
    new_map(window)
    window.controls.onSingleColorChange()
    assert np.nanmax(window.annotator.preview_data) == pytest.approx(1)

    window.controls.tabs.setCurrentIndex(1)
    window.controls.onThreeColorChange()
    preview = window.annotator.preview_data
    assert preview.shape == (1280, 1280, 3)
    for index in range(3):
        assert np.nanmin(preview[:, :, index]) == pytest.approx(0)
        assert np.nanmax(preview[:, :, index]) == pytest.approx(1)


def test_open_keeps_saved_annotations(window, tmp_path, monkeypatch):
    saved = np.full((1280, 1280), 4, dtype=np.uint8)
    path = tmp_path / "saved.fits"
    ThematicMap(saved, {"DATE-OBS": "2023-06-01T12:00:00"}, window.config.solar_class_name).save(path)
    monkeypatch.setattr(gui.QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(path), ""))

    window.file_open()
    np.testing.assert_array_equal(window.annotator.thmap_data, saved)
    assert window.initialized


def test_download_failure_shows_error_instead_of_crashing(window, monkeypatch):
    def offline(date, satellite="auto", local_dir=None):
        raise URLError("offline")

    errors = []
    monkeypatch.setattr(ImageSet, "retrieve", staticmethod(offline))
    monkeypatch.setattr(gui.QMessageBox, "critical", lambda *args, **kwargs: errors.append(args))
    new_map(window)
    assert errors
    assert not window.initialized


def test_new_file_passes_satellite_and_local_dir(window, monkeypatch, fake_image_set, tmp_path):
    calls = []

    def record(date, satellite="auto", local_dir=None):
        calls.append((satellite, local_dir))
        return fake_image_set

    monkeypatch.setattr(ImageSet, "retrieve", staticmethod(record))
    window.new_file()
    popup = window.new_file_popup
    assert popup.satellite_combo.currentData() == "auto"
    assert not popup.local_dir_edit.isEnabled()
    assert popup.local_hint.isHidden()

    popup.satellite_combo.setCurrentIndex(popup.satellite_combo.findData("GOES18"))
    popup.local_option.setChecked(True)
    assert popup.local_dir_edit.isEnabled()
    assert not popup.local_hint.isHidden()
    popup.local_dir_edit.setText(str(tmp_path))
    popup.onSubmit()
    assert calls == [("GOES18", str(tmp_path))]
    assert window.initialized

    # File > Open reuses the data source chosen in File > New
    path = tmp_path / "saved.fits"
    ThematicMap(np.zeros((1280, 1280), dtype=np.uint8), {"DATE-OBS": "2023-06-01T12:00:00"},
                window.config.solar_class_name).save(path)
    monkeypatch.setattr(gui.QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(path), ""))
    window.file_open()
    assert calls[-1] == ("GOES18", str(tmp_path))


def test_new_file_without_choosing_satellite_uses_default(window, monkeypatch, fake_image_set):
    calls = []

    def record(date, satellite="auto", local_dir=None):
        calls.append((satellite, local_dir))
        return fake_image_set

    monkeypatch.setattr(ImageSet, "retrieve", staticmethod(record))
    window.new_file()
    window.new_file_popup.local_option.setChecked(True)  # checked but left blank, so it downloads
    window.new_file_popup.onSubmit()
    assert calls == [("auto", None)]
