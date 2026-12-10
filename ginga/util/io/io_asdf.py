# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
"""
Module wrapper for loading ASDF files.

.. note:: The API for this module is currently unstable
          and may change in a future release.

"""
import io

import numpy as np

try:
    import asdf  # noqa
    have_asdf = True
except ImportError:
    have_asdf = False

from ginga import AstroImage
from ginga.util import iohelper, wcsmod
from ginga.util.io import io_base
# need this specific WCS for ASDF loads
from ginga.util.wcsmod import wcs_astropy   # noqa

__all__ = ['have_asdf', 'load_file', 'load_asdf', 'load_from_asdf',
           'ASDFFileHandler']


def load_from_asdf(asdf_obj, data_key='data', wcs_key='wcs', header_key='meta'):
    """
    Load from an ASDF object.  This method is primarily used internally
    to extract the correct parts of an ASDF file to reconstruct an image
    with WCS and metadata.

    Parameters
    ----------
    asdf_obj : obj
        ASDF or ASDF-in-FITS object.

    data_key, wcs_key, header_key : str
        Key values to specify where to find data, WCS, and header
        in ASDF.

    Returns
    -------
    data : ndarray or `None`
        Image data, if found.

    wcs : obj or `None`
        GWCS object or models, if found.

    ahdr : dict
        Header containing metadata.

    """
    if 'roman' in asdf_obj.keys():
        # files from the Roman Space Telescope have everything under this
        asdf_obj = asdf_obj['roman']

    asdf_keys = asdf_obj.keys()

    if header_key in asdf_keys:
        ahdr = asdf_obj[header_key]
    else:
        ahdr = {}

    if wcs_key in asdf_keys:
        wcs = asdf_obj[wcs_key]
    elif wcs_key in ahdr:
        wcs = ahdr[wcs_key]
    else:
        wcs = None

    # TODO: What about non-image ASDF data, such as table?
    if data_key in asdf_keys:
        data = np.asarray(asdf_obj[data_key])
    # TODO: This hack is so earlier test files would still
    # load, but we need to make customization easier so
    # we can remove this hack.
    elif 'sci' in asdf_keys:
        data = np.asarray(asdf_obj['sci'])
    else:
        data = None

    return data, wcs, ahdr


def _detach_wcs(wcs):
    """Make a copy of a WCS from an open ASDF file that can be used after
    the file is closed.

    Arrays in the file (e.g. a table of distortions) are normally not read
    until they are used.  This reads only those that are part of the WCS.
    """
    buf = io.BytesIO()
    asdf.AsdfFile(dict(wcs=wcs)).write_to(buf)
    buf.seek(0)
    with asdf.open(buf, lazy_load=False) as asdf_f:
        return asdf_f['wcs']


def load_asdf(asdf_obj, idx=None, logger=None):
    """
    Load data from an open ASDF object.

    Parameters
    ----------
    asdf_obj : obj
        ASDF or ASDF-in-FITS object.

    idx : None
        Currently unused. Reserved for future use to identify specific
        data set of an ASDF object containing the data of interest.

    logger : python logging object
        Currently unused. Reserved for future use in logging

    Returns
    -------
    data : ndarray or `None`
        Image data, if found.

    wcs : obj or `None`
        GWCS object or models, if found.

    ahdr : dict
        Header containing metadata.

    """
    # TODO: support other types, like AstroTable, if ASDF can contain them
    data_obj = AstroImage.AstroImage(logger=logger)

    # TODO: idx may contain info about what part of the file to load
    #  e.g. should we pass as 'data_key' parameter?
    data, wcs, ahdr = load_from_asdf(asdf_obj)

    if wcs is not None and not (hasattr(wcs, 'low_level_wcs') or
                                hasattr(wcs, 'pixel_to_world_values')):
        # <-- asdf didn't know how to make the WCS object
        data_obj.logger.warning("Can't use the WCS in the ASDF data: you may "
                                "need to install 'gwcs' or other packages")
        wcs = None

    if wcs is not None and have_asdf and isinstance(asdf_obj, asdf.AsdfFile):
        try:
            wcs = _detach_wcs(wcs)
        except Exception as e:
            data_obj.logger.warning("Couldn't copy the WCS in the ASDF data; "
                                    "it may not work: {}".format(e))

    data_obj.setup_data(data, naxispath=None)

    wcsinfo = wcsmod.get_wcs_class('astropy')
    data_obj.wcs = wcsinfo.wrapper_class(logger=logger)
    data_obj.wcs.wcs = wcs

    if hasattr(wcs, 'output_frame'):
        # <-- GWCS (the frame can be just a name)
        frame = wcs.output_frame
        data_obj.wcs.coordsys = getattr(frame, 'name', frame)
    elif hasattr(wcs, 'to_header'):
        # <-- FITS WCS
        data_obj.wcs.coordsys = wcsmod.common.get_coord_system_name(
            wcs.to_header(relax=True))

    return data_obj


def load_file(filepath, idx=None, logger=None, **kwargs):
    """
    Load an object from an ASDF file.
    See :func:`ginga.util.loader` for more info.

    """
    # see ginga.util.loader module
    opener = ASDFFileHandler(logger)
    data_obj = opener.load_file(filepath, idx=idx, **kwargs)

    return data_obj


class ASDFFileHandler(io_base.BaseIOHandler):
    """For loading ASDF data files.
    """
    name = 'asdf'
    mimetypes = ['image/asdf']

    @classmethod
    def check_availability(cls):
        if not have_asdf:
            raise ValueError("Install 'asdf' to use this opener")

    def __init__(self, logger):
        super(ASDFFileHandler, self).__init__(logger)

        self._path = None

    def load_asdf(self, asdf_f, idx=None, **kwargs):

        data_obj = load_asdf(asdf_f, idx=idx, logger=self.logger)

        # set important metadata
        # TODO: is it possible to set the name without a filename?
        data_obj.set(idx=idx)
        data_obj.io = self

        return data_obj

    def load_asdf_hdu_in_fits(self, fits_f, hdu, **kwargs):
        """*** This is a special method that should only be called from
        WITHIN io_fits.py to open up ASDF-embedded-in-FITS ***
        """

        # Handle ASDF embedded in FITS (see load_hdu() in io_fits.py)
        # TODO: Populate EXTNAME, EXTVER, NAXISn in ASDF meta
        #   from HDU?
        # TODO: How to read from all the different ASDF layouts?
        # TODO: Cache the ASDF object?

        # (asdf itself no longer supports this, since v3.0)
        try:
            from stdatamodels import asdf_in_fits
        except ImportError:
            raise ValueError("Install 'stdatamodels' to load ASDF data "
                             "embedded in a FITS file")

        # TODO: hdu is ignored for now, but presumably this loader might
        # eventually want to check it
        with asdf_in_fits.open(fits_f) as asdf_f:
            data_obj = self.load_asdf(asdf_f, logger=self.logger, **kwargs)

        # metadata will be hopefully be set back in io_fits
        return data_obj

    def load_file(self, filepath, idx=None, **kwargs):

        with asdf.open(filepath) as asdf_f:
            data_obj = load_asdf(asdf_f, idx=idx, logger=self.logger)

        # set important metadata
        name = iohelper.name_image_from_path(filepath, idx=None)
        data_obj.set(path=filepath, name=name, idx=idx,
                     image_loader=load_file)
        data_obj.io = self

        return data_obj

    def open_file(self, filepath, **kwargs):
        # TODO: this should open the ASDF file and make a full inventory
        # of what is available to load
        self._path = filepath
        return self

    def close(self):
        # TODO: this should close the ASDF file
        self._path = None

    def __len__(self):
        return 1

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    def load_idx(self, idx, **kwargs):
        if self._path is None:
            raise ValueError("Please call open_file() first!")

        return self.load_file(self._path, idx=idx, **kwargs)

    def load_idx_cont(self, idx_spec, loader_cont_fn, **kwargs):

        data_obj = self.load_idx(None, **kwargs)

        # call continuation function
        loader_cont_fn(data_obj)
