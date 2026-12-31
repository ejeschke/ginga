# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
"""
Plugin to create an image mosaic by constructing a composite image.

**Plugin Type: Local**

``Mosaic`` is a local plugin, which means it is associated with a
channel.  An instance can be opened for each channel.

**Usage**

.. warning:: This can be very memory intensive.

This plugin is used to automatically build a mosaic image in the channel
using images provided by the user (e.g., using ``FBrowser``).
The position of an image on the mosaic is determined by its WCS (see
"Method" below for how distortion is handled).  This is meant as a
quick-look tool, not a replacement for image drizzling that resamples and
combines the images properly.
The mosaic only exists in memory but you can save it out to a
FITS file using ``SaveImage``.

When a mosaic falls out of memory, it is no longer accessible in Ginga.
To avoid this, you must configure your session such that your Ginga data cache
is sufficiently large (see "Customizing Ginga" in the manual).

To create a new mosaic, set the FOV and drag files onto the display window.
Images must have a working WCS.  The mosaic is made when the first files
are dropped, oriented like the image shown in the channel then (or, if there
is none, like the first image dropped).  Files dropped later are added to
it, until "New Mosaic" is pressed.

The mosaic exists only in memory, so it can't be loaded again if it is
removed from the channel: by the user, or because more images have been
added to the channel than it holds in memory (see "Num Images"
in the channel's ``Preferences``).  Then it is removed from ``Thumbs`` and
``Contents`` (it is still shown in the channel until another image is
shown), and the next files dropped start a new mosaic.  Use ``SaveImage``
to save a mosaic you want to keep.

**Controls**

The "Method" control is used to choose a method for mosaicing the images in
the mosaic.  It has two values: 'simple' and 'warp':

- 'simple' will attempt to rotate and flip the images according to the WCS.
  It is a fast method, at the expense of accuracy.  It will not handle
  distortions near the edge of the field that should skew the image.
- 'warp' will use the WCS of each image to map every pixel into the frame
  of the reference image's WCS (taking the nearest pixel), which corrects
  for differences in scale and rotation, and for distortion described by
  the WCS.  It is usually somewhat slower than the simple method.

Both methods place each tile to the nearest whole pixel, unless "Sub-pixel"
is checked.  Then the tiles are interpolated (bilinearly), so that they are
placed to a small fraction of a pixel.  A pixel at the edge of a tile that is
only partly covered by it is shared with the tile next to it, according to
how much of the pixel each covers.  Note that interpolating smooths the data
a little: the noise is lower, and correlated between pixels, and a bad pixel
can affect up to four pixels.  The image that orients the mosaic is not
changed, if it is one of the tiles.  "Sub-pixel" takes effect with the next
new mosaic.

The "Num Threads" box sets how many threads are used to load the files and
to transform the tiles.  The "Stop" button stops the loading or mosaicing;
the tiles mosaiced until then are kept.

"Alpha layer" gives the mosaic an alpha (transparency) layer that is
transparent where no tile covers it, so the gaps between tiles show the
viewer's background.  Without it, the mosaic has the same dimensions as the
tiles (e.g. a 2D image, which is what you want to save it to a FITS file),
and the gaps hold a fill value: NaN for floating point data, or 0 for
integer data (which can't hold a NaN).  It takes effect with the next new
mosaic.

**Difference from `Collage` plugin**

- Allocates a single large array to hold all the mosaic contents
- Slower to build, but can be quicker to manipulate large resultant images
- Can save the mosaic as a new data file
- Fills in values between tiles with a fill value (can be `NaN`)

"""
import time
from datetime import datetime, timezone
import threading

import numpy as np

from ginga.AstroImage import AstroImage
from ginga.misc.Bunch import Bunch
from ginga.util import wcs, dp
from ginga.util.io import io_fits
from ginga.util.mosaic import ImageMosaicer, MosaicInterrupted
from ginga import GingaPlugin
from ginga.gw import Widgets


__all__ = ['Mosaic']


class Mosaic(GingaPlugin.LocalPlugin):

    def __init__(self, fv, fitsimage):
        # superclass defines some variables for us, like logger
        super(Mosaic, self).__init__(fv, fitsimage)

        # Load plugin preferences
        prefs = self.fv.get_preferences()
        self.settings = prefs.create_category('plugin_Mosaic')
        self.settings.set_defaults(annotate_images=False, fov_deg=0.2,
                                   match_bg=False, trim_px=0,
                                   merge=False, num_threads=4,
                                   drop_creates_new_mosaic=False,
                                   mosaic_hdus=False, skew_limit=0.1,
                                   allow_expand=True, expand_pad_deg=0.01,
                                   max_center_deg_delta=2.0,
                                   make_thumbs=True, reuse_image=False,
                                   mosaic_method='simple', ann_fits_kwd=None,
                                   alpha_layer=True, subpixel=False)
        self.settings.load(onError='silent')

        self.mosaicer = ImageMosaicer(self.logger, settings=self.settings)
        self.mosaicer.add_callback('progress', self._mosaic_progress_cb)
        self.mosaicer.add_callback('finished', self._mosaic_finished_cb)

        self.mosaic_count = 0
        self.img_mosaic = None
        self.bg_ref = 0.0

        self.ev_intr = threading.Event()
        self.lock = threading.RLock()
        # held while the mosaic is being made or added to, so that files
        # dropped while that happens wait for it
        self.mosaic_lock = threading.Lock()
        self.load_time = 0.0
        # can set this to annotate images with a specific
        # value drawn from the FITS kwd
        self.ann_fits_kwd = self.settings.get('ann_fits_kwd', None)

        self.dc = self.fv.get_draw_classes()

        canvas = self.dc.DrawingCanvas()
        canvas.enable_draw(False)
        canvas.add_callback('drag-drop', self.drop_cb)
        canvas.set_surface(fitsimage)
        #canvas.ui_set_active(True)
        self.canvas = canvas
        self.layertag = 'mosaic-canvas'

        # channel where mosaic should appear (default=ours)
        self.mosaic_chname = self.chname

        # hook to allow special processing before inlining
        self.preprocess = lambda x: x

        self.fv.add_callback('remove-image', self._remove_image_cb)
        self.fv.add_callback('rename-channel', self._rename_channel_cb)

        self.gui_up = False

    def build_gui(self, container):
        top = Widgets.VBox()
        top.set_border_width(4)

        vbox, sw, orientation = Widgets.get_oriented_box(container,
                                                         orientation=self.settings.get('orientation', None))
        vbox.set_border_width(4)
        vbox.set_spacing(2)

        fr = Widgets.Frame(_tr("Mosaic"))

        captions = [
            ("FOV (deg):", 'label', 'Fov', 'llabel', 'set_fov', 'entryset'),
            ("New Mosaic", 'button', "Method:", 'label', 'method', 'combobox'),
            ("Mosaic HDUs", 'checkbutton', "Label images", 'checkbutton',
             "Match bg", 'checkbutton'),
            ("Trim Pixels:", 'label', 'Trim Px', 'llabel',
             'trim_pixels', 'entryset'),
            ("Num Threads:", 'label', 'Num Threads', 'llabel',
             'set_num_threads', 'entryset'),
            ("Merge data", 'checkbutton', "Drop new", 'checkbutton',
             "Allow expansion", 'checkbutton'),
            ("Alpha layer", 'checkbutton', "Sub-pixel", 'checkbutton'),
        ]
        w, b = Widgets.build_info(captions, orientation=orientation)
        self.w.update(b)

        fov_deg = self.settings.get('fov_deg', 1.0)
        if np.isscalar(fov_deg):
            fov_str = str(fov_deg)
        else:
            x_fov, y_fov = fov_deg
            fov_str = str(x_fov) + ', ' + str(y_fov)
        #b.set_fov.set_length(8)
        b.fov.set_text(fov_str)
        b.set_fov.set_text(fov_str)
        b.set_fov.add_callback('activated', self.set_fov_cb)
        b.set_fov.set_tooltip(_tr("Set size of mosaic FOV (deg)"))

        b.new_mosaic.add_callback('activated', lambda w: self.new_mosaic_cb())

        combobox = b.method
        options = ['simple', 'warp']
        for name in options:
            combobox.append_text(name)
        method = self.settings.get('mosaic_method', 'simple')
        combobox.set_text(method)
        combobox.add_callback('activated', self.set_mosaic_method_cb)
        combobox.set_tooltip(_tr("Choose mosaic method: %s") % ','.join(options))

        labelem = self.settings.get('annotate_images', False)
        b.label_images.set_state(labelem)
        b.label_images.set_tooltip(_tr("Label tiles with their names"))
        b.label_images.add_callback('activated', self.annotate_cb)

        mosaic_hdus = self.settings.get('mosaic_hdus', False)
        b.mosaic_hdus.set_tooltip(_tr("Mosaic data HDUs in each file"))
        b.mosaic_hdus.set_state(mosaic_hdus)
        b.mosaic_hdus.add_callback('activated', self.mosaic_hdus_cb)

        match_bg = self.settings.get('match_bg', False)
        b.match_bg.set_tooltip(_tr("Try to match background levels"))
        b.match_bg.set_state(match_bg)
        b.match_bg.add_callback('activated', self.match_bg_cb)

        b.allow_expansion.set_tooltip(_tr("Allow image to expand the FOV"))
        allow_expand = self.settings.get('allow_expand', True)
        b.allow_expansion.set_state(allow_expand)
        b.allow_expansion.add_callback('activated', self.allow_expand_cb)

        trim_px = self.settings.get('trim_px', 0)
        b.trim_pixels.set_tooltip(_tr("Set number of pixels to trim from each edge"))
        b.trim_px.set_text(str(trim_px))
        b.trim_pixels.add_callback('activated', self.trim_pixels_cb)
        #b.trim_pixels.set_length(8)
        b.trim_pixels.set_text(str(trim_px))

        num_threads = self.settings.get('num_threads', 4)
        b.num_threads.set_text(str(num_threads))
        #b.set_num_threads.set_length(8)
        b.set_num_threads.set_text(str(num_threads))
        b.set_num_threads.set_tooltip(_tr("Number of threads to use for mosaicing"))
        b.set_num_threads.add_callback('activated', self.set_num_threads_cb)

        merge = self.settings.get('merge', False)
        b.merge_data.set_tooltip(_tr("Merge data instead of overlay"))
        b.merge_data.set_state(merge)
        b.merge_data.add_callback('activated', self.merge_cb)

        drop_new = self.settings.get('drop_creates_new_mosaic', False)
        b.drop_new.set_tooltip(_tr("Dropping files on image starts a new mosaic"))
        b.drop_new.set_state(drop_new)
        b.drop_new.add_callback('activated', self.drop_new_cb)

        alpha_layer = self.settings.get('alpha_layer', True)
        b.alpha_layer.set_tooltip(_tr("Make the mosaic transparent where "
                                      "there is no tile (takes effect "
                                      "with a new mosaic)"))
        b.alpha_layer.set_state(alpha_layer)
        b.alpha_layer.add_callback('activated', self.alpha_layer_cb)

        subpixel = self.settings.get('subpixel', False)
        b.sub_pixel.set_tooltip(_tr("Place tiles to a fraction of a pixel, "
                                    "by interpolating them (takes effect "
                                    "with a new mosaic)"))
        b.sub_pixel.set_state(subpixel)
        b.sub_pixel.add_callback('activated', self.subpixel_cb)

        # (how to add images)
        fr_vbox = Widgets.VBox()
        fr_vbox.set_spacing(4)
        fr_vbox.add_widget(w, stretch=0)
        lbl = Widgets.Label(_tr("Drag images from a file manager or the "
                                "FBrowser\nplugin into the channel viewer "
                                "window to mosaic them"))
        fr_vbox.add_widget(lbl, stretch=0)
        fr.set_widget(fr_vbox)
        vbox.add_widget(fr, stretch=0)

        vbox2 = Widgets.VBox()
        # Mosaic evaluation status
        hbox = Widgets.HBox()
        hbox.set_spacing(4)
        hbox.set_border_width(4)
        label = Widgets.Label()
        self.w.eval_status = label
        hbox.add_widget(self.w.eval_status, stretch=0)
        hbox.add_widget(Widgets.Label(''), stretch=1)
        vbox2.add_widget(hbox, stretch=0)

        # Mosaic evaluation progress bar and stop button
        hbox = Widgets.HBox()
        hbox.set_spacing(4)
        hbox.set_border_width(4)
        btn = Widgets.Button(_tr("Stop"))
        btn.add_callback('activated', lambda w: self.eval_intr())
        btn.set_enabled(False)
        self.w.btn_intr_eval = btn
        hbox.add_widget(btn, stretch=0)

        self.w.eval_pgs = Widgets.ProgressBar()
        hbox.add_widget(self.w.eval_pgs, stretch=1)

        vbox2.add_widget(hbox, stretch=0)
        vbox2.add_widget(Widgets.Label(''), stretch=1)
        vbox.add_widget(vbox2, stretch=1)

        self.w.vbox = Widgets.VBox()
        vbox.add_widget(self.w.vbox, stretch=0)

        spacer = Widgets.Label('')
        vbox.add_widget(spacer, stretch=1)

        top.add_widget(sw, stretch=1)

        btns = Widgets.HBox()
        btns.set_spacing(3)

        btn = Widgets.Button(_tr("Close"))
        btn.add_callback('activated', lambda w: self.close())
        btns.add_widget(btn, stretch=0)
        btn = Widgets.Button(_tr("Help"))
        btn.add_callback('activated', lambda w: self.help())
        btns.add_widget(btn, stretch=0)
        btns.add_widget(Widgets.Label(''), stretch=1)
        top.add_widget(btns, stretch=0)

        container.add_widget(top, stretch=1)
        self.gui_up = True

    def set_preprocess(self, fn):
        if fn is None:
            fn = lambda x: x  # noqa
        self.preprocess = fn

    def prepare_mosaic(self, ref_image, name=None):
        """Prepare a new (blank) mosaic image based on the pointing of
        the parameter image
        """
        old_mosaic = self.mosaicer.baseimage
        self.update_status("Making the mosaic image...")
        img_mosaic = self.mosaicer.prepare_mosaic(ref_image)

        if img_mosaic is not old_mosaic:
            if name is not None:
                img_mosaic.set(name=name)
            imname = img_mosaic.get('name', ref_image.get('name', "NoName"))
            self.logger.debug("mosaic name is '%s'" % (imname))

            # avoid making a thumbnail of this if seed image is also that way
            nothumb = not self.settings.get('make_thumbs', False)
            if nothumb:
                img_mosaic.set(nothumb=True)

            # image is not on disk, set indication for other plugins
            img_mosaic.set(path=None)

            self.img_mosaic = img_mosaic
            self.logger.info("adding mosaic image '%s' to channel" % (imname))
            self.fv.gui_call(self.fv.add_image, imname, img_mosaic,
                             chname=self.mosaic_chname)

        return img_mosaic

    def close(self):
        self.fv.stop_local_plugin(self.chname, str(self))
        self.gui_up = False
        return True

    def start(self):
        # insert layer if it is not already
        p_canvas = self.fitsimage.get_canvas()
        try:
            p_canvas.get_object_by_tag(self.layertag)

        except KeyError:
            # Add canvas layer
            p_canvas.add(self.canvas, tag=self.layertag)

        # the mosaic is made when files are dropped (with the image shown
        # in the channel then, if there is one, as its reference image)
        self.mosaicer.reset()

        self.resume()

    def stop(self):
        self.canvas.ui_set_active(False)
        p_canvas = self.fitsimage.get_canvas()
        try:
            p_canvas.delete_object_by_tag(self.layertag)
        except Exception:
            pass
        # dereference potentially large mosaic image
        self.mosaicer.reset()
        self.fv.show_status("")

    def pause(self):
        # comment this to NOT disable the UI for this plugin
        # when it loses focus
        #self.canvas.ui_set_active(False)
        pass

    def resume(self):
        self.canvas.ui_set_active(True)

    def new_mosaic_cb(self):
        self.reset()
        self.fitsimage.onscreen_message("Drag new files...",
                                        delay=2.0)

    def drop_cb(self, canvas, drop_event, *args):
        # TODO: check type of drop
        paths = drop_event.contents['body']
        self.logger.info("files dropped: %s" % str(paths))
        new_mosaic = self.settings.get('drop_creates_new_mosaic', False)
        self.fv.gui_do(self.fv.error_wrap, self.mosaic, paths,
                       new_mosaic=new_mosaic)
        return True

    def annotate_cb(self, widget, tf):
        self.settings.set(annotate_images=tf)
        self.mosaicer.annotate_images(self.canvas)

    def allow_expand_cb(self, widget, tf):
        self.settings.set(allow_expand=tf)

    def load_tiles(self, job, paths, image_loader=None, preprocess=None):
        """Load ``paths`` (in a non-GUI thread), for the files dropped
        described by ``job``; the last group loaded starts mosaicing."""
        self.fv.assert_nongui_thread()

        if image_loader is None:
            image_loader = self.fv.load_image
        if preprocess is None:
            preprocess = self.preprocess

        try:
            for url in paths:
                if self.ev_intr.is_set():
                    break
                mosaic_hdus = self.settings.get('mosaic_hdus', False)
                if mosaic_hdus:
                    self.logger.debug("loading hdus")
                    opener = io_fits.get_fitsloader(logger=self.logger)
                    # User wants us to mosaic HDUs
                    opener.open_file(url, memmap=False)
                    try:
                        for i in range(len(opener)):
                            self.logger.debug("ingesting hdu #%d" % (i))
                            try:
                                image = opener.load_idx(i)

                            except Exception as e:
                                self.logger.error(
                                    "Failed to open HDU #%d: %s" % (i, str(e)))
                                continue

                            if not isinstance(image, AstroImage):
                                self.logger.debug(
                                    "HDU #%d is not an image; skipping..." % (i))
                                continue

                            data = image.get_data()
                            if data is None:
                                # skip blank data
                                continue

                            if image.ndim != 2:
                                # skip images without 2 dimensions
                                continue

                            wd, ht = image.get_size()
                            if wd == 0 or ht == 0:
                                # or size 0 in either dimension
                                continue

                            if preprocess is not None:
                                image = preprocess(image)

                            with self.lock:
                                job.images.append(image)

                    finally:
                        opener.close()
                        opener = None

                else:
                    image = image_loader(url)

                    if preprocess is not None:
                        image = preprocess(image)

                    with self.lock:
                        job.images.append(image)

                with self.lock:
                    job.num_loaded += 1
                    self.update_progress(job.num_loaded / job.num_files)

        finally:
            with self.lock:
                job.num_groups -= 1
                done = job.num_groups <= 0
            if done:
                self.fv.gui_do(self.finish_mosaic, job)

    def finish_mosaic(self, job):
        self.fv.assert_gui_thread()

        self.update_status("mosaicing images...")
        job.load_time = time.time() - job.start_time
        self.logger.info("num images={}".format(len(job.images)))

        if self.ev_intr.is_set():
            self.update_status("mosaicing cancelled!")
            self.end_progress()
            return

        self.w.eval_pgs.set_value(0.0)
        # leave the Stop button enabled: mosaicing can take a while
        self.fv.nongui_do(self._mosaic_images, job)

    def _mosaic_images(self, job):
        """Mosaic the images loaded for ``job`` (in a non-GUI thread),
        handling a stop by the user or an error."""
        self.fv.assert_nongui_thread()
        images = job.images
        try:
            with self.mosaic_lock:
                self.load_time = job.load_time
                self.mosaicer.mosaic(images, ev_intr=self.ev_intr)

        except MosaicInterrupted:
            self.update_status("mosaicing stopped!")
            self.fv.gui_do(self._redraw_mosaic)
            return

        except Exception as e:
            self.logger.error("error mosaicing: {}".format(e), exc_info=True)
            self.update_status("error mosaicing: {}".format(e))
            self.fv.gui_do(self._redraw_mosaic)
            return

        finally:
            self.end_progress()

        def _record_change():
            # Add description for ChangeHistory
            info = dict(time_modified=datetime.now(tz=timezone.utc),
                        reason_modified='Added {0}'.format(
                ','.join([str(im.get('name')) for im in images])))
            self.fv.update_image_info(self.mosaicer.baseimage, info)
        self.fv.gui_do(_record_change)

    def _redraw_mosaic(self):
        # show what we have of the mosaic (e.g. after it was stopped)
        if self.mosaicer.baseimage is not None:
            self.mosaicer.annotate_images(self.canvas)
            self.mosaicer.baseimage.make_callback('modified')

    def reset(self):
        self.canvas.delete_all_objects()
        self.mosaicer.reset()
        self.fitsimage.clear()

    def mosaic(self, paths, new_mosaic=False, name=None, image_loader=None,
               preprocess=None):
        """Mosaic images obtained by loading ``paths`` using optional
        ``image_loader`` and ``proprocess`` (post-load, pre-mosaic)
        functions.  A new mosaic is started if ``new_mosaic`` is True
        otherwise an existing mosaic is built on.

        This can be called from any thread: it starts the work in the GUI
        thread, and loads and mosaics the images in non-GUI threads.
        (It used to have to be called from a non-GUI thread, and plugins
        built on this one, e.g. stginga's MosaicAuto, still do that.)
        """
        if not self.fv.is_gui_thread():
            self.fv.gui_do(self.fv.error_wrap, self.mosaic, paths,
                           new_mosaic=new_mosaic, name=name,
                           image_loader=image_loader, preprocess=preprocess)
            return

        if image_loader is None:
            image_loader = self.fv.load_image

        if len(paths) == 0:
            return

        if new_mosaic:
            self.reset()

        self.ev_intr.clear()
        self.init_progress()
        self.update_status("Loading images...")
        # what is needed to load and mosaic these files (several sets of
        # files can be in progress, if they are dropped quickly)
        job = Bunch(images=[], num_groups=0, start_time=time.time(),
                    load_time=0.0, num_files=len(paths), num_loaded=0)
        # the image shown in the channel orients a new mosaic
        ref_image = None
        if self.mosaicer.baseimage is None:
            ref_image = self.fitsimage.get_image()

        # loading the first image and allocating the mosaic (which can
        # be very large) takes too long to do in the GUI thread
        self.fv.nongui_do(self._start_mosaic, job, paths, ref_image, name,
                          image_loader, preprocess)

    def _start_mosaic(self, job, paths, ref_image, name, image_loader,
                      preprocess):
        """Prepare the mosaic for ``paths`` if needed and start loading
        them (in a non-GUI thread)."""
        self.fv.assert_nongui_thread()
        with self.mosaic_lock:
            ok = self.fv.error_wrap(self._prepare_for, paths[0], ref_image,
                                    name, image_loader)
        if not ok:
            self.update_status("error mosaicing")
            self.end_progress()
            return

        num_threads = self.settings.get('num_threads', 4)
        groups = dp.split_n(paths, num_threads)
        job.num_groups = len(groups)
        self.logger.info("num groups=%d" % (job.num_groups))

        self.update_status("Loading images...")
        for group in groups:
            self.fv.nongui_do(self.load_tiles, job, group,
                              image_loader=image_loader, preprocess=preprocess)

    def _prepare_for(self, path, ref_image, name, image_loader):
        """Make the mosaic, if there is none, oriented like ``ref_image``
        or else like the image at ``path`` (in a non-GUI thread, holding
        ``mosaic_lock``)."""
        img_mosaic = self.mosaicer.baseimage
        if (img_mosaic is not None and
                img_mosaic.get('name', None) not in
                self.fv.get_channel(self.mosaic_chname)):
            # it has been removed from the channel, but not yet forgotten
            # (see _remove_image_cb())
            self.mosaicer.reset()
            self.img_mosaic = img_mosaic = None
        max_center_deg_delta = self.settings.get('max_center_deg_delta', None)
        if img_mosaic is None and ref_image is not None:
            self.prepare_mosaic(ref_image, name=name)
            return True
        if img_mosaic is not None and max_center_deg_delta is None:
            return True

        image = image_loader(path)

        # If there is no current mosaic then prepare a new one
        if img_mosaic is None:
            img_mosaic = self.prepare_mosaic(image, name=name)

        else:
            # get our center position
            ctr_x, ctr_y = img_mosaic.get_center()
            ra1_deg, dec1_deg = img_mosaic.pixtoradec(ctr_x, ctr_y)

            # get new image's center position
            ctr_x, ctr_y = image.get_center()
            ra2_deg, dec2_deg = image.pixtoradec(ctr_x, ctr_y)

            # distance between our center and new image's center
            dist = wcs.deltaStarsRaDecDeg(ra1_deg, dec1_deg,
                                          ra2_deg, dec2_deg)
            # if distance is greater than trip setting, start a new mosaic
            if dist > max_center_deg_delta:
                self.fv.gui_call(self.reset)
                self.prepare_mosaic(image, name=name)

        return True

    def set_fov_cb(self, w):
        fov_str = w.get_text()
        if ',' in fov_str:
            x_fov, y_fov = fov_str.split(',')
            x_fov, y_fov = float(x_fov), float(y_fov)
            fov_deg = (x_fov, y_fov)
            self.w.fov.set_text(str(x_fov) + ', ' + str(y_fov))
        else:
            fov_deg = float(fov_str)
            self.w.fov.set_text(str(fov_deg))
        self.settings.set(fov_deg=fov_deg)

    def trim_pixels_cb(self, w):
        trim_px = int(w.get_text())
        self.w.trim_px.set_text(str(trim_px))
        self.settings.set(trim_px=trim_px)

    def match_bg_cb(self, w, tf):
        self.settings.set(match_bg=tf)

    def merge_cb(self, w, tf):
        self.settings.set(merge=tf)

    def drop_new_cb(self, w, tf):
        self.settings.set(drop_creates_new_mosaic=tf)

    def mosaic_hdus_cb(self, w, tf):
        self.settings.set(mosaic_hdus=tf)

    def alpha_layer_cb(self, w, tf):
        self.settings.set(alpha_layer=tf)

    def subpixel_cb(self, w, tf):
        self.settings.set(subpixel=tf)

    def set_mosaic_method_cb(self, w, idx):
        method = w.get_text()
        self.settings.set(mosaic_method=method)

    def set_num_threads_cb(self, w):
        num_threads = int(w.get_text())
        self.w.num_threads.set_text(str(num_threads))
        self.settings.set(num_threads=num_threads)

    def _remove_image_cb(self, fv, chname, imname, impath):
        """Called when an image is removed from a channel (e.g. by the
        user, or because it was dropped from memory)."""
        img_mosaic = self.mosaicer.baseimage
        if (img_mosaic is None or chname != self.mosaic_chname or
                imname != img_mosaic.get('name', None)):
            return
        # our mosaic has been removed: stop adding to it, and forget it
        # (freeing its memory), so that the next files dropped start a
        # new mosaic
        self.ev_intr.set()
        self.fv.nongui_do(self._forget_mosaic, img_mosaic)

    def _rename_channel_cb(self, fv, channel, old_chname):
        """Called when a channel is renamed."""
        # NOTE: channel names are not case sensitive
        if self.mosaic_chname.lower() == old_chname.lower():
            self.mosaic_chname = channel.name

    def _forget_mosaic(self, img_mosaic):
        self.fv.assert_nongui_thread()
        with self.mosaic_lock:
            if self.mosaicer.baseimage is img_mosaic:
                self.mosaicer.reset()
                self.img_mosaic = None

    def update_status(self, text):
        if self.gui_up:
            self.fv.gui_do(self.w.eval_status.set_text, text)
            self.fv.gui_do(self.fv.update_pending)

    def _mosaic_progress_cb(self, mosaicer, category, pct):
        self.fv.gui_do(self.w.eval_status.set_text, category + '...')
        self.fv.gui_do(self.w.eval_pgs.set_value, pct)

    def _mosaic_finished_cb(self, mosaicer, t_sec):
        self.fv.gui_do(self._redraw_mosaic)

        total = self.load_time + t_sec
        msg = "done. load: %.4f mosaic: %.4f total: %.4f sec" % (
            self.load_time, t_sec, total)
        self.update_status(msg)

    def init_progress(self):
        def _foo():
            self.w.btn_intr_eval.set_enabled(True)
            self.w.eval_pgs.set_value(0.0)
        if self.gui_up:
            self.fv.gui_do(_foo)

    def update_progress(self, pct):
        if self.gui_up:
            self.fv.gui_do(self.w.eval_pgs.set_value, pct)

    def end_progress(self):
        if self.gui_up:
            self.fv.gui_do(self.w.btn_intr_eval.set_enabled, False)

    def eval_intr(self):
        self.ev_intr.set()

    def __str__(self):
        return 'mosaic'


# Append module docstring with config doc for auto insert by Sphinx.
from ginga.util.toolbox import generate_cfg_example  # noqa
from ginga.locale.localize import _tr
if __doc__ is not None:
    __doc__ += generate_cfg_example('plugin_Mosaic', package='ginga')
