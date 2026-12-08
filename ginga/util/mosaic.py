#
# mosaic.py -- Classes for quick and dirty mosaicing of FITS images
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import collections
import concurrent.futures
import math
import time

import numpy as np

from ginga import AstroImage, trcalc
from ginga.util import wcs, loader, dp, iqcalc
from ginga.util.io import io_fits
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

    # footprint of the input in the output: map the edges of the input
    xs = np.unique(np.append(np.arange(0, wd, step), wd - 1))
    ys = np.unique(np.append(np.arange(0, ht, step), ht - 1))
    edge = np.concatenate([np.array((xs, np.full_like(xs, 0))).T,
                           np.array((xs, np.full_like(xs, ht - 1))).T,
                           np.array((np.full_like(ys, 0), ys)).T,
                           np.array((np.full_like(ys, wd - 1), ys)).T])
    out_edge = wcs_out.wcspt_to_datapt(wcs_in.datapt_to_wcspt(edge))
    (x0, y0) = np.floor(np.nanmin(out_edge, axis=0)).astype(int)
    (x1, y1) = np.ceil(np.nanmax(out_edge, axis=0)).astype(int)
    new_wd, new_ht = x1 - x0 + 1, y1 - y0 + 1

    # exact inverse mapping (output -> input pixel) on a coarse grid
    gw = max(2, int(math.ceil((new_wd - 1) / step)) + 1)
    gh = max(2, int(math.ceil((new_ht - 1) / step)) + 1)
    gyi, gxi = np.mgrid[0:gh, 0:gw]
    grid_pts = np.array(((gxi.ravel() * step) + x0,
                         (gyi.ravel() * step) + y0)).T
    in_pts = wcs_in.wcspt_to_datapt(wcs_out.datapt_to_wcspt(grid_pts))
    in_x = _interp_grid(in_pts[:, 0].reshape(gh, gw), step, new_ht, new_wd)
    in_y = _interp_grid(in_pts[:, 1].reshape(gh, gw), step, new_ht, new_wd)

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
    # Get our own (mosaic) rotation and scale
    header = baseimage.get_header()
    ((xrot_ref, yrot_ref),
     (cdelt1_ref, cdelt2_ref)) = wcs.get_xy_rotation_and_scale(header)

    scale_x, scale_y = math.fabs(cdelt1_ref), math.fabs(cdelt2_ref)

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

        # Get rotation and scale of piece
        header = image.get_header()
        ((xrot, yrot),
         (cdelt1, cdelt2)) = wcs.get_xy_rotation_and_scale(header)
        baseimage.logger.debug("image(%s) xrot=%f yrot=%f cdelt1=%f "
                               "cdelt2=%f" % (name, xrot, yrot, cdelt1, cdelt2))

        # scale if necessary
        # TODO: combine with rotation?
        if (not np.isclose(math.fabs(cdelt1), scale_x) or
            not np.isclose(math.fabs(cdelt2), scale_y)):
            nscale_x = math.fabs(cdelt1) / scale_x
            nscale_y = math.fabs(cdelt2) / scale_y
            baseimage.logger.debug("scaling piece by x(%f), y(%f)" % (
                nscale_x, nscale_y))
            data_np, (ascale_x, ascale_y) = trcalc.get_scaled_cutout_basic(
                data_np, 0, 0, wd - 1, ht - 1, nscale_x, nscale_y,
                logger=baseimage.logger)

        # Rotate piece into our orientation, according to wcs
        rot_dx, rot_dy = xrot - xrot_ref, yrot - yrot_ref

        flip_x = False
        flip_y = False

        # Optomization for 180 rotations
        if (np.isclose(math.fabs(rot_dx), 180.0) or
            np.isclose(math.fabs(rot_dy), 180.0)):
            rotdata = trcalc.transform(data_np,
                                       flip_x=True, flip_y=True)
            rot_dx = 0.0
            rot_dy = 0.0
        else:
            rotdata = data_np

        # Finish with any necessary rotation of piece
        if not np.isclose(rot_dy, 0.0):
            rot_deg = rot_dy
            baseimage.logger.debug("rotating %s by %f deg" % (name, rot_deg))
            rotdata = trcalc.rotate(rotdata, rot_deg,
                                    #rotctr_x=ctr_x, rotctr_y=ctr_y
                                    logger=baseimage.logger)

        # Flip X due to negative CDELT1
        if np.sign(cdelt1) != np.sign(cdelt1_ref):
            flip_x = True

        # Flip Y due to negative CDELT2
        if np.sign(cdelt2) != np.sign(cdelt2_ref):
            flip_y = True

        if flip_x or flip_y:
            rotdata = trcalc.transform(rotdata,
                                       flip_x=flip_x, flip_y=flip_y)

        # Get size and data of new image
        ht, wd = rotdata.shape[:2]
        ctr_x, ctr_y = trcalc.get_center(rotdata)

        # Find location of image piece (center) in our array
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

    ra_deg, dec_deg = image0.get_keywords_list('CRVAL1', 'CRVAL2')
    header = image0.get_header()
    (rot_deg, cdelt1, cdelt2) = wcs.get_rotation_and_scale(header)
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
    header = img_mosaic.get_header()
    (rot, cdelt1, cdelt2) = wcs.get_rotation_and_scale(header)
    logger.debug("mosaic rot=%f cdelt1=%f cdelt2=%f" % (rot, cdelt1, cdelt2))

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
                             alpha_layer=True)

        # these are updated in prepare_mosaic() and represent measurements
        # on the reference image
        self.bg_ref = 0.0
        self.xrot_ref, self.yrot_ref = 0.0, 0.0
        self.cdelt1_ref, self.cdelt2_ref = 1.0, 1.0
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.baseimage = None
        # the value of pixels not covered by a tile
        self.fill = np.nan
        # which pixels are covered by a tile, when the mosaic has no
        # alpha layer to tell
        self._covered = None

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

        header = ref_image.get_header()
        ra_deg, dec_deg = header['CRVAL1'], header['CRVAL2']

        (rot_deg, cdelt1, cdelt2) = wcs.get_rotation_and_scale(header,
                                                               skew_threshold=self.t_['skew_limit'])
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

        if alpha is None:
            wd, ht = self.baseimage.get_size()
            self._covered = np.zeros((ht, wd), dtype=bool)
        else:
            self._covered = None

        header = self.baseimage.get_header()

        # TODO: handle skew (differing rotation for each axis)?
        (rot_xy, cdelt_xy) = wcs.get_xy_rotation_and_scale(header)
        self.logger.debug("ref image rot_x=%f rot_y=%f cdelt1=%f cdelt2=%f" % (
            rot_xy[0], rot_xy[1], cdelt_xy[0], cdelt_xy[1]))

        # Store base image rotation and scale
        self.xrot_ref, self.yrot_ref = rot_xy
        self.cdelt1_ref, self.cdelt2_ref = cdelt_xy
        self.scale_x = math.fabs(cdelt_xy[0])
        self.scale_y = math.fabs(cdelt_xy[1])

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

        # Get rotation and scale of piece
        header = image.get_header()
        ((xrot, yrot),
         (cdelt1, cdelt2)) = wcs.get_xy_rotation_and_scale(header)
        self.logger.debug("image(%s) xrot=%f yrot=%f cdelt1=%f "
                          "cdelt2=%f" % (name, xrot, yrot, cdelt1, cdelt2))

        method = self.t_['mosaic_method']

        if method == 'simple':
            # scale if necessary to scale of reference image
            if (not np.isclose(math.fabs(cdelt1), self.scale_x) or
                not np.isclose(math.fabs(cdelt2), self.scale_y)):
                nscale_x = math.fabs(cdelt1) / self.scale_x
                nscale_y = math.fabs(cdelt2) / self.scale_y
                self.logger.debug("scaling piece by x(%f), y(%f)" % (
                    nscale_x, nscale_y))
                data_np, (ascale_x, ascale_y) = trcalc.get_scaled_cutout_basic(
                    data_np, 0, 0, wd, ht, nscale_x, nscale_y,
                    logger=self.logger)

            self.logger.debug("plotting by rotating/flipping image by WCS")
            # CASE 1: simple rotation and flips
            # Rotate piece into our orientation, according to wcs
            rot_dx, rot_dy = xrot - self.xrot_ref, yrot - self.yrot_ref

            flip_x = False
            flip_y = False

            # Optomization for 180 rotations
            if (np.isclose(math.fabs(rot_dx), 180.0) or
                np.isclose(math.fabs(rot_dy), 180.0)):
                rotdata = trcalc.transform(data_np,
                                           flip_x=True, flip_y=True)
                rot_dx = 0.0
                rot_dy = 0.0
            else:
                rotdata = data_np

            # convert to same type as basedata
            rotdata = rotdata.astype(dtype)

            # add an alpha layer
            minv, maxv = trcalc.get_minmax_dtype(rotdata.dtype)
            rotdata = trcalc.add_alpha(rotdata, alpha=maxv)

            # Finish with any necessary rotation of piece
            if not np.isclose(rot_dy, 0.0):
                rot_deg = rot_dy
                self.logger.debug("rotating %s by %f deg" % (name, rot_deg))
                rotdata = rotate_tile(rotdata, rot_deg)

            # Flip X due to negative CDELT1
            if np.sign(cdelt1) != np.sign(self.cdelt1_ref):
                flip_x = True

            # Flip Y due to negative CDELT2
            if np.sign(cdelt2) != np.sign(self.cdelt2_ref):
                flip_y = True

            if flip_x or flip_y:
                rotdata = trcalc.transform(rotdata,
                                           flip_x=flip_x, flip_y=flip_y)

            # Get size and data of new image
            ht, wd = rotdata.shape[:2]
            ctr_x, ctr_y = trcalc.get_center(rotdata)

            # Find location of image piece (center) in our array
            x0, y0 = ref_wcs.radectopix(ra, dec, coords='data')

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
            rotdata, (xlo, ylo) = warp_image(data_np, image.wcs, ref_wcs)

        else:
            raise ValueError(f"don't understand mosaic method '{method}'")

        return dict(name=name, ra=ra, dec=dec, data=rotdata,
                    xlo=int(xlo), ylo=int(ylo),
                    minval=minval, maxval=maxval)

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
            new_cov = np.zeros((new_ht, new_wd), dtype=bool)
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
                             center_image=False, num_threads=1)

        self.ingest_count = 0
        # holds processed images to be inserted into mosaic image
        self.total_images = 0

        # these are updated in prepare_mosaic() and represent measurements
        # on the reference image
        self.bg_ref = 0.0
        self.xrot_ref, self.yrot_ref = 0.0, 0.0
        self.cdelt1_ref, self.cdelt2_ref = 1.0, 1.0
        self.scale_x = 1.0
        self.scale_y = 1.0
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

        header = ref_image.get_header()

        # TODO: handle skew (differing rotation for each axis)?
        (rot_xy, cdelt_xy) = wcs.get_xy_rotation_and_scale(header)
        self.logger.debug("ref image rot_x=%f rot_y=%f cdelt1=%f cdelt2=%f" % (
            rot_xy[0], rot_xy[1], cdelt_xy[0], cdelt_xy[1]))

        # Store base image rotation and scale
        self.xrot_ref, self.yrot_ref = rot_xy
        self.cdelt1_ref, self.cdelt2_ref = cdelt_xy
        self.scale_x = math.fabs(cdelt_xy[0])
        self.scale_y = math.fabs(cdelt_xy[1])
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

    def _ref_wcs(self):
        """Return the class and a copy of the header of the reference
        image's WCS, from which each thread makes its own WCS."""
        header = dict(self.ref_image.get_header().items())
        return (self.ref_image.wcs.__class__, header)

    def _transform(self, image, name, tag, ref):
        """Transform ``image`` to be plotted according to the WCS of the
        reference image (described by ``ref``, from ``_ref_wcs``).

        Only reads the state of the mosaicer, so it can be called from
        several threads.  Returns (new_image, ra, dec, bounds), or `None`.
        """
        data_np = image._get_data()
        if 0 in data_np.shape:
            self.logger.info("Skipping image with zero length axis")
            return None

        # a WCS of our own: astropy's is not safe to share between threads
        wcs_class, ref_header = ref
        ref_wcs = wcs_class(logger=self.logger)
        ref_wcs.load_header(ref_header)

        ht, wd = data_np.shape[:2]

        # If caller asked us to match background of pieces then
        # fix up this data
        if self.t_['match_bg']:
            bg = iqcalc.get_median(data_np)
            bg_inc = self.bg_ref - bg
            data_np = data_np + bg_inc

        # Calculate sky position at the center of the piece
        ctr_x, ctr_y = trcalc.get_center(data_np)
        ra, dec = image.pixtoradec(ctr_x, ctr_y, coords='data')

        # Get rotation and scale of piece
        header = image.get_header()
        ((xrot, yrot),
         (cdelt1, cdelt2)) = wcs.get_xy_rotation_and_scale(header)
        self.logger.debug("image(%s) xrot=%f yrot=%f cdelt1=%f "
                          "cdelt2=%f" % (name, xrot, yrot, cdelt1, cdelt2))

        method = self.t_['collage_method']

        if method == 'simple':
            # scale if necessary to scale of reference image
            if (not np.isclose(math.fabs(cdelt1), self.scale_x) or
                not np.isclose(math.fabs(cdelt2), self.scale_y)):
                nscale_x = math.fabs(cdelt1) / self.scale_x
                nscale_y = math.fabs(cdelt2) / self.scale_y
                self.logger.debug("scaling piece by x(%f), y(%f)" % (
                    nscale_x, nscale_y))
                data_np, (ascale_x, ascale_y) = trcalc.get_scaled_cutout_basic(
                    data_np, 0, 0, wd, ht, nscale_x, nscale_y,
                    logger=self.logger)

            self.logger.debug("plotting by rotating/flipping image by WCS")
            # CASE 1: simple rotation and flips
            # Rotate piece into our orientation, according to wcs
            rot_dx, rot_dy = xrot - self.xrot_ref, yrot - self.yrot_ref

            flip_x = False
            flip_y = False

            # Optomization for 180 rotations
            if (np.isclose(math.fabs(rot_dx), 180.0) or
                np.isclose(math.fabs(rot_dy), 180.0)):
                rotdata = trcalc.transform(data_np,
                                           flip_x=True, flip_y=True)
                rot_dx = 0.0
                rot_dy = 0.0
            else:
                rotdata = data_np

            # Finish with any necessary rotation of piece
            ignore_alpha = False
            if not np.isclose(rot_dy, 0.0):
                rot_deg = rot_dy
                minv, maxv = trcalc.get_minmax_dtype(rotdata.dtype)
                rotdata = trcalc.add_alpha(rotdata, alpha=maxv)
                self.logger.debug("rotating %s by %f deg" % (name, rot_deg))
                rotdata = rotate_tile(rotdata, rot_deg)
                ignore_alpha = True

            # Flip X due to negative CDELT1
            if np.sign(cdelt1) != np.sign(self.cdelt1_ref):
                flip_x = True

            # Flip Y due to negative CDELT2
            if np.sign(cdelt2) != np.sign(self.cdelt2_ref):
                flip_y = True

            if flip_x or flip_y:
                rotdata = trcalc.transform(rotdata,
                                           flip_x=flip_x, flip_y=flip_y)

            # new wrapper for transformed image
            metadata = dict(header=header, ignore_alpha=ignore_alpha)
            new_image = AstroImage.AstroImage(data_np=rotdata, metadata=metadata)

            # Get size and data of new image
            ht, wd = rotdata.shape[:2]
            ctr_x, ctr_y = trcalc.get_center(rotdata)

            # Find location of image piece (center) in our array
            x0, y0 = ref_wcs.radectopix(ra, dec, coords='data')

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

    def transform_image(self, image):
        """Prepare ``image`` to be plotted in the right place according to
        the reference image WCS.  A new image is returned.

        This method is typically called internally.
        """
        name, tag = self._get_name_tag(image)
        res = self._transform(image, name, tag, self._ref_wcs())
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
        ref = self._ref_wcs()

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
