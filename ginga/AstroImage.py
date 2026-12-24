#
# AstroImage.py -- Abstraction of an astronomical data image.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
from collections import OrderedDict

import numpy as np

from ginga import trcalc
from ginga.util import wcs, wcsmod
from ginga.BaseImage import BaseImage, ImageError, Header


class AstroHeader(Header):
    pass


class AstroImage(BaseImage):
    """
    Abstraction of an astronomical data (image).

    NOTE: this module is NOT thread-safe!
    """
    # class variables for WCS and IO can be set
    wcsClass = None
    ioClass = None

    @classmethod
    def set_wcsClass(cls, klass):
        cls.wcsClass = klass

    @classmethod
    def set_ioClass(cls, klass):
        cls.ioClass = klass

    def __init__(self, data_np=None, metadata=None, logger=None,
                 name=None, wcsclass=None, ioclass=None, **kwargs):

        BaseImage.__init__(self, data_np=data_np, metadata=metadata,
                           logger=logger, name=name)

        # wcsclass specifies a pluggable WCS module
        if wcsclass is None:
            if self.wcsClass is None:
                wcsclass = wcsmod.WCS
            else:
                wcsclass = self.wcsClass
        self.wcs = wcsclass(self.logger)

        # ioclass specifies a pluggable IO module
        if ioclass is None:
            if self.ioClass is None:
                from ginga.util.io import io_fits
                ioclass = io_fits.fitsLoaderClass
            else:
                ioclass = self.ioClass

        self.io = ioclass(self.logger)

        if metadata is not None:
            header = self.get_header()
            self.wcs.load_header(header)

        # For navigating multidimensional data
        self.naxispath = []
        self.revnaxis = []
        self._md_data = None

    def setup_data(self, data, naxispath=None):
        # initialize data attribute to something reasonable
        if data is None:
            data = np.zeros((0, 0))
        elif 0 in data.shape:
            data = np.zeros((0, 0))

        # this is a handle to the full data array
        self._md_data = data
        self.axisdim = data.shape

        # this will get reset in set_naxispath() if array is
        # multidimensional
        self._data = self._md_data

        if naxispath is None:
            naxispath = []

        # Set naxispath to drill down to first 2D data slice
        if len(naxispath) == 0:
            naxispath = ([0] * (len(data.shape) - 2))

        self.set_naxispath(naxispath)

    def load_hdu(self, hdu, fobj=None, naxispath=None,
                 **kwargs):
        """NOTE: hdu type must be compatible with ioclass set in this
        AstroImage; for example:
        - astropy loaded HDU with AstropyFitsFileHandler, or
        - fitsio loaded HDU with FitsioFileHandler
        """

        if self.io is None:
            raise ImageError("No IO loader defined")

        self.io.load_hdu(hdu, dstobj=self, fobj=fobj, naxispath=naxispath,
                         **kwargs)

    def load_nddata(self, ndd, naxispath=None):
        """Load from an astropy.nddata.NDData object.
        """
        self.clear_metadata()

        # Make a header based on any NDData metadata
        ahdr = self.get_header()
        ahdr.update(ndd.meta)

        self.setup_data(ndd.data, naxispath=naxispath)

        if ndd.wcs is None:
            # no wcs in ndd obj--let's try to make one from the header
            self.wcs = wcsmod.WCS(logger=self.logger)
            self.wcs.load_header(ahdr)
        else:
            # already have a valid wcs in the ndd object
            # we assume it needs an astropy compatible wcs
            wcsinfo = wcsmod.get_wcs_class('astropy')
            self.wcs = wcsinfo.wrapper_class(logger=self.logger)
            self.wcs.load_nddata(ndd)

    def load_file(self, filespec, **kwargs):

        if self.io is None:
            raise ImageError("No IO loader defined")

        self.io.load_file(filespec, dstobj=self, **kwargs)

    def load_data(self, data_np, naxispath=None, metadata=None):

        self.clear_metadata()

        self.setup_data(data_np, naxispath=naxispath)

        if metadata is not None:
            self.update_metadata(metadata)

    def load_buffer(self, buf, dims, dtype, byteswap=False,
                    naxispath=None, metadata=None):
        data = np.frombuffer(buf, dtype=dtype)
        if byteswap:
            data.byteswap(True)
        data = data.reshape(dims)

        self.load_data(data, naxispath=naxispath, metadata=metadata)

    def get_mddata(self):
        return self._md_data

    def set_naxispath(self, naxispath):
        """Choose a slice out of multidimensional data.
        """
        revnaxis = list(naxispath)
        revnaxis.reverse()

        # construct slice view and extract it
        ndim = min(self.ndim, 2)
        view = tuple(revnaxis + [slice(None)] * ndim)
        data = self.get_mddata()[view]

        if len(data.shape) not in (1, 2):
            raise ImageError(
                "naxispath does not lead to a 1D or 2D slice: {}".format(naxispath))

        self.naxispath = naxispath
        self.revnaxis = revnaxis

        self.set_data(data)

    def set_wcs(self, wcs):
        self.wcs = wcs

    def set_io(self, io):
        self.io = io

    def get_data_size(self):
        return self.get_size()

    def get_header(self, create=True, include_primary_header=None):
        # By convention, the fits header is stored in a dictionary
        # under the metadata keyword 'header'
        if 'header' not in self:
            if not create:
                # TODO: change to ValueError("No header found")
                raise KeyError('header')

            hdr = AstroHeader()
            self.set(header=hdr)
        else:
            hdr = self['header']

        if include_primary_header is None:
            include_primary_header = self.get('inherit_primary_header', False)

        # If it was saved during loading, by convention, the primary fits
        # header is stored in a dictionary under the keyword 'primary_header'
        if include_primary_header and self.has_primary_header():
            # Inherit PRIMARY header for display but keep metadata intact
            displayhdr = AstroHeader()
            displayhdr.merge(hdr)
            primary_hdr = self['primary_header']
            displayhdr.merge(primary_hdr, override_keywords=False)
        else:
            # Normal, separate header
            displayhdr = hdr

        return displayhdr

    def get_keyword(self, kwd, *args):
        """Get an item from the fits header, if any."""
        try:
            kwds = self.get_header()
            return kwds[kwd]
        except KeyError:
            # return a default if there is one
            if len(args) > 0:
                return args[0]
            raise KeyError(kwd)

    def get_keywords_list(self, *args):
        return list(map(self.get_keyword, args))

    def set_keyword(self, kwd, value, create=True):
        kwds = self.get_header(create=create)
        kwd = kwd.upper()
        if not create:
            prev = kwds[kwd]  # this raises KeyError if kwd is not present
        kwds[kwd] = value

    def update_keywords(self, key_dict):
        hdr = self.get_header()
        # Upcase all keywords
        for kwd, val in key_dict.items():
            hdr[kwd.upper()] = val

        # Try to make a wcs object on the header
        if hasattr(self, 'wcs') and self.wcs is not None:
            self.wcs.load_header(hdr)

    def set_keywords(self, **kwds):
        """Set an item in the fits header, if any."""
        return self.update_keywords(kwds)

    def update_metadata(self, key_dict):
        self.update(key_dict)

        # refresh the WCS
        if hasattr(self, 'wcs') and self.wcs is not None:
            header = self.get_header()
            self.wcs.load_header(header)

    def has_primary_header(self):
        primary_hdr = self.get('primary_header', None)
        return isinstance(primary_hdr, AstroHeader)

    def clear_all(self):
        # clear metadata and data
        super(AstroImage, self).clear_all()

        # unreference full data array
        self._md_data = self._data

    def transfer(self, other, astype=None):
        data = self._get_data()
        other.set_data(trcalc.copy_array(data), astype=astype)
        other.update_metadata(self.metadata)

    def copy(self, astype=None):
        data = self._get_data()
        other = AstroImage(data, logger=self.logger)
        self.transfer(other, astype=astype)
        return other

    def as_nddata(self, nddata_class=None):
        "Return a version of ourself as an astropy.nddata.NDData object"
        if nddata_class is None:
            from astropy.nddata import NDData
            nddata_class = NDData

        # transfer header, preserving ordering
        ahdr = self.get_header()
        header = OrderedDict(ahdr.items())
        data = self.get_mddata()

        wcs = None
        if hasattr(self, 'wcs') and self.wcs is not None:
            # for now, assume self.wcs wraps an astropy wcs object
            wcs = self.wcs.wcs

        ndd = nddata_class(data, wcs=wcs, meta=header)
        return ndd

    def as_hdu(self):
        "Return a version of ourself as an astropy.io.fits.PrimaryHDU object"
        from astropy.io import fits

        # transfer header, preserving ordering
        ahdr = self.get_header()
        header = fits.Header(ahdr.items())
        data = self.get_mddata()
        if trcalc.get_namespace(data) is not None:
            # astropy can write dask and zarr arrays, but not others
            data = trcalc.to_numpy(data)

        hdu = fits.PrimaryHDU(data=data, header=header)
        return hdu

    def astype(self, type_name):
        """Convert AstroImage object to some other kind of object.
        """
        if type_name == 'nddata':
            return self.as_nddata()

        if type_name == 'hdu':
            return self.as_hdu()

        raise ValueError("Unrecognized conversion type '%s'" % (type_name))

    def save_as_file(self, filepath, **kwdargs):
        data = self._get_data()
        header = self.get_header()
        self.io.save_as_file(filepath, data, header, **kwdargs)

    def pixtocoords(self, x, y, system=None, coords='data'):
        args = [x, y] + self.revnaxis
        return self.wcs.pixtocoords(args, system=system, coords=coords)

    def spectral_coord(self, coords='data'):
        args = [0, 0] + self.revnaxis
        return self.wcs.spectral_coord(args, coords=coords)

    def pixtoradec(self, x, y, format='deg', coords='data'):
        args = [x, y] + self.revnaxis
        ra_deg, dec_deg = self.wcs.pixtoradec(args, coords=coords)

        if format == 'deg':
            return ra_deg, dec_deg
        return wcs.deg2fmt(ra_deg, dec_deg, format)

    def radectopix(self, ra_deg, dec_deg, format='deg', coords='data'):
        if format != 'deg':
            # convert coordinates to degrees
            ra_deg = wcs.lon_to_deg(ra_deg)
            dec_deg = wcs.lat_to_deg(dec_deg)
        return self.wcs.radectopix(ra_deg, dec_deg, coords=coords,
                                   naxispath=self.revnaxis)

    def pixtospec(self, x, y):

        # check for cached wavelength array
        waveimg = self.get('wavelen_array', None)
        if waveimg is None:
            # build wavelength array
            # Check that image is 2D
            naxis = self.get_keyword('NAXIS')
            if naxis != 2:
                raise ValueError("Image must be 2-dimensional")

            # Find the spectral axis (using CTYPE)
            spec_axis = None
            for i in range(1, naxis + 1):
                ctype = self.get_keyword(f'CTYPE{i}')
                if 'LAMBDA' in ctype.upper():
                    spec_axis = i
                    break

            if spec_axis is None:
                # Default to axis 1 if not found
                spec_axis = 1

            # Read WCS keywords for spectral axis
            kwds = [f'CRVAL{spec_axis}', f'CDELT{spec_axis}', f'CRPIX{spec_axis}', f'NAXIS{spec_axis}']
            crval, cdelt, crpix, naxis_spec = self.get_keywords_list(*kwds)
            naxis_spat = self.get_keyword(f'NAXIS{3 - spec_axis}')

            # Build wavelength array
            pix_arr = np.arange(naxis_spec) - (crpix - 1)
            wave_array = crval + pix_arr * cdelt

            # Create 2D wavelength image matching data shape
            _ht, _wd = (naxis_spat, naxis_spec) if spec_axis == 1 else (naxis_spec, naxis_spat)  # height, width

            if spec_axis == 1:
                # Spectral axis is along rows
                waveimg = np.tile(wave_array, (_ht, 1))
            elif spec_axis == 2:
                # Spectral axis is along columns
                waveimg = np.tile(wave_array[:, np.newaxis], _wd)
            else:
                raise ValueError(f"Unsupported spectral axis: {spec_axis}")
            self.set(wavelen_array=waveimg)

        _ht, _wd = waveimg.shape

        # We report the value across the pixel, even though the coords
        # change halfway across the pixel
        _x = int(np.floor(x + 0.5))
        _y = int(np.floor(y + 0.5))
        wav = waveimg[_y, _x] if 0 <= _y < _ht and 0 <= _x < _wd else None
        #labels
        wav_lbl, spat_lbl = "\u03bb", ""

        return wav, None, wav_lbl, spat_lbl

    def info_xy(self, data_x, data_y, settings):
        info = super().info_xy(data_x, data_y, settings)

        system = settings.get('wcs_coords', None)
        format = settings.get('wcs_display', 'sexagesimal')
        ra_lbl, dec_lbl = chr(945), chr(948)
        wcs_error = None

        # Calculate WCS coords, if available
        try:
            if self.wcs is None:
                self.logger.debug("No WCS for this image")
                ra_txt = dec_txt = 'NO WCS'

            elif self.wcs.coordsys == 'raw':
                self.logger.debug("No coordinate system determined")
                ra_txt = dec_txt = 'NO WCS'

            elif self.wcs.coordsys == 'pixel':
                args = [data_x, data_y] + self.revnaxis
                x, y = self.wcs.pixtosystem(args, system=system, coords='data')
                ra_txt = "%+.3f" % (x)
                dec_txt = "%+.3f" % (y)
                ra_lbl, dec_lbl = "X", "Y"
            elif self.wcs.coordsys == 'spectral':
                wav, spat, wav_lb, spat_lbl = self.pixtospec(data_x, data_y)
                ra_txt = f"{wav:<14.6g}" if wav is not None else ''
                dec_txt = ""
                ra_lbl, dec_lbl = wav_lb, spat_lbl

            else:
                args = [data_x, data_y] + self.revnaxis

                lon_deg, lat_deg = self.wcs.pixtosystem(
                    args, system=system, coords='data')
                # the system shown (the WCS gives ICRS for None), whose
                # longitude is in hours if it is equatorial (e.g. 'icrs')
                # and in degrees otherwise (e.g. 'galactic',
                # 'barycentricmeanecliptic', 'supergalactic')
                shown = 'icrs' if system is None else system
                equatorial = wcs.is_equatorial(shown)

                if not (np.isfinite(lon_deg) and np.isfinite(lat_deg)):
                    # this pixel has no position on the sky (e.g. it is
                    # off the edge of the projection): not an error
                    ra_txt = dec_txt = ''

                elif format == 'sexagesimal':
                    if not equatorial:
                        sign, deg, min, sec = wcs.degToDms(lon_deg,
                                                           isLatitude=False)
                        ra_fmt = '+%03d:%02d:%02d.%03d'
                    else:
                        deg, min, sec = wcs.degToHms(lon_deg)
                        ra_fmt = '%02d:%02d:%02d.%03d'

                    frac_sec, sec = np.modf(sec)
                    frac_sec = int(frac_sec * 1000)
                    ra_txt = ra_fmt % (deg, min, sec, frac_sec)

                    sign, deg, min, sec = wcs.degToDms(lat_deg)
                    if sign < 0:
                        sign = '-'
                    else:
                        sign = '+'
                    frac_sec, sec = np.modf(sec)
                    frac_sec = int(frac_sec * 1000)
                    dec_txt = '%s%02d:%02d:%02d.%03d' % (sign, deg, min, sec,
                                                         frac_sec)

                else:
                    ra_txt = '%+10.7f' % (lon_deg)
                    dec_txt = '%+10.7f' % (lat_deg)

                if not equatorial:
                    # e.g. l and b, or lambda and beta
                    dec_lbl, ra_lbl = wcs.compass_labels(shown)
                if shown == 'helioprojective':
                    ra_txt = "%+5.3f" % (lon_deg * 3600)
                    dec_txt = "%+5.3f" % (lat_deg * 3600)
                    ra_lbl, dec_lbl = "x-Solar", "y-Solar"

        except Exception as e:
            # This is called for every movement of the cursor, so don't
            # log it (except for debugging): the error is recorded in the
            # result, and the caller decides whether to report it (see
            # the Cursor plugin's "show_wcs_errors" setting)
            self.logger.debug("Bad coordinate conversion: %s" % (str(e)),
                              exc_info=True)
            ra_txt = dec_txt = 'BAD WCS'
            wcs_error = e

        info.update(dict(itype='astro', ra_txt=ra_txt, dec_txt=dec_txt,
                         ra_lbl=ra_lbl, dec_lbl=dec_lbl))
        if wcs_error is not None:
            info.wcs_error = wcs_error
        return info
