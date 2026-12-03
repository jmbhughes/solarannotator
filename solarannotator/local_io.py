"""
Find SUVI composites and GONG H-alpha images in a local directory instead of downloading them.

Based on the local data support proposed by Vicente Salinas in
https://github.com/jmbhughes/solarannotator/pull/17
"""
import os
import re
from datetime import datetime, timedelta

SUVI_CHANNELS = ("94", "131", "171", "195", "284", "304")

# e.g. dr_suvi-l2-ci195_g16_s20230601T120000Z_e20230601T120400Z_v1-0-1.fits
SUVI_COMPOSITE_PATTERN = re.compile(
    r"^[a-z]+_suvi-l2-ci(?P<channel>\d{3})_g(?P<satellite>\d{2})_s(?P<start>\d{8}T\d{6})Z_e\d{8}T\d{6}Z_.*\.fits(\.gz)?$"
)

# e.g. 20230601120034Lh.fits.fz, where the letter is the GONG site
GONG_HALPHA_PATTERN = re.compile(r"^(?P<start>\d{14})[A-Z]h\.fits(\.fz|\.gz)?$")


def _satellite_number(satellite):
    """Turn a goessolarretriever Satellite, or a name like "GOES16", into the two digit number used in file names"""
    name = getattr(satellite, "name", str(satellite))
    digits = re.sub(r"\D", "", name)
    if len(digits) != 2:
        raise ValueError("Could not determine the GOES satellite number from {}".format(satellite))
    return digits


def _mirror_directories(directory, satellite_number, channel, date):
    """
    Directories where NOAA's archive layout would put the files, for example
    <directory>/goes16/l2/data/suvi-l2-ci195/2023/06/01/
    """
    for day in (date - timedelta(days=1), date, date + timedelta(days=1)):
        yield os.path.join(directory, "goes{}".format(satellite_number), "l2", "data",
                           "suvi-l2-ci{}".format(channel.zfill(3)), day.strftime("%Y/%m/%d"))


def _walk_files(directory):
    for root, _, files in os.walk(directory):
        for name in files:
            yield root, name


def _list_files(directories):
    for directory in directories:
        if os.path.isdir(directory):
            for name in os.listdir(directory):
                yield directory, name


def _nearest(matches, date):
    """Pick the (path, time) pair closest to date"""
    if not matches:
        return None
    return min(matches, key=lambda match: abs(match[1] - date))[0]


def find_suvi_composites(directory, satellite, date):
    """
    Find the SUVI composite nearest to a date for each channel in a local directory.
    Files can follow NOAA's archive layout (goes16/l2/data/suvi-l2-ci195/YYYY/MM/DD/) or sit anywhere below
    the directory. Files whose names are not SUVI composites are ignored.
    :param directory: directory to search
    :param satellite: goessolarretriever Satellite or a name like "GOES16"
    :param date: datetime of the observation
    :return: dictionary mapping channel ("94", "131", ...) to a file path
    :raises RuntimeError: if any channel has no matching file
    """
    if not os.path.isdir(directory):
        raise RuntimeError("Local data directory {} does not exist".format(directory))
    date = date.replace(tzinfo=None)
    satellite_number = _satellite_number(satellite)

    def search(entries, channel):
        matches = []
        for root, name in entries:
            match = SUVI_COMPOSITE_PATTERN.match(name)
            if match and match["satellite"] == satellite_number and match["channel"].lstrip("0") == channel:
                matches.append((os.path.join(root, name), datetime.strptime(match["start"], "%Y%m%dT%H%M%S")))
        return _nearest(matches, date)

    found, missing = {}, []
    for channel in SUVI_CHANNELS:
        path = search(_list_files(_mirror_directories(directory, satellite_number, channel, date)), channel)
        if path is None:
            path = search(_walk_files(directory), channel)
        if path is None:
            missing.append(channel)
        else:
            found[channel] = path

    if missing:
        raise RuntimeError("No GOES-{} SUVI composites for channel(s) {} in {}".format(
            satellite_number, ", ".join(missing), directory))
    return found


def find_gong_image(directory, date, tolerance=timedelta(hours=1)):
    """
    Find the GONG H-alpha image nearest to a date anywhere below a local directory
    :param directory: directory to search
    :param date: datetime of the observation
    :param tolerance: largest allowed time difference
    :return: path to the file, or None if there is none within the tolerance
    """
    date = date.replace(tzinfo=None)
    matches = []
    for root, name in _walk_files(directory):
        match = GONG_HALPHA_PATTERN.match(name)
        if match:
            start = datetime.strptime(match["start"], "%Y%m%d%H%M%S")
            if abs(start - date) <= tolerance:
                matches.append((os.path.join(root, name), start))
    return _nearest(matches, date)
