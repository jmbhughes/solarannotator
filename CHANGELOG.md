# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/), 

## [Unreleased]

## [1.1.1] - 2026-12-03
### Added
* Loading SUVI composites (and optionally GONG H-alpha) from a local directory instead of downloading them, from the
  "Use local data" option in File > New or the `local_data_dir` config option. Files must be within an hour of the requested time; otherwise an error names the
  closest available time. Based on work by Vicente Salinas in #17.
* A satellite picker in File > New (Auto, GOES-16, 17, 18, or 19), also from #17.

## [1.1.0] - 2026-12-03
### Added
* Satellite selection for SUVI downloads. A new `satellite` config option defaults to `"auto"`, which uses GOES-16 before
  2025-04-07 and GOES-19 afterward, and falls back to the other GOES satellites if data is missing.
* Tests for solar radius detection, thematic map I/O, satellite selection, and GUI smoke tests that run offscreen.
### Changed
* Packaging moved from `setup.py`/`requirements.txt` to `pyproject.toml`. The default configuration now ships inside
  the package and is found with `importlib.resources`.
* Requires `sunpy[map,net]`, since plain `sunpy` no longer installs what `sunpy.map` needs. Dropped unused direct
  dependencies (`lxml`, `zeep`, `drms`, `scikit-image`).
* CI tests Python 3.10 through 3.15 with current GitHub Actions versions.
* Faster launch: sunpy and goes-solar-retriever are now imported only when data is downloaded.
* A missing GONG image no longer stops a date from loading. A blank GONG channel is used and a warning is issued.
### Fixed
* Crash in solar radius detection with NumPy 2, which broke "New" with a template and File > Open. The edge
  detection now uses the radius with the largest drop instead of always the second radius.
* Crash when right-clicking the thematic map to draw a boundary with newer Matplotlib.
* GONG images failed to load with sunpy 7 and later, which removed `Helioprojective.assume_spherical_screen`.
  Now uses `SphericalScreen`, falling back to the old API on sunpy older than 6.0.
* File > Open replaced the saved annotations with a blank template.
* Network errors while downloading crashed the app instead of showing an error.
* Three-color preview clipped all channels with each channel's limits and used the whole cube for the blue maximum.

## [0.3.1]
### Fixed
* Removes interpolation from thematic map display that was causing a weird outline

## [0.3.0]
### Added
* Support for GONG
### Fixed
* Bug that did not prompt "save as" for new files

## [0.2.15]
### Fixed
* Should save thematic maps as uint8 instead of a larger float format

## [0.2.14]
### Changed
* Only has support for Matplotlib's pyqt5 backend now. 

## [0.2.13]
### Changed
* GUI has a window title of "SolarAnnotator" that gets update with the current file's time when loaded,
previously did not work when a new image was made. Now it does.

## [0.2.12]
### New
* GUI has a window title of "SolarAnnotator" that gets update with the current file's time when loaded
* Minimzie and maximize buttons

## [0.2.11]
### Changed
* GUI no longer has to stay on top of other windows

## [0.2.10]
### Fixed
* Normalization now adjusts to spread the data over the entire data range

## [0.2.9]
### Added
* Added back relabeling by left click after bug fix

### Changed
* Switched to tight layout for better space usage in annotation window

## [0.2.8]
### Removed
* Temporarily removed relabeling by left click on thematic map due to bug

## [0.2.7]
### Added
* Program prompts the user to save before exiting

### Changed
* Preview controls now have three decimals of precision for min, max, and scale
* Thematic map metadata is more complete

### Fixed
* Solar north is now up instead of down.
* Recognizes correctly when a thematic map is initialized

## [0.2.6]
### Added
* Warning box if composite data does not exist
* Scaling for single color images
* Undo of thematic map edits
* Added colored theme background for theme radio buttons
* Added prompting box for downloads
* Font color for theme radio button changes depending on darkness of theme color, e.g. white for black backgrounds

### Changed
* Resized the thematic map annotator window

## [0.2.5]
### Added
* Left click on the thematic map relabels the contiguous region
* Right click on the thematic map draws boundaries on the preview image

## [0.2.4]
First stable release. Not all features added. 

[0.3.1]: https://github.com/jmbhughes/solarannotator/releases/tag/v0.3.1
[0.3.0]: https://github.com/jmbhughes/solarannotator/releases/tag/v0.3.0
[0.2.15]: https://github.com/jmbhughes/solarannotator/releases/tag/v0.2.15
[0.2.14]: https://github.com/jmbhughes/solarannotator/releases/tag/v0.2.14
[0.2.13]: https://github.com/jmbhughes/solarannotator/releases/tag/v0.2.13
[0.2.12]: https://github.com/jmbhughes/solarannotator/releases/tag/v0.2.12
[0.2.11]: https://github.com/jmbhughes/solarannotator/releases/tag/v0.2.11
[0.2.10]: https://github.com/jmbhughes/solarannotator/releases/tag/v0.2.10      
[0.2.9]: https://github.com/jmbhughes/solarannotator/releases/tag/v0.2.9
[0.2.8]: https://github.com/jmbhughes/solarannotator/releases/tag/v0.2.8
[0.2.7]: https://github.com/jmbhughes/solarannotator/releases/tag/v0.2.7
[0.2.6]: https://github.com/jmbhughes/solarannotator/releases/tag/v0.2.6
[0.2.5]: https://github.com/jmbhughes/solarannotator/releases/tag/v0.2.5 
[0.2.4]: https://github.com/jmbhughes/solarannotator/releases/tag/v0.2.4