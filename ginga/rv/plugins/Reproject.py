# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
"""
``Reproject`` reprojects an image to another World Coordinate System (WCS),
or removes the distortion of its WCS, using the Astropy-affiliated
'reproject' package.

**Plugin Type: Local**

``Reproject`` is a local plugin, which means it is associated with a channel.
An instance can be opened for each channel.

**Requirements**

The 'reproject' package must be installed (e.g. ``pip install reproject``).
The images must have a celestial WCS that astropy can read (whichever
WCS package Ginga is set to use: astropy is used for the reprojection).

**Usage**

*Reprojecting an image to the WCS of another image*

1. Start the plugin on a channel (from the "Operations" menu, under
   "Utils").
2. Load the image with the WCS that you want to reproject to into the
   channel (e.g. by dragging it onto the viewer) and click "Set WCS".  The
   image is shown in the plugin's viewer and "WCS set" appears there
   briefly.
3. Load the image that you want to reproject into the channel, choose the
   type and order of the reprojection, and click "Reproject".
4. When it is done, the reprojected image is added to the channel, with the
   name of the image followed by "-rpjt-<n>".

You can load and reproject more images to the same WCS, or click "Set WCS"
again at any time to save another one.

The reprojected image has the projection, reference point and orientation
of the saved WCS, but keeps the pixel scale of the image that is
reprojected.  The two WCSes may be in different celestial frames (e.g. a
galactic image can be reprojected to an equatorial WCS).  The result is
made just large enough to hold all of the reprojected image, so it is not
clipped; the pixels that the image does not cover are NaN.  A reprojection
that would have more than 16 times the pixels of the image is refused.

The "Grid" control can instead put the result on the pixel grid of the
saved image (its pixel scale and WCS, including any distortion: SIP
polynomials, or HST lookup tables, which are written as extensions of the
result's file):

- "Saved grid": the result is the same size as the saved image, so the
  two line up pixel for pixel (e.g. to compare them, or to use one as a
  mask for the other).  The parts of the image that fall outside of the
  saved image are cut off.
- "Saved grid, extended": the pixels are those of the saved image, but
  the result covers both the saved image and all of the image, so
  nothing is cut off.  The saved image's area is a part of it, offset by
  whole pixels (its WCS gives the offset).  A result with more than 16
  times the pixels of the larger of the two images is refused.

*Removing distortion*

The WCS of some images includes a distortion: the sky is not mapped onto
the pixels by the projection alone, but also by polynomials (SIP
coefficients, as in HST and Spitzer images and many others) or lookup
tables (as in HST images; they are read from the image's file).  Ginga
uses the distortion for the sky coordinates of the image, but the pixels
themselves are distorted: e.g. stars are not where a simple projection
would put them, and the image does not line up with others pixel for
pixel.  "Undistort" makes a copy of the image without the distortion:

1. Start the plugin on a channel and load the image into it.  "Undistort"
   is enabled if its WCS has a distortion ("Set WCS" is not needed).
2. Choose the type and order of the reprojection (as for "Reproject") and
   click "Undistort".
3. When it is done, the corrected image is added to the channel, with the
   name of the image followed by "-rpjt-<n>".

The corrected image has the WCS of the image without the distortion: the
same projection, reference point, orientation and pixel scale, so its
pixels are where the image's WCS without distortion puts them.  It is
made just large enough to hold all of the corrected image (the pixels
that the image does not cover are NaN), so it is usually a little larger
than the image, and its reference pixel is moved to match.  As its WCS is
a simple projection, it can be used with tools that don't handle the
distortion, or saved with "Set WCS" to reproject other images to it.  The
"Grid" control is not used.

**Controls**

- "Reproject" reprojects the channel image to the saved WCS (it is enabled
  once a WCS has been saved).
- "Set WCS" saves the WCS of the channel image as the one to reproject to.
- "Undistort" removes the distortion of the channel image's WCS (it is
  enabled only if its WCS has a distortion; see above).
- "Type" chooses the reprojection algorithm of the 'reproject' package:

  - "interp": interpolation (the fastest);
  - "adaptive": the adaptive, anti-aliased algorithm of DeForest (2004);
  - "exact": the exact overlap of the pixels on the sky (the most
    accurate, and the slowest).

- "Order" is the interpolation order for "interp" ("nearest-neighbor",
  "bilinear", "biquadratic" or "bicubic").  For "adaptive" it is labeled
  "Kernel" and chooses the kernel ("gaussian" or "hann"); it is not used
  for "exact".
- "Grid" chooses the pixel grid of the result: "Image scale" (the saved
  WCS at the pixel scale of the image), "Saved grid" or "Saved grid,
  extended" (see above).  It is not used by "Undistort".
- The status line shows "Working..." while a reprojection runs, and the
  progress bar shows how far it has gone.  "Stop" stops it (and no image
  is added).  The buttons are disabled while a reprojection runs.

The reprojected image is also written as a FITS file, with its name, to
the system's temporary directory.
"""
import os.path
import tempfile
import threading
import weakref
import numpy as np
#np.set_printoptions(threshold=np.inf)
from astropy.io import fits
from astropy.wcs import WCS, Sip, DistortionLookupTable
from astropy.wcs.utils import proj_plane_pixel_scales

have_reproject = False
try:
    import reproject
    have_reproject = True
except ImportError:
    pass

from ginga import GingaPlugin, AstroImage
from ginga.misc import Future
from ginga.gw import Widgets, Viewers
from ginga.util.wcsmod import common
from ginga.locale.localize import _tr, N_

__all__ = ['Reproject', 'astropy_wcs', 'has_distortion',
           'fit_output_wcs', 'scaled_wcs',
           'reproject_in_strips', 'ReprojectInterrupted']

# for each type of reprojection: its function and the choices for its
# parameter (`param`; none for 'exact') shown in the "Order" control
if have_reproject:
    _choose = {'adaptive': dict(param='kernel', order=['gaussian', 'hann'],
                                label=N_('Kernel:'),
                                method=reproject.reproject_adaptive),
               'interp': dict(param='order',
                              order=['nearest-neighbor', 'bilinear',
                                     'biquadratic', 'bicubic'],
                              label=N_('Order:'),
                              method=reproject.reproject_interp),
               'exact': dict(param=None, order=['n/a'], label=N_('Order:'),
                             method=reproject.reproject_exact),
               }
else:
    _choose = {}


# the choices of the output grid: (value, text of the "Grid" control)
_grids = [('image', N_('Image scale')),
          ('saved', N_('Saved grid')),
          ('extended', N_('Saved grid, extended'))]


# astropy WCS objects made for images whose WCS is of another package
_wcs_cache = weakref.WeakKeyDictionary()


def astropy_wcs(image):
    """Return an astropy WCS of `image` (an AstroImage), or None if it has
    none.  This is the image's own WCS object if Ginga uses astropy for
    WCS; otherwise (e.g. "WCSpkg = 'starlink'" in general.cfg) one is made
    from the image's header, with the lookup-table distortions read from
    the image's file if it has them (as HST images do).
    """
    if image is None or image.wcs is None:
        return None
    wcs = image.wcs.wcs
    if wcs is None or isinstance(wcs, WCS):
        return wcs
    try:
        return _wcs_cache[image]
    except KeyError:
        pass

    hdr = common.fits_header(image.get_header())
    try:
        path = image.get('path', None)
        if path is not None and os.path.isfile(path):
            try:
                with fits.open(path) as fobj:
                    wcs = WCS(hdr, fobj=fobj, relax=True)
            except OSError:
                # (not a FITS file)
                wcs = WCS(hdr, relax=True)
        else:
            wcs = WCS(hdr, relax=True)
        if not wcs.has_celestial:
            wcs = None
    except Exception as e:
        image.logger.warning("can't make an astropy WCS: {}".format(e))
        wcs = None
    _wcs_cache[image] = wcs
    return wcs


def has_distortion(wcs):
    """True if the astropy WCS `wcs` has a distortion (SIP polynomials, or
    the lookup tables of HST images) that "Undistort" can remove.
    """
    # (astropy's test: a detector-to-image table counts only if there is
    # one for both axes, as in HST images; astropy inverts it only then)
    return wcs is not None and wcs.has_distortion


def without_distortion(wcs):
    """Return a copy of the celestial part of the astropy WCS `wcs`
    without its distortion.
    """
    wcs = wcs.celestial.deepcopy()
    wcs.sip = None
    wcs.cpdis1 = wcs.cpdis2 = None
    wcs.det2im1 = wcs.det2im2 = None
    return wcs


class ReprojectInterrupted(Exception):
    """Raised when a reprojection is stopped by the user."""
    pass


def reproject_in_strips(method, input_data, wcs_out, shape_out,
                        min_rows=64, max_strips=50, progress_cb=None,
                        ev_intr=None, **kwargs):
    """Reproject with `method` (a function of the 'reproject' module) in
    horizontal strips of the output, so that progress can be reported and
    the work stopped between strips.

    The result is the same as that of a single call (each output pixel is
    computed independently).  The strips are at least `min_rows` rows high
    and there are at most `max_strips` of them.  ``progress_cb(fraction)``
    is called after each strip; if the event `ev_intr` is set, the work
    stops with `ReprojectInterrupted`.  `kwargs` are passed to `method`.

    Returns (data, footprint) as `method` does.
    """
    ht, wd = shape_out
    num = int(max(1, min(max_strips, ht // min_rows)))
    edges = np.linspace(0, ht, num + 1).astype(int)
    data_out = footprint = None
    for i, (y0, y1) in enumerate(zip(edges[:-1], edges[1:])):
        if ev_intr is not None and ev_intr.is_set():
            raise ReprojectInterrupted("reprojection stopped")
        # (the output WCS, with the strip's first row at pixel 0; slicing
        # also moves the reference pixel of any SIP distortion)
        wcs_strip = wcs_out.slice((slice(y0, y1), slice(None)))
        wcs_strip.pixel_shape = (wd, y1 - y0)
        data, fp = method(input_data, wcs_strip, shape_out=(y1 - y0, wd),
                          return_footprint=True, **kwargs)
        if data_out is None:
            data_out = np.empty((ht, wd), dtype=data.dtype)
            footprint = np.empty((ht, wd), dtype=fp.dtype)
        data_out[y0:y1] = data
        footprint[y0:y1] = fp
        if progress_cb is not None:
            progress_cb(float(i + 1) / num)
    return data_out, footprint


def _edge_points(shape, num=64):
    """Points (x, y) along the outer edges of the pixels of an image of
    shape `shape` (0-based pixel coordinates)."""
    ht, wd = shape[:2]
    xs = np.linspace(-0.5, wd - 0.5, num)
    ys = np.linspace(-0.5, ht - 0.5, num)
    x = np.concatenate([xs, xs, np.full(num, -0.5), np.full(num, wd - 0.5)])
    y = np.concatenate([np.full(num, -0.5), np.full(num, ht - 0.5), ys, ys])
    return x, y


def fit_output_wcs(wcs_in, shape_in, wcs_out, max_factor=16.0,
                   max_pixels=None, cover_shape=None):
    """Fit the output grid of a reprojection to the image.

    Returns a copy of `wcs_out` (an astropy WCS), with its reference pixel
    moved by whole pixels (so the output pixels are those of `wcs_out`),
    and the shape (ht, wd) of an output array that holds all of an image
    of shape `shape_in` with WCS `wcs_in` (including its distortion, if
    any), so that the reprojected image is not clipped.  If `cover_shape`
    (ht, wd) is given, the output also covers the pixels 0..wd-1, 0..ht-1
    of `wcs_out` (e.g. the saved image).

    Raises ValueError if the image does not fall in the output projection,
    or if the output would have more than `max_pixels` pixels (by default
    `max_factor` times those of the image; e.g. a much finer pixel scale).
    """
    wcs_out = wcs_out.deepcopy()
    # (the edges of the image are the edges of its reprojection, for any
    # continuous mapping; sampled, as a distortion can bend them)
    x, y = _edge_points(shape_in)
    # (as sky coordinates, converted to the frame of the output, e.g.
    # galactic to equatorial, as 'reproject' does)
    sky = wcs_in.pixel_to_world(x, y)
    with np.errstate(invalid='ignore'):
        ox, oy = wcs_out.world_to_pixel(sky)
    ok = np.isfinite(ox) & np.isfinite(oy)
    if not np.any(ok):
        raise ValueError("the image does not fall in the output projection")

    # the output pixels (centered on integers) covering the region
    x0 = int(np.floor(ox[ok].min() + 0.5))
    x1 = int(np.ceil(ox[ok].max() - 0.5))
    y0 = int(np.floor(oy[ok].min() + 0.5))
    y1 = int(np.ceil(oy[ok].max() - 0.5))
    if cover_shape is not None:
        x0, y0 = min(x0, 0), min(y0, 0)
        x1, y1 = max(x1, cover_shape[1] - 1), max(y1, cover_shape[0] - 1)
    wd, ht = x1 - x0 + 1, y1 - y0 + 1

    ht_in, wd_in = shape_in[:2]
    if max_pixels is None:
        max_pixels = max_factor * wd_in * ht_in
    if wd * ht > max_pixels:
        raise ValueError("the reprojected image would be too large "
                         "({}x{} pixels)".format(wd, ht))

    # pixel (0, 0) of the output is pixel (x0, y0) of the original grid
    offset = np.array([x0, y0])
    wcs_out.wcs.crpix = wcs_out.wcs.crpix - offset
    if wcs_out.sip is not None:
        # (the distortion is relative to its own reference pixel)
        sip = wcs_out.sip
        wcs_out.sip = Sip(sip.a, sip.b, sip.ap, sip.bp, sip.crpix - offset)
    for attr in ('cpdis1', 'cpdis2', 'det2im1', 'det2im2'):
        # (and the lookup tables, to the pixel of their reference value)
        table = getattr(wcs_out, attr)
        if table is not None:
            setattr(wcs_out, attr, DistortionLookupTable(
                table.data, table.crpix,
                tuple(np.array(table.crval) - offset), table.cdelt))
    wcs_out.pixel_shape = (wd, ht)
    return wcs_out, (ht, wd)


def scaled_wcs(wcs_ref, wcs_in):
    """A copy of the celestial WCS `wcs_ref` (its projection, reference
    point and orientation), with the pixel scale of `wcs_in` and without
    distortion (which is in terms of the reference's pixels)."""
    wcs_out = without_distortion(wcs_ref)
    factor = (proj_plane_pixel_scales(wcs_in.celestial) /
              proj_plane_pixel_scales(wcs_out))
    # (the columns of the matrix are the pixel axes)
    matrix = wcs_out.pixel_scale_matrix * factor[np.newaxis, :]
    if wcs_out.wcs.has_cd():
        wcs_out.wcs.cd = matrix
    else:
        wcs_out.wcs.pc = matrix
        wcs_out.wcs.cdelt = [1.0, 1.0]
    wcs_out.wcs.set()
    return wcs_out


class Reproject(GingaPlugin.LocalPlugin):

    def __init__(self, fv, fitsimage):
        # superclass defines some variables for us, like logger
        super(Reproject, self).__init__(fv, fitsimage)

        self._wd = 400
        self._ht = 300
        _sz = max(self._wd, self._ht)
        # hack to set a reasonable starting position for the splitter
        self._split_sizes = [_sz, _sz]

        self.count = 1
        self.cache_dir = tempfile.gettempdir()
        self.img_out = None
        self._proj_types = list(_choose.keys())
        self._proj_types.sort()
        self._proj_type = 'interp'
        # set to stop a reprojection
        self.ev_intr = threading.Event()
        self._busy = False
        # the output grid: 'image' (the saved WCS at the image's pixel
        # scale), 'saved' (the saved image's grid) or 'extended' (the saved
        # image's grid, extended to hold all of the image)
        self._grid = 'image'

    def build_gui(self, container):
        if not have_reproject:
            raise Exception("Please install the 'reproject' module to use "
                            "this plugin")
        vtop = Widgets.VBox()
        vtop.set_border_width(4)

        box, sw, orientation = Widgets.get_oriented_box(container)
        zi = Viewers.CanvasView(logger=self.logger)
        zi.set_desired_size(self._wd, self._ht)
        zi.enable_autozoom('override')
        zi.enable_autocuts('override')
        zi.set_bg(0.4, 0.4, 0.4)
        zi.show_pan_mark(True)
        # for debugging
        zi.set_name('reproject-image')
        self.rpt_image = zi

        bd = zi.get_bindings()
        bd.enable_all(True)

        iw = Viewers.GingaViewerWidget(zi)
        iw.resize(self._wd, self._ht)
        paned = Widgets.Splitter(orientation=orientation)
        paned.add_widget(iw)
        self.w.splitter = paned

        vbox2 = Widgets.VBox()
        captions = (("Reproject", 'button', "Set WCS", 'button'),
                    ("Undistort", 'button'),
                    )
        w, b = Widgets.build_info(captions, orientation=orientation)
        self.w.update(b)
        vbox2.add_widget(w, stretch=0)

        b.reproject.add_callback('activated', self.reproject_cb, False)
        b.reproject.set_tooltip(
            _tr("Click to reproject channel image using saved WCS"))
        b.reproject.set_enabled(False)
        b.set_wcs.add_callback('activated', self.set_wcs_cb)
        b.set_wcs.set_tooltip(
            _tr("Click to save channel image as reprojection WCS"))
        b.undistort.add_callback('activated', self.reproject_cb, True)
        b.undistort.set_tooltip(_tr("Click to remove the distortion of the "
                                    "image's WCS (SIP, or HST lookup tables)"))
        #b.undistort.set_enabled(False)

        captions = (("Type:", 'label', "Reproject type", 'combobox'),
                    ("Order:", 'label', "Order", 'combobox'),
                    ("Grid:", 'label', "Output grid", 'combobox'),
                    ("status", 'llabel'),
                    )
        w, b = Widgets.build_info(captions, orientation=orientation)
        self.w.update(b)
        vbox2.add_widget(w, stretch=0)

        b.status.set_text("")

        # progress of a reprojection, and a button to stop it
        hbox = Widgets.HBox()
        hbox.set_spacing(4)
        hbox.set_border_width(4)
        btn = Widgets.Button(_tr("Stop"))
        btn.add_callback('activated', lambda w: self.stop_reproject())
        btn.set_tooltip(_tr("Stop the reprojection"))
        btn.set_enabled(False)
        self.w.btn_stop = btn
        hbox.add_widget(btn, stretch=0)
        self.w.progress = Widgets.ProgressBar()
        hbox.add_widget(self.w.progress, stretch=1)
        vbox2.add_widget(hbox, stretch=0)

        cb = b.reproject_type
        for name in self._proj_types:
            cb.insert_alpha(name)
        cb.set_tooltip(_tr("Set type of reprojection"))
        cb.add_callback('activated', self.set_reprojection_cb)
        idx = self._proj_types.index(self._proj_type)
        cb.set_index(idx)

        self._adjust_orders()

        cb = b.output_grid
        for value, text in _grids:
            cb.append_text(_tr(text))
        cb.set_index([g[0] for g in _grids].index(self._grid))
        cb.set_tooltip(_tr("Pixel grid of the reprojected image: the saved "
                           "WCS at the image's pixel scale, the saved image's "
                           "grid (clipped to it), or the saved image's grid "
                           "extended to hold all of the image"))
        cb.add_callback('activated', self.set_grid_cb)

        # stretch
        spacer = Widgets.Label('')
        vbox2.add_widget(spacer, stretch=1)

        box.add_widget(vbox2, stretch=1)

        paned.add_widget(sw)
        paned.set_sizes(self._split_sizes)

        vtop.add_widget(paned, stretch=5)

        btns = Widgets.HBox()
        btns.set_border_width(4)
        btns.set_spacing(4)

        btn = Widgets.Button(_tr("Close"))
        btn.add_callback('activated', lambda w: self.close())
        btns.add_widget(btn)
        btn = Widgets.Button(_tr("Help"))
        btn.add_callback('activated', lambda w: self.help())
        btns.add_widget(btn, stretch=0)
        btns.add_widget(Widgets.Label(''), stretch=1)
        vtop.add_widget(btns, stretch=0)

        container.add_widget(vtop, stretch=5)
        self.gui_up = True

    def close(self):
        self.fv.stop_local_plugin(self.chname, str(self))
        return True

    def start(self):
        self.redo()

    def stop(self):
        # (stop a reprojection that is still running)
        self.ev_intr.set()
        self.img_out = None
        self._split_sizes = self.w.splitter.get_sizes()
        self.gui_up = False

    def redo(self):
        if not self.gui_up:
            return
        image = self.fitsimage.get_image()
        wcs = astropy_wcs(image)
        if self._busy or wcs is None:
            # (also while a reprojection is running)
            self.w.set_wcs.set_enabled(wcs is not None and not self._busy)
            self.w.reproject.set_enabled(False)
            self.w.undistort.set_enabled(False)
        else:
            self.w.set_wcs.set_enabled(True)
            self.w.reproject.set_enabled(self.img_out is not None)
            self.w.undistort.set_enabled(has_distortion(wcs))

    def reproject(self, image, name=None, undistort=False, cache_dir=None,
                  order=None, progress_cb=None, ev_intr=None, grid=None):
        """Reproject `image` (to the saved WCS, or without the distortion
        of its WCS if `undistort`).  `order` is the setting of the
        "Order" control (read from it if `None`); `progress_cb` and
        `ev_intr` are as for `reproject_in_strips`.  `grid` is the output
        grid ('image', 'saved' or 'extended'; the setting of the "Grid"
        control if `None`).  Returns an AstroImage.
        """
        if grid is None:
            grid = self._grid
        wcs_in = astropy_wcs(image)
        if wcs_in is None:
            raise ValueError("the image has no WCS")
        data_in = image.get_data()

        if undistort:
            # the image's own WCS, without the distortion
            if not has_distortion(wcs_in):
                raise ValueError("the WCS of the image has no distortion")
            proj_out = without_distortion(wcs_in)
            grid = 'image'
        else:
            wcs_ref = astropy_wcs(self.img_out)
            if wcs_ref is None:
                raise ValueError("no WCS has been saved")
            if grid in ('saved', 'extended'):
                # the WCS (and pixels) of the saved image
                proj_out = wcs_ref.celestial.deepcopy()
                shape = self.img_out.get_data().shape[:2]
            else:
                # the projection, reference point and orientation of the
                # saved WCS, at the pixel scale of the image
                proj_out = scaled_wcs(wcs_ref, wcs_in)

        if grid != 'saved':
            # an output grid that holds all of the reprojected image (for
            # the extended saved grid, up to 16 times the larger of the
            # two images: its pixel scale is chosen)
            max_pixels = cover_shape = None
            if grid == 'extended':
                # (and all of the saved image)
                cover_shape = shape
                max_pixels = 16.0 * max(np.prod(data_in.shape[:2]),
                                        np.prod(shape))
            proj_out, shape = fit_output_wcs(wcs_in, data_in.shape, proj_out,
                                             max_pixels=max_pixels,
                                             cover_shape=cover_shape)

        _ch = _choose[self._proj_type]
        method = _ch['method']

        kwargs = dict()
        if _ch['param'] is not None:
            if order is None:
                order = self.w.order.get_text()
            kwargs[_ch['param']] = order

        # do reprojection (in strips, to show the progress)
        data_out, mask = reproject_in_strips(method, (data_in, wcs_in),
                                             proj_out, shape,
                                             progress_cb=progress_cb,
                                             ev_intr=ev_intr, **kwargs)
        if grid == 'saved' and not np.any(mask > 0):
            raise ValueError("the image does not overlap the saved image")

        # TODO: use mask (probably as alpha mask)
        # Add WCS to the new image (the one it was reprojected to, with
        # any distortion of the saved image's: the lookup tables of an HST
        # image are extensions of the file)
        # TODO: carry over other keywords besides WCS?
        hdulst = proj_out.to_fits(relax=True)
        hdu = hdulst[0]
        hdu.data = data_out

        if name is None:
            name = self.get_name(image.get('name'), cache_dir)

        # Write image to cache directory, if one is defined
        path = None
        if cache_dir is not None:
            path = os.path.join(cache_dir, name + '.fits')
            hdulst.writeto(path)
            self.logger.info("wrote {}".format(path))

        img_out = AstroImage.AstroImage(logger=self.logger)
        # (the WCS reads the lookup tables from the other HDUs)
        img_out.load_hdu(hdu, fobj=hdulst)
        img_out.set(name=name, path=path)
        if not isinstance(img_out.wcs.wcs, WCS):
            # (for a WCS package other than astropy: the WCS of the result)
            _wcs_cache[img_out] = proj_out

        return img_out

    def set_wcs_cb(self, w):
        image = self.fitsimage.get_image()
        if astropy_wcs(image) is None:
            return

        self.rpt_image.set_image(image)
        self.img_out = image
        self.w.reproject.set_enabled(True)
        self.rpt_image.onscreen_message(_tr("WCS set"), delay=1.0)

    def _reproject_cont(self, future):
        self.fv.gui_do(self._reproject_done)
        try:
            img_out = future.get_value()

        except ReprojectInterrupted:
            self.fv.gui_do(self._set_status, _tr("Stopped"))
            return

        except Exception as e:
            self.fv.gui_do(self._set_status, "")
            self.fv.show_error(_tr("reproject error: {}").format(e))
            return

        self.fv.gui_do(self._set_status, "")
        if img_out is not None:
            self.fv.gui_do(self.channel.add_image, img_out)

    def _set_status(self, text):
        if self.gui_up:
            self.w.status.set_text(text)

    def _reproject_done(self):
        self._busy = False
        if self.gui_up:
            self.w.btn_stop.set_enabled(False)
            self.redo()

    def _update_progress(self, fraction):
        # (called from the non-GUI thread)
        if self.gui_up:
            self.fv.gui_do(self.w.progress.set_value, fraction)

    def reproject_cb(self, w, undistort):
        image = self.fitsimage.get_image()
        # (the controls are read here, in the GUI thread)
        order = self.w.order.get_text()

        self.ev_intr.clear()
        future = Future.Future()
        future.freeze(self.reproject, image, cache_dir=self.cache_dir,
                      undistort=undistort, order=order,
                      progress_cb=self._update_progress,
                      ev_intr=self.ev_intr, grid=self._grid)
        future.add_callback('resolved', self._reproject_cont)

        # one reprojection at a time
        self._busy = True
        self.redo()
        self.w.btn_stop.set_enabled(True)
        self.w.progress.set_value(0.0)
        self.w.status.set_text(_tr("Working..."))
        self.fv.nongui_do_future(future)

    def stop_reproject(self):
        """Stop a reprojection (after the strip being done)."""
        self.ev_intr.set()
        self.w.status.set_text(_tr("Stopping..."))

    def get_name(self, name_in, cache_dir):
        found = False
        while not found:
            name = name_in + '-rpjt-{}'.format(self.count)
            self.count += 1

            # Write image to cache directory, if one is defined
            path = None
            if cache_dir is None:
                return name

            path = os.path.join(cache_dir, name + '.fits')
            if not os.path.exists(path):
                return name

    def set_grid_cb(self, w, idx):
        self._grid = _grids[idx][0]

    def set_reprojection_cb(self, w, idx):
        self._proj_type = w.get_text()
        self._adjust_orders()

    def _adjust_orders(self):
        # (the label says what the choices are for this type)
        text = _choose[self._proj_type]['label']
        self.w.lbl_order.set_text(_tr(text))
        order = _choose[self._proj_type]['order']
        self.w.order.clear()
        for name in order:
            self.w.order.insert_alpha(name)

    def __str__(self):
        return 'reproject'
