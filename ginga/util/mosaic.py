#
# mosaic.py -- Classes for quick and dirty mosaicing of FITS images
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import collections
import concurrent.futures
import math
import threading
import time

import numpy as np

from ginga import AstroImage, trcalc
from ginga.util import wcs, loader, dp, iqcalc
from ginga.util.io import io_fits
from ginga.util.wcsmod.common import (WCSError, decompose_matrix,
                                      wrap_angle)
from ginga.misc import Callback, Settings


class MosaicInterrupted(Exception):
    """Raised by a mosaicer when it is stopped by the caller."""
    pass


def fill_value(dtype):
    """Return the value for pixels of a mosaic not covered by a tile:
    NaN for floating point data and 0 for integer data (which can't
    hold a NaN)."""
    if issubclass(np.dtype(dtype).type, np.floating):
        return np.nan
    return 0


def get_warp_indexes(shape_in, wcs_in, wcs_out):
    """Get numpy index arrays to warp an image into another projection.

    For every pixel coordinate for numpy array shape ``shape_in``,
    convert to wcs coordinates according to ``wcs_in`` and then back
    to pixel coordinates according to ``wcs_out``.

    Parameters
    ----------
    shape_in : numpy ndarray shape
        The shape of the array to be projected

    wcs_in : subclass of `~ginga.util.wcsmod.common.BaseWCS`
        Ginga WCS wrapper that is associated with the input array

    wcs_out : subclass of `~ginga.util.wcsmod.common.BaseWCS`
        Ginga WCS wrapper that is associated with the output

    Returns
    -------
    Returns a 3-tuple (old_pts, coords, new_pts), where all three
    arrays are Nx2
    """
    ht, wd = shape_in[:2]
    yi, xi = np.mgrid[0:ht, 0:wd]
    old_pts = np.array((xi.ravel(), yi.ravel())).T

    # convert data coords of pixels as sky coords
    coords = wcs_in.datapt_to_wcspt(old_pts)

    # calc these sky points in data x, y according to the *wcs_ref*
    new_pts = wcs_out.wcspt_to_datapt(coords)

    return (old_pts, coords, new_pts)


def _interp_grid(grid, step, ht, wd):
    """Bilinearly interpolate ``grid``, sampled every ``step`` pixels on
    both axes, to a full (ht, wd) array (float32)."""
    gh, gw = grid.shape
    gx = np.arange(wd, dtype=np.float64) / step
    i0 = np.minimum(np.floor(gx).astype(np.intp), gw - 2)
    fx = (gx - i0).astype(np.float32)
    gy = np.arange(ht, dtype=np.float64) / step
    j0 = np.minimum(np.floor(gy).astype(np.intp), gh - 2)
    fy = (gy - j0).astype(np.float32)[:, np.newaxis]
    grid = grid.astype(np.float32)
    # interpolate along x for every grid row, then along y
    rows = grid[:, i0] * (1.0 - fx) + grid[:, i0 + 1] * fx
    return rows[j0] * (1.0 - fy) + rows[j0 + 1] * fy


def _warp_extent(wd, ht, wcs_in, wcs_out, step, border=0.0):
    """Get the extent, in pixels of ``wcs_out``, of an image of size
    (wd, ht), by mapping points along its edges.

    The edges go through the centers of the outermost pixels, or ``border``
    pixels outside of these.  Returns ((xmin, ymin), (xmax, ymax)).
    """
    xs = np.unique(np.append(np.arange(0, wd, step), wd - 1)).astype(float)
    ys = np.unique(np.append(np.arange(0, ht, step), ht - 1)).astype(float)
    if border != 0:
        xs = np.concatenate([[-border], xs, [wd - 1 + border]])
        ys = np.concatenate([[-border], ys, [ht - 1 + border]])
    edge = np.concatenate([np.array((xs, np.full_like(xs, ys[0]))).T,
                           np.array((xs, np.full_like(xs, ys[-1]))).T,
                           np.array((np.full_like(ys, xs[0]), ys)).T,
                           np.array((np.full_like(ys, xs[-1]), ys)).T])
    out_edge = wcs_out.wcspt_to_datapt(wcs_in.datapt_to_wcspt(edge))
    return np.nanmin(out_edge, axis=0), np.nanmax(out_edge, axis=0)


def _warp_coords(wcs_in, wcs_out, pos, wd, ht, step):
    """Get the position in the input image of every pixel of an output
    image of size (wd, ht), whose first pixel is at ``pos`` in ``wcs_out``.

    The mapping is computed exactly with the WCS on a grid every ``step``
    pixels and interpolated in between.

    Returns a 3-tuple (in_x, in_y, in_pts): two (ht, wd) arrays (float32)
    and the exact positions of the grid, as a (rows, columns, 2) array.
    """
    gw = max(2, int(math.ceil((wd - 1) / step)) + 1)
    gh = max(2, int(math.ceil((ht - 1) / step)) + 1)
    gyi, gxi = np.mgrid[0:gh, 0:gw]
    grid_pts = np.array(((gxi.ravel() * step) + pos[0],
                         (gyi.ravel() * step) + pos[1])).T
    in_pts = wcs_in.wcspt_to_datapt(wcs_out.datapt_to_wcspt(grid_pts))
    in_pts = np.asarray(in_pts).reshape(gh, gw, 2)
    in_x = _interp_grid(in_pts[..., 0], step, ht, wd)
    in_y = _interp_grid(in_pts[..., 1], step, ht, wd)
    return in_x, in_y, in_pts


def warp_image(data_in, wcs_in, wcs_out, fill=None, step=16):
    """Warp image in 2D numpy array ``data_in`` to a new array.

    Warps ``data_in`` using ``wcs_in`` and projecting into ``wcs_out``.
    Each pixel of the output is sampled from the nearest pixel of the
    input (inverse mapping), so the output has no holes.  The mapping is
    computed exactly with the WCS on a grid every ``step`` pixels and
    interpolated in between; distortions vary slowly enough over a
    detector that this is far more accurate than the nearest pixel
    sampling.

    Parameters
    ----------
    data_in : numpy 2D ndarray
        The array to be warped (projected)

    wcs_in : subclass of `~ginga.util.wcsmod.common.BaseWCS`
        Ginga WCS wrapper that is associated with the input array

    wcs_out : subclass of `~ginga.util.wcsmod.common.BaseWCS`
        Ginga WCS wrapper that is associated with the output

    fill : scalar value or `None` (optional, defaults to `None`)
        The value for output pixels outside of the input image
        (`None` selects NaN for float types and 0 for integer types)

    step : `int` (optional, defaults to 16)
        The spacing, in output pixels, of the grid on which the WCS
        mapping is computed exactly (1 computes it for every pixel)

    Returns
    -------
    Returns a 2-tuple (data_out, (x0, y0)).  ``data_out`` is the warped
    image, with an alpha mask layer attached, which is 0 for pixels outside
    of the input image.  ``(x0, y0)`` is the integer position of
    ``data_out[0, 0]`` in the pixel coordinates of ``wcs_out``.
    """
    ht, wd = data_in.shape[:2]
    step = max(int(step), 1)

    # footprint of the input in the output
    (xmin, ymin), (xmax, ymax) = _warp_extent(wd, ht, wcs_in, wcs_out, step)
    x0, y0 = int(math.floor(xmin)), int(math.floor(ymin))
    x1, y1 = int(math.ceil(xmax)), int(math.ceil(ymax))
    new_wd, new_ht = x1 - x0 + 1, y1 - y0 + 1

    in_x, in_y, _ = _warp_coords(wcs_in, wcs_out, (x0, y0), new_wd, new_ht,
                                 step)

    # nearest input pixel for each output pixel
    with np.errstate(invalid='ignore'):
        xi = np.rint(in_x)
        yi = np.rint(in_y)
        valid = (xi >= 0) & (xi <= wd - 1) & (yi >= 0) & (yi <= ht - 1)
    in_x = in_y = None
    xi = xi[valid].astype(np.intp)
    yi = yi[valid].astype(np.intp)

    if fill is None:
        # select a suitable fill value if one is not provided
        fill = fill_value(data_in.dtype)

    data_out = np.full((new_ht, new_wd, 2), fill, dtype=data_in.dtype)
    data_out[..., 0][valid] = data_in[yi, xi]

    # alpha layer: full opacity where we have data and 0 elsewhere
    mn_v, mx_v = trcalc.get_minmax_dtype(data_out.dtype)
    data_out[..., 1] = np.where(valid, mx_v, 0)

    return (data_out, (x0, y0))


def rotate_tile(data_np, theta_deg):
    """Rotate ``data_np`` by ``theta_deg`` about its center.

    Does the same rotation as `ginga.trcalc.rotate` (nearest pixel), but
    into the smallest array that holds the result, rather than a square
    the size of the diagonal, which is much faster for a long tile.
    Pixels outside of the input are zero (so an alpha layer, if
    ``data_np`` has one, is transparent there).  The center of the input,
    as `ginga.trcalc.get_center` gives it, is at the center of the output.
    """
    if math.fmod(theta_deg, 360.0) == 0.0:
        return data_np

    ht, wd = data_np.shape[:2]
    ocx, ocy = trcalc.get_center(data_np)
    t = math.radians(theta_deg)
    cos_t, sin_t = math.cos(t), math.sin(t)

    # input pixel for output pixel o (relative to the centers) is R o;
    # find the extent of the output from the corners of the input
    cx = np.array((0, wd - 1, 0, wd - 1)) - ocx
    cy = np.array((0, 0, ht - 1, ht - 1)) - ocy
    ox = cx * cos_t + cy * sin_t
    oy = -cx * sin_t + cy * cos_t
    new_wd = int(math.ceil(ox.max() - ox.min())) + 1
    new_ht = int(math.ceil(oy.max() - oy.min())) + 1
    ncx, ncy = new_wd // 2, new_ht // 2

    xs = np.arange(new_wd, dtype=np.float32) - ncx
    ys = (np.arange(new_ht, dtype=np.float32) - ncy)[:, np.newaxis]
    cos_t, sin_t = np.float32(cos_t), np.float32(sin_t)
    xi = np.rint(xs * cos_t - ys * sin_t + ocx)
    yi = np.rint(xs * sin_t + ys * cos_t + ocy)
    valid = (xi >= 0) & (xi <= wd - 1) & (yi >= 0) & (yi <= ht - 1)

    newdata = np.zeros((new_ht, new_wd) + data_np.shape[2:],
                       dtype=data_np.dtype)
    newdata[valid] = data_np[yi[valid].astype(np.intp),
                             xi[valid].astype(np.intp)]
    return newdata


def orient_tile(data_np, matrix, alpha=None, logger=None):
    """Scale, flip and rotate ``data_np`` to match a reference image.

    Operations that would move the corners of the tile by less than half a
    pixel are not done.

    Parameters
    ----------
    data_np : numpy ndarray
        The data of the tile

    matrix : numpy ndarray
        A (2, 2) array that converts an offset in pixels of the tile to one
        in pixels of the reference image (see
        `~ginga.util.wcsmod.common.BaseWCS.get_relative_matrix`)

    alpha : scalar value or `None` (optional, defaults to `None`)
        If not `None`, then an alpha layer with this value is added if the
        tile has to be rotated (it is 0 for pixels outside of the input)

    Returns
    -------
    Returns a 2-tuple (data_out, (x, y)).  ``(x, y)`` is the position in
    ``data_np`` of the center pixel (as `ginga.trcalc.get_center` gives it)
    of ``data_out``.  Pixels of ``data_out`` outside of the input are zero.
    """
    scale_x, scale_y, flip_x, rot_deg = decompose_matrix(matrix)
    ht, wd = data_np.shape[:2]

    # scale if necessary to scale of reference image
    new_wd, new_ht = wd * scale_x, ht * scale_y
    if abs(new_wd - wd) >= 0.5 or abs(new_ht - ht) >= 0.5:
        if logger is not None:
            logger.debug("scaling piece by x(%f), y(%f)" % (scale_x, scale_y))
        data_np, _ = trcalc.get_scaled_cutout_wdht(
            data_np, 0, 0, wd - 1, ht - 1, max(1, round(new_wd)),
            max(1, round(new_ht)), logger=logger)
    s_ht, s_wd = data_np.shape[:2]

    # rotating by 180 degrees is the same as flipping both axes
    half_diag = math.hypot(s_wd, s_ht) / 2.0

    def is_small(deg):
        return abs(math.radians(wrap_angle(deg))) * half_diag < 0.5

    flip_y = False
    if is_small(rot_deg - 180.0):
        flip_x, flip_y, rot_deg = not flip_x, True, 0.0

    if flip_x or flip_y:
        data_np = trcalc.transform(data_np, flip_x=flip_x, flip_y=flip_y)

    # the center pixel doesn't move when rotated, so find which it is
    x, y = trcalc.get_center(data_np)
    if flip_x:
        x = s_wd - 1 - x
    if flip_y:
        y = s_ht - 1 - y

    def unscale(i, scale):
        # (allows for how trcalc samples the data)
        return min((i + 0.5) * scale - 0.5, i * scale)

    x, y = unscale(x, wd / s_wd), unscale(y, ht / s_ht)

    if not is_small(rot_deg):
        if logger is not None:
            logger.debug("rotating piece by %f deg" % (rot_deg))
        if alpha is not None:
            data_np = trcalc.add_alpha(data_np, alpha=alpha)
        # (this rotates clockwise)
        data_np = rotate_tile(data_np, -rot_deg)

    return data_np, (x, y)


# Sub-pixel placement
#
# A tile is interpolated to the pixel grid of the mosaic, and comes with the
# coverage of each pixel: how much of its area is on the tile.  Coverage is
# kept as uint8, where FULL_COVERAGE means that all of the pixel is covered.
FULL_COVERAGE = 255

# offsets smaller than this (in pixels) are not worth interpolating for; a
# pixel covered by less than this is not covered (as uint8 coverage)
_MIN_OFFSET = 0.5 / FULL_COVERAGE

# cv2.remap() has this limit on the size of its input and output
_MAX_REMAP_SIZE = 32766


def _float_type(dtype):
    """Get the type in which to interpolate data of type ``dtype``."""
    dtype = np.dtype(dtype)
    if issubclass(dtype.type, np.floating):
        return np.result_type(dtype, np.float32)
    return np.dtype(np.float32 if dtype.itemsize <= 2 else np.float64)


def _to_type(data_np, dtype):
    """Convert interpolated data to ``dtype`` (rounding for integers)."""
    if issubclass(np.dtype(dtype).type, np.integer):
        data_np = np.rint(data_np)
    return data_np.astype(dtype, copy=False)


def _to_coverage(area):
    """Convert the covered fraction of pixels (0-1) to uint8 coverage."""
    return np.rint(area * FULL_COVERAGE).astype(np.uint8)


def interpolate(data_np, in_x, in_y):
    """Interpolate ``data_np`` bilinearly at the given positions.

    Outside of the data the value is that of the closest point on its
    edge, so a pixel partly outside isn't mixed with some fill value.

    Parameters
    ----------
    data_np : numpy 2D ndarray
        The data to be interpolated

    in_x, in_y : numpy 2D ndarray of float32
        The positions, which must be finite

    Returns
    -------
    data_out : numpy 2D ndarray
        An array of the type of ``data_np``, in the shape of ``in_x``
    """
    ht, wd = data_np.shape
    dtype = data_np.dtype

    if (trcalc.have_opencv and trcalc._use in (None, 'opencv') and
            dtype.name in ('uint8', 'uint16', 'int16',
                                              'float32', 'float64') and
            max(data_np.shape + in_x.shape) <= _MAX_REMAP_SIZE):
        cv2 = trcalc.cv2
        # (data from a FITS file is usually not in the native byte order)
        data_np = np.ascontiguousarray(data_np, dtype=dtype.newbyteorder('='))
        data_out = cv2.remap(data_np, in_x, in_y, cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_REPLICATE)
        return data_out.astype(dtype, copy=False)

    ftype = _float_type(dtype)
    data_out = np.empty(in_x.shape, dtype=dtype)
    # step to the next pixel along x and y (there is none if the size is 1)
    dx, dy = min(1, wd - 1), min(1, ht - 1) * wd
    flat = data_np.ravel()

    # a few rows at a time, so that the work arrays fit in the CPU's cache
    num_rows = max(1, 2**18 // max(1, in_x.shape[1]))
    for row in range(0, in_x.shape[0], num_rows):
        rows = slice(row, row + num_rows)
        x = np.clip(in_x[rows], 0, wd - 1)
        y = np.clip(in_y[rows], 0, ht - 1)
        xi = np.minimum(x.astype(np.intp), max(0, wd - 2))
        yi = np.minimum(y.astype(np.intp), max(0, ht - 2))
        fx, fy = (x - xi).astype(ftype), (y - yi).astype(ftype)

        idx = yi * wd + xi
        lo = flat[idx].astype(ftype)
        lo += (flat[idx + dx].astype(ftype) - lo) * fx
        idx += dy
        hi = flat[idx].astype(ftype)
        hi += (flat[idx + dx].astype(ftype) - hi) * fx
        hi -= lo
        hi *= fy
        lo += hi
        data_out[rows] = _to_type(lo, dtype)

    return data_out


def _get_coverage(in_x, in_y, wd, ht, step_x, step_y):
    """Get how much of each pixel is covered by a tile.

    Parameters
    ----------
    in_x, in_y : numpy 2D ndarray
        The position in the tile of the center of each pixel

    wd, ht : `int`
        The size of the tile

    step_x, step_y : `float`
        The size of a pixel, in pixels of the tile, across the edges of
        the tile that are parallel to its Y and X axes

    Returns
    -------
    coverage : numpy 2D ndarray of uint8
    """
    def covered(pos, size, step):
        # distance of the pixel center from the closest edge of the tile
        # (which is half a pixel out from the center of its last pixel)
        half = np.float32(size / 2.0)
        area = np.abs(pos - np.float32((size - 1) / 2.0))
        np.subtract(half, area, out=area)
        area *= np.float32(1.0 / step)
        area += np.float32(0.5)
        return np.clip(area, 0, 1, out=area)

    area = covered(in_x, wd, step_x)
    area *= covered(in_y, ht, step_y)
    return _to_coverage(area)


def shift_tile(data_np, pos):
    """Shift a tile by a fraction of a pixel.

    Parameters
    ----------
    data_np : numpy 2D ndarray
        The data of the tile

    pos : tuple of `float`
        The (x, y) position in the mosaic of the first pixel of the tile

    Returns
    -------
    Returns a 3-tuple (data_out, coverage, (x0, y0)).  ``(x0, y0)`` is the
    integer position in the mosaic of ``data_out[0, 0]``.
    """
    dtype = data_np.dtype
    ftype = _float_type(dtype)
    origin, areas = [], []
    data = data_np

    # x, then y
    for axis, p in ((1, pos[0]), (0, pos[1])):
        i = int(math.floor(p + _MIN_OFFSET))
        frac = p - i
        size = data.shape[axis]
        origin.append(i)
        if frac < _MIN_OFFSET:
            areas.append(np.ones(size, dtype=np.float32))
            continue

        # each pixel gets a part of two pixels of the tile, except the
        # first and last, which are only partly covered, by one
        area = np.ones(size + 1, dtype=np.float32)
        area[0], area[-1] = 1.0 - frac, frac
        areas.append(area)

        data = np.moveaxis(data, axis, 0)
        out = np.empty((size + 1,) + data.shape[1:], dtype=ftype)
        out = np.moveaxis(out, 0, axis)
        dst = np.moveaxis(out, axis, 0)
        dst[0], dst[-1] = data[0], data[-1]
        dst[1:-1] = data[1:]
        dst[1:-1] *= float(1.0 - frac)
        dst[1:-1] += data[:-1].astype(ftype, copy=False) * float(frac)
        data = out

    coverage = _to_coverage(areas[1][:, np.newaxis] * areas[0])
    return _to_type(data, dtype), coverage, tuple(origin)


def _pixel_range(lo, hi):
    """Get the first and last pixel that are covered by at least
    ``_MIN_OFFSET`` by something extending from ``lo`` to ``hi``."""
    first = int(math.floor(lo + 0.5 + _MIN_OFFSET))
    last = int(math.ceil(hi - 0.5 - _MIN_OFFSET))
    return first, max(first, last)


def orient_tile_subpixel(data_np, matrix, ctr, pos):
    """Scale, flip, rotate and shift a tile to match a reference image.

    This does what `orient_tile` does, but with a single interpolation, that
    also places it to a fraction of a pixel.

    Parameters
    ----------
    data_np : numpy 2D ndarray
        The data of the tile

    matrix : numpy ndarray
        See `orient_tile`

    ctr : tuple of `float`
        An (x, y) position in the tile

    pos : tuple of `float`
        The (x, y) position of ``ctr`` in the reference image

    Returns
    -------
    Returns a 3-tuple (data_out, coverage, (x0, y0)), as `shift_tile`.
    """
    ht, wd = data_np.shape
    matrix = np.asarray(matrix, dtype=float)
    corners = np.array(((-0.5, -0.5), (wd - 0.5, -0.5), (-0.5, ht - 0.5),
                        (wd - 0.5, ht - 0.5))) - ctr
    out_corners = corners @ matrix.T

    # if the corners move by a small part of a pixel then just shift it
    if np.abs(out_corners - corners).max() < 0.05:
        return shift_tile(data_np, (pos[0] - ctr[0], pos[1] - ctr[1]))

    out_corners += pos
    x0, x1 = _pixel_range(out_corners[:, 0].min(), out_corners[:, 0].max())
    y0, y1 = _pixel_range(out_corners[:, 1].min(), out_corners[:, 1].max())

    # position in the tile of each output pixel
    inv = np.linalg.inv(matrix)
    xs = np.arange(x0, x1 + 1) - pos[0]
    ys = (np.arange(y0, y1 + 1) - pos[1])[:, np.newaxis]
    in_x = ((xs * inv[0, 0] + ctr[0]).astype(np.float32) +
            (ys * inv[0, 1]).astype(np.float32))
    in_y = ((xs * inv[1, 0] + ctr[1]).astype(np.float32) +
            (ys * inv[1, 1]).astype(np.float32))

    step_x, step_y = np.hypot(inv[:, 0], inv[:, 1])
    coverage = _get_coverage(in_x, in_y, wd, ht, step_x, step_y)
    return interpolate(data_np, in_x, in_y), coverage, (x0, y0)


def warp_tile_subpixel(data_np, wcs_in, wcs_out, step=16):
    """Warp a tile to the pixels of a reference image, interpolating it.

    This does what `warp_image` does (see that for the parameters), but
    interpolates instead of taking the nearest pixel.

    Returns a 3-tuple (data_out, coverage, (x0, y0)), as `shift_tile`.
    """
    ht, wd = data_np.shape
    lo, hi = _warp_extent(wd, ht, wcs_in, wcs_out, step, border=0.5)
    x0, x1 = _pixel_range(lo[0], hi[0])
    y0, y1 = _pixel_range(lo[1], hi[1])
    in_x, in_y, in_pts = _warp_coords(wcs_in, wcs_out, (x0, y0),
                                      x1 - x0 + 1, y1 - y0 + 1, step)

    if not np.all(np.isfinite(in_pts)):
        # (somewhere off the tile that the WCS can't handle)
        bad = ~(np.isfinite(in_x) & np.isfinite(in_y))
        in_x[bad] = in_y[bad] = -10.0 * max(wd, ht)

    # size of an output pixel, in pixels of the tile
    dx = np.diff(in_pts, axis=1)[:-1] / step
    dy = np.diff(in_pts, axis=0)[:, :-1] / step
    step_x, step_y = np.nanmedian(np.hypot(dx, dy), axis=(0, 1))

    coverage = _get_coverage(in_x, in_y, wd, ht, step_x, step_y)
    return interpolate(data_np, in_x, in_y), coverage, (x0, y0)


def _get_subpixel_transform(image, shape, ref_wcs, method, trim=0,
                            ref_revnaxis=()):
    """Get a function to interpolate a tile to a reference image's pixels.

    Parameters
    ----------
    image : `~ginga.AstroImage.AstroImage`
        The image that the tile is from

    shape : tuple of `int`
        The (height, width) of the tile

    ref_wcs : `~ginga.util.wcsmod.common.BaseWCS`
        The WCS of the reference image

    method : `str`
        'simple' or 'warp'

    trim : `int` (optional, defaults to 0)
        The number of pixels that were removed from each edge of the image

    ref_revnaxis : sequence of `int` (optional)
        The position of the reference image in its axes above the first two

    Returns
    -------
    A function that takes a 2D array of the given shape and returns a 3-tuple
    (data_out, coverage, (x0, y0)), as `shift_tile`.
    """
    if method == 'simple':
        ctr_y, ctr_x = (shape[0] // 2, shape[1] // 2)
        x, y = ctr_x + trim, ctr_y + trim
        pos = ref_wcs.radectopix(*image.pixtoradec(x, y, coords='data'),
                                 coords='data')
        matrix = image.wcs.get_relative_matrix(
            [x, y] + image.revnaxis, ref_wcs, list(pos) + list(ref_revnaxis))

        def transform(data):
            return orient_tile_subpixel(data, matrix, (ctr_x, ctr_y), pos)

    elif method == 'warp':
        wcs_in = image.wcs if trim == 0 else _TrimmedWCS(image.wcs, trim)

        def transform(data):
            return warp_tile_subpixel(data, wcs_in, ref_wcs)

    else:
        raise ValueError(f"don't understand mosaic method '{method}'")

    return transform


def _mask_coverage(coverage, mask, transform):
    """Set ``coverage`` to 0 for pixels that got something from a pixel of
    the tile where ``mask`` is `False`.  ``transform`` is the function that
    the tile was transformed with."""
    part = transform(mask.astype(np.float32))[0]
    coverage[part < 1.0 - _MIN_OFFSET] = 0


def _get_reference(image):
    """Get the point of ``image`` to use as the reference for a mosaic.

    This is the reference point of its header, if its WCS is made from that,
    or otherwise the center of the image.

    Returns (ra_deg, dec_deg, x, y).
    """
    axes = image.wcs.get_sky_axes()
    if axes is None:
        raise WCSError("No sky coordinates in the WCS of the reference image")

    def get_radec(sky):
        if axes[0] > axes[1]:
            # (latitude is first)
            return sky[1], sky[0]
        return sky[0], sky[1]

    try:
        kwds = image.get_keywords_list('CRVAL1', 'CRVAL2', 'CRPIX1', 'CRPIX2')
        sky, pix = kwds[:2], (float(kwds[2]) - 1.0, float(kwds[3]) - 1.0)
        # NOTE: some files have a header that just approximates the WCS
        if np.allclose(image.radectopix(*sky), pix, rtol=0, atol=0.01):
            return get_radec(sky) + pix
    except (KeyError, ValueError, TypeError, WCSError):
        pass

    wd, ht = image.get_size()
    pix = ((wd - 1) / 2.0, (ht - 1) / 2.0)
    return get_radec(image.pixtoradec(*pix)) + pix


class _ThreadWCS:
    """Gives each thread its own copy of a WCS, because astropy's is not safe
    to share between threads."""

    def __init__(self, wcs):
        self._lock = threading.Lock()
        self._local = threading.local()
        self._wcs = wcs.copy()

    def get(self):
        if not hasattr(self._local, 'wcs'):
            with self._lock:
                self._local.wcs = self._wcs.copy()
        return self._local.wcs


class _TrimmedWCS:
    """The WCS of an image that had ``trim`` pixels removed from each edge."""

    def __init__(self, wcs, trim):
        self._wcs = wcs
        self._trim = trim

    def datapt_to_wcspt(self, datapt):
        return self._wcs.datapt_to_wcspt(np.asarray(datapt) + self._trim)

    def wcspt_to_datapt(self, wcspt):
        return np.asarray(self._wcs.wcspt_to_datapt(wcspt)) - self._trim


def _map_ordered(fn, items, num_threads, ev_intr=None):
    """Call ``fn(item)`` for each of ``items`` in a pool of ``num_threads``
    threads, yielding the results in the order of ``items``.

    Only a few more items than there are threads are in progress at a
    time, to limit the memory held by results waiting to be used.
    Raises `MosaicInterrupted` if ``ev_intr`` (a `threading.Event`) is set.
    """
    num_threads = max(1, int(num_threads))
    items = iter(items)
    pending = collections.deque()

    with concurrent.futures.ThreadPoolExecutor(
            max_workers=num_threads) as executor:

        def submit_next():
            item = next(items, _end)
            if item is not _end:
                pending.append(executor.submit(fn, item))

        try:
            for i in range(num_threads * 2):
                submit_next()

            while len(pending) > 0:
                future = pending.popleft()
                while True:
                    if ev_intr is not None and ev_intr.is_set():
                        raise MosaicInterrupted("interrupted by user")
                    try:
                        res = future.result(timeout=0.25)
                        break
                    except concurrent.futures.TimeoutError:
                        continue
                submit_next()
                yield res
        finally:
            # don't start any items not yet started (e.g. on error)
            for future in pending:
                future.cancel()


_end = object()


def mosaic_inline(baseimage, imagelist, bg_ref=None, trim_px=None,
                  merge=False, allow_expand=True, expand_pad_deg=0.01,
                  max_expand_pct=None,
                  update_minmax=True, suppress_callback=False):
    """Drops new images into the image `baseimage` (if there is room),
    relocating them according the WCS between the two images.
    """
    # drop each image in the right place in the new data array
    mydata = baseimage._get_data()

    count = 1
    res = []
    for image in imagelist:
        name = image.get('name', 'image%d' % (count))
        count += 1

        data_np = image._get_data()
        if 0 in data_np.shape:
            baseimage.logger.info("Skipping image with zero length axis")
            continue

        # Calculate sky position at the center of the piece
        ctr_x, ctr_y = trcalc.get_center(data_np)
        ra, dec = image.pixtoradec(ctr_x, ctr_y, coords='data')

        # User specified a trim?  If so, trim edge pixels from each
        # side of the array
        ht, wd = data_np.shape[:2]
        if trim_px:
            xlo, xhi = trim_px, wd - trim_px
            ylo, yhi = trim_px, ht - trim_px
            data_np = data_np[ylo:yhi, xlo:xhi, ...]
            ht, wd = data_np.shape[:2]

        # If caller asked us to match background of pieces then
        # get the median of this piece
        if bg_ref is not None:
            bg = iqcalc.get_median(data_np)
            bg_inc = bg_ref - bg
            data_np = data_np + bg_inc

        # Determine max/min to update our values
        if update_minmax:
            maxval = np.nanmax(data_np)
            minval = np.nanmin(data_np)
            baseimage.maxval = max(baseimage.maxval, maxval)
            baseimage.minval = min(baseimage.minval, minval)

        # Transform piece into our orientation and scale, according to wcs
        x0, y0 = baseimage.radectopix(ra, dec, coords='data')
        matrix = image.wcs.get_relative_matrix(
            [ctr_x, ctr_y] + image.revnaxis, baseimage.wcs, (x0, y0))
        rotdata, (px, py) = orient_tile(data_np, matrix,
                                        logger=baseimage.logger)

        # Get size and data of new image
        ht, wd = rotdata.shape[:2]
        ctr_x, ctr_y = trcalc.get_center(rotdata)

        # Find location of image piece (center) in our array
        trim = trim_px if trim_px else 0
        ra, dec = image.pixtoradec(px + trim, py + trim, coords='data')
        x0, y0 = baseimage.radectopix(ra, dec, coords='data')

        # Merge piece as closely as possible into our array
        # Unfortunately we lose a little precision rounding to the
        # nearest pixel--can't be helped with this approach
        x0, y0 = int(np.rint(x0)), int(np.rint(y0))
        baseimage.logger.debug("Fitting image '%s' into mosaic at %d,%d" % (
            name, x0, y0))

        # This is for useful debugging info only
        my_ctr_x, my_ctr_y = trcalc.get_center(mydata)
        off_x, off_y = x0 - my_ctr_x, y0 - my_ctr_y
        baseimage.logger.debug("centering offsets: %d,%d" % (off_x, off_y))

        # Sanity check piece placement
        xlo, xhi = x0 - ctr_x, x0 + wd - ctr_x
        ylo, yhi = y0 - ctr_y, y0 + ht - ctr_y
        assert (xhi - xlo == wd), \
            Exception("Width differential %d != %d" % (xhi - xlo, wd))
        assert (yhi - ylo == ht), \
            Exception("Height differential %d != %d" % (yhi - ylo, ht))

        mywd, myht = baseimage.get_size()
        if xlo < 0 or xhi > mywd or ylo < 0 or yhi > myht:
            if not allow_expand:
                raise Exception("New piece doesn't fit on image and "
                                "allow_expand=False")

            # <-- Resize our data array to allow the new image

            # determine amount to pad expansion by
            _, (scale_x, scale_y) = wcs.get_xy_rotation_and_scale(baseimage)
            scale_x = math.fabs(scale_x)
            expand_x = max(int(expand_pad_deg / scale_x), 0)
            expand_y = max(int(expand_pad_deg / scale_y), 0)

            nx1_off, nx2_off = 0, 0
            if xlo < 0:
                nx1_off = abs(xlo) + expand_x
            if xhi > mywd:
                nx2_off = (xhi - mywd) + expand_x
            xlo, xhi = xlo + nx1_off, xhi + nx1_off

            ny1_off, ny2_off = 0, 0
            if ylo < 0:
                ny1_off = abs(ylo) + expand_y
            if yhi > myht:
                ny2_off = (yhi - myht) + expand_y
            ylo, yhi = ylo + ny1_off, yhi + ny1_off

            new_wd = mywd + nx1_off + nx2_off
            new_ht = myht + ny1_off + ny2_off

            # sanity check on new mosaic size
            old_area = mywd * myht
            new_area = new_wd * new_ht
            expand_pct = new_area / old_area
            if ((max_expand_pct is not None) and
                    (expand_pct > max_expand_pct)):
                raise Exception("New area exceeds current one by %.2f %%;"
                                "increase max_expand_pct (%.2f) to allow" %
                                (expand_pct * 100, max_expand_pct))

            # go for it!
            new_data = np.zeros((new_ht, new_wd))
            # place current data into new data
            new_data[ny1_off:ny1_off + myht, nx1_off:nx1_off + mywd] = \
                mydata
            baseimage._data = new_data
            mydata = new_data

            if (nx1_off > 0) or (ny1_off > 0):
                # Adjust our WCS for relocation of the reference pixel
                crpix1, crpix2 = baseimage.get_keywords_list('CRPIX1', 'CRPIX2')
                kwds = dict(CRPIX1=crpix1 + nx1_off,
                            CRPIX2=crpix2 + ny1_off,
                            NAXIS1=new_wd, NAXIS2=new_ht)
                baseimage.update_keywords(kwds)

        # fit image piece into our array
        try:
            if merge:
                mydata[ylo:yhi, xlo:xhi, ...] += rotdata[0:ht, 0:wd, ...]
            else:
                idx = (mydata[ylo:yhi, xlo:xhi, ...] == 0.0)
                mydata[ylo:yhi, xlo:xhi, ...][idx] = \
                    rotdata[0:ht, 0:wd, ...][idx]

        except Exception as e:
            baseimage.logger.error("Error fitting tile: %s" % (str(e)))
            raise

        res.append((xlo, ylo, xhi, yhi))

    # TODO: recalculate min and max values
    # Can't use usual techniques because it adds too much time to the
    # mosacing
    #baseimage._set_minmax()

    # Notify watchers that our data has changed
    if not suppress_callback:
        baseimage.make_callback('modified')

    return res


def mosaic(logger, itemlist, fov_deg=None):
    """
    Parameters
    ----------
    logger : logger object
        a logger object passed to created AstroImage instances
    itemlist : sequence like
        a sequence of either filenames or AstroImage instances
    """

    if isinstance(itemlist[0], AstroImage.AstroImage):
        image0 = itemlist[0]
        name = image0.get('name', 'image0')
    else:
        # Assume it is a file and load it
        filepath = itemlist[0]
        logger.info("Reading file '%s' ..." % (filepath))
        image0 = loader.load_data(filepath, logger=logger)
        name = filepath

    ra_deg, dec_deg, x, y = _get_reference(image0)
    (rot_deg, cdelt1, cdelt2) = wcs.get_rotation_and_scale(image0, x=x, y=y)
    logger.debug("image0 rot=%f cdelt1=%f cdelt2=%f" % (rot_deg,
                                                        cdelt1, cdelt2))

    px_scale = math.fabs(cdelt1)
    expand = False
    if fov_deg is None:
        # TODO: calculate fov?
        expand = True

    cdbase = [np.sign(cdelt1), np.sign(cdelt2)]
    img_mosaic = dp.create_blank_image(ra_deg, dec_deg,
                                       fov_deg, px_scale, rot_deg,
                                       cdbase=cdbase,
                                       logger=logger)
    logger.debug("Processing '%s' ..." % (name))
    tup = mosaic_inline(img_mosaic, [image0], allow_expand=expand)
    logger.debug("placement %s" % (str(tup)))

    count = 1
    for item in itemlist[1:]:
        if isinstance(item, AstroImage.AstroImage):
            image = item
        else:
            # Create and load the image
            filepath = item
            logger.info("Reading file '%s' ..." % (filepath))
            image = io_fits.load_file(filepath, logger=logger)

        name = image.get('name', 'image%d' % (count))

        logger.debug("Inlining '%s' ..." % (name))
        tup = mosaic_inline(img_mosaic, [image])
        logger.debug("placement %s" % (str(tup)))
        count += 1

    logger.info("Done.")
    return img_mosaic


class ImageMosaicer(Callback.Callbacks):
    """Class for creating mosaics in a `~ginga.AstroImage.AstroImage`.

    Individual tiles are transformed and inserted into the right place
    in the image ndarray.  The array can be automatically enlarged as
    necessary to accomodate the new tiles.

    Typical usage:

    >>> mosaicer = ImageMosaicer(logger)
    >>> mosaicer.mosaic(images)

    where ``images`` is a list of `~ginga.AstroImage.AstroImage` that
    should be plotted in ``viewer``.
    """
    def __init__(self, logger, settings=None):
        super(ImageMosaicer, self).__init__()

        self.logger = logger

        self.ingest_count = 0
        # holds processed images to be inserted into mosaic image
        self.total_images = 0
        self.image_list = []

        # options
        if settings is None:
            settings = Settings.SettingGroup(name='mosaicer',
                                             logger=self.logger)
        self.t_ = settings
        self.t_.set_defaults(fov_deg=0.2,
                             match_bg=False, trim_px=0, merge=False,
                             mosaic_hdus=False, skew_limit=0.1,
                             allow_expand=True, expand_pad_deg=0.01,
                             reuse_image=False, mosaic_method='simple',
                             update_minmax=True, max_expand_pct=None,
                             annotate_images=False, annotate_color='pink',
                             annotate_fontsize=10.0, ann_fits_kwd=None,
                             ann_tag_pfx='ann_', num_threads=1,
                             alpha_layer=True, subpixel=False)

        # these are updated in prepare_mosaic() and represent measurements
        # on the reference image
        self.bg_ref = 0.0
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.baseimage = None
        # the value of pixels not covered by a tile
        self.fill = np.nan
        # which pixels are covered by a tile, when the mosaic has no
        # alpha layer to tell; or, if tiles are placed to a fraction of a
        # pixel, how much of each pixel is covered (uint8)
        self._covered = None
        self._subpixel = False

        for name in ['progress', 'finished']:
            self.enable_callback(name)

    def get_settings(self):
        return self.t_

    def prepare_mosaic(self, ref_image):
        """Prepare a new (blank) mosaic image based on the pointing of
        the reference image ``ref_image``.
        Returns a `~ginga.AstroImage.AstroImage`

        This method is typically called internally.
        """
        # if user requesting us to match backgrounds, then calculate
        # median of root image and save it
        data_np = ref_image.get_data()
        dtype = data_np.dtype
        #dtype = None
        fill = fill_value(dtype)
        self.fill = fill
        # an alpha layer (0 where there is no tile) or just the data
        alpha = 0 if self.t_['alpha_layer'] else None
        fov_deg = self.t_['fov_deg']

        if self.t_['match_bg']:
            self.bg_ref = iqcalc.get_median(data_np)

        ra_deg, dec_deg, x, y = _get_reference(ref_image)

        ((rot_x, rot_deg),
         (cdelt1, cdelt2)) = wcs.get_xy_rotation_and_scale(ref_image, x=x, y=y)
        # the 'simple' method rotates each tile as a whole, so it can't
        # follow skew (the 'warp' method takes care of it)
        skew = math.fabs(wrap_angle(rot_x - rot_deg))
        if (self.t_['mosaic_method'] != 'warp' and
                skew > self.t_['skew_limit']):
            self.logger.warning(
                "the X and Y axes of the reference image are skewed by "
                "%.3f deg; tiles may be misplaced by up to %.1f pixels at "
                "their edges (the 'warp' method corrects for this)" % (
                    skew, math.radians(skew / 2) *
                    math.hypot(*ref_image.get_size()) / 2))
        self.logger.debug("ref_image rot=%f cdelt1=%f cdelt2=%f" % (rot_deg,
                                                                    cdelt1, cdelt2))

        # Prepare pixel scale for each axis
        px_scale = (math.fabs(cdelt1), math.fabs(cdelt2))
        cdbase = [np.sign(cdelt1), np.sign(cdelt2)]

        if (not self.t_['reuse_image'] or self.baseimage is None or
                (self.baseimage.get_data().ndim == 3) != (alpha is not None) or
                self.baseimage.get_data().dtype != dtype):
            self.logger.debug("creating blank image to hold mosaic")
            # GC old mosaic
            self.baseimage = None

            self.baseimage = dp.create_blank_image(ra_deg, dec_deg,
                                                   fov_deg, px_scale, rot_deg,
                                                   cdbase=cdbase,
                                                   logger=self.logger,
                                                   pfx='mosaic',
                                                   dtype=dtype,
                                                   alpha=alpha, fill=fill)
        else:
            # <-- reuse image (faster)
            self.logger.debug("Reusing previous mosaic image")
            dp.recycle_image(self.baseimage, ra_deg, dec_deg,
                             fov_deg, px_scale, rot_deg,
                             cdbase=cdbase,
                             logger=self.logger,
                             pfx='mosaic', alpha=alpha, fill=fill)

        # (this can't change for tiles added later)
        self._subpixel = bool(self.t_['subpixel'])
        if self._subpixel:
            # line up the pixels with those of the reference image, so that
            # it doesn't have to be interpolated
            crpix1, crpix2 = self.baseimage.get_keywords_list('CRPIX1',
                                                              'CRPIX2')
            self.baseimage.update_keywords(
                dict(CRPIX1=crpix1 + float(x - np.rint(x)),
                     CRPIX2=crpix2 + float(y - np.rint(y))))
        if self._subpixel or alpha is None:
            wd, ht = self.baseimage.get_size()
            self._covered = np.zeros((ht, wd), dtype=(
                np.uint8 if self._subpixel else bool))
        else:
            self._covered = None

        # Store base image scale
        self.scale_x, self.scale_y = px_scale

        return self.baseimage

    def _snapshot_wcs(self):
        """Return a copy of the mosaic image's WCS header, the class of
        its WCS and its reference pixel.

        Tiles are positioned against a WCS made from this copy (so it can
        be done in several threads while the mosaic grows) and then shifted
        by any change of the reference pixel when they are placed.
        """
        header = dict(self.baseimage.get_header().items())
        crpix = (header['CRPIX1'], header['CRPIX2'])
        return (self.baseimage.wcs.__class__, header), crpix

    def _transform_tile(self, image, ref, dtype):
        """Transform an image into the orientation and scale of the mosaic
        described by ``ref`` (from ``_snapshot_wcs``) and find where it goes.

        Only reads the state of the mosaicer, so it can be called from
        several threads.  Returns a dict, or `None` if there is nothing
        to place.
        """
        # a WCS of our own: astropy's is not safe to share between threads
        wcs_class, header = ref
        ref_wcs = wcs_class(logger=self.logger)
        ref_wcs.load_header(header)

        data_np = image._get_data()
        if 0 in data_np.shape:
            self.logger.info("Skipping image with zero length axis")
            return None
        name = image.get('name', None)

        # Calculate sky position at the center of the piece
        ctr_x, ctr_y = trcalc.get_center(data_np)
        ra, dec = image.pixtoradec(ctr_x, ctr_y, coords='data')

        # User specified a trim?  If so, trim edge pixels from each
        # side of the array
        ht, wd = data_np.shape[:2]
        if self.t_['trim_px'] is not None:
            xlo, xhi = self.t_['trim_px'], wd - self.t_['trim_px']
            ylo, yhi = self.t_['trim_px'], ht - self.t_['trim_px']
            data_np = data_np[ylo:yhi, xlo:xhi, ...]
            ht, wd = data_np.shape[:2]

        # If caller asked us to match background of pieces then
        # fix up this data
        if self.t_['match_bg']:
            bg = iqcalc.get_median(data_np)
            bg_inc = self.bg_ref - bg
            data_np = data_np + bg_inc

        # Determine max/min to update our values
        minval = maxval = None
        if self.t_['update_minmax']:
            maxval = np.nanmax(data_np)
            minval = np.nanmin(data_np)

        method = self.t_['mosaic_method']
        coverage = None

        if self._subpixel:
            rotdata, coverage, (xlo, ylo) = self._transform_subpixel(
                image, data_np.astype(dtype), ref_wcs, method)

        elif method == 'simple':
            self.logger.debug("plotting by rotating/flipping image by WCS")
            # CASE 1: simple rotation and flips
            # convert to same type as basedata
            data_np = data_np.astype(dtype)

            # Transform piece into our orientation and scale, according to wcs
            x0, y0 = ref_wcs.radectopix(ra, dec, coords='data')
            matrix = image.wcs.get_relative_matrix(
                [ctr_x, ctr_y] + image.revnaxis, ref_wcs, (x0, y0))
            minv, maxv = trcalc.get_minmax_dtype(data_np.dtype)
            rotdata, (px, py) = orient_tile(data_np, matrix, alpha=maxv,
                                            logger=self.logger)
            # add an alpha layer, if it doesn't have one already
            rotdata = trcalc.add_alpha(rotdata, alpha=maxv)

            # Get size and data of new image
            ctr_x, ctr_y = trcalc.get_center(rotdata)

            # Find location of image piece (center) in our array
            trim = self.t_['trim_px'] or 0
            x0, y0 = ref_wcs.radectopix(
                *image.pixtoradec(px + trim, py + trim, coords='data'),
                coords='data')

            # Unfortunately we lose a little precision rounding to the
            # nearest pixel--can't be helped with this approach
            x0, y0 = int(np.rint(x0)), int(np.rint(y0))
            xlo, ylo = x0 - ctr_x, y0 - ctr_y

        elif method == 'warp':
            # convert to same type as basedata
            data_np = data_np.astype(dtype)

            self.logger.debug("plotting by warping image according to WCS")
            # CASE 2: user wants precise transformation of image using WCS
            # (this also takes care of any difference in scale)
            trim = self.t_['trim_px'] or 0
            wcs_in = image.wcs if trim == 0 else _TrimmedWCS(image.wcs, trim)
            rotdata, (xlo, ylo) = warp_image(data_np, wcs_in, ref_wcs)

        else:
            raise ValueError(f"don't understand mosaic method '{method}'")

        return dict(name=name, ra=ra, dec=dec, data=rotdata,
                    coverage=coverage, xlo=int(xlo), ylo=int(ylo),
                    minval=minval, maxval=maxval)

    def _transform_subpixel(self, image, data_np, ref_wcs, method):
        """Interpolate a tile to the pixels of the mosaic.

        ``data_np`` is the data of ``image``, trimmed.  Returns a 3-tuple
        (data, coverage, (x, y)), as `shift_tile`.
        """
        trim = self.t_['trim_px'] or 0
        mask = None
        if data_np.ndim == 3:
            # tile has its own alpha layer
            mask = data_np[..., 1] > 0
            data_np = data_np[..., 0]

        transform = _get_subpixel_transform(image, data_np.shape, ref_wcs,
                                            method, trim=trim)
        res = transform(data_np)
        if mask is not None:
            _mask_coverage(res[1], mask, transform)
        return res

    def _place_tile(self, tile, crpix_ref):
        """Merge a tile made by ``_transform_tile`` into the mosaic image,
        expanding it if necessary and allowed.  Not thread-safe.
        """
        self.ingest_count += 1
        tag = 'image{}'.format(self.ingest_count)
        name = tile['name'] if tile['name'] is not None else tag
        self.image_list.append((name, tag, tile['ra'], tile['dec']))

        if tile['maxval'] is not None:
            self.baseimage.maxval = max(self.baseimage.maxval, tile['maxval'])
            self.baseimage.minval = min(self.baseimage.minval, tile['minval'])

        rotdata = tile['data']
        ht, wd = rotdata.shape[:2]
        # the tile was positioned against the WCS as it was in crpix_ref;
        # shift it by any expansion of the mosaic on the low sides since
        crpix1, crpix2 = self.baseimage.get_keywords_list('CRPIX1', 'CRPIX2')
        xlo = tile['xlo'] + int(round(crpix1 - crpix_ref[0]))
        ylo = tile['ylo'] + int(round(crpix2 - crpix_ref[1]))
        xhi, yhi = xlo + wd, ylo + ht
        self.logger.debug("Fitting image '%s' into mosaic at %d,%d" % (
            name, xlo, ylo))

        nx1_off, ny1_off = self._expand(xlo, ylo, xhi, yhi)
        xlo, xhi = xlo + nx1_off, xhi + nx1_off
        ylo, yhi = ylo + ny1_off, yhi + ny1_off
        mydata = self.baseimage._get_data()

        if self._subpixel:
            self._blend_tile(mydata[ylo:yhi, xlo:xhi, ...],
                             self._covered[ylo:yhi, xlo:xhi],
                             rotdata, tile['coverage'])
            return (xlo, ylo, xhi, yhi)

        # fit image piece into our array
        try:
            # (tiles always have an alpha layer, which is 0 outside of the
            # tile's data)
            tile_data = rotdata[0:ht, 0:wd, 0]
            tile_alpha = rotdata[0:ht, 0:wd, 1]
            tile_cov = tile_alpha > 0
            dst = mydata[ylo:yhi, xlo:xhi, ...]
            if mydata.ndim == 3:
                # the alpha layer of the mosaic says what is covered
                dst_data, dst_alpha = dst[..., 0], dst[..., 1]
                covered = dst_alpha > 0
            else:
                dst_data, dst_alpha = dst, None
                covered = self._covered[ylo:yhi, xlo:xhi]

            if self.t_['merge']:
                # add the data where it overlaps
                both = tile_cov & covered
                dst_data[both] += tile_data[both]
            # and fill the pixels that are still empty
            new = tile_cov & ~covered
            np.copyto(dst_data, tile_data, where=new)
            if dst_alpha is not None:
                np.copyto(dst_alpha, tile_alpha, where=new)
            else:
                covered |= tile_cov

        except Exception as e:
            self.logger.error("Error fitting tile: %s" % (str(e)))
            raise

        return (xlo, ylo, xhi, yhi)

    def _blend_tile(self, dst, dst_cov, data_np, coverage):
        """Merge an interpolated tile into part of the mosaic.

        Pixels only partly covered so far (at the edges of tiles) become
        the average of what is there and this tile, weighted by how much of
        the pixel each covers.  A pixel that is entirely covered keeps its
        value, unless merging, where the data is added.

        Parameters
        ----------
        dst, dst_cov : numpy ndarray
            The part of the mosaic, and of its coverage, to be modified

        data_np, coverage : numpy 2D ndarray
            The data of the tile and its coverage
        """
        dst_data = dst[..., 0] if dst.ndim == 3 else dst
        on_tile = coverage > 0
        new = on_tile & (dst_cov == 0)

        # NOTE: indexes, because few pixels are blended unless merging
        idx = on_tile & (dst_cov > 0)
        if not self.t_['merge']:
            idx &= (dst_cov < FULL_COVERAGE)
        idx = np.nonzero(idx)
        if len(idx[0]) > 0:
            ftype = _float_type(dst_data.dtype)
            old_wt = dst_cov[idx].astype(ftype)
            wt = coverage[idx].astype(ftype)
            if not self.t_['merge']:
                # this tile only gets what is left of the pixel
                wt = np.minimum(wt, FULL_COVERAGE - old_wt)
            total = np.minimum(old_wt + wt, FULL_COVERAGE)
            value = (dst_data[idx] * old_wt + data_np[idx] * wt) / total
            if issubclass(dst_data.dtype.type, np.integer):
                # (a sum can be too large)
                info = np.iinfo(dst_data.dtype)
                value = np.clip(value, info.min, info.max)
            dst_data[idx] = _to_type(value, dst_data.dtype)
            dst_cov[idx] = total.astype(np.uint8)

        np.copyto(dst_data, data_np, where=new)
        np.copyto(dst_cov, coverage, where=new)
        if dst.ndim == 3:
            _, maxv = trcalc.get_minmax_dtype(dst.dtype)
            dst[..., 1][new] = maxv

    def _expand(self, xlo, ylo, xhi, yhi):
        """Expand the mosaic image, if necessary and allowed, so that it
        covers the pixel region (xlo, ylo)-(xhi, yhi) (end exclusive).
        Returns the offsets (x, y) by which existing pixels moved.
        """
        mywd, myht = self.baseimage.get_size()
        if xlo >= 0 and xhi <= mywd and ylo >= 0 and yhi <= myht:
            return (0, 0)

        if not self.t_['allow_expand']:
            raise Exception("New piece doesn't fit on image and "
                            "allow_expand=False")

        # determine amount to pad expansion by
        expand_x = max(int(self.t_['expand_pad_deg'] / self.scale_x), 0)
        expand_y = max(int(self.t_['expand_pad_deg'] / self.scale_y), 0)

        nx1_off, nx2_off = 0, 0
        if xlo < 0:
            nx1_off = abs(xlo) + expand_x
        if xhi > mywd:
            nx2_off = (xhi - mywd) + expand_x

        ny1_off, ny2_off = 0, 0
        if ylo < 0:
            ny1_off = abs(ylo) + expand_y
        if yhi > myht:
            ny2_off = (yhi - myht) + expand_y

        new_wd = mywd + nx1_off + nx2_off
        new_ht = myht + ny1_off + ny2_off

        # sanity check on new mosaic size
        old_area = mywd * myht
        new_area = new_wd * new_ht
        expand_pct = new_area / old_area
        if ((self.t_['max_expand_pct'] is not None) and
                (expand_pct > self.t_['max_expand_pct'])):
            raise Exception("New area exceeds current one by %.2f %%;"
                            "increase max_expand_pct (%.2f) to allow" %
                            (expand_pct * 100, self.t_['max_expand_pct']))

        self.logger.debug("expanding mosaic to %dx%d" % (new_wd, new_ht))
        mydata = self.baseimage._get_data()
        new_data = np.full((new_ht, new_wd) + mydata.shape[2:], self.fill,
                           dtype=mydata.dtype)
        if mydata.ndim == 3:
            new_data[..., 1] = 0

        # place current data into new data
        new_data[ny1_off:ny1_off + myht, nx1_off:nx1_off + mywd] = mydata
        self.baseimage._data = new_data

        if self._covered is not None:
            new_cov = np.zeros((new_ht, new_wd), dtype=self._covered.dtype)
            new_cov[ny1_off:ny1_off + myht,
                    nx1_off:nx1_off + mywd] = self._covered
            self._covered = new_cov

        kwds = dict(NAXIS1=new_wd, NAXIS2=new_ht)
        if (nx1_off > 0) or (ny1_off > 0):
            # Adjust our WCS for relocation of the reference pixel
            crpix1, crpix2 = self.baseimage.get_keywords_list('CRPIX1',
                                                              'CRPIX2')
            kwds.update(dict(CRPIX1=crpix1 + nx1_off,
                             CRPIX2=crpix2 + ny1_off))
        self.baseimage.update_keywords(kwds)

        return (nx1_off, ny1_off)

    def _footprint(self, images):
        """Return the region (xlo, ylo, xhi, yhi) of the mosaic image that
        ``images`` cover (from the corners of each), or `None`."""
        pts = []
        for image in images:
            try:
                ht, wd = image.get_data().shape[:2]
                if wd == 0 or ht == 0:
                    continue
                corners = np.array(((0, 0), (wd - 1, 0), (0, ht - 1),
                                    (wd - 1, ht - 1)), dtype=float)
                sky = image.wcs.datapt_to_wcspt(corners)
                pts.append(self.baseimage.wcs.wcspt_to_datapt(sky))
            except Exception as e:
                self.logger.debug("can't get footprint of tile: %s" % (
                    str(e)))
        if len(pts) == 0:
            return None
        pts = np.concatenate(pts)
        if not np.all(np.isfinite(pts)):
            return None
        (xlo, ylo) = np.floor(pts.min(axis=0) - 0.5).astype(int)
        (xhi, yhi) = np.ceil(pts.max(axis=0) + 1.5).astype(int)
        return (xlo, ylo, xhi, yhi)

    def ingest_image(self, image):
        """Ingest an image, transform it and merge it in the right place in
        the image array.

        This method is typically called internally.
        """
        ref, crpix_ref = self._snapshot_wcs()
        tile = self._transform_tile(image, ref,
                                    self.baseimage._get_data().dtype)
        if tile is None:
            return None
        return self._place_tile(tile, crpix_ref)

    def ingest_one(self, image):
        """Ingest an image in the right place in the image array.

        This method is typically called internally.
        """
        self.ingest_image(image)

        self.make_callback('progress', 'fitting',
                           float(self.ingest_count) / self.total_images)

    def reset(self):
        """Prepare for a new mosaic.
        The next call to ```mosaic`` will create a new mosaic.
        """
        self.baseimage = None
        self._covered = None
        self.image_list = []
        self.ingest_count = 0
        self.total_images = 0

    def annotate_images(self, canvas):
        tagpfx = self.t_['ann_tag_pfx']
        tags = canvas.get_tags_by_tag_pfx(tagpfx)
        canvas.delete_objects_by_tag(tags, redraw=False)

        if self.t_['annotate_images']:
            dc = canvas.get_draw_classes()
            for name, tag, ra, dec in self.image_list:
                x, y = self.baseimage.radectopix(ra, dec)
                text = dc.Text(x, y, name,
                               color=self.t_['annotate_color'],
                               fontsize=self.t_['annotate_fontsize'],
                               fontscale=True)
                tag = tagpfx + tag
                canvas.add(text, tag=tag, redraw=False)

        canvas.update_canvas(whence=3)

    def mosaic(self, images, ev_intr=None):
        """Create a mosaic of ``images``.

        Returns a `~ginga.AstroImage.AstroImage`
        """
        num_images = len(images)
        if num_images == 0:
            return
        self.total_images += num_images

        self.make_callback('progress', 'fitting', 0.0)
        t1 = time.time()

        # If there is no current mosaic then prepare a new one
        if self.baseimage is None:
            ref_image = images[0]
            self.prepare_mosaic(ref_image)

        num_threads = max(1, int(self.t_.get('num_threads', 1)))
        self.logger.info("fitting tiles ({} threads)...".format(num_threads))

        # Tiles are transformed (the slow part) in a pool of threads and
        # placed, in order, in this one; a few more are kept in progress
        # than there are threads, to limit the memory held by tiles waiting
        # to be placed
        # Expand the mosaic once for all the tiles, instead of a little at
        # a time as each is placed (each expansion copies the mosaic)
        if self.t_['allow_expand']:
            region = self._footprint(images)
            if region is not None:
                self._expand(*region)

        ref, crpix_ref = self._snapshot_wcs()
        dtype = self.baseimage._get_data().dtype

        def transform(image):
            return self._transform_tile(image, ref, dtype)

        # Tiles are transformed (the slow part) in a pool of threads and
        # placed, in order, in this one
        for tile in _map_ordered(transform, images, num_threads,
                                 ev_intr=ev_intr):
            if tile is not None:
                self._place_tile(tile, crpix_ref)
            self.make_callback('progress', 'fitting',
                               float(self.ingest_count) / self.total_images)

        self.logger.info("finishing...")
        self.make_callback('progress', 'finishing', 0.0)

        self.process_elapsed = time.time() - t1
        self.logger.info("mosaic done. process=%.4f (sec)" % (
            self.process_elapsed))

        self.make_callback('finished', self.process_elapsed)

        return self.baseimage


class CanvasMosaicer(Callback.Callbacks):
    """Class for creating collages on a Ginga canvas.

    A collage is sort of like a mosaic, except that instead of creating a
    large image array, individual tiles are transformed and plotted on a
    canvas.

    Typical usage:

    >>> collager = CanvasMosaicer(logger)
    >>> collager.mosaic(viewer, images)

    where ``images`` is a list of `~ginga.AstroImage.AstroImage` that
    should be plotted in ``viewer``.
    """
    def __init__(self, logger, settings=None):
        super(CanvasMosaicer, self).__init__()

        self.logger = logger

        if settings is None:
            settings = Settings.SettingGroup(name='collager',
                                             logger=self.logger)
        # options
        self.t_ = settings
        self.t_.set_defaults(annotate_images=False, annotate_color='pink',
                             annotate_fontsize=10.0, ann_fits_kwd=None,
                             ann_tag_pfx='ann_',
                             match_bg=False, collage_method='simple',
                             center_image=False, num_threads=1,
                             subpixel=False)

        self.ingest_count = 0
        # holds processed images to be inserted into mosaic image
        self.total_images = 0

        # this is updated in prepare_mosaic()
        self.bg_ref = 0.0
        self.limits = None
        self.ref_image = None
        # reference image of a new collage, not yet shown in the viewer
        self._new_ref_image = None
        self.image_list = []
        self.process_elapsed = 0.0

        for name in ['progress', 'finished']:
            self.enable_callback(name)

    def get_settings(self):
        return self.t_

    def prepare_mosaic(self, ref_image):
        """Prepare for a new mosaic image based on the pointing of
        the reference image ``ref_image``.

        This method is typically called internally.
        """
        self.ref_image = ref_image

        # if user requesting us to match backgrounds, then calculate
        # median of root image and save it
        if self.t_['match_bg']:
            data_np = ref_image.get_data()
            self.bg_ref = iqcalc.get_median(data_np)

        self.limits = ((0, 0), (0, 0))

    def _get_name_tag(self, image):
        self.ingest_count += 1
        tag = 'image{}'.format(self.ingest_count)

        ann_fits_kwd = self.t_['ann_fits_kwd']
        if ann_fits_kwd is not None:
            header = image.get_header()
            name = str(header[ann_fits_kwd])
        else:
            name = image.get('name', tag)

        tag = image.get('tag', tag)
        return (name, tag)

    def _transform(self, image, name, tag, ref):
        """Transform ``image`` to be plotted according to the WCS of the
        reference image (``ref`` is a `_ThreadWCS` of that).

        Only reads the state of the mosaicer, so it can be called from
        several threads.  Returns (new_image, ra, dec, bounds), or `None`.
        """
        data_np = image._get_data()
        if 0 in data_np.shape:
            self.logger.info("Skipping image with zero length axis")
            return None

        # a WCS of our own: astropy's is not safe to share between threads
        ref_wcs = ref.get()

        # If caller asked us to match background of pieces then
        # fix up this data
        if self.t_['match_bg']:
            bg = iqcalc.get_median(data_np)
            bg_inc = self.bg_ref - bg
            data_np = data_np + bg_inc

        # Calculate sky position at the center of the piece
        ctr_x, ctr_y = trcalc.get_center(data_np)
        ra, dec = image.pixtoradec(ctr_x, ctr_y, coords='data')

        header = image.get_header()

        method = self.t_['collage_method']

        if self.t_['subpixel']:
            self.logger.debug("plotting by interpolating image")
            dst, (xlo, ylo) = self._transform_subpixel(image, data_np,
                                                       ref_wcs, method)

            # (an alpha layer that was added isn't part of the data)
            metadata = dict(header=header,
                            ignore_alpha=(dst.ndim > data_np.ndim))
            new_image = AstroImage.AstroImage(data_np=dst, metadata=metadata)

            new_ht, new_wd = dst.shape[:2]
            xhi, yhi = xlo + new_wd, ylo + new_ht

        elif method == 'simple':
            self.logger.debug("plotting by rotating/flipping image by WCS")
            # CASE 1: simple rotation and flips
            # Transform piece into our orientation and scale, according to wcs
            x0, y0 = ref_wcs.radectopix(ra, dec, coords='data')
            matrix = image.wcs.get_relative_matrix(
                [ctr_x, ctr_y] + image.revnaxis, ref_wcs,
                [x0, y0] + self.ref_image.revnaxis)

            minv, maxv = trcalc.get_minmax_dtype(data_np.dtype)
            rotdata, (px, py) = orient_tile(data_np, matrix, alpha=maxv,
                                            logger=self.logger)

            # new wrapper for transformed image
            ignore_alpha = (rotdata.ndim > data_np.ndim)
            metadata = dict(header=header, ignore_alpha=ignore_alpha)
            new_image = AstroImage.AstroImage(data_np=rotdata, metadata=metadata)

            # Get size and data of new image
            ht, wd = rotdata.shape[:2]
            ctr_x, ctr_y = trcalc.get_center(rotdata)

            # Find location of image piece (center) in our array
            x0, y0 = ref_wcs.radectopix(
                *image.pixtoradec(px, py, coords='data'), coords='data')

            self.logger.debug("Fitting image '%s' into mosaic at %f,%f" % (
                name, x0, y0))

            # update limits
            xlo, xhi = x0 - ctr_x, x0 + ctr_x
            ylo, yhi = y0 - ctr_y, y0 + ctr_y

        elif method == 'warp':
            # Need to convert to float for this type
            data_np = data_np.astype(np.float32)

            self.logger.debug("plotting by warping image according to WCS")
            # CASE 2: user wants precise transformation of image using WCS
            # (this also takes care of any difference in scale)
            dst, (xlo, ylo) = warp_image(data_np, image.wcs, ref_wcs)

            # new wrapper for transformed image
            metadata = dict(header=header, ignore_alpha=True)
            new_image = AstroImage.AstroImage(data_np=dst, metadata=metadata)

            # x, y at which to plot image
            self.logger.debug("Fitting image '%s' into mosaic at %f,%f" % (
                name, xlo, ylo))

            new_ht, new_wd = dst.shape[:2]
            xhi, yhi = xlo + new_wd, ylo + new_ht

        else:
            raise ValueError(f"don't understand mosaic method '{method}'")

        new_image.set(xpos=xlo, ypos=ylo, name=name, tag=tag)

        return (new_image, ra, dec, (xlo, ylo, xhi, yhi))

    def _transform_subpixel(self, image, data_np, ref_wcs, method):
        """Interpolate a tile to the pixels of the reference image.

        A pixel that is partly covered by the tile has the value of the
        tile there, and hides what is below it.

        Returns a 2-tuple (data, (x, y)), where the data has an alpha layer
        if there are pixels that are not covered.
        """
        transform = _get_subpixel_transform(
            image, data_np.shape[:2], ref_wcs, method,
            ref_revnaxis=self.ref_image.revnaxis)

        if data_np.ndim == 2:
            bands, mask = [data_np], None
        else:
            # interpolate each band, except for an alpha layer
            bands = [data_np[..., i] for i in range(data_np.shape[2])]
            mask = bands.pop() > 0 if len(bands) in (2, 4) else None

        res = [transform(band) for band in bands]
        _, coverage, pos = res[0]
        bands = [data for data, _, _ in res]
        if mask is not None:
            _mask_coverage(coverage, mask, transform)

        covered = coverage > 0
        if mask is not None or not covered.all():
            _, maxv = trcalc.get_minmax_dtype(data_np.dtype)
            bands.append(np.where(covered, maxv, 0).astype(data_np.dtype))

        data = bands[0] if len(bands) == 1 else np.dstack(bands)
        return data, pos

    def transform_image(self, image):
        """Prepare ``image`` to be plotted in the right place according to
        the reference image WCS.  A new image is returned.

        This method is typically called internally.
        """
        name, tag = self._get_name_tag(image)
        res = self._transform(image, name, tag, _ThreadWCS(self.ref_image.wcs))
        if res is None:
            return None
        new_image, ra, dec, bounds = res
        self.image_list.append((name, tag, ra, dec))
        self._update_limits(bounds)
        return new_image

    def _update_limits(self, bounds):
        # calculate new limits of canvas
        xlo, ylo, xhi, yhi = bounds
        _xlo, _ylo, = self.limits[0]
        _xhi, _yhi, = self.limits[1]
        _xlo, _ylo = min(_xlo, xlo), min(_ylo, ylo)
        _xhi, _yhi = max(_xhi, xhi), max(_yhi, yhi)
        self.limits = ((_xlo, _ylo), (_xhi, _yhi))

    def annotate_images(self, canvas):
        tagpfx = self.t_['ann_tag_pfx']
        tags = canvas.get_tags_by_tag_pfx(tagpfx)
        canvas.delete_objects_by_tag(tags, redraw=False)

        if self.t_['annotate_images']:
            dc = canvas.get_draw_classes()
            for name, tag, ra, dec in self.image_list:
                x, y = self.ref_image.radectopix(ra, dec)
                text = dc.Text(x, y, name,
                               color=self.t_['annotate_color'],
                               fontsize=self.t_['annotate_fontsize'],
                               fontscale=True)
                tag = tagpfx + tag
                canvas.add(text, tag=tag, redraw=False)

        canvas.update_canvas(whence=3)

    def plot_image(self, canvas, image):
        """Plot a new image created by ``transform_image()`` on ``canvas``.

        This is typically called internally.
        """
        dc = canvas.get_draw_classes()
        xpos, ypos, name, tag = image.get_list('xpos', 'ypos',
                                               'name', 'tag')
        img = dc.NormImage(xpos, ypos, image)
        img.is_data = True
        canvas.add(img, tag=tag, redraw=False)

    def reset(self):
        """Prepare for a new mosaic.
        The next call to ```mosaic`` will create a new mosaic.
        """
        self.ref_image = None
        self._new_ref_image = None
        self.ingest_count = 0
        self.total_images = 0
        self.image_list = []

    def ingest_one(self, canvas, image):
        """Plot ``image`` in the right place on the ``canvas``.

        This is typically called internally.
        """
        new_image = self.transform_image(image)
        if new_image is not None:
            self.plot_image(canvas, new_image)

        self.make_callback('progress', 'fitting',
                           float(self.ingest_count) / self.total_images)

    def transform_images(self, images, ev_intr=None):
        """Transform ``images`` to be plotted by ``plot_images``.

        This does the slow part of making a collage, in a pool of
        ``num_threads`` threads, and does not touch the viewer, so it can
        be called from a non-GUI thread.  If there is no current collage
        the first image becomes the reference image of a new one.

        Returns a list of `~ginga.AstroImage.AstroImage`.  If ``ev_intr``
        (a `threading.Event`) is set it raises `MosaicInterrupted`, whose
        ``images`` attribute holds the images transformed until then.
        """
        t1 = time.time()
        images = list(images)    # because we might pop(0)
        num_images = len(images)
        if num_images == 0:
            return []
        self.total_images += num_images
        self.make_callback('progress', 'fitting', 0.0)

        # If there is no current mosaic then prepare a new one
        if self.ref_image is None:
            ref_image = images.pop(0)
            name, tag = self._get_name_tag(ref_image)
            self.prepare_mosaic(ref_image)
            self._new_ref_image = ref_image

            # save position of reference image for annotation
            name, tag = self._get_name_tag(ref_image)
            wd, ht = ref_image.get_size()
            ctr_x, ctr_y = wd * 0.5, ht * 0.5
            ctr_ra, ctr_dec = ref_image.pixtoradec(ctr_x, ctr_y)
            self.image_list.append((name, tag, ctr_ra, ctr_dec))

        num_threads = self.t_.get('num_threads', 1)
        self.logger.info("fitting tiles ({} threads)...".format(num_threads))

        # names and tags are assigned here, in order
        items = [(image,) + self._get_name_tag(image) for image in images]
        ref = _ThreadWCS(self.ref_image.wcs)

        def transform(item):
            return self._transform(item[0], item[1], item[2], ref)

        new_images = []
        try:
            for i, res in enumerate(_map_ordered(transform, items,
                                                 num_threads,
                                                 ev_intr=ev_intr)):
                if res is not None:
                    new_image, ra, dec, bounds = res
                    name, tag = new_image.get_list('name', 'tag')
                    self.image_list.append((name, tag, ra, dec))
                    new_image.set(bounds=bounds)
                    new_images.append(new_image)
                self.make_callback('progress', 'fitting',
                                   float(i + 1) / len(items))

        except MosaicInterrupted as e:
            e.images = new_images
            raise

        finally:
            self.process_elapsed = time.time() - t1

        return new_images

    def plot_images(self, viewer, new_images, canvas=None):
        """Plot ``new_images``, made by ``transform_images``, in ``viewer``
        on ``canvas``.  If ``canvas`` is `None` the viewer's default canvas
        is used.  This must be called from the GUI thread.
        """
        if len(new_images) == 0 and self._new_ref_image is None:
            return
        t1 = time.time()
        if canvas is None:
            canvas = viewer.get_canvas()

        with viewer.suppress_redraw:
            if self._new_ref_image is not None:
                ref_image, self._new_ref_image = self._new_ref_image, None
                # TODO: delete only items we may have added
                canvas.delete_all_objects(redraw=False)
                # first image is loaded in the usual way
                viewer.set_image(ref_image)
                self.limits = viewer.get_limits()

            for new_image in new_images:
                self.plot_image(canvas, new_image)
                self._update_limits(new_image.get('bounds'))

            self.logger.info("finishing...")
            self.annotate_images(canvas)
            self.make_callback('progress', 'finishing', 0.0)

            viewer.set_limits(self.limits)
            if self.t_['center_image']:
                viewer.center_image()
            canvas.update_canvas(whence=0)

        self.process_elapsed += time.time() - t1
        self.logger.info("collage done. process=%.4f (sec)" % (
            self.process_elapsed))

        self.make_callback('finished', self.process_elapsed)

    def mosaic(self, viewer, images, canvas=None, ev_intr=None):
        """Plot a mosaic of ``images`` in ``viewer`` on ``canvas``.
        If ``canvas`` is `None` the viewer's default canvas is used.

        This is ``transform_images`` followed by ``plot_images``, all in
        the calling (GUI) thread.
        """
        images = list(images)
        if len(images) == 0:
            return
        new_images = self.transform_images(images, ev_intr=ev_intr)
        self.plot_images(viewer, new_images, canvas=canvas)
