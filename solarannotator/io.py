from astropy.io import fits
import numpy as np
from collections import namedtuple
import tempfile
import os
import warnings
from dateutil.parser import parse as parse_date_str
from datetime import datetime, timedelta

from .local_io import find_gong_image, find_suvi_composites

# sunpy, goessolarretriever, and their dependencies take several seconds to import, so they are imported
# inside the functions that download data instead of here. That keeps the GUI quick to launch.

Image = namedtuple('Image', 'data header')


def _read_image_hdu(path):
    """
    Read the first HDU that holds image data, which is extension 1 for compressed files and 0 otherwise
    :param path: FITS file path
    :return: data and header
    """
    with fits.open(path) as hdul:
        for hdu in hdul:
            if hdu.data is not None:
                return hdu.data.copy(), hdu.header.copy()
    raise RuntimeError("{} has no image data".format(path))


def _spherical_screen(center):
    """
    Treat off-disk coordinates as lying on a spherical screen centered on `center` while reprojecting.
    sunpy 6.0 replaced Helioprojective.assume_spherical_screen with SphericalScreen and later removed the old name.
    """
    try:
        from sunpy.coordinates import SphericalScreen
    except ImportError:  # sunpy < 6.0
        from sunpy.coordinates import Helioprojective
        return Helioprojective.assume_spherical_screen(center, only_off_disk=True)
    return SphericalScreen(center, only_off_disk=True)


# GOES-19 replaced GOES-16 as the operational GOES-East satellite on 2025-04-07.
GOES_EAST_SWITCH_DATE = datetime(2025, 4, 7)


def satellite_candidates(date, satellite="auto"):
    """
    Determine which GOES satellites to try, in order, for SUVI composites at a given date
    :param date: datetime of the observation
    :param satellite: "auto" to choose based on the date, or a name like "GOES16", "GOES18", "GOES19"
    :return: list of Satellite enums to try in order
    """
    from goessolarretriever import Satellite

    if satellite is not None and str(satellite).lower() != "auto":
        try:
            return [Satellite[str(satellite).upper().replace("-", "")]]
        except KeyError:
            raise ValueError("Unknown satellite {}. Options are 'auto' or one of {}".format(
                satellite, [s.name for s in Satellite]))
    if date.replace(tzinfo=None) >= GOES_EAST_SWITCH_DATE:
        return [Satellite.GOES19, Satellite.GOES18, Satellite.GOES16]
    return [Satellite.GOES16, Satellite.GOES18, Satellite.GOES19]


class ImageSet:
    def __init__(self, mapping):
        super().__init__()
        self.images = mapping

    @staticmethod
    def retrieve(date, satellite="auto", local_dir=None):
        """
        Get SUVI composites and a GONG H-alpha image nearest to the date
        :param date: datetime to retrieve
        :param satellite: "auto" or a specific GOES satellite name, e.g. "GOES19"
        :param local_dir: if given, read SUVI composites from this directory instead of downloading them. A GONG
            image in the directory is used when there is one; otherwise GONG is downloaded.
        :return: ImageSet
        """
        errors = []
        for candidate in satellite_candidates(date, satellite):
            try:
                if local_dir:
                    full_set = ImageSet._load_local_suvi_composites(local_dir, date, candidate)
                else:
                    full_set = ImageSet._load_suvi_composites(date, candidate)
                break
            except RuntimeError as e:
                errors.append("{}: {}".format(candidate.name, e))
        else:
            raise RuntimeError("SUVI composites not found. " + " ".join(errors))

        try:
            gong_path = find_gong_image(local_dir, date) if local_dir else None
            if gong_path is not None:
                full_set['gong'] = ImageSet._reproject_gong_image(*_read_image_hdu(gong_path), full_set['195'])
            else:
                full_set['gong'] = ImageSet._load_gong_image(date, full_set['195'])
        except Exception as e:  # GONG is supplementary, so fall back to a blank image instead of failing
            warnings.warn("Could not load GONG image, using a blank image instead: {}".format(e))
            full_set['gong'] = Image(np.zeros_like(full_set['195'].data), {})
        return ImageSet(full_set)

    @staticmethod
    def _load_local_suvi_composites(directory, date, satellite):
        """
        Read the SUVI composites nearest to the date from a local directory
        :param directory: directory to search, see local_io.find_suvi_composites for the layouts it understands
        :param date: datetime of the observation
        :param satellite: goessolarretriever Satellite
        :return: dictionary mapping channel to Image
        """
        composites = {}
        for channel, path in find_suvi_composites(directory, satellite, date).items():
            composites[channel] = Image(*_read_image_hdu(path))
        return composites

    @staticmethod
    def _load_gong_image(date, suvi_195_image):
        import astropy.units as u
        from sunpy.net import Fido, attrs as a

        # Find an image and download it
        results = Fido.search(a.Time(date - timedelta(hours=1), date + timedelta(hours=1)),
                              a.Wavelength(6563 * u.Angstrom), a.Source("GONG"))
        if len(results) == 0 or len(results[0]) == 0:
            raise RuntimeError("No GONG H-alpha image found near {}".format(date))
        selection = results[0][len(results[0]) // 2]  # only download the middle image
        downloads = Fido.fetch(selection)
        with fits.open(downloads[0]) as hdul:
            gong_data = hdul[1].data
            gong_head = hdul[1].header

        return ImageSet._reproject_gong_image(gong_data, gong_head, suvi_195_image)

    @staticmethod
    def _reproject_gong_image(gong_data, gong_head, suvi_195_image):
        """
        Reproject a GONG H-alpha image onto the SUVI 195 image's pixel grid
        :param gong_data: GONG H-alpha image data
        :param gong_head: GONG H-alpha FITS header
        :param suvi_195_image: SUVI 195 Image whose header defines the output grid
        :return: Image of the reprojected GONG data
        """
        import sunpy.map

        gong_head = gong_head.copy()
        # update the header to actually load in a SunPy map
        gong_head['CTYPE1'] = "HPLN-TAN"
        gong_head['CTYPE2'] = "HPLT-TAN"
        gong_head['CUNIT1'] = "arcsec"
        gong_head['CUNIT2'] = "arcsec"
        # number below from SunPy discussions: https://github.com/sunpy/sunpy/issues/6656#issuecomment-1344413011
        gong_head['CDELT1'] = 1.082371820584223
        gong_head['CDELT2'] = 1.082371820584223

        # Load as a map
        gong_map = sunpy.map.Map(gong_data, gong_head)
        suvi_map = sunpy.map.Map(suvi_195_image.data, suvi_195_image.header)

        with _spherical_screen(suvi_map.observer_coordinate):
            out = gong_map.reproject_to(suvi_195_image.header)

        return Image(out.data, dict(out.meta))

    @staticmethod
    def _load_suvi_composites(date, satellite=None):
        from goessolarretriever import Product, Retriever, Satellite

        if satellite is None:
            satellite = Satellite.GOES16
        products = {"94": Product.suvi_l2_ci094,
                    "131": Product.suvi_l2_ci131,
                    "171": Product.suvi_l2_ci171,
                    "195": Product.suvi_l2_ci195,
                    "284": Product.suvi_l2_ci284,
                    "304": Product.suvi_l2_ci304}
        composites = {}
        r = Retriever()
        for wavelength, product in products.items():
            fn = r.retrieve_nearest(satellite, product, date, tempfile.gettempdir())
            with fits.open(fn) as hdus:
                data = hdus[1].data
                header = hdus[1].header
                composites[wavelength] = Image(data, header)
            os.remove(fn)
        return composites

    @staticmethod
    def create_empty():
        mapping = {"94": Image(np.zeros((1280, 1280)), {}),
                   '131': Image(np.zeros((1280, 1280)), {}),
                   '171': Image(np.zeros((1280, 1280)), {}),
                   '195': Image(np.zeros((1280, 1280)), {}),
                   '284': Image(np.zeros((1280, 1280)), {}),
                   '304': Image(np.zeros((1280, 1280)), {}),
                   'gong': Image(np.zeros((1280, 1280)), {})}
        return ImageSet(mapping)

    def __getitem__(self, key):
        return self.images[key]

    def channels(self):
        return list(self.images.keys())

    def get_solar_radius(self, channel="304", refine=True):
        """
        Gets the solar radius from the header of the specified channel
        :param channel: channel to get radius from
        :param refine: whether to refine the metadata radius to better approximate the edge
        :return: solar radius specified in the header
        """

        # Return the solar radius
        if channel not in self.channels():
            raise RuntimeError("Channel requested must be one of {}".format(self.channels()))
        try:
            solar_radius = self.images[channel].header['DIAM_SUN'] / 2
            if refine:
                composite_img = self.images[channel].data
                # Determine image size
                image_size = np.shape(composite_img)[0]
                # Find center and radial mesh grid
                center = (image_size / 2) - 0.5
                xm, ym = np.meshgrid(np.linspace(0, image_size - 1, num=image_size),
                                     np.linspace(0, image_size - 1, num=image_size))
                xm_c = xm - center
                ym_c = ym - center
                rads = np.sqrt(xm_c ** 2 + ym_c ** 2)
                # Iterate through radii within a range past the solar radius
                accuracy = 15
                rad_iterate = np.linspace(solar_radius, solar_radius + 50, num=accuracy)
                img_avgs = []
                for rad in rad_iterate:
                    # Create a temporary solar image corresponding to the layer
                    solar_layer = np.zeros((image_size, image_size))
                    # Find indices in mask of the layer
                    indx_layer = np.where(rad >= rads)
                    # Set temporary image corresponding to indices to solar image values
                    solar_layer[indx_layer] = composite_img[indx_layer]
                    # Appends average to image averages
                    img_avgs.append(np.mean(solar_layer))
                # Find "drop off" where mask causes average image brightness to drop
                diff_avgs = np.asarray(img_avgs[0:accuracy - 1]) - np.asarray(img_avgs[1:accuracy])
                # Return the radius that best represents the edge of the sun
                solar_radius = rad_iterate[np.argmax(diff_avgs) + 1]
        except KeyError:
            raise RuntimeError("Header does not include the solar diameter or radius")
        else:
            return solar_radius


class ThematicMap:
    def __init__(self, data, metadata, theme_mapping):
        """
        A representation of a thematic map
        :param data: the image of numbers for the labelling
        :param metadata: dictionary of header information
        :param theme_mapping: dictionary of theme indices to theme names, the second hdu info
        """
        self.data = data
        self.metadata = metadata
        self.date_obs = parse_date_str(self.metadata['DATE-OBS'])
        self.theme_mapping = theme_mapping

    @staticmethod
    def load(path):
        """
        Load a thematic map
        :param path: path to the file
        :return: ThematicMap object that was loaded
        """
        with fits.open(path) as hdulist:
            data = hdulist[0].data
            metadata = dict(hdulist[0].header)
            theme_mapping = dict(hdulist[1].data)
            if 0 in theme_mapping:
                del theme_mapping[0]
        return ThematicMap(data, metadata, theme_mapping)

    def complies_with_mapping(self, other_theme_mapping):
        """
        Checks that the theme mappings match, i.e. they have identical entries
        :param other_theme_mapping: a dictionary of another theme_mapping, e.g. {1: 'outer_space'}
        :return: true or false depending on the matching
        """
        for theme_i, theme_name in self.theme_mapping.items():
            if theme_i not in other_theme_mapping:
                return False
            if other_theme_mapping[theme_i] != self.theme_mapping[theme_i]:
                return False

        for theme_i, theme_name in other_theme_mapping.items():
            if theme_i not in self.theme_mapping:
                return False
            if other_theme_mapping[theme_i] != self.theme_mapping[theme_i]:
                return False
        return True

    def save(self, path):
        """
        Write out a thematic map FITS
        :param path: where to save thematic maps fits file
        :return:
        """
        pri_hdu = fits.PrimaryHDU(data=self.data.astype(np.uint8))
        for k, v in self.metadata.items():
            if k != 'COMMENT':
                pri_hdu.header[k] = v

        map_val = []
        map_label = []
        for key, value in sorted(self.theme_mapping.items(), key=lambda k_v: (k_v[0], k_v[1])):
            map_label.append(value)
            map_val.append(key)
        c1 = fits.Column(name="Thematic Map Value", format="B", array=np.array(map_val))
        c2 = fits.Column(name="Feature Name", format="22A", array=np.array(map_label))
        bintbl_hdr = fits.Header([("XTENSION", "BINTABLE")])
        sec_hdu = fits.BinTableHDU.from_columns([c1, c2], header=bintbl_hdr)
        hdu = fits.HDUList([pri_hdu, sec_hdu])
        hdu.writeto(path, overwrite=True, checksum=True)

    def copy_195_metadata(self, image_set):
        keys_to_copy = ['YAW_FLIP', 'ECLIPSE', 'WCSNAME', 'CTYPE1', 'CTYPE2', 'CUNIT1', 'CUNIT2',
                        'PC1_1', 'PC1_2', 'PC2_1', 'PC2_2', 'CDELT1', 'CDELT2', 'CRVAL1', 'CRVAL2',
                        'CRPIX1', 'CRPIX2', 'DIAM_SUN', 'LONPOLE', 'CROTA', 'SOLAR_B0', 'ORIENT', 'DSUN_OBS']
        if image_set.images['195'].header != {}:
            for key in keys_to_copy:
                self.metadata[key] = image_set.images['195'].header[key]
