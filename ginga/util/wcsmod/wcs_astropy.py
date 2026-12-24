#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import copy

import numpy as np

import astropy.wcs as pywcs
from astropy.io import fits as pyfits
from astropy import coordinates, units

from ginga.util.wcsmod import common

try:
    import sunpy.coordinates  # noqa
except ImportError:
    pass
coord_types = [f.name for f in
               coordinates.frame_transform_graph.frame_set]

_equatorial_frames = (coordinates.ICRS, coordinates.FK5, coordinates.FK4,
                      coordinates.FK4NoETerms)


class AstropyWCS(common.BaseWCS):
    """
    A WCS interface for astropy.

    This can wrap a FITS WCS (`astropy.wcs.WCS`), which is what is made from
    a header, or any other object that follows the common Python interface
    for WCS (Astropy APE 14), such as a GWCS.

    """
    def __init__(self, logger):
        super().__init__(logger)
        self.kind = 'astropy/WCSLIB'

        # for caching information about the world axes of self.wcs
        # NOTE: self.wcs can also be set directly (see ginga.util.io.io_asdf)
        self._axis_info = None
        self._axis_info_wcs = None
        # whether frames are equivalent to the frame of the WCS (see
        # _get_sky_frame())
        self._frame_equiv = {}

    def load_header(self, header, fobj=None):
        try:
            # reconstruct a pyfits header, because otherwise we take an
            # incredible performance hit in astropy.wcs
            self.logger.debug("Reconstructing astropy.io.fits header")
            self.header = common.fits_header(header)

            self.logger.debug("Trying to make astropy-- wcs object")
            self.wcs = pywcs.WCS(self.header, fobj=fobj, relax=True)
            self.logger.debug("made astropy wcs object")

            self.coordsys = common.get_coord_system_name(self.header)
            self.logger.debug("Coordinate system is: %s" % (self.coordsys))

        except Exception as e:
            self.logger.error("Error making WCS object: %s" % (str(e)))
            self.wcs = None

    def load_nddata(self, ndd):
        try:
            # reconstruct a pyfits header, because otherwise we take an
            # incredible performance hit in astropy.wcs
            self.logger.debug("Reconstructing astropy.io.fits header")
            self.header = pyfits.Header(ndd.meta)

            if ndd.wcs is None:
                self.logger.debug("Trying to make astropy FITS WCS object")
                self.wcs = pywcs.WCS(self.header, relax=True)
                self.logger.debug("made astropy wcs object")
            else:
                self.logger.debug("reused nddata wcs object")
                self.wcs = ndd.wcs

            if hasattr(self.wcs, 'output_frame'):
                # <-- GWCS (the frame can be just a name)
                frame = self.wcs.output_frame
                self.coordsys = getattr(frame, 'name', frame)
            else:
                self.coordsys = common.get_coord_system_name(self.header)
            self.logger.debug("Coordinate system is: %s" % (self.coordsys))

        except Exception as e:
            self.logger.error("Error making WCS object: %s" % (str(e)))
            self.wcs = None

    def copy(self):
        # NOTE: self.wcs may not be made from the header
        other = self.__class__(self.logger)
        other.header = self.header
        other.coordsys = self.coordsys
        other.wcs = copy.deepcopy(self.wcs)
        return other

    def get_sky_axes(self):
        if isinstance(self.wcs, pywcs.WCS):
            self.wcs.wcs.set()
            axes = (self.wcs.wcs.lng, self.wcs.wcs.lat)
            return None if min(axes) < 0 else axes

        if self.wcs is None:
            return None
        wcs = self._get_low_level_wcs()
        for name, info in wcs.world_axis_object_classes.items():
            if info[0] is coordinates.SkyCoord:
                axes = {comp[1]: axis for axis, comp in
                        enumerate(wcs.world_axis_object_components)
                        if comp[0] == name}
                return axes[0], axes[1]
        return None

    def _get_low_level_wcs(self):
        # a "high level" WCS object doesn't necessarily have the methods that
        # take and return plain values
        return getattr(self.wcs, 'low_level_wcs', self.wcs)

    def _get_axis_info(self):
        """Get information about the world axes of the WCS.

        Returns
        -------
        info : tuple of (frame, lon_axis, lat_axis, to_deg)
            `frame` is the astropy coordinate frame of the sky coordinates,
            or `None` if it is not known, and `lon_axis` and `lat_axis` are
            the indexes of their axes.  `to_deg` is an array of the factors
            that convert the values of sky axes to degrees (1 for others).
        """
        if self._axis_info is not None and self._axis_info_wcs is self.wcs:
            return self._axis_info

        wcs = self._get_low_level_wcs()
        frame, lon_axis, lat_axis = None, 0, 1
        to_deg = np.ones(wcs.world_n_dim)

        for name, info in wcs.world_axis_object_classes.items():
            if info[0] is coordinates.SkyCoord and 'frame' in info[2]:
                axes = {comp[1]: axis for axis, comp in
                        enumerate(wcs.world_axis_object_components)
                        if comp[0] == name}
                frame, lon_axis, lat_axis = info[2]['frame'], axes[0], axes[1]
                for axis in (lon_axis, lat_axis):
                    unit = units.Unit(wcs.world_axis_units[axis])
                    to_deg[axis] = unit.to(units.degree)

                if (wcs.world_axis_physical_types[lon_axis] == 'pos.ecliptic.lon' and
                    isinstance(frame, _equatorial_frames)):
                    # astropy gives the equatorial frame that the ecliptic
                    # coordinates of a FITS WCS are based on
                    frame = coordinates.BarycentricMeanEcliptic(
                        equinox=getattr(frame, 'equinox', 'J2000'))
                break

        if frame is None:
            # astropy doesn't know the frame, so go by the name from the header
            frame_class = coordinates.frame_transform_graph.lookup_name(
                self.coordsys)
            if frame_class is not None:
                frame = frame_class()

        self._axis_info = (frame, lon_axis, lat_axis, to_deg)
        self._axis_info_wcs = self.wcs
        return self._axis_info

    def _pix_to_world(self, pts, coords, naxispath=None):
        """Convert an array of pixel coordinates to one of world coordinates
        (with all of the world axes).
        """
        origin = 0 if coords == 'data' else 1
        pts = np.asarray(pts, dtype=float)
        if naxispath:
            pts = np.hstack((pts, np.zeros((len(pts), len(naxispath)))))

        if isinstance(self.wcs, pywcs.WCS):
            # NOTE: unlike pixel_to_world_values(), this also works for
            # points outside of the bounds of the WCS, if it has any
            return self.wcs.all_pix2world(pts, origin)

        wcs = self._get_low_level_wcs()
        res = wcs.pixel_to_world_values(*(pts - origin).T)
        if wcs.world_n_dim == 1:
            res = [res]
        return np.asarray(res, dtype=float).T * self._get_axis_info()[3]

    def _world_to_pix(self, pts, coords, naxispath=None):
        """Convert an array of world coordinates to one of pixel coordinates
        (of the first two axes).
        """
        origin = 0 if coords == 'data' else 1
        pts = np.asarray(pts, dtype=float)
        if naxispath:
            pts = np.hstack((pts, np.zeros((len(pts), len(naxispath)))))

        if isinstance(self.wcs, pywcs.WCS):
            try:
                res = self.wcs.all_world2pix(pts, origin, maxiter=20,
                                             detect_divergence=True,
                                             quiet=False)
            except pywcs.NoConvergence as e:
                res = e.best_solution
            return res[:, :2]

        wcs = self._get_low_level_wcs()
        pts = pts / self._get_axis_info()[3]
        res = wcs.world_to_pixel_values(*pts.T)
        return np.asarray(res, dtype=float).T[:, :2] + origin

    def _world_to_system(self, wcspt, system):
        """Convert an array of world coordinates (with all of the world axes)
        to an astropy coordinate in the named system.
        """
        if system is None:
            system = 'icrs'
        to_class = coordinates.frame_transform_graph.lookup_name(system)
        if to_class is None:
            raise common.WCSError("Unknown coordinate system '%s'" % (system))

        frame, lon_axis, lat_axis, _ = self._get_axis_info()
        if frame is None:
            raise common.WCSError("No known sky coordinates in WCS")

        # NOTE: the frame includes the equinox, etc.
        coord = frame.realize_frame(coordinates.UnitSphericalRepresentation(
            wcspt[..., lon_axis] * units.degree,
            wcspt[..., lat_axis] * units.degree))

        to_frame = common.get_astropy_frame(to_class)
        if not frame.is_equivalent_frame(to_frame):
            coord = coord.transform_to(to_frame)
        return coord

    def spectral_coord(self, idxs, coords='data'):
        try:
            return float(self._pix_to_world([idxs], coords)[0, 2])

        except Exception as e:
            self.logger.debug(
                "Error calculating spectral coordinate: %s" % (str(e)))
            raise common.WCSError(e)

    def pixtoradec(self, idxs, coords='data'):
        try:
            sky = self._pix_to_world([idxs], coords)

        except Exception as e:
            self.logger.debug("Error calculating pixtoradec: %s" % (str(e)))
            raise common.WCSError(e)

        return float(sky[0, 0]), float(sky[0, 1])

    def radectopix(self, ra_deg, dec_deg, coords='data', naxispath=None):
        try:
            pix = self._world_to_pix([(ra_deg, dec_deg)], coords,
                                     naxispath=naxispath)

        except Exception as e:
            self.logger.debug("Error calculating radectopix: %s" % (str(e)))
            raise common.WCSError(e)

        return float(pix[0, 0]), float(pix[0, 1])

    def pixtocoords(self, idxs, system=None, coords='data'):
        if self.coordsys == 'raw':
            raise common.WCSError("No usable WCS")

        try:
            wcspt = self._pix_to_world([idxs], coords)

        except Exception as e:
            self.logger.debug("Error calculating pixtocoords: %s" % (str(e)))
            raise common.WCSError(e)

        return self._world_to_system(wcspt[0], system)

    def pixtosystem(self, idxs, system=None, coords='data'):
        if self.coordsys == 'pixel':
            return self.pixtoradec(idxs, coords=coords)

        c = self.pixtocoords(idxs, system=system, coords=coords)
        r = c.data.represent_as(coordinates.UnitSphericalRepresentation)
        return r.lon.deg, r.lat.deg

    def datapt_to_wcspt(self, datapt, coords='data', naxispath=None):
        try:
            return self._pix_to_world(datapt, coords, naxispath=naxispath)

        except Exception as e:
            self.logger.debug(
                "Error calculating datapt_to_wcspt: %s" % (str(e)))
            raise common.WCSError(e)

    def wcspt_to_datapt(self, wcspt, coords='data', naxispath=None):
        try:
            return self._world_to_pix(wcspt, coords, naxispath=naxispath)

        except Exception as e:
            self.logger.debug(
                "Error calculating wcspt_to_datapt: %s" % (str(e)))
            raise common.WCSError(e)

    def _get_sky_frame(self, frame):
        """Get the frame of the sky coordinates of the WCS, and whether
        `frame` is equivalent to it (so that sky coordinates in `frame` need
        no transform).
        """
        wcs_frame = self._get_axis_info()[0]
        if wcs_frame is None:
            raise common.WCSError("No known sky coordinates in WCS")
        # NOTE: frames are immutable, and checking them for equivalence
        # takes much longer than the rest of a conversion of a few points
        key = (id(frame), id(wcs_frame))
        res = self._frame_equiv.get(key, None)
        if res is None or res[0] is not frame or res[1] is not wcs_frame:
            res = (frame, wcs_frame, frame.is_equivalent_frame(wcs_frame))
            if len(self._frame_equiv) >= 256:
                # (each canvas object in 'sky' coordinates can have a frame
                # of its own)
                self._frame_equiv.clear()
            self._frame_equiv[key] = res
        return wcs_frame, res[2]

    def lonlat_to_datapt(self, lon, lat, frame, coords='data',
                         naxispath=None):
        wcs_frame, same = self._get_sky_frame(frame)
        _, lon_axis, lat_axis, _ = self._get_axis_info()

        try:
            lon = np.atleast_1d(np.asarray(lon, dtype=float))
            lat = np.atleast_1d(np.asarray(lat, dtype=float))
            if not same:
                coord = frame.realize_frame(
                    coordinates.UnitSphericalRepresentation(
                        lon * units.deg, lat * units.deg))
                lon, lat = common.skycoord_to_lonlat(coord, wcs_frame)

            if self._get_low_level_wcs().world_n_dim == 2:
                wcspt = np.empty((len(lon), 2))
            else:
                # the world coordinates of the other axes (e.g. spectral)
                # are those of the image plane given by naxispath
                wcspt = self._pix_to_world([(0., 0.)], coords,
                                           naxispath=naxispath)[0]
                wcspt = np.tile(wcspt, (len(lon), 1))
            wcspt[:, lon_axis] = lon
            wcspt[:, lat_axis] = lat
            return self._world_to_pix(wcspt, coords)

        except Exception as e:
            self.logger.debug(
                "Error calculating lonlat_to_datapt: %s" % (str(e)))
            raise common.WCSError(e)

    def datapt_to_lonlat(self, datapt, frame, coords='data',
                         naxispath=None):
        wcs_frame, same = self._get_sky_frame(frame)
        _, lon_axis, lat_axis, _ = self._get_axis_info()

        try:
            wcspt = self._pix_to_world(datapt, coords, naxispath=naxispath)
            lon, lat = wcspt[:, lon_axis], wcspt[:, lat_axis]
            if same:
                return np.mod(lon, 360.), lat
            coord = wcs_frame.realize_frame(
                coordinates.UnitSphericalRepresentation(
                    lon * units.deg, lat * units.deg))
            return common.skycoord_to_lonlat(coord, frame)

        except Exception as e:
            self.logger.debug(
                "Error calculating datapt_to_lonlat: %s" % (str(e)))
            raise common.WCSError(e)

    def skycoord_to_datapt(self, coord, coords='data', naxispath=None):
        wcs_frame, _ = self._get_sky_frame(common.get_sky_frame(coord))
        try:
            lon, lat = common.skycoord_to_lonlat(coord, wcs_frame)

        except Exception as e:
            self.logger.debug(
                "Error calculating skycoord_to_datapt: %s" % (str(e)))
            raise common.WCSError(e)

        return self.lonlat_to_datapt(lon, lat, wcs_frame, coords=coords,
                                     naxispath=naxispath)

    def datapt_to_skycoord(self, datapt, frame=None, coords='data',
                           naxispath=None):
        wcs_frame = self._get_axis_info()[0]
        if wcs_frame is None:
            raise common.WCSError("No known sky coordinates in WCS")
        frame = wcs_frame if frame is None else common.get_sky_frame(frame)
        lon, lat = self.datapt_to_lonlat(datapt, frame, coords=coords,
                                         naxispath=naxispath)
        try:
            return common.lonlat_to_skycoord(lon, lat, frame)

        except Exception as e:
            self.logger.debug(
                "Error calculating datapt_to_skycoord: %s" % (str(e)))
            raise common.WCSError(e)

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

        """
        if self.coordsys == 'raw':
            raise common.WCSError("No usable WCS")

        wcspt = self.datapt_to_wcspt(datapt, coords=coords,
                                     naxispath=naxispath)
        return self._world_to_system(wcspt, system)


# register our WCS with ginga
common.register_wcs('astropy', AstropyWCS, coord_types)
