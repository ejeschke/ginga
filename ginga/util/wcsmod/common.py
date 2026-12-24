#
# common.py -- common global functions for WCS calculations.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import re

import numpy as np
from astropy import coordinates, units

from ginga.misc import Bunch

__all__ = ['WCSError', 'BaseWCS', 'register_wcs', 'choose_coord_units',
           'get_coord_system_name', 'get_astropy_frame', 'get_sky_frame',
           'is_sky_coord', 'skycoord_to_lonlat', 'lonlat_to_skycoord',
           'fits_header']

# Holds custom WCSes that are registered
custom_wcs = Bunch.caselessDict()

# Cache Astropy coordinate frames
astropy_coord_frames = {}


class WCSError(Exception):
    pass


class BaseWCS:
    """Base class for WCS."""

    def __init__(self, logger):
        self.logger = logger
        # The header (or WCS parts thereof) that is in a format readable
        # by the WCS package used by the wrapper.
        self.header = None
        # Internal object holding the wrapped WCS object.  This should
        # be None if no valid WCS could be created by the WCS package.
        self.wcs = None
        # Name of the coordinate system defined by the keywords in
        # the header.  "raw" means no system that ginga understands.
        # See types returned by get_coord_system_name()
        self.coordsys = 'raw'

    def load_header(self, header, fobj=None):
        """
        Initializes the internal package WCS from the keywords in
        the WCS header.

        Parameters
        ----------
        header : dict-like
            A dictionary like object mapping WCS keywords to values.

        fobj : object, optional
            A handle to the open object used to load the image.

        This method is called to create and initialize a wrapped WCS
        object from WCS keywords.  It typically will set self.header
        as needed and from that initialize self.wcs

        If the WCS creation fails, self.wcs should be set to None and
        a WCSError raised.

        The value of `fobj` depends on the method used to open the file,
        but will usually be an open handle to the file (e.g. astropy.io.fits)
        """
        pass

    def spectral_coord(self, idxs, coords='data'):
        """
        Map data (pixel) indexes into an element of the WCS coordinate.

        Parameters
        ----------
        idxs : tuple-like
            A sequence of indexes making up a data coordinate

        coords : 'data' or None, optional, default to 'data'
            Expresses whether the data coordinate is indexed from zero

        See `pixtoradec` for discussion of the `idxs` and `coords`
        parameters.

        Returns
        -------
        The spectral coordinate resolved from the wrapped WCS.

        This is usually the WCS value in the third axis of the coordinate
        system defined by the WCS for multidimensional (i.e. > 2D) data.
        """
        pass

    def pixtoradec(self, idxs, coords='data'):
        """
        Map pixel indexes into a sky coordinate in the WCS system
        defined by the header.

        Parameters
        ----------
        idxs : tuple-like
            A sequence of indexes making up a data coordinate

        coords : 'data' or None, optional, default to 'data'
            Expresses whether the data coordinate is indexed from zero

        This method returns part of the world coordinates for the data
        (e.g. pixel) coordinate specified by `idxs`.

        `idxs` is expressed as a sequence of floating point values,
        usually representing (possibly fractional) pixel values.

        The `coords` parameter should be consulted to determine whether
        to increment the constituents of the data coordinate, depending
        on the API for the wrapped WCS.  If coords == 'data', then the
        indexes originate at 0, otherwise they can be assumed to originate
        from 1.

        Returns
        -------
        Returns a 2-tuple containing the WCS converted values in the
        first two axes of the coordinate system defined by the WCS
        (e.g. (ra_deg, dec_deg) as floats).
        """
        pass

    def radectopix(self, ra_deg, dec_deg, coords='data', naxispath=None):
        """
        Map a sky coordinate in the WCS system defined by the header
        into pixel indexes.

        Parameters
        ----------
        ra_deg : float
            First coordinate

        dec_deg : float
            Second coordinate

        coords : 'data' or None, optional, defaults to 'data'
            Expresses whether to return coordinates indexed from zero

        naxispath : list-like or None, optional, defaults to None
            A sequence defining the pixel indexes > 2D, if any

        This method returns the 2D data (e.g. pixel) coordinate for the
        world coordinate defined by (ra_deg, dec_deg) + [0]*len(naxispath)

        ra_deg and dec_deg are expressed in degrees (float) and prepended
        to the naxispath, which is usually provided only for dimensions > 2D.

        The `coords` parameter should be consulted to determine whether
        to return the values of the data coordinates at origin 0 or 1.
        If coords == 'data', then the values should be returned at 0
        origin.

        Returns
        -------
        Returns a 2-tuple containing the data (pixel) values in the
        first two axes of the data coordinate system defined by the WCS
        (e.g. (x, y) as floats).
        """
        pass

    def pixtosystem(self, idxs, system=None, coords='data'):
        """
        Map pixel values into a sky coordinate in a named system.

        Parameters
        ----------
        idxs : tuple-like
            A sequence of indexes making up a data coordinate

        system : str or None
            A string naming a coordinate system

        coords : 'data' or None, optional, default to 'data'
            Expresses whether the data coordinate is indexed from zero

        See `pixtoradec` for discussion of the `idxs` and `coords`
        parameters.

        `system` names a coordinate system in which the results are
        expected.  For example, the wrapped WCS may express a coordinate
        system in "fk5" and the `system` parameter is "galactic".

        This call differs from pixtoradec() in that it may need to do
        a secondary mapping from the image's default coordinate system
        to the `system` one.

        Returns
        -------
        Returns a 2-tuple containing the WCS converted values in the
        first two axes of the coordinate system defined by `system`
        (e.g. (ra_deg, dec_deg) as floats).
        """
        pass

    def datapt_to_wcspt(self, datapt, coords='data', naxispath=None):
        """
        Convert multiple data points to WCS.

        Parameters
        ----------
        datapt : array-like
            Pixel coordinates in the format of
            ``[[x0, y0, ...], [x1, y1, ...], ..., [xn, yn, ...]]``.

        coords : 'data' or None, optional, default to 'data'
            Expresses whether the data coordinate is indexed from zero.

        naxispath : list-like or None, optional, defaults to None
            A sequence defining the pixel indexes > 2D, if any.

        Returns
        -------
        wcspt : array-like
            WCS coordinates in the format of
            ``[[ra0, dec0], [ra1, dec1], ..., [ran, decn]]``.

        """
        # We provide a list comprehension version for WCS packages that
        # don't support array operations.
        if naxispath:
            raise NotImplementedError

        return np.asarray([self.pixtoradec((pt[0], pt[1]), coords=coords)
                           for pt in datapt])

    def wcspt_to_datapt(self, wcspt, coords='data', naxispath=None):
        """
        Convert multiple WCS to data points.

        Parameters
        ----------
        wcspt : array-like
            WCS coordinates in the format of
            ``[[ra0, dec0, ...], [ra1, dec1, ...], ..., [ran, decn, ...]]``.

        coords : 'data' or None, optional, default to 'data'
            Expresses whether the data coordinate is indexed from zero.

        naxispath : list-like or None, optional, defaults to None
            A sequence defining the pixel indexes > 2D, if any.

        Returns
        -------
        datapt : array-like
            Pixel coordinates in the format of
            ``[[x0, y0], [x1, y1], ..., [xn, yn]]``.

        """
        # We provide a list comprehension version for WCS packages that
        # don't support array operations.
        if naxispath:
            raise NotImplementedError

        return np.asarray([self.radectopix(pt[0], pt[1], coords=coords)
                           for pt in wcspt])

    def lonlat_to_datapt(self, lon, lat, frame, coords='data',
                         naxispath=None):
        """
        Convert sky coordinates given as longitudes and latitudes in a frame
        to data points.

        This is what :meth:`skycoord_to_datapt` does, without astropy
        coordinate objects, which take much longer to make than a
        conversion of a few points does when no transform between frames
        is needed.

        Parameters
        ----------
        lon, lat : float or array-like
            The longitudes and latitudes, in degrees.

        frame : `~astropy.coordinates.BaseCoordinateFrame`
            Their frame (with no coordinates): they are transformed to the
            frame of the WCS as needed.

        coords : 'data' or None, optional, default to 'data'
            Expresses whether the data coordinate is indexed from zero.

        naxispath : list-like or None, optional, defaults to None
            A sequence defining the pixel indexes > 2D, if any.

        Returns
        -------
        datapt : array-like
            Pixel coordinates in the format of
            ``[[x0, y0], [x1, y1], ..., [xn, yn]]``.

        """
        raise WCSError("Sky coordinates need the astropy WCS package "
                       "(this WCS is '%s')" % (
                           getattr(self, 'kind', type(self).__name__)))

    def datapt_to_lonlat(self, datapt, frame, coords='data',
                         naxispath=None):
        """
        Convert data points to sky coordinates given as longitudes and
        latitudes in a frame (see :meth:`lonlat_to_datapt`).

        Parameters
        ----------
        datapt : array-like
            Pixel coordinates in the format of
            ``[[x0, y0, ...], [x1, y1, ...], ..., [xn, yn, ...]]``.

        frame : `~astropy.coordinates.BaseCoordinateFrame`
            The frame of the sky coordinates (with no coordinates).

        coords : 'data' or None, optional, default to 'data'
            Expresses whether the data coordinate is indexed from zero.

        naxispath : list-like or None, optional, defaults to None
            A sequence defining the pixel indexes > 2D, if any.

        Returns
        -------
        lon, lat : `~numpy.ndarray`
            The longitudes (from 0 to 360) and latitudes, in degrees.

        """
        raise WCSError("Sky coordinates need the astropy WCS package "
                       "(this WCS is '%s')" % (
                           getattr(self, 'kind', type(self).__name__)))

    def skycoord_to_datapt(self, coord, coords='data', naxispath=None):
        """
        Convert sky coordinates to data points.

        Parameters
        ----------
        coord : `~astropy.coordinates.SkyCoord` or `~astropy.coordinates.BaseCoordinateFrame`
            The sky coordinates (a frame must have data), in any frame: they
            are transformed to the frame of the WCS as needed.

        coords : 'data' or None, optional, default to 'data'
            Expresses whether the data coordinate is indexed from zero.

        naxispath : list-like or None, optional, defaults to None
            A sequence defining the pixel indexes > 2D, if any.

        Returns
        -------
        datapt : array-like
            Pixel coordinates in the format of
            ``[[x0, y0], [x1, y1], ..., [xn, yn]]``.

        """
        raise WCSError("Sky coordinates need the astropy WCS package "
                       "(this WCS is '%s')" % (
                           getattr(self, 'kind', type(self).__name__)))

    def datapt_to_skycoord(self, datapt, frame=None, coords='data',
                           naxispath=None):
        """
        Convert data points to sky coordinates.

        Parameters
        ----------
        datapt : array-like
            Pixel coordinates in the format of
            ``[[x0, y0, ...], [x1, y1, ...], ..., [xn, yn, ...]]``.

        frame : str, frame, `~astropy.coordinates.SkyCoord` or None, optional
            The frame of the sky coordinates (see :func:`get_sky_frame`), or
            None (the default) for the frame of the WCS.

        coords : 'data' or None, optional, default to 'data'
            Expresses whether the data coordinate is indexed from zero.

        naxispath : list-like or None, optional, defaults to None
            A sequence defining the pixel indexes > 2D, if any.

        Returns
        -------
        coord : `~astropy.coordinates.SkyCoord`
            The sky coordinates of the points.

        """
        raise WCSError("Sky coordinates need the astropy WCS package "
                       "(this WCS is '%s')" % (
                           getattr(self, 'kind', type(self).__name__)))

    def datapt_to_system(self, datapt, system=None, coords='data',
                         naxispath=None):
        """
        Map points to given coordinate system.

        Parameters
        ----------
        datapt : array-like
            Pixel coordinates in the format of
            ``[[x0, y0, ...], [x1, y1, ...], ..., [xn, yn, ...]]``.

        system : str or None, optional, default to 'icrs'
            Coordinate system name.

        coords : 'data' or None, optional, default to 'data'
            Expresses whether the data coordinate is indexed from zero

        naxispath : list-like or None, optional, defaults to None
            A sequence defining the pixel indexes > 2D, if any

        Returns
        -------
        wcspt : array-like
            WCS coordinates in the format of
            ``[[ra0, dec0], [ra1, dec1], ..., [ran, decn]]``.

        """
        if self.coordsys == 'raw':
            raise WCSError("No usable WCS")

        raise NotImplementedError

    def copy(self):
        """
        Return a copy of this WCS, e.g. for use in another thread.
        """
        other = self.__class__(self.logger)
        other.load_header(self.header if self.header is not None else {})
        return other

    def get_sky_axes(self):
        """
        Return the indexes of the axes of the world coordinates (e.g. those
        given by `datapt_to_wcspt`) that are the longitude and the latitude
        as a 2-tuple, or `None` if they are not sky coordinates.
        """
        axes = {}
        for i in range(2):
            ctype = ''
            if self.header is not None:
                ctype = str(self.header.get('CTYPE%d' % (i + 1), '')).upper()
            name = ctype.split('-')[0]
            if name == 'RA' or name.endswith(('LON', 'LN')):
                axes['lon'] = i
            elif name == 'DEC' or name.endswith(('LAT', 'LT')):
                axes['lat'] = i
        if len(axes) != 2:
            return None
        return axes['lon'], axes['lat']

    def _get_derivative(self, idxs, coords='data'):
        """
        Measure how the world coordinate changes with the first two pixel
        indexes, at a point.

        Returns
        -------
        result : tuple of (lonlat, deriv)
            For sky coordinates, `lonlat` is the longitude and latitude
            of the point and `deriv` is a (3, 2) array: the change, in
            degrees per pixel, of the position on the unit sphere.
            Otherwise, `lonlat` is `None` and `deriv` is a (2, 2) array: the
            change of the first two world coordinates.
        """
        # the point, and half a pixel either side of it along each axis
        pts = np.tile(np.asarray(idxs, dtype=float), (5, 1))
        pts[1:, :2] += ((-0.5, 0.0), (0.5, 0.0), (0.0, -0.5), (0.0, 0.5))
        world = np.asarray(self.datapt_to_wcspt(pts, coords=coords),
                           dtype=float)

        def is_valid(deriv):
            # can't make a 2D image of e.g. a sky and a spectral axis
            # using just the sky coordinates
            if not np.all(np.isfinite(deriv)):
                return False
            sizes = np.linalg.svd(deriv, compute_uv=False)
            return sizes[1] > 1e-6 * sizes[0]

        axes = self.get_sky_axes()
        if axes is not None:
            lonlat = world[:, list(axes)]
            lon, lat = np.radians(lonlat.T)
            vec = np.array((np.cos(lat) * np.cos(lon),
                            np.cos(lat) * np.sin(lon), np.sin(lat)))
            deriv = np.degrees(vec[:, (2, 4)] - vec[:, (1, 3)])
            if is_valid(deriv):
                return tuple(lonlat[0]), deriv

        world = world[:, :2].T
        deriv = world[:, (2, 4)] - world[:, (1, 3)]
        if not is_valid(deriv):
            raise WCSError("Can't get the orientation from the WCS at "
                           "{}".format(tuple(idxs)))
        return None, deriv

    def get_orientation(self, idxs, coords='data'):
        """
        Measure the scale and the rotation of the image at a point, using
        the WCS.

        Parameters
        ----------
        idxs : tuple-like
            A sequence of indexes making up a data coordinate

        coords : 'data' or None, optional, default to 'data'
            Expresses whether the data coordinate is indexed from zero

        See `pixtoradec` for discussion of the `idxs` and `coords`
        parameters.

        Returns
        -------
        result : `~ginga.misc.Bunch.Bunch`
            Contains the following items:

            - ``matrix``: a (2, 2) array that converts a small offset in
              pixels (x, y) to one in degrees to the (east, north)
            - ``scale_x``, ``scale_y``: the size of a pixel along each axis
              of the image, in degrees
            - ``rot_x_deg``, ``rot_y_deg``: the rotation of each axis of
              the image, in degrees (they are different if the axes are
              skewed); that of the Y axis is the angle from the Y axis to
              north, counterclockwise, if the axes are not skewed
            - ``skew_deg``: the difference of the rotations, in degrees
            - ``parity``: -1 if east is to the left when north is up (as
              usual for an image of the sky), 1 if it is to the right

            If the WCS doesn't have sky coordinates, then these are for the
            first two world coordinates, in their units.

        Raises
        ------
        ginga.util.wcsmod.common.WCSError
            The WCS can't be used at that point.
        """
        lonlat, deriv = self._get_derivative(idxs, coords=coords)
        if lonlat is None:
            matrix = deriv
        else:
            lon, lat = np.radians(lonlat)
            east = (-np.sin(lon), np.cos(lon), 0.0)
            north = (-np.sin(lat) * np.cos(lon), -np.sin(lat) * np.sin(lon),
                     np.cos(lat))
            matrix = np.dot((east, north), deriv)

        parity = -1 if np.linalg.det(matrix) < 0 else 1
        scale_x, scale_y = np.hypot(matrix[0], matrix[1])
        # i.e. matrix = diag(parity, 1) * rotation * diag(scale_x, scale_y)
        rot_x = np.degrees(np.arctan2(-matrix[1, 0], parity * matrix[0, 0]))
        rot_y = np.degrees(np.arctan2(parity * matrix[0, 1], matrix[1, 1]))

        return Bunch.Bunch(matrix=matrix, parity=parity,
                           scale_x=float(scale_x), scale_y=float(scale_y),
                           rot_x_deg=float(rot_x), rot_y_deg=float(rot_y),
                           skew_deg=float(wrap_angle(rot_x - rot_y)))

    def get_relative_matrix(self, idxs, ref_wcs, ref_idxs):
        """
        Get the matrix that converts a small offset in pixels of this WCS
        to one in pixels of another WCS.

        Parameters
        ----------
        idxs : tuple-like
            The data coordinate of a point in this WCS (indexed from zero)

        ref_wcs : subclass of `BaseWCS`
            The other WCS

        ref_idxs : tuple-like
            The data coordinate in the other WCS, usually of the same point
            of the sky

        Returns
        -------
        matrix : array
            A (2, 2) array
            (see `~ginga.util.wcsmod.common.decompose_matrix`).
        """
        lonlat, deriv = self._get_derivative(idxs)
        ref_lonlat, ref_deriv = ref_wcs._get_derivative(ref_idxs)
        if (lonlat is None) != (ref_lonlat is None):
            raise WCSError("Only one WCS has sky coordinates")
        # NOTE: this doesn't use the direction of north, so it is fine at
        # the poles
        return np.linalg.lstsq(ref_deriv, deriv, rcond=None)[0]

    def get_keyword(self, key):
        return self.header[key]

    def get_keywords(self, *args):
        return [self.header[key] for key in args]

    def fix_bad_headers(self):
        """
        Fix up bad headers that cause problems for the wrapped WCS
        module.

        Subclass can override this method to fix up issues with the
        header for problem FITS files.
        """
        # WCSLIB doesn't like "nonstandard" units
        unit = self.header.get('CUNIT1', 'deg')
        if unit.upper() == 'DEGREE':
            # self.header.update('CUNIT1', 'deg')
            self.header['CUNIT1'] = 'deg'
        unit = self.header.get('CUNIT2', 'deg')
        if unit.upper() == 'DEGREE':
            # self.header.update('CUNIT2', 'deg')
            self.header['CUNIT2'] = 'deg'

    def has_valid_wcs(self):
        return self.wcs is not None


# ---------------- Help functions ---------------- #

def wrap_angle(deg):
    """Return the angle `deg` in the range -180 <= angle < 180."""
    return (deg + 180.0) % 360.0 - 180.0


def get_matrix_rotation(matrix):
    """Return the rotation in degrees (counterclockwise) that is closest to
    the (2, 2) array `matrix`.
    """
    return float(np.degrees(np.arctan2(matrix[1, 0] - matrix[0, 1],
                                       matrix[0, 0] + matrix[1, 1])))


def decompose_matrix(matrix):
    """Find the simple operations that, done in order, are closest to
    `matrix`.

    Parameters
    ----------
    matrix : array
        A (2, 2) array, e.g. from `BaseWCS.get_relative_matrix`

    Returns
    -------
    result : tuple of (scale_x, scale_y, flip_x, rot_deg)
        Scale by `scale_x` and `scale_y`, then flip in X if `flip_x` is
        true and then rotate by `rot_deg` degrees (counterclockwise).
    """
    scale_x, scale_y = np.hypot(matrix[0], matrix[1])
    flip_x = bool(np.linalg.det(matrix) < 0)
    rot = matrix / (-scale_x if flip_x else scale_x, scale_y)
    return float(scale_x), float(scale_y), flip_x, get_matrix_rotation(rot)


def register_wcs(name, wrapper_class, coord_types):
    """
    Register a custom WCS wrapper.

    Parameters
    ----------
    name : str
        The name of the custom WCS wrapper

    wrapper_class : subclass of `~ginga.util.wcsmod.BaseWCS`
        The class implementing the WCS wrapper

    coord_types : list of str
        List of names of coordinate types supported by the WCS
    """
    global custom_wcs
    custom_wcs[name] = Bunch.Bunch(name=name,
                                   wrapper_class=wrapper_class,
                                   coord_types=coord_types)


def choose_coord_units(header):
    """Return the appropriate key code for the units value for the axes by
    examining the FITS header.
    """
    cunit = header['CUNIT1']
    match = re.match(r'^deg\s*$', cunit)
    if match:
        return 'degree'

    # raise WCSError("Don't understand units '%s'" % (cunit))
    return 'degree'


def get_coord_system_name(header):
    """Return an appropriate key code for the axes coordinate system by
    examining the FITS header.
    """
    try:
        ctype = header['CTYPE1'].strip().upper()
    except KeyError:
        try:
            # see if we have an "RA" header
            ra = header['RA']  # noqa
            try:
                equinox = float(header['EQUINOX'])
                if equinox < 1984.0:
                    radecsys = 'FK4'
                else:
                    radecsys = 'FK5'
            except KeyError:
                radecsys = 'ICRS'
            return radecsys.lower()

        except KeyError:
            return 'raw'

    match = re.match(r'^GLON\-.*$', ctype)
    if match:
        return 'galactic'

    match = re.match(r'^ELON\-.*$', ctype)
    if match:
        return 'ecliptic'

    match = re.match(r'^RA\-\-\-.*$', ctype)
    if match:
        hdkey = 'RADECSYS'
        try:
            radecsys = header[hdkey]

        except KeyError:
            try:
                hdkey = 'RADESYS'
                radecsys = header[hdkey]
            except KeyError:
                # missing keyword
                # RADESYS defaults to IRCS unless EQUINOX is given
                # alone, in which case it defaults to FK4 prior to 1984
                # and FK5 after 1984.
                try:
                    equinox = float(header['EQUINOX'])
                    if equinox < 1984.0:
                        radecsys = 'FK4'
                    else:
                        radecsys = 'FK5'
                except KeyError:
                    radecsys = 'ICRS'

        radecsys = radecsys.strip()

        return radecsys.lower()

    match = re.match(r'^HPLN\-.*$', ctype)
    if match:
        return 'helioprojective'

    match = re.match(r'^HGLT\-.*$', ctype)
    if match:
        return 'heliographicstonyhurst'

    # check for spectral image. The spectral info could be in any axis,
    # so we need to check 2 CTYPEi keywords. It needs to go before PIXEL
    # and LINEAR checks.
    # these check CTYPE1 first
    match = re.match(r'^LAMBDA$', ctype)
    if match:
        return 'spectral'

    match = re.match(r'^WAVE$', ctype)
    if match:
        return 'spectral'

    # Now check CTYPE2
    match2 = None
    match3 = None
    try:
        ctype2 = header['CTYPE2'].strip().upper()
        match2 = re.match(r'^LAMBDA$', ctype2)
        match3 = re.match(r'^WAVE$', ctype2)
    except KeyError:
        pass

    if match2 or match3:
        return 'spectral'

    match = re.match(r'^PIXEL$', ctype)
    if match:
        return 'pixel'

    match = re.match(r'^LINEAR$', ctype)
    if match:
        return 'pixel'

    #raise WCSError("Cannot determine appropriate coordinate system from FITS header")  # noqa
    return 'icrs'


def get_astropy_frame(to_class):
    """Obtain and instance of requested Astropy coordinates frame class.
    This instance is cached, if necessary.
    """
    global astropy_coord_frames

    cname = to_class.__name__
    if cname not in astropy_coord_frames:
        astropy_coord_frames[cname] = to_class()
    return astropy_coord_frames[cname]


def get_sky_frame(frame=None):
    """
    Get the astropy coordinate frame (without coordinates) named or given by
    `frame`.

    Parameters
    ----------
    frame : str, frame, frame class, `~astropy.coordinates.SkyCoord` or None
        The name of a frame (e.g. 'icrs', 'fk5', 'galactic'), a frame or a
        frame class, sky coordinates (whose frame, with its attributes such
        as the equinox, is the one used), or None for ICRS.

    Returns
    -------
    frame : `~astropy.coordinates.BaseCoordinateFrame`
        The frame, with no coordinates.

    """
    if frame is None:
        return coordinates.ICRS()
    if isinstance(frame, str):
        frame_class = coordinates.frame_transform_graph.lookup_name(
            frame.lower())
        if frame_class is None:
            raise ValueError("Unknown coordinate frame '%s'" % (frame))
        return frame_class()
    if isinstance(frame, type) and issubclass(frame,
                                              coordinates.BaseCoordinateFrame):
        return frame()
    if isinstance(frame, coordinates.SkyCoord):
        frame = frame.frame
    if isinstance(frame, coordinates.BaseCoordinateFrame):
        return frame.replicate_without_data() if frame.has_data else frame
    raise TypeError("Not a coordinate frame: %r" % (frame,))


def is_sky_coord(obj):
    """
    Whether `obj` holds astropy sky coordinates: a
    `~astropy.coordinates.SkyCoord`, or a frame with coordinates.
    """
    if isinstance(obj, coordinates.SkyCoord):
        return True
    return isinstance(obj, coordinates.BaseCoordinateFrame) and obj.has_data


def skycoord_to_lonlat(coord, frame):
    """
    Get the longitudes and latitudes of the sky coordinates `coord` in
    `frame`, in degrees.

    Parameters
    ----------
    coord : `~astropy.coordinates.SkyCoord` or `~astropy.coordinates.BaseCoordinateFrame`
        The sky coordinates (a scalar or an array), in any frame.

    frame : `~astropy.coordinates.BaseCoordinateFrame`
        The frame of the result: `coord` is transformed to it if its frame
        is not equivalent.

    Returns
    -------
    lon, lat : float or `~numpy.ndarray`
        The longitudes and latitudes, in degrees.

    """
    if not coord.is_equivalent_frame(frame):
        coord = coord.transform_to(frame)
    rep = coord.represent_as(coordinates.UnitSphericalRepresentation)
    return rep.lon.to_value(units.deg), rep.lat.to_value(units.deg)


def lonlat_to_skycoord(lon, lat, frame):
    """
    Make sky coordinates in `frame` from longitudes and latitudes in degrees.

    Parameters
    ----------
    lon, lat : float or array-like
        The longitudes and latitudes, in degrees.

    frame : `~astropy.coordinates.BaseCoordinateFrame`
        The frame of the coordinates.

    Returns
    -------
    coord : `~astropy.coordinates.SkyCoord`
        The sky coordinates.

    """
    rep = coordinates.UnitSphericalRepresentation(
        np.asarray(lon, dtype=float) * units.deg,
        np.asarray(lat, dtype=float) * units.deg)
    return coordinates.SkyCoord(frame.realize_frame(rep))


def fits_header(header):
    """Make an astropy FITS header of the items of `header` (e.g. a ginga
    AstroHeader).

    All of the keywords are kept (a name longer than 8 characters becomes a
    HIERARCH card, and record-valued ones such as HST's 'D2IM1.AXIS.1' stay
    as they are).  Only an item whose value can't be in a FITS card at all
    is left out, e.g. the embedded color profile (bytes) or an EXIF tag
    object of an RGB image that has a WCS (see ginga.util.io.io_rgb); a
    header read from a FITS file has none.
    """
    import warnings
    from astropy.io import fits
    from astropy.io.fits.verify import VerifyWarning

    hdr = fits.Header()
    with warnings.catch_warnings():
        # (astropy warns that a long name becomes a HIERARCH card)
        warnings.simplefilter('ignore', VerifyWarning)
        for kwd, val in header.items():
            try:
                hdr.append((kwd, val), end=True)
            except (ValueError, TypeError):
                # (a value that can't be in a FITS card)
                continue
    return hdr
