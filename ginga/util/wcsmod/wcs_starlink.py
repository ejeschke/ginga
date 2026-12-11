#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import starlink.Ast as Ast

import numpy as np
from astropy import coordinates, units

from ginga.util.wcsmod import common

coord_types = ['icrs', 'fk5', 'fk4', 'galactic', 'ecliptic']

# AST's names of the coordinate systems
_ast_system = dict(icrs='ICRS', fk5='FK5', fk4='FK4', galactic='GALACTIC',
                   ecliptic='ECLIPTIC')
# astropy's names of the coordinate systems (for datapt_to_system())
_astropy_system = dict(ecliptic='geocentricmeanecliptic')


def _wrap(lon_deg, ref_deg):
    """Wrap longitudes to within 180 degrees of `ref_deg`."""
    return ref_deg + np.mod(lon_deg - ref_deg + 180.0, 360.0) - 180.0


class StarlinkWCS(common.BaseWCS):
    """
    A WCS interface for Starlink AST
    You need to install python module 'starlink-pyast'
    (https://github.com/Starlink/starlink-pyast)
    if you want to use this version.

    It gives the same results as the astropy wrapper: world coordinates
    are in the coordinate system of the header (sky coordinates in degrees,
    spectral ones in SI units), in the order of its axes.
    """
    def __init__(self, logger):
        super(StarlinkWCS, self).__init__(logger)

        self.kind = 'starlink'
        # the indexes (0-based) of the longitude and latitude axes, if any
        self._lonlat = None
        # the factor that converts the world coordinate of each axis to
        # the units of the astropy wrapper (sky axes: radians to degrees)
        self._scale = None
        # the longitude (degrees) around which longitudes are given (as
        # wcslib: within 180 degrees of the reference value)
        self._lon_ref = 180.0
        # cache of the conversions from the sky frame to other systems
        self._sys_trans = {}

    def load_header(self, header, fobj=None):
        self.header = {}
        self.header.update(header.items())

        self.fix_bad_headers()

        self.wcs = None
        self._lonlat = None
        self._sys_trans = {}
        self.coordsys = common.get_coord_system_name(self.header)
        self.logger.debug("Coordinate system is: %s" % (self.coordsys))

        try:
            self.logger.debug("Trying to make starlink wcs object")
            # the FITS cards of the header (without the items that can't
            # be FITS cards)
            cards = [card.image
                     for card in common.fits_header(self.header).cards]
            fitschan = Ast.FitsChan(cards)
            # (a FrameSet of the pixel frame and the world one, or None if
            # the header has no WCS)
            wcs = fitschan.read()

        except Exception as e:
            self.logger.error("Error making WCS object: %s" % (str(e)))
            return

        if wcs is None:
            self.logger.debug("No WCS in the header")
            return

        self.wcs = wcs
        naxes = wcs.Naxes
        lon = lat = None
        scale = np.ones(naxes)
        for i in range(naxes):
            domain = wcs.get('Domain(%d)' % (i + 1))
            if domain == 'SKY':
                scale[i] = np.degrees(1.0)
                if wcs.get('IsLonAxis(%d)' % (i + 1)) == '1':
                    lon = i
                else:
                    lat = i
            elif domain == 'SPECTRUM':
                # (in SI units, as wcslib)
                try:
                    unit = units.Unit(wcs.get('Unit(%d)' % (i + 1)))
                    scale[i] = unit.si.scale
                except Exception:
                    pass
        self._scale = scale
        if lon is not None and lat is not None:
            self._lonlat = (lon, lat)
            try:
                # (the axes of the FrameSet are those of the header)
                self._lon_ref = float(self.header['CRVAL%d' % (lon + 1)])
            except (KeyError, TypeError, ValueError):
                self._lon_ref = 180.0

    def get_sky_axes(self):
        return self._lonlat

    def _check(self):
        if self.wcs is None:
            raise common.WCSError("No usable WCS")

    def _pix2world(self, datapt, coords, naxispath=None):
        """Convert data points (N, M) to world coordinates (N, Naxes)."""
        self._check()
        datapt = np.atleast_2d(np.asarray(datapt, dtype=float))
        if naxispath:
            datapt = np.hstack((datapt, np.zeros((len(datapt),
                                                  len(naxispath)))))
        if coords == 'data':
            # AST's pixel coordinates are referenced from 1
            datapt = datapt + 1.0
        wcspt = np.asarray(self.wcs.tran(datapt.T, 1)).T * self._scale
        if self._lonlat is not None:
            # (AST gives longitudes in -180..180 degrees)
            lon = self._lonlat[0]
            wcspt[:, lon] = _wrap(wcspt[:, lon], self._lon_ref)
        return wcspt

    def _world2pix(self, wcspt, coords, naxispath=None):
        """Convert world coordinates (N, M) to data points (N, Naxes)."""
        self._check()
        wcspt = np.atleast_2d(np.asarray(wcspt, dtype=float))
        if naxispath:
            wcspt = np.hstack((wcspt, np.zeros((len(wcspt),
                                                len(naxispath)))))
        datapt = np.asarray(self.wcs.tran((wcspt / self._scale).T, 0)).T
        if coords == 'data':
            datapt = datapt - 1.0
        return datapt

    def _to_system(self, wcspt, system):
        """Convert world coordinates (N, Naxes) to the longitudes and
        latitudes (degrees) in coordinate system `system`."""
        if self._lonlat is None:
            raise common.WCSError("No sky coordinates in the WCS")
        lon, lat = self._lonlat
        lonlat = np.radians(wcspt[:, [lon, lat]])
        if system not in self._sys_trans:
            if system.lower() not in _ast_system:
                raise common.WCSError(
                    "Unknown coordinate system: '{}'".format(system))
            skyframe = self.wcs.getframe(Ast.CURRENT)
            if self.wcs.Naxes > 2:
                # (just the sky axes)
                skyframe, _ = skyframe.pickaxes([lon + 1, lat + 1])
            toframe = Ast.SkyFrame("System=%s" % (
                _ast_system[system.lower()]))
            self._sys_trans[system] = skyframe.convert(toframe)
        res = np.degrees(np.asarray(self._sys_trans[system].tran(lonlat.T,
                                                                 1)).T)
        # (longitudes in 0..360 degrees, as astropy)
        res[:, 0] = np.mod(res[:, 0], 360.0)
        return res

    def spectral_coord(self, idxs, coords='data'):
        try:
            wcspt = self._pix2world([idxs], coords)
            return float(wcspt[0, 2])

        except Exception as e:
            self.logger.debug(
                "Error calculating spectral coordinate: %s" % (str(e)))
            raise common.WCSError(e)

    def pixtoradec(self, idxs, coords='data'):
        try:
            wcspt = self._pix2world([idxs], coords)

        except Exception as e:
            self.logger.debug("Error calculating pixtoradec: %s" % (str(e)))
            raise common.WCSError(e)

        return float(wcspt[0, 0]), float(wcspt[0, 1])

    def radectopix(self, ra_deg, dec_deg, coords='data', naxispath=None):
        try:
            datapt = self._world2pix([(ra_deg, dec_deg)], coords,
                                     naxispath=naxispath)

        except Exception as e:
            self.logger.debug("Error calculating radectopix: %s" % (str(e)))
            raise common.WCSError(e)

        return float(datapt[0, 0]), float(datapt[0, 1])

    def pixtosystem(self, idxs, system=None, coords='data'):
        if self.coordsys == 'raw':
            raise common.WCSError("No usable WCS")

        if self.coordsys == 'pixel':
            # these will actually be x, y pixel values
            return self.pixtoradec(idxs, coords=coords)

        if system is None:
            system = 'icrs'

        try:
            wcspt = self._pix2world([idxs], coords)
            res = self._to_system(wcspt, system)

        except Exception as e:
            self.logger.debug("Error calculating pixtosystem: %s" % (str(e)))
            raise common.WCSError(e)

        return float(res[0, 0]), float(res[0, 1])

    def datapt_to_wcspt(self, datapt, coords='data', naxispath=None):
        try:
            return self._pix2world(datapt, coords, naxispath=naxispath)

        except Exception as e:
            self.logger.debug(
                "Error calculating datapt_to_wcspt: %s" % (str(e)))
            raise common.WCSError(e)

    def wcspt_to_datapt(self, wcspt, coords='data', naxispath=None):
        try:
            datapt = self._world2pix(wcspt, coords, naxispath=naxispath)

        except Exception as e:
            self.logger.debug(
                "Error calculating wcspt_to_datapt: %s" % (str(e)))
            raise common.WCSError(e)

        return datapt[:, :2]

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
        coord : SkyCoord
            (as the astropy wrapper; the conversion is done by AST)

        """
        if self.coordsys == 'raw':
            raise common.WCSError("No usable WCS")

        if system is None:
            system = 'icrs'

        wcspt = self.datapt_to_wcspt(datapt, coords=coords,
                                     naxispath=naxispath)
        try:
            res = self._to_system(wcspt, system)

        except Exception as e:
            self.logger.debug(
                "Error calculating datapt_to_system: %s" % (str(e)))
            raise common.WCSError(e)

        frame = _astropy_system.get(system.lower(), system.lower())
        return coordinates.SkyCoord(res[:, 0] * units.degree,
                                    res[:, 1] * units.degree, frame=frame)


# register our WCS with ginga
common.register_wcs('starlink', StarlinkWCS, coord_types)
