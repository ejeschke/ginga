#
# mixins.py -- classes for basic shapes drawn on ginga canvases.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import math
import numpy as np
from copy import deepcopy

from astropy import units

from ginga.canvas.CanvasObject import Point, MovePoint, ScalePoint
from ginga import trcalc
from ginga.util.wcsmod import common as wcs_common


def sky_points(pts, kwdargs):
    """
    Convert the points of an object in 'sky' or 'wcs' coordinates given as
    astropy sky coordinates or angles to the numbers that the object holds.

    NOTE: astropy values are only looked for in an object in 'sky' or 'wcs'
    coordinates, so that making an object in other coordinates from numbers
    takes no checks of its points.

    Parameters
    ----------
    pts : sequence or `~astropy.coordinates.SkyCoord`
        The points of the object: a sequence with a point for each, or an
        array `~astropy.coordinates.SkyCoord` with a coordinate for each.
        In 'sky' coordinates, a point can be a scalar
        `~astropy.coordinates.SkyCoord` (or a frame with coordinates); in
        'sky' and 'wcs' coordinates, a pair of astropy angles (e.g. an
        `~astropy.coordinates.Angle` or a `~astropy.units.Quantity` with
        angular units for each of the longitude and latitude).  The points
        are all of one kind, or all numbers.

    kwdargs : dict
        The keyword arguments of the object.  For points given as sky
        coordinates, its 'sky_frame' is set to their frame, unless one is
        given, in which case they are transformed to it.  Angles are in the
        frame given by 'sky_frame' ('sky' coordinates; ICRS by default) or
        that of the WCS of the image ('wcs' coordinates).

    Returns
    -------
    pts : sequence or `~numpy.ndarray`
        `pts` as given, if they are numbers or the object is not in 'sky' or
        'wcs' coordinates, or an array of (lon, lat) in degrees, one row for
        each point.

    Raises
    ------
    ValueError
        If points of different kinds are given, sky coordinates are given
        for an object in 'wcs' coordinates, or a point has an angle and a
        number or a value that is not an angle.

    """
    coord = kwdargs.get('coord', None)
    if coord not in ('sky', 'wcs'):
        return pts

    if wcs_common.is_sky_coord(pts):
        kind, coords = 'sky', [pts]
    else:
        if isinstance(pts, np.ndarray):
            # (numbers)
            return pts
        pts = list(pts)
        kinds = set(_point_kind(pt) for pt in pts)
        if len(kinds) == 0 or kinds == {'number'}:
            return pts
        if len(kinds) > 1:
            raise ValueError("Points can't mix astropy sky coordinates, "
                             "angles and numbers")
        kind, coords = kinds.pop(), pts

    if kind == 'angle':
        return np.asarray([_angle_point(pt) for pt in pts], dtype=float)

    if coord != 'sky':
        raise ValueError("Points given as astropy sky coordinates are in "
                         "coord='sky' (coord='wcs' is in the frame of the "
                         "WCS of the image)")

    frame = kwdargs.get('sky_frame', None)
    frame = wcs_common.get_sky_frame(coords[0] if frame is None else frame)
    lon, lat = [], []
    for c in coords:
        c_lon, c_lat = wcs_common.skycoord_to_lonlat(c, frame)
        lon.append(np.atleast_1d(c_lon))
        lat.append(np.atleast_1d(c_lat))
    lon, lat = np.concatenate(lon), np.concatenate(lat)

    kwdargs['sky_frame'] = frame
    return np.column_stack((lon, lat))


def float_points(pts, kwdargs):
    """
    Get the points of an object as an array of floats, from numbers, or from
    astropy sky coordinates or angles for an object in 'sky' or 'wcs'
    coordinates (see :func:`sky_points`).

    Parameters
    ----------
    pts : sequence or `~astropy.coordinates.SkyCoord`
        The points of the object.

    kwdargs : dict
        The keyword arguments of the object.

    Returns
    -------
    pts : `~numpy.ndarray`
        The points, one row for each.

    Raises
    ------
    ValueError
        If astropy values are given for an object that is not in 'sky' or
        'wcs' coordinates (or see :func:`sky_points`).

    """
    pts = sky_points(pts, kwdargs)
    try:
        return np.asarray(pts, dtype=float)

    except (TypeError, ValueError) as e:
        # NOTE: astropy values are only looked for here, when the points
        # are not numbers
        if _has_astropy_values(pts):
            raise ValueError(
                "Points given as astropy sky coordinates or angles are for "
                "an object in coord='sky' (or coord='wcs', for angles in the "
                "frame of the WCS of the image), not coord=%r" % (
                    kwdargs.get('coord', None))) from e
        raise


def _point_kind(pt):
    """The kind of point `pt`: 'sky' (sky coordinates), 'angle' (a pair of
    angles, as far as can be told from its first values) or 'number'."""
    if wcs_common.is_sky_coord(pt):
        return 'sky'
    if (isinstance(pt, (tuple, list)) and
            any(isinstance(val, units.Quantity) for val in pt[:2])):
        return 'angle'
    return 'number'


def _angle_point(pt):
    """Point `pt`, whose longitude and latitude are astropy angles, with
    them in degrees (and any other values as they are)."""
    if not all(isinstance(val, units.Quantity) for val in pt[:2]):
        raise ValueError("Both coordinates of a point given as astropy "
                         "angles must be angles: %r" % (pt,))
    return [_to_degrees(val) for val in pt[:2]] + list(pt[2:])


def _to_degrees(val):
    """Astropy angle `val` in degrees."""
    try:
        return val.to_value(units.deg)

    except units.UnitConversionError as e:
        raise ValueError("Not an angle: %s (%s)" % (val, e)) from e


def _has_astropy_values(pts):
    """Whether points `pts` include astropy sky coordinates or angles."""
    if wcs_common.is_sky_coord(pts):
        return True
    try:
        return any(_point_kind(pt) != 'number' for pt in pts)

    except TypeError:
        return False


def angle_value(val, kwdargs):
    """
    Convert a size or an angle of an object in 'sky' or 'wcs' coordinates
    given as an astropy angle to degrees.

    NOTE: astropy values are only looked for in an object in 'sky' or 'wcs'
    coordinates, whose sizes are angles on the sky (see :func:`sky_points`).

    Parameters
    ----------
    val : float or `~astropy.units.Quantity`
        The value: a number, or an astropy angle (e.g. an
        `~astropy.coordinates.Angle`, or ``5 * u.arcsec``).

    kwdargs : dict
        The keyword arguments of the object.

    Returns
    -------
    val : float
        The value, in degrees if it is an astropy angle.

    Raises
    ------
    ValueError
        If `val` is a quantity that is not an angle.

    """
    if kwdargs.get('coord', None) not in ('sky', 'wcs'):
        return val
    if isinstance(val, units.Quantity):
        return _to_degrees(val)
    return val


def draw_offset(cxt):
    """
    The offsets (x, y) of the current position of drawing context `cxt`
    from its start, in the coordinates of the drawing (e.g. tangent plane
    offsets in degrees for 'wcs' coordinates, as an object's radius is):
    for an object's ``idraw()`` to take its size from.
    """
    start = (cxt.start_x, cxt.start_y)
    cur = (cxt.x, cxt.y)
    crdmap = cxt.get('crdmap', None)
    if crdmap is None:
        return tuple(np.subtract(cur, start))
    return crdmap.calc_offset(start, cur)


#
#   ==== MIXIN CLASSES FOR BASE OBJECTS ====
#
class OnePointMixin:

    # --- For backward compatibility ---
    def __get_x(self):
        return self.points[0][0]

    def __set_x(self, val):
        self.points[0][0] = val

    x = property(__get_x, __set_x)

    def __get_y(self):
        return self.points[0][1]

    def __set_y(self, val):
        self.points[0][1] = val

    y = property(__get_y, __set_y)
    # ----------------------------------

    def get_center_pt(self):
        points = self.get_data_points()
        return points[0]

    def setup_edit(self, detail):
        detail.center_pos = self.get_center_pt()
        detail.points = deepcopy(self.get_data_points())

    def set_edit_point(self, i, pt, detail):
        if i == 0:
            self.move_to_pt(pt)
        else:
            raise ValueError("No point corresponding to index %d" % (i))

    def get_edit_points(self, viewer):
        return [MovePoint(*self.get_center_pt())]

    def get_llur(self):
        x, y = self.crdmap.to_data((self.x, self.y))
        return (x - 0.5, y - 0.5, x + 0.5, y + 0.5)

    def rotate_by_deg(self, thetas):
        pass

    def scale_by_factors(self, factors):
        pass


class TwoPointMixin:

    # --- For backward compatibility ---
    def __get_x1(self):
        return self.points[0][0]

    def __set_x1(self, val):
        self.points[0][0] = val

    x1 = property(__get_x1, __set_x1)

    def __get_y1(self):
        return self.points[0][1]

    def __set_y1(self, val):
        self.points[0][1] = val

    y1 = property(__get_y1, __set_y1)

    def __get_x2(self):
        return self.points[1][0]

    def __set_x2(self, val):
        self.points[1][0] = val

    x2 = property(__get_x2, __set_x2)

    def __get_y2(self):
        return self.points[1][1]

    def __set_y2(self, val):
        self.points[1][1] = val

    y2 = property(__get_y2, __set_y2)
    # ----------------------------------

    def get_center_pt(self):
        points = self.get_data_points(points=[
            ((self.x1 + self.x2) / 2., (self.y1 + self.y2) / 2.),
        ])
        return points[0]

    def set_edit_point(self, i, pt, detail):
        if i == 0:
            self.move_to_pt(pt)
        elif i in (1, 2):
            self.set_point_by_index(i - 1, pt)
        elif i == 3:
            scalef = self.calc_scale_from_pt(pt, detail)
            self.rescale_by_factors((scalef, scalef), detail)
        elif i == 4:
            delta_deg = self.calc_rotation_from_pt(pt, detail)
            self.rerotate_by_deg([delta_deg], detail)
        else:
            raise ValueError("No point corresponding to index %d" % (i))

    def get_edit_points(self, viewer):
        move_pt, scale_pt, rotate_pt = self.get_move_scale_rotate_pts(viewer)
        points = self.get_data_points()
        return [move_pt,
                Point(*points[0]),
                Point(*points[1]),
                scale_pt,
                rotate_pt,
                ]

    def setup_edit(self, detail):
        detail.center_pos = self.get_center_pt()
        detail.points = deepcopy(self.get_data_points())

    def get_llur(self):
        points = self.get_data_points()
        x1, y1 = points[0]
        x2, y2 = points[1]
        return self.swapxy(x1, y1, x2, y2)


class OnePointOneRadiusMixin(OnePointMixin):

    def __init__(self):
        OnePointMixin.__init__(self)

    def set_edit_point(self, i, pt, detail):
        if i == 0:
            self.move_to_pt(pt)
        elif i == 1:
            scalef = self.calc_scale_from_pt(pt, detail)
            self.radius = detail.radius * scalef
        elif i == 2:
            delta_deg = self.calc_rotation_from_pt(pt, detail)
            self.rotate_by_deg([delta_deg])
        else:
            raise ValueError("No point corresponding to index %d" % (i))

    def get_edit_points(self, viewer):
        move_pt, scale_pt, rotate_pt = self.get_move_scale_rotate_pts(viewer)
        points = self.get_data_points(points=(
            self.crdmap.offset_pt((self.x, self.y), (self.radius, 0)),
        ))
        return [move_pt,
                ScalePoint(*points[0]),
                rotate_pt,
                ]

    def setup_edit(self, detail):
        detail.center_pos = self.get_center_pt()
        detail.radius = self.radius
        detail.points = deepcopy(self.get_data_points())

    def get_llur(self):
        points = (self.crdmap.offset_pt((self.x, self.y),
                                        (-self.radius, -self.radius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (self.radius, -self.radius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (self.radius, self.radius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (-self.radius, self.radius)))
        mpts = np.asarray(self.get_data_points(points=points))

        if hasattr(self, 'rot_deg'):
            xd, yd = self.crdmap.to_data((self.x, self.y))
            mpts = trcalc.rotate_coord(mpts, [self.rot_deg], [xd, yd])

        a, b = trcalc.get_bounds(mpts)
        return (a[0], a[1], b[0], b[1])

    def rotate_by_deg(self, thetas):
        pass

    def scale_by_factors(self, factors):
        self.radius *= np.asarray(factors).max()


class OnePointTwoRadiusMixin(OnePointMixin):

    def __init__(self):
        OnePointMixin.__init__(self)

    def set_edit_point(self, i, pt, detail):
        if i == 0:
            self.move_to_pt(pt)
        elif i == 1:
            scale_x, scale_y = self.calc_dual_scale_from_pt(pt, detail)
            self.xradius = detail.xradius * scale_x
        elif i == 2:
            scale_x, scale_y = self.calc_dual_scale_from_pt(pt, detail)
            self.yradius = detail.yradius * scale_y
        elif i == 3:
            scale_x, scale_y = self.calc_dual_scale_from_pt(pt, detail)
            self.xradius = detail.xradius * scale_x
            self.yradius = detail.yradius * scale_y
        elif i == 4:
            scalef = self.calc_scale_from_pt(pt, detail)
            self.xradius = detail.xradius * scalef
            self.yradius = detail.yradius * scalef
        elif i == 5:
            delta_deg = self.calc_rotation_from_pt(pt, detail)
            self.rotate_by_deg([delta_deg])
        else:
            raise ValueError("No point corresponding to index %d" % (i))

    def get_edit_points(self, viewer):
        move_pt, scale_pt, rotate_pt = self.get_move_scale_rotate_pts(viewer)

        points = (self.crdmap.offset_pt((self.x, self.y),
                                        (self.xradius, 0)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (0, self.yradius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (self.xradius, self.yradius)),
                  )
        points = self.get_data_points(points=points)
        return [move_pt,    # location
                Point(*points[0]),  # adj xradius
                Point(*points[1]),  # adj yradius
                Point(*points[2]),  # adj both
                scale_pt,
                rotate_pt,
                ]

    def setup_edit(self, detail):
        detail.center_pos = self.get_center_pt()
        detail.xradius = self.xradius
        detail.yradius = self.yradius
        detail.points = deepcopy(self.get_data_points())

    def rotate_by_deg(self, thetas):
        new_rot = math.fmod(self.rot_deg + thetas[0], 360.0)
        self.rot_deg = new_rot
        return new_rot

    def scale_by_factors(self, factors):
        self.xradius *= factors[0]
        self.yradius *= factors[1]

    def get_llur(self):
        points = (self.crdmap.offset_pt((self.x, self.y),
                                        (-self.xradius, -self.yradius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (self.xradius, -self.yradius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (self.xradius, self.yradius)),
                  self.crdmap.offset_pt((self.x, self.y),
                                        (-self.xradius, self.yradius)))
        mpts = np.asarray(self.get_data_points(points=points))

        if hasattr(self, 'rot_deg'):
            xd, yd = self.crdmap.to_data((self.x, self.y))
            mpts = trcalc.rotate_coord(mpts, [self.rot_deg], [xd, yd])

        a, b = trcalc.get_bounds(mpts)
        return (a[0], a[1], b[0], b[1])


class PolygonMixin:
    """Mixin for polygon-based objects.
    """
    def __init__(self):
        pass

    def insert_pt(self, idx, pt):
        points = np.asarray(self.points)
        self.points = np.insert(points, idx, pt, axis=0)

    def delete_pt(self, idx):
        points = np.asarray(self.points)
        self.points = np.delete(points, idx, axis=0)

    def get_center_pt(self):
        # default is geometric average of points
        P = np.asarray(self.get_data_points())
        x = P[:, 0]
        y = P[:, 1]
        ctr_x = np.sum(x) / float(len(x))
        ctr_y = np.sum(y) / float(len(y))
        return ctr_x, ctr_y

    def get_llur(self):
        a, b = trcalc.get_bounds(self.get_data_points())
        return (a[0], a[1], b[0], b[1])

    def contains_pts(self, pts):
        if len(pts) == 0:
            return np.array([], dtype=bool)
        points = self.get_data_points()
        if len(points) == 0:
            return np.asarray([False] * len(pts))

        # NOTE: we use a version of the ray casting algorithm
        # See: http://alienryderflex.com/polygon/
        x_arr, y_arr = np.asarray(pts).T
        x_arr, y_arr = (x_arr.astype(float, copy=False),
                        y_arr.astype(float, copy=False))
        xa, ya = x_arr, y_arr

        result = np.empty(y_arr.shape, dtype=bool)
        result.fill(False)

        xj, yj = points[-1]
        for point in points:
            xi, yi = point
            tf = np.logical_and(
                np.logical_or(np.logical_and(yi < ya, yj >= ya),
                              np.logical_and(yj < ya, yi >= ya)),
                np.logical_or(xi <= xa, xj <= xa))
            # NOTE: get a divide by zero here for some elements whose tf=False
            # Need to figure out a way to conditionally do those w/tf=True
            cross = ((xi + (ya - yi).astype(float, copy=False) /
                      (yj - yi) * (xj - xi)) < xa)

            idx = np.nonzero(tf)
            result[idx] ^= cross[idx]
            xj, yj = xi, yi

        return result

    def set_edit_point(self, i, pt, detail):
        num_points = len(self.points)
        if i == 0:
            self.move_to_pt(pt)
        elif i - 1 < num_points:
            self.set_point_by_index(i - 1, pt)
        elif i == num_points + 1:
            scalef = self.calc_scale_from_pt(pt, detail)
            self.rescale_by_factors((scalef, scalef), detail)
        elif i == num_points + 2:
            delta_deg = self.calc_rotation_from_pt(pt, detail)
            self.rerotate_by_deg([delta_deg], detail)
        else:
            raise ValueError("No point corresponding to index %d" % (i))

    def get_edit_points(self, viewer):
        move_pt, scale_pt, rotate_pt = self.get_move_scale_rotate_pts(viewer)
        points = self.get_data_points()
        return [move_pt] + list(points) + [scale_pt, rotate_pt]

    def setup_edit(self, detail):
        detail.center_pos = self.get_center_pt()
        detail.points = deepcopy(self.get_data_points())


# END
