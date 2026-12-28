# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
"""
The ``Thumbs`` plugin provides a thumbnail index of all images viewed since
the program was started.

**Plugin Type: Global**

``Thumbs`` is a global plugin.  Only one instance can be opened.

**Usage**

By default, ``Thumbs`` appear in chronological viewing history,
with the newest images at the bottom and the oldest at the top.
The sorting can be made alphanumeric by setting "sort_order" to
'alpha' in the "plugin_Thumbs.cfg" configuration file: the thumbs are
then sorted by channel, and by image name within a channel.  With
"sort_order" set to None (the default) they are in the order in which
the images were loaded.

.. note:: The "Sort Order" setting of a channel (in ``Preferences``,
          under the "General" settings) does not change the order of
          ``Thumbs``: it sets the order in which the channel steps
          through its images (e.g. with the up/down "arrow" keys or
          buttons).

Clicking on a thumbnail navigates you directly to that image in the
associated channel.  Hovering the cursor over a thumbnail will show a
tool tip that contains a couple of useful pieces of metadata from the
image.

The "Auto Scroll" checkbox, if checked, will cause the ``Thumbs`` pan to
scroll to the active image.

This plugin is not usually configured to be closeable, but the user can
make it so by setting the "closeable" setting to True in the configuration
file--then Close and Help buttons will be added to the bottom of the UI.

**Excluding images from Thumbs**

.. note:: This also controls the behavior of ``Contents``.

Although the default behavior is for every image that is loaded into the
reference viewer to show up in ``Thumbs``, there may be cases where this
is undesirable (e.g., when there are many images being loaded at a
periodic rate by some automated process).  In such cases there are two
mechanisms for suppressing certain images from showing up in ``Thumbs``:

* Assigning the "genthumb" setting to False in a channel's settings
  (for example from the ``Preferences`` plugin, under the "General"
  settings) will exclude the channel itself and any of its images.
* Setting the "nothumb" keyword in the metadata of an image wrapper
  (not the FITS header, but by e.g., ``image.set(nothumb=True)``)
  will exclude that particular image from ``Thumbs``, even if the
  "genthumb" setting is True for that channel.

"""
import os
import math
import time
import threading
import bisect
import asyncio
from collections import deque

import numpy as np

from ginga import GingaPlugin
from ginga import RGBImage, trcalc
from ginga.misc import Bunch
from ginga.util import iohelper
from ginga.gw import Widgets, Viewers
from ginga.plot.PlotView import PlotViewBase
from ginga.ImageView import ImageViewBase
from ginga.util.paths import icondir
from ginga.pilw.ImageViewPil import CanvasView
from ginga.util.io import io_rgb

__all__ = ['Thumbs']


class Thumbs(GingaPlugin.GlobalPlugin):

    def __init__(self, fv):
        # superclass defines some variables for us, like logger
        super(Thumbs, self).__init__(fv)

        # For thumbnail pane
        self.thumblock = threading.RLock()
        # Thumbnail rendering is serialized through this queue.  The thumb
        # generator is a single stateful viewer: set the image, then read
        # the rendered pixels back out.  Two callers interleaving those two
        # steps get each other's pixels, so exactly one request may be
        # rendering at a time.  See _submit_gen_request().
        self._gen_queue = deque()
        self._gen_lock = threading.Lock()
        self._gen_busy = False
        # guards against add_visible_thumbs() re-entering itself
        self._updating_visible = False
        self._update_again = False
        self.thumb_dict = {}
        self.thumb_list = []
        self.thumb_num_cols = 1
        self._wd = 300
        self._ht = 400
        self._cmxoff = 0
        self._cmyoff = 0
        self._displayed_thumb_dict = {}
        tt_keywords = ['OBJECT', 'FRAMEID', 'UT', 'DATE-OBS']

        spec = self.fv.get_plugin_spec(str(self))

        prefs = self.fv.get_preferences()
        self.settings = prefs.create_category('plugin_Thumbs')
        self.settings.add_defaults(cache_thumbs=False,
                                   cache_location='local',
                                   auto_scroll=False,
                                   rebuild_wait=0.5,
                                   tt_keywords=tt_keywords,
                                   mouseover_name_key='NAME',
                                   thumb_length=180,
                                   thumb_hsep=15,
                                   thumb_vsep=15,
                                   sort_order=None,
                                   label_length=25,
                                   label_cutoff='right',
                                   highlight_tracks_keyboard_focus=True,
                                   label_font_color='white',
                                   label_font='sans condensed',
                                   label_font_size=10,
                                   label_bg_color='lightgreen',
                                   autoload_visible_thumbs=False,
                                   autoload_interval=0.25,
                                   update_interval=0.25,
                                   gen_yield_interval=0.05,
                                   closeable=not spec.get('hidden', False),
                                   transfer_attrs=['transforms',
                                                   'cutlevels', 'rgbmap',
                                                   'icc', 'interpolation'])
        self.settings.load(onError='silent')
        # max length of thumb on the long side
        self.thumb_width = self.settings.get('thumb_length', 180)
        # distance in pixels between thumbs
        self.thumb_hsep = self.settings.get('thumb_hsep', 15)
        self.thumb_vsep = self.settings.get('thumb_vsep', 15)
        self.transfer_attrs = self.settings.get('transfer_attrs', [])

        # used to open thumbnails on disk
        self.rgb_opener = io_rgb.RGBFileHandler(self.logger)
        tmp_path = os.path.join(icondir, 'fits.png')
        self.placeholder_image = self.rgb_opener.load_file(tmp_path)

        # Build our thumb generator
        self.thumb_generator = self.get_thumb_generator()
        self.thumb_generator.name = 'thumb-generator'

        # a timer that controls how fast we attempt to update a thumbnail
        # after its associated full image has been modified
        self.timer_redo = self.fv.get_backend_timer()
        self.timer_redo.add_callback('expired', self.timer_redo_cb)
        self.lagtime = self.settings.get('rebuild_wait', 0.5)

        # a timer that controls how quickly we attempt to autoload missing
        # thumbnails
        self.timer_autoload = self.fv.get_backend_timer()
        self.timer_autoload.add_callback('expired', self.timer_autoload_cb)
        self.autoload_interval = self.settings.get('autoload_interval',
                                                   0.25)
        self.autoload_visible = self.settings.get('autoload_visible_thumbs',
                                                  False)
        self.autoload_serial = time.time()
        # how often the thumb generator yields to the event loop when it is
        # sharing a single thread with the GUI (async/browser mode)
        self.gen_yield_interval = self.settings.get('gen_yield_interval',
                                                    0.05)

        # timer that controls how quickly we attempt to rebuild thumbs after
        # a pan/scroll operation
        self.timer_update = self.fv.get_backend_timer()
        self.timer_update.add_callback('expired', self.timer_update_cb)
        self.update_interval = 0.25
        self._to_build = set([])
        # thumbkey of the current image of the active channel, or None
        self._current_thumb = None
        # set to a thumbkey by scroll_to_current(); consumed by the next
        # update_thumbs().  Only a change of the current image may scroll
        # the pane.
        self._scroll_to_thumb = None
        self.save_thumbs = self.settings.get('cache_thumbs', False)

        # this will hold the thumbnails pane viewer
        self.c_view = None

        # TODO: these maybe should be configurable by channel
        # different instruments have different keywords of interest
        self.keywords = self.settings.get('tt_keywords', tt_keywords)
        self.keywords.insert(0, self.settings.get('mouseover_name_key', 'NAME'))

        # thumbkeys of all the thumbs that should be highlighted, including
        # those not drawn yet
        self.re_hilite_set = set([])
        self.highlight_tracks_keyboard_focus = self.settings.get(
            'highlight_tracks_keyboard_focus', True)
        self._tkf_highlight = set([])

        fv.set_callback('add-image', self.add_image_cb)
        fv.set_callback('add-image-info', self.add_image_info_cb)
        fv.set_callback('remove-image-info', self.remove_image_info_cb)
        fv.set_callback('add-channel', self.add_channel_cb)
        fv.set_callback('delete-channel', self.delete_channel_cb)
        fv.add_callback('rename-channel', self.rename_channel_cb)
        fv.add_callback('channel-change', self.focus_cb)
        fv.add_callback('viewer-create', self.viewer_create_cb)

        self.gui_up = False

    def build_gui(self, container):
        vbox = Widgets.VBox()
        vbox.set_border_width(4)
        vbox.set_spacing(2)

        # construct an interactive viewer to view and scroll
        # the thumbs pane
        self.c_view = Viewers.CanvasView(logger=self.logger)
        c_v = self.c_view
        c_v.set_desired_size(self._wd, self._ht)
        c_v.enable_autozoom('off')
        c_v.enable_autocuts('off')
        c_v.set_pan(0, 0)
        c_v.scale_to(1.0, 1.0)
        # Y-axis flipped
        c_v.transform(False, True, False)
        c_v.cut_levels(0, 255)
        c_v.set_bg(0.4, 0.4, 0.4)
        # for debugging
        c_v.set_name('cmimage')
        c_v.add_callback('configure', self.thumbpane_resized_cb)
        c_v.add_callback('drag-drop', self.drag_drop_cb)
        c_v.get_settings().get_setting('pan').add_callback('set', self.thumbs_pan_cb)

        canvas = c_v.get_canvas()
        canvas.register_for_cursor_drawing(c_v)
        canvas.set_draw_mode('pick')
        canvas.ui_set_active(True, viewer=c_v)
        self.canvas = canvas

        bd = c_v.get_bindings()
        bd.enable_pan(True)
        bd.enable_zoom(False)
        bd.enable_cmap(False)
        bd.get_settings().set(scroll_pan_lock_x=True)

        # remap some bindings for pan mode into no mode needed
        bm = c_v.get_bindmap()
        for name in ['home', 'end', 'page_up', 'page_down',
                     'left', 'right', 'up', 'down']:
            bm.map_event(None, [], 'kp_%s' % name, 'pan_%s' % name)
        # scroll wheel
        bm.map_event(None, [], 'sc_scroll', 'pan')

        iw = Viewers.GingaScrolledViewerWidget(c_v)
        iw.scroll_bars(horizontal='auto', vertical='auto')

        vbox.add_widget(iw, stretch=1)

        captions = (('Auto scroll', 'checkbutton', 'Clear', 'button'),
                    )
        w, b = Widgets.build_info(captions)
        self.w.update(b)

        b.auto_scroll.set_tooltip(_tr("Scroll the thumbs window to show the active image"))
        b.auto_scroll.add_callback('activated',
                                   lambda w, tf: self.scroll_to_current())
        b.clear.set_tooltip(_tr("Remove all current thumbnails"))
        b.clear.add_callback('activated', lambda w: self.clear())
        auto_scroll = self.settings.get('auto_scroll', False)
        b.auto_scroll.set_state(auto_scroll)
        vbox.add_widget(w, stretch=0)

        if self.settings.get('closeable', False):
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
            vbox.add_widget(btns, stretch=0)

        container.add_widget(vbox, stretch=1)

        self.gui_up = True

    def get_thumb_generator(self):
        tg = CanvasView(logger=self.logger)
        tg.configure_surface(self.thumb_width, self.thumb_width)
        tg.enable_autozoom('on')
        tg.set_autocut_params('histogram')
        tg.enable_autocuts('on')
        tg.enable_auto_orient(True)
        tg.defer_redraw = False
        tg.set_bg(0.7, 0.7, 0.7)
        return tg

    def drag_drop_cb(self, viewer, drop_event):
        """Punt drag-drops to the ginga shell.
        """
        # TODO: check type of drop
        urls = drop_event.contents['body']
        channel = self.fv.get_current_channel()
        if channel is None:
            return
        self.fv.open_uris(urls, chname=channel.name, bulk_add=True)
        return True

    def start(self):
        self.add_visible_thumbs()

    def stop(self):
        self.gui_up = False

    def close(self):
        # clear current thumbs
        canvas = self.c_view.get_canvas()
        canvas.delete_all_objects()
        self._displayed_thumb_dict = dict()

        self.fv.stop_global_plugin(str(self))
        self.c_view = None
        return True

    def _get_thumb_key(self, chname, image):
        path = image.get('path', None)
        return self.get_thumb_key(chname, image.get('name'), path)

    def get_thumb_key(self, chname, imname, path):
        if path is not None:
            path = os.path.abspath(path)
        thumbkey = (chname, imname, path)
        return thumbkey

    def add_image_cb(self, fv, chname, image, info):
        """This callback happens when an image is loaded into one of the
        channels in the Ginga shell.
        """
        channel = self.fv.get_channel(chname)
        genthumb = channel.channel_settings.get('genthumb', True)
        if not genthumb or image.get('nothumb', False):
            return False

        self.fv.gui_do(self._add_image, fv, chname, image, info)

    def _add_image(self, fv, chname, image, info):
        # invoked via add_image_cb()
        self.fv.assert_gui_thread()

        channel = self.fv.get_channel(chname)
        if info is None:
            try:
                imname = image.get('name', None)
                info = channel.get_image_info(imname)
            except KeyError:
                self.logger.warning("no information in channel about "
                                    "image '%s'", imname)
                return False

        # Get any previously stored thumb information in the image info
        extras = info.setdefault('thumb_extras', Bunch.Bunch())

        # Get metadata for mouse-over tooltip
        metadata = self._get_tooltip_metadata(info, image)

        # Update the tooltip, in case of new or changed metadata
        text = self._mk_tooltip_text(metadata)
        extras.tooltip = text

        # Register the thumb *before* asking for its image.  Generation is
        # queued and can fail, and a thumb missing from the pane entirely
        # is a worse outcome than one still showing a placeholder.
        self._add_image_info(fv, channel, info)

        if 'rgbimg' not in extras and not extras.get('pending', False):
            # we have the full size image in hand, so queue a thumbnail
            # from it rather than make the GUI wait for the render
            thumbkey = self.get_thumb_key(chname, info.name, info.path)
            self._submit_gen_request(
                self._mk_gen_request(thumbkey, image, extras, channel.viewer,
                                     metadata=metadata))
        return True

    def add_image_info_cb(self, fv, channel, info):
        """This callback happens when an image is loaded into one of the
        channels in the Ginga shell OR information about an image (without)
        the actual image data is loaded into the channel (a lazy load).

        NOTE: in the case where image data is loaded into the channel, BOTH
        `add_image_cb` and `add_image_info_cb` will be called.
        """
        genthumb = channel.channel_settings.get('genthumb', True)
        if not genthumb or info.get('nothumb', False):
            return False

        self.fv.gui_do(self._add_image_info, fv, channel, info)

    def _add_image_info(self, fv, channel, info):
        # invoked via add_image_info_cb()
        self.fv.assert_gui_thread()

        # Do we already have this thumb loaded?
        chname = channel.name
        thumbkey = self.get_thumb_key(chname, info.name, info.path)
        thumbpath = self.get_thumbpath(info.path)

        with self.thumblock:
            try:
                bnch = self.thumb_dict[thumbkey]

                if bnch.thumbpath == thumbpath:
                    self.logger.debug("we have this thumb--skipping regeneration")
                    return False

                # if these are not equal then the mtime must have
                # changed on the file, better reload and regenerate
                self.logger.debug("we have this thumb, but thumbpath is different--regenerating thumb")
                bnch.thumbpath = thumbpath
                #bnch.extras.setvals(placeholder=True)
                return

            except KeyError:
                self.logger.debug("we don't seem to have this thumb--generating thumb")

            self._insert_lazy_thumb(thumbkey, chname, info, thumbpath)

        return True

    def remove_image_info_cb(self, fv, channel, image_info):
        """This callback is called when an image is removed from a channel
        in the Ginga shell.
        """
        chname, imname, impath = channel.name, image_info.name, image_info.path
        try:
            thumbkey = self.get_thumb_key(chname, imname, impath)
            self.remove_thumb(thumbkey)
        except Exception as e:
            self.logger.error("Error removing thumb for %s: %s" % (
                imname, str(e)))

    def remove_thumb(self, thumbkey):
        """Remove the thumb indicated by `thumbkey`.
        """
        with self.thumblock:
            self.logger.debug("Removing thumb %s" % (str(thumbkey)))
            if thumbkey in self.thumb_dict:
                del self.thumb_dict[thumbkey]
            if thumbkey in self.thumb_list:
                self.thumb_list.remove(thumbkey)

            # Unhighlight
            chname = thumbkey[0]
            channel = self.fv.get_channel(chname)
            self.re_hilite_set.discard(thumbkey)
            if thumbkey == self._current_thumb:
                self._current_thumb = None
            self._tkf_highlight.discard(thumbkey)
            channel.extdata.thumbs_old_highlight.discard(thumbkey)

        self.timer_update.set(self.update_interval)

    def thumbpane_resized_cb(self, thumb_viewer, width, height):
        """This callback is called when the Thumbs pane is resized.
        """
        self.fv.gui_do_oneshot('thumbs-resized', self._resized, width, height)

    def _resized(self, width, height):
        # invoked via thumbpane_resized_cb()
        self.fv.assert_gui_thread()
        self.logger.debug("thumbs resized, width=%d" % (width))

        with self.thumblock:
            self._cmxoff = -width // 2 + 10
            cols = max(1, width // (self.thumb_width + self.thumb_hsep))
            self.logger.debug("column count is now %d" % (cols))
            self.thumb_num_cols = cols

        self.timer_update.set(self.update_interval)
        return False

    def load_file(self, thumbkey, chname, info):
        """Called when a thumbnail is clicked (denoted by `thumbkey`)
        to load the thumbnail.
        """
        self.fv.assert_gui_thread()
        self.logger.debug("loading image: %s" % (str(thumbkey)))
        # TODO: deal with channel object directly?
        self.fv.switch_name(chname, info.name, path=info.path,
                            image_future=info.image_future)

    def clear(self):
        """Called when "Clear" button is clicked to clear the pane
        of thumbnails.
        """
        with self.thumblock:
            self.thumb_list = []
            self.thumb_dict = {}
            self._displayed_thumb_dict = {}
            # NOTE: the highlights are kept, as they tell which images are
            # current, in case their thumbs are added again
            self._current_thumb = None
            self.canvas.delete_all_objects(redraw=False)
            self.canvas.update_canvas(whence=0)

        self.timer_update.set(self.update_interval)

    def viewer_create_cb(self, fv, channel, viewer):
        """Called when a viewer is created for a channel.

        Depending on the viewer type, we add certain callbacks to change
        our thumbnail when certain changes happen in the viewer.
        """
        if isinstance(viewer, ImageViewBase):
            # <-- image viewer
            self.logger.debug("image viewer created in channel {}".format(channel.name))
            fitssettings = viewer.get_settings()
            for name in ['cuts']:
                fitssettings.get_setting(name).add_callback(
                    'set', self.cutset_cb, viewer)
            viewer.add_callback('transform', self.transform_cb)

            rgbmap = viewer.get_rgbmap()
            rgbmap.add_callback('changed', self.rgbmap_cb, viewer)

        elif isinstance(viewer, PlotViewBase):
            self.logger.debug("plot viewer created in channel {}".format(channel.name))
            viewer.add_callback('redraw', self.plot_view_updated_cb)

    def add_channel_cb(self, fv, channel):
        """Called when a channel is added from the main interface.
        """
        # add old highlight set to channel external data
        channel.extdata.setdefault('thumbs_old_highlight', set([]))

    def focus_cb(self, fv, channel):
        """This callback is called when a channel viewer is focused.
        We use this to highlight the proper thumbs in the Thumbs pane.
        """
        # Reflect transforms, colormap, etc.
        viewer = channel.viewer
        image = channel.get_current_image()
        if image is not None:
            chname = channel.name
            thumbkey = self._get_thumb_key(chname, image)
            new_highlight = set([thumbkey])
            self._set_current_thumb(thumbkey)

            if self.have_thumbnail(viewer, image):
                # schedule an update of the thumbnail to pick up changes
                self.redo_delay(viewer)
        else:
            # no image has the focus
            new_highlight = set([])
            self._set_current_thumb(None)

        if self.highlight_tracks_keyboard_focus:
            self.update_highlights(self._tkf_highlight, new_highlight)
            self._tkf_highlight = new_highlight

    def transform_cb(self, viewer):
        """Called when a channel viewer has a transform event.
        Used to transform the corresponding thumbnail.
        """
        self.redo_delay(viewer)
        return True

    def cutset_cb(self, setting, value, viewer):
        """Called when a channel viewer has a cut levels event.
        Used to adjust cuts on the corresponding thumbnail.
        """
        self.redo_delay(viewer)
        return True

    def rgbmap_cb(self, rgbmap, viewer):
        """Called when a channel viewer has an RGB mapper event.
        Used to make color and contrast adjustments on the corresponding
        thumbnail.
        """
        # color mapping has changed in some way
        self.redo_delay(viewer)
        return True

    def plot_view_updated_cb(self, viewer, whence):
        self.redo_delay(viewer)
        return True

    def redo_delay(self, viewer):
        # Delay regeneration of thumbnail until most changes have propagated
        self.timer_redo.data.setvals(viewer=viewer)
        self.timer_redo.set(self.lagtime)
        return True

    def timer_redo_cb(self, timer):
        """Called when the redo timer expires; used to rebuild the thumbnail
        corresponding to changes in the viewer.
        """
        self.fv.assert_gui_thread()
        self.redo_thumbnail(timer.data.viewer)

    def timer_autoload_cb(self, timer):
        """Called when the autoload timer expires; used to expand placeholder
        thumbnails.
        """
        self.fv.assert_gui_thread()
        self.fv.nongui_do(self._autoload_thumbs)

    def _autoload_thumbs(self):
        # invoked via timer_autoload_cb()
        self.logger.debug("autoload missing thumbs")
        self.fv.assert_nongui_thread()

        with self.thumblock:
            to_build = self._to_build.copy()

        serial = self.autoload_serial
        for thumbkey in to_build:
            if serial != self.autoload_serial or len(to_build) == 0:
                # cancel this autoload session if autoload set has changed
                return

            with self.thumblock:
                bnch = self.thumb_dict.get(thumbkey, None)
            if bnch is None:
                # removed under us; the others may still be good
                continue

            # Get any previously stored thumb information in the image info
            extras = bnch.extras

            placeholder = extras.get('placeholder', True)
            ignore = extras.get('ignore', False)
            # already queued for the generator--don't ask twice
            pending = extras.get('pending', False)
            path = bnch.info.path
            if placeholder and path is not None and not ignore and not pending:
                self.force_load_for_thumb(thumbkey, path, bnch, extras)

    def force_load_for_thumb(self, thumbkey, path, bnch, extras):
        """Called by _autoload_thumbs() to find an image for a thumb that
        the pane is currently showing a placeholder for.

        Runs off the GUI thread.  It finds the *data*; turning that into a
        thumbnail is the generator's job, so the result is handed back to
        the GUI thread, which queues the render (see _submit_gen_request).
        """
        self.logger.debug("autoload missing [%s]" % (path))
        info = bnch.info
        chname = thumbkey[0]
        channel = self.fv.get_channel(chname)
        try:
            # [A] is there a thumbnail cached on disk from a past session?
            image, needs_render = self.load_cached_thumb(info)
            if image is not None and not needs_render:
                self.fv.gui_do(self._publish_thumb, thumbkey, extras, image)
                return

            # [B] is the full image still in the channel's memory?
            if image is None:
                try:
                    image = channel.get_loaded_image(info.name)

                except KeyError:
                    pass

            # [C] <-- No easy thumb to load.  Forced to load the full image
            #         if we want a thumbnail
            if image is None:
                if not self.autoload_visible:
                    return

                image = self.fv.load_image(path, show_error=False)
                self.logger.debug("loaded [%s]" % (path))

            ## self.fv.gui_do(channel.add_image_update, image, info,
            ##                update_viewer=False)

            self.fv.gui_do(self.redo_thumbnail_image, channel,
                           channel.fitsimage, image, bnch,
                           save_thumb=self.save_thumbs)

        except Exception:
            self.logger.error("autoload missing [%s] failed:" % (path),
                              exc_info=True)
            # load errors will be reported in self.fv.load_image()
            # Just ignore autoload errors for now...
            extras.ignore = True

    def update_highlights(self, old_highlight_set, new_highlight_set):
        """Unhighlight the thumbnails represented by `old_highlight_set`
        and highlight the ones represented by new_highlight_set.

        Both are sets of thumbkeys.
        """
        with self.thumblock:
            common = old_highlight_set & new_highlight_set
            un_hilite_set = old_highlight_set - common

            bg = self.settings.get('label_bg_color', 'lightgreen')
            fg = self.settings.get('label_font_color', 'white')

            # unhighlight thumb labels that should NOT be highlighted any more
            for thumbkey in un_hilite_set:
                if thumbkey in self.thumb_dict:
                    bnch = self.thumb_dict[thumbkey]
                    namelbl = bnch.get('namelbl', None)
                    if namelbl is not None:
                        namelbl.fillcolor = fg

            # highlight new labels that should be
            for thumbkey in new_highlight_set:
                if thumbkey in self.thumb_dict:
                    bnch = self.thumb_dict[thumbkey]
                    namelbl = bnch.get('namelbl', None)
                    if namelbl is not None:
                        namelbl.fillcolor = bg

            # NOTE: there may be others, of other channels
            self.re_hilite_set = ((self.re_hilite_set - un_hilite_set) |
                                  new_highlight_set)

        if self.gui_up:
            self.c_view.redraw(whence=3)

    def redo(self, channel, image):
        """This method is called when an image is set in a channel.
        In this plugin it mostly serves to cause a different thumbnail
        label to be highlighted.
        """
        self.fv.assert_gui_thread()
        self.logger.debug("image set")
        chname = channel.name

        # get old highlighted thumbs for this channel -- will be
        # an empty set or one thumbkey
        old_highlight = channel.extdata.thumbs_old_highlight

        # calculate new highlight thumbkeys -- again, an empty set
        # or one thumbkey
        if image is not None:
            thumbkey = self._get_thumb_key(chname, image)
            new_highlight = set([thumbkey])
        else:
            # no image has the focus
            new_highlight = set([])

        nothumb = (image.get('nothumb', False) or
                   not channel.channel_settings.get('genthumb', True))

        with self.thumblock:
            #if not self.have_thumbnail(channel.fitsimage, image):
            if thumbkey not in self.thumb_dict and not nothumb:
                # No memory of this thumbnail, so regenerate it
                if not self._add_image(self.fv, chname, image, None):
                    return

        # is this the active channel?  If not, focus_cb() takes care of the
        # image when the channel becomes active
        is_active = (channel is self.fv.get_current_channel())
        if is_active:
            self._set_current_thumb(thumbkey)

        self.logger.debug("highlighting")
        # Only highlights active image in the current channel
        if self.highlight_tracks_keyboard_focus:
            if is_active:
                self.update_highlights(self._tkf_highlight, new_highlight)
                self._tkf_highlight = new_highlight

        # Highlight all active images in all channels
        else:
            self.update_highlights(old_highlight, new_highlight)
            channel.extdata.thumbs_old_highlight = new_highlight

        self.redo_delay(channel.fitsimage)

    def have_thumbnail(self, fitsimage, image):
        """Returns True if we already have a thumbnail version of this image
        cached, False otherwise.
        """
        chname = self.fv.get_channel_name(fitsimage)

        # Look up our version of the thumb
        idx = image.get('idx', None)
        path = image.get('path', None)
        if path is not None:
            path = os.path.abspath(path)
            name = iohelper.name_image_from_path(path, idx=idx)
        else:
            name = 'NoName'

        # get image name
        name = image.get('name', name)

        thumbkey = self.get_thumb_key(chname, name, path)
        with self.thumblock:
            return thumbkey in self.thumb_dict

    def _save_thumb(self, thumb_image, bnch):
        extras = bnch.extras
        if extras.get('ignore', False) or extras.get('placeholder', False):
            # don't save placeholders, or thumbs we are instructed to ignore
            return

        thumbpath = self.get_thumbpath(bnch.info.path)
        if thumbpath is not None:
            if os.path.exists(thumbpath):
                os.remove(thumbpath)
            thumb_image.save_as_file(thumbpath)

    def redo_thumbnail(self, viewer, save_thumb=None):
        """Regenerate the thumbnail for the image in the channel viewer
        (`viewer`).  If `save_thumb` is `True`, then save a copy of the
        thumbnail if the user has allowed it.
        """
        # Get the main data object being viewed
        image = viewer.get_dataobj()
        if image is None:
            return

        imname = image.get('name', None)
        if imname is None:
            return

        chname = self.fv.get_channel_name(viewer)
        channel = self.fv.get_channel(chname)
        try:
            info = channel[imname]
        except KeyError:
            # don't generate a thumbnail without info
            return

        thumbkey = self.get_thumb_key(chname, imname, info.path)
        with self.thumblock:
            if thumbkey not in self.thumb_dict:
                # No memory of this thumbnail
                return

            bnch = self.thumb_dict[thumbkey]
            self.redo_thumbnail_image(channel, viewer, image, bnch,
                                      save_thumb=save_thumb)

    def redo_thumbnail_image(self, channel, viewer, image, bnch,
                             save_thumb=None):
        """Regenerate the thumbnail for image `image`, in the channel
        `channel` for viewer `viewer`, and whose entry in the thumb_dict
        is `bnch`.

        If `save_thumb` is `True`, then save a copy of the thumbnail if
        the user has allowed it.
        """
        # image is flagged not to make a thumbnail?
        nothumb = (image.get('nothumb', False) or
                   not channel.channel_settings.get('genthumb', True))
        if nothumb:
            return

        self.logger.debug("redoing thumbnail ...")
        self.fv.assert_gui_thread()
        if save_thumb is None:
            save_thumb = self.save_thumbs

        # Get metadata for mouse-over tooltip
        info = bnch.info
        metadata = self._get_tooltip_metadata(info, image)

        chname = channel.name
        thumbkey = self.get_thumb_key(chname, info.name, info.path)
        with self.thumblock:
            if thumbkey not in self.thumb_dict:
                # This shouldn't happen, but if it does, ignore the thumbkey
                self.logger.warning("No memory of %s..." % (str(thumbkey)))
                return

            bnch = self.thumb_dict[thumbkey]

            # Get any previously stored thumb information in the image info
            extras = bnch.extras

        # Queue the thumbnail.  _gen_complete() will save and display it.
        self._submit_gen_request(
            self._mk_gen_request(thumbkey, image, extras, viewer,
                                 save_thumb=(save_thumb and
                                             info.path is not None),
                                 metadata=metadata))

    def delete_channel_cb(self, fv, channel):
        """Called when a channel is deleted from the main interface.
        Parameter is channel (a bunch).
        """
        chname_del = channel.name
        # TODO: delete thumbs for this channel!
        self.logger.debug("deleting thumbs for channel '%s'" % (chname_del))
        with self.thumblock:
            new_thumb_list = []
            un_hilite_set = set([])
            for thumbkey in self.thumb_list:
                chname = thumbkey[0]
                if chname != chname_del:
                    new_thumb_list.append(thumbkey)
                else:
                    if thumbkey in self.thumb_dict:
                        del self.thumb_dict[thumbkey]
                    un_hilite_set.add(thumbkey)

            self.thumb_list = new_thumb_list
            self._tkf_highlight -= un_hilite_set  # Unhighlight
            self.re_hilite_set -= un_hilite_set
            if self._current_thumb in un_hilite_set:
                self._current_thumb = None

        self.timer_update.set(self.update_interval)

    def rename_channel_cb(self, fv, channel, old_chname):
        """Called when a channel is renamed from `old_chname`.  The thumbs
        of the channel, which are keyed by its name, take the new one.
        """
        chname = channel.name

        def _new_key(thumbkey):
            if thumbkey is not None and thumbkey[0] == old_chname:
                return (chname,) + tuple(thumbkey[1:])
            return thumbkey

        with self.thumblock:
            thumb_dict = {}
            for thumbkey, bnch in self.thumb_dict.items():
                if thumbkey[0] == old_chname:
                    bnch.chname = chname
                    # the canvas objects of the thumb have callbacks with
                    # the old name: they are made again when it is shown
                    for key in ('widget', 'image', 'namelbl'):
                        bnch.pop(key, None)
                thumb_dict[_new_key(thumbkey)] = bnch
            self.thumb_dict = thumb_dict

            thumb_list = [_new_key(thumbkey) for thumbkey in self.thumb_list]
            if self.settings.get('sort_order', None) is not None:
                # (the thumbs are sorted by their keys)
                thumb_list.sort()
            self.thumb_list = thumb_list

            self._to_build = set(map(_new_key, self._to_build))
            self.re_hilite_set = set(map(_new_key, self.re_hilite_set))
            self._tkf_highlight = set(map(_new_key, self._tkf_highlight))
            self._current_thumb = _new_key(self._current_thumb)
            self._scroll_to_thumb = _new_key(self._scroll_to_thumb)
            old_highlight = channel.extdata.get('thumbs_old_highlight', None)
            if old_highlight is not None:
                channel.extdata.thumbs_old_highlight = set(
                    map(_new_key, old_highlight))

        self.timer_update.set(self.update_interval)

    def _get_tooltip_metadata(self, info, image, keywords=None):
        """Construct a metadata dict containing values for selected
        `keywords` (defaults to `self.keywords`) for the image `image`
        (can be `None`) whose info dict is `info`.
        """
        # Get metadata for mouse-over tooltip
        header = {}
        if image is not None:
            header = image.get_header()

        if keywords is None:
            keywords = self.keywords
        metadata = {kwd: header.get(kwd, 'N/A')
                    for kwd in keywords}

        # assign a name in the metadata if we don't have one yet
        name_key = self.settings.get('mouseover_name_key', 'NAME')
        if metadata.setdefault(name_key, info.name) == 'N/A':
            metadata[name_key] = info.name

        return metadata

    def make_tt(self, thumbs_viewer, canvas, text, pt, obj, fontsize=10):
        """Create a tooltip pop-up for a thumbnail to be displayed in
        `thumbs_viewer` on its `canvas` based on `text` where the cursor
        is at point `pt` and on the thumbnail object `obj`.  This object
        is created but not added to the canvas.

        NOTE: currently `pt` is not used, but kept for possible future use.
        """
        # Determine pop-up position on canvas.  Try to align a little below
        # the thumbnail image and offset a bit
        x1, y1, x2, y2 = obj.get_llur()

        x = x1 + 10
        y = y1 + 10
        mxwd = 0
        lines = text.split('\n')

        # create the canvas object representing the tooltip
        point = canvas.dc.Point(x, y, radius=0, color='black', alpha=0.0)
        rect = canvas.dc.Rectangle(x, y, x, y, color='black', fill=True,
                                   fillcolor='lightyellow')
        crdmap = thumbs_viewer.get_coordmap('offset')
        crdmap.refobj = point

        l = [point, rect]
        a, b = 2, 0
        for line in lines:
            text = canvas.dc.Text(a, b, text=line, color='black',
                                  font='sans condensed', fontsize=fontsize)
            text.crdmap = crdmap
            l.append(text)
            txt_wd, txt_ht = thumbs_viewer.renderer.get_dimensions(text)
            b += txt_ht + 2
            text.y = b
            mxwd = max(mxwd, txt_wd)
        rect.x2 = rect.x1 + mxwd + 2
        rect.y2 = rect.y1 + b + 4

        obj = canvas.dc.CompoundObject(*l)

        # sanity check and adjustment so that popup will be minimally obscured
        # by a window edge
        x3, y3, x4, y4 = thumbs_viewer.get_data_rect()
        if rect.x2 > x4:
            off = rect.x2 - x4
            rect.x1 -= off
            rect.x2 -= off
            point.x -= off
        if rect.y1 < y3:
            off = y3 - rect.y1
            rect.y1 += off
            rect.y2 += off
            point.y += off
        if rect.y2 > y4:
            off = rect.y2 - y4
            rect.y1 -= off
            rect.y2 -= off
            point.y -= off

        return obj

    def show_tt(self, obj, canvas, event, pt,
                thumbkey, chname, info, tf):
        """Removing any previous tooltip, and if `tf` is `True`, pop up a
        new tooltip on the thumbnail viewer window for the thumb denoted
        by `thumbkey`.  `obj` is the thumbnail compound object, `canvas`
        if the thumbnail viewer canvas, `event` is the cursor event that
        caused the popup. The cursor is at point `pt`. The channel for this
        image has name `chname` and has image info `info`.
        """
        text = info.thumb_extras.tooltip

        tag = '_$tooltip'
        try:
            canvas.delete_object_by_tag(tag)
        except KeyError:
            pass
        if tf:
            tt = self.make_tt(self.c_view, canvas, text, pt, obj)
            canvas.add(tt, tag=tag)

    #############################################################
    # Thumbnail generation.
    #
    # `self.thumb_generator` is one stateful viewer shared by every
    # thumbnail: _render_thumb() sets an image on it and then reads the
    # rendered pixels back.  Those two steps have to be atomic with
    # respect to each other, or one caller publishes another caller's
    # pixels -- silently, since nothing raises.  So all rendering is
    # funnelled through _submit_gen_request() and performed by a single
    # drain at a time.
    #
    # The split of work is deliberate: anything that has to touch a live
    # channel viewer happens on the GUI thread in _mk_gen_request(), the
    # render itself happens off the GUI thread in _render_thumb(), and
    # the result is published back on the GUI thread by _gen_complete().
    #############################################################

    def _mk_gen_request(self, thumbkey, image, extras, viewer,
                        save_thumb=False, metadata=None):
        """Make a thumbnail generation request for `image`.

        Must be called on the GUI thread: the request captures everything
        the generator will need from the live channel viewer (`viewer`,
        which may be `None`), because the generator runs where it cannot
        safely be touched.  Pass the result to _submit_gen_request().
        """
        self.fv.assert_gui_thread()

        req = Bunch.Bunch(thumbkey=thumbkey, image=image, extras=extras,
                          metadata=metadata, save_thumb=save_thumb,
                          attrs=None, rgb_array=None, ignore=False)

        if isinstance(viewer, ImageViewBase):
            # the thumb should look like the image does in the channel, so
            # snapshot the viewer's settings for the generator to apply
            if viewer.get_image() is not None:
                req.attrs = viewer.snapshot_attributes(self.transfer_attrs)

        elif viewer is not None:
            # Anything the image-based thumb generator cannot draw -- a
            # plot, a table -- renders its own thumbnail.  Ask for it
            # here, on the GUI thread, where the viewer may be touched.
            length = self.thumb_width
            try:
                req.rgb_array = viewer.get_thumbnail_array(image,
                                                           (length, length))
            except Exception as e:
                self.logger.warning(
                    "Error getting a thumbnail from %s: %s" % (
                        str(viewer), str(e)))

        return req

    def _submit_gen_request(self, req):
        """Queue `req` for rendering, starting a drain if none is running.

        Safe to call from any thread.  A request already queued for the
        same thumb is replaced, so a burst of adjustments to one image
        (dragging cut levels, say) collapses to a single render of its
        final state instead of a backlog.
        """
        # mark the thumb as spoken for, so _autoload_thumbs() does not
        # queue it a second time while this request is in flight
        req.extras.setvals(pending=True)

        with self._gen_lock:
            for i, queued in enumerate(self._gen_queue):
                if queued.thumbkey == req.thumbkey:
                    self._gen_queue[i] = req
                    break
            else:
                self._gen_queue.append(req)

            if self._gen_busy:
                # the drain already running will pick this up
                return
            self._gen_busy = True

        if self.fv.get_taskpool_type() == 'async':
            # single event loop (e.g. Pyodide/the browser): the drain is a
            # coroutine that yields between renders
            self.fv.nongui_do(self._gen_drain_async)
        else:
            self.fv.nongui_do(self._gen_drain)

    def _next_gen_request(self):
        """Take the next request off the queue, or `None` if it is empty.

        Clears the busy flag, under the lock, in the same breath as
        finding the queue empty.  A producer that takes the lock after
        this therefore always either sees us still busy (and leaves the
        work to us, because we have not yet looked) or sees us idle (and
        starts a new drain) -- never neither, which would strand the
        request.
        """
        with self._gen_lock:
            if len(self._gen_queue) == 0:
                self._gen_busy = False
                return None
            return self._gen_queue.popleft()

    def _gen_drain(self):
        """Render queued thumbnails off the GUI thread, one at a time.

        Returns as soon as the queue is empty rather than parking on it:
        the worker belongs to a shared pool, and a task that never
        returns holds its thread for good.
        """
        self.fv.assert_nongui_thread()

        while not self.fv.ev_quit.is_set():
            req = self._next_gen_request()
            if req is None:
                return
            self._render_and_publish(req)

    async def _gen_drain_async(self):
        """_gen_drain() for single-threaded (async) operation.

        Here the "worker" shares the one thread with the GUI, so the drain
        hands control back to the event loop between renders -- otherwise
        a run of thumbnails would stall the UI exactly as rendering them
        inline used to.  Serialization is free in this mode (there is
        nothing to preempt us mid-render), but the queue is still what
        guarantees it: the yields below are the only points at which
        another drain could interleave, and the busy flag means there is
        never another drain.
        """
        t_last = time.monotonic()

        while not self.fv.ev_quit.is_set():
            req = self._next_gen_request()
            if req is None:
                return
            self._render_and_publish(req)

            if time.monotonic() - t_last >= self.gen_yield_interval:
                await asyncio.sleep(0)
                t_last = time.monotonic()

    def _render_and_publish(self, req):
        """Render one request and hand the result to the GUI thread."""
        try:
            thumb_image = self._render_thumb(req)

        except Exception as e:
            self.logger.error("Error generating thumbnail for %s: %s" % (
                str(req.thumbkey), str(e)), exc_info=True)
            # let the autoload pass have another go at it
            self.fv.gui_do(self._gen_failed, req)
            return

        self.fv.gui_do(self._gen_complete, req, thumb_image)

    def _render_thumb(self, req):
        """Render the thumbnail image for `req`.

        The only user of `self.thumb_generator`, and the only part of
        thumbnail generation that runs off the GUI thread.  It touches no
        widgets: everything it needs to know about the channel viewer was
        captured by _mk_gen_request() while that was still possible.
        """
        self.logger.debug("generating new thumbnail")

        if req.rgb_array is not None:
            # a plot or table viewer screenshot: only needs scaling down
            return self._scale_rgb_thumb(req.rgb_array)

        tg = self.thumb_generator
        image = req.image

        if not tg.viewable(image):
            # this is not something we know how to open
            req.ignore = True
            return self.placeholder_image

        tg.set_image(image)
        if req.attrs:
            # make the thumb look like the image does in the channel
            tg.apply_attributes(req.attrs)

        order = tg.rgb_order
        rgb_img = tg.get_image_as_array(order=order)
        return RGBImage.RGBImage(rgb_img, order=order)

    def _scale_rgb_thumb(self, vwr_img):
        """Scale a viewer's own thumbnail rendering to thumbnail size."""
        vwr_img = np.asarray(vwr_img)
        if vwr_img.ndim == 3 and vwr_img.shape[2] > 3:
            # we build an RGB image below, so drop any alpha now rather
            # than relabel the channels
            vwr_img = vwr_img[:, :, :3]
        ht, wd = vwr_img.shape[:2]
        length = self.settings.get('thumb_length', 128)
        aspect = min(wd, ht) / max(wd, ht)
        if ht > wd:
            new_ht, new_wd = length, int(aspect * length)
        else:
            new_wd, new_ht = length, int(aspect * length)
        rgb_img, scales = trcalc.get_scaled_cutout_wdht(vwr_img,
                                                        0, 0, wd, ht,
                                                        new_wd, new_ht,
                                                        interpolation='basic',
                                                        logger=None,
                                                        dtype=np.uint8)
        return RGBImage.RGBImage(rgb_img, order='RGB')

    def _gen_complete(self, req, thumb_image):
        """Publish a rendered thumbnail.  Invoked on the GUI thread."""
        self.fv.assert_gui_thread()

        if req.ignore:
            # nothing we can render: don't come back for this one
            req.extras.setvals(ignore=True)

        self._publish_thumb(req.thumbkey, req.extras, thumb_image,
                            metadata=req.metadata, time_update=time.time())

        if req.save_thumb:
            self._try_save_thumb(req.thumbkey, thumb_image)

    def _gen_failed(self, req):
        """Note that a render failed.  Invoked on the GUI thread."""
        self.fv.assert_gui_thread()
        req.extras.setvals(pending=False)

    def _publish_thumb(self, thumbkey, extras, thumb_image, metadata=None,
                       time_update=None):
        """Make `thumb_image` the thumbnail for `thumbkey`."""
        self.fv.assert_gui_thread()

        extras.setvals(rgbimg=thumb_image, placeholder=False, pending=False,
                       time_update=time_update)
        self.update_thumbnail(thumbkey, thumb_image, metadata)

    def _try_save_thumb(self, thumbkey, thumb_image):
        """Persist a thumbnail for future browsing, if we can."""
        with self.thumblock:
            bnch = self.thumb_dict.get(thumbkey, None)

        if bnch is None or bnch.info.path is None:
            return
        try:
            self._save_thumb(thumb_image, bnch)

        except Exception as e:
            # if we can't persist the thumbnail, don't let that stop
            # everything
            self.logger.error("Couldn't persist thumbnail: {}".format(e))

    def load_cached_thumb(self, info):
        """Load a thumbnail saved on disk by an earlier session, if there
        is one for the data item described by `info`.

        Returns a 2-tuple of the image (or `None` if there is nothing
        usable) and whether it still has to go through the generator to
        be rescaled to the thumbnail size in force now.

        Only reads a file, so it is safe to call off the GUI thread.
        """
        thumbpath = self.get_thumbpath(info.path)
        if thumbpath is None or not os.path.exists(thumbpath):
            return None, False

        try:
            thumb_image = self.rgb_opener.load_file(thumbpath)

        except Exception as e:
            self.logger.warning("Error loading thumbnail: %s" % (str(e)))
            return None, False

        wd, ht = thumb_image.get_size()[:2]
        if max(wd, ht) > self.thumb_width:
            # <-- thumb size does not match our expected size
            return thumb_image, True

        thumb_image.set(name=info.name)
        return thumb_image, False

    def _get_thumb_image(self, channel, info, image, extras):
        """Get something to draw for this thumb right now.

        Returns the best image available without rendering anything: a
        thumbnail made earlier, one cached on disk at the right size, or
        the placeholder.  Rendering needs the thumb generator and so
        cannot happen here (see _submit_gen_request) -- when there is an
        image to render, a request is queued and the placeholder stands in
        until it lands.

        Runs on the GUI thread.
        """
        self.fv.assert_gui_thread()

        # Choice [A]: is there a thumb image attached to the image info?
        if 'rgbimg' in extras:
            # yes
            return extras.rgbimg

        # Choice [B]: is there a cached thumbnail on disk we can use as-is?
        cached, needs_render = self.load_cached_thumb(info)
        if cached is not None and not needs_render:
            self._publish_extras(extras, cached)
            return cached

        # Choice [C]: is there something we can render a thumbnail from?
        #             If so, queue it -- the placeholder below stands in
        #             until the generator gets to it.
        if image is None:
            try:
                image = channel.get_loaded_image(info.name)

            except KeyError:
                # fall back to rescaling the mis-sized cached thumb
                image = cached

        if image is not None and not extras.get('pending', False):
            thumbkey = self.get_thumb_key(channel.name, info.name, info.path)
            # a rescale of a cached thumb has no business taking its
            # appearance from the channel viewer
            viewer = None if image is cached else channel.viewer
            self._submit_gen_request(
                self._mk_gen_request(thumbkey, image, extras, viewer))

        # Choice [D]: use a placeholder image
        data_np = self.placeholder_image.get_data()
        thumb_image = RGBImage.RGBImage(data_np=data_np)
        thumb_image.set(name=info.name, path=None)
        extras.setvals(placeholder=True, time_update=None)

        return thumb_image

    def _publish_extras(self, extras, thumb_image):
        """Record `thumb_image` as this thumb's image, without redrawing."""
        extras.setvals(rgbimg=thumb_image, placeholder=False, pending=False,
                       time_update=None)

    def get_thumbpath(self, path, makedir=True):
        """Return the path for the thumbnail location on disk based on the
        path of the original.  Can return `None` if there is no suitable path.
        The preference for where to store thumbnails is set in the settings
        for this plugin.
        """
        if path is None:
            return None

        path = os.path.abspath(path)
        dirpath, filename = os.path.split(path)
        # Get thumb directory
        cache_location = self.settings.get('cache_location', 'local')
        if cache_location == 'ginga':
            # thumbs in .ginga cache
            prefs = self.fv.get_preferences()
            thumbdir = os.path.join(prefs.get_baseFolder(), 'thumbs')
            thumbdir = os.path.join(thumbdir, iohelper.gethex(dirpath))
        else:
            # thumbs in .thumbs subdirectory of image folder
            thumbdir = os.path.join(dirpath, '.thumbs')

        try:
            thumbpath = iohelper.get_thumbpath(thumbdir, path,
                                               makedir=makedir)

        except Exception as e:
            self.logger.debug("Error getting thumb path for '%s': %s" % (
                path, str(e)))
            thumbpath = None

        return thumbpath

    def _calc_thumb_pos(self, row, col):
        """Calculate the thumb data coordinates on the thumbs canvas for
        a thumb at row `row` and column `col`.  Returns a 4-tuple of x/y
        positions for the text item and the image item.
        """
        self.logger.debug("row, col = %d, %d" % (row, col))
        # TODO: should really be text ht
        text_ht = self.thumb_vsep

        # calc in data coords
        thumb_height = self.thumb_width
        twd_hplus = self.thumb_width + self.thumb_hsep
        twd_vplus = thumb_height + text_ht + self.thumb_vsep
        xt = self._cmxoff + (col * twd_hplus)
        yt = self._cmyoff + (row * twd_vplus)

        # position of image
        xi = xt
        yi = yt + 6
        self.logger.debug("xt, yt = %d, %d" % (xt, yt))

        return (xt, yt, xi, yi)

    def get_visible_rows(self):
        """Return the list of thumbkeys for the thumbs that should be
        visible in the Thumbs pane.
        """
        x1, y1, x2, y2 = self.c_view.get_data_rect()
        self.logger.debug("datarect=(%f, %f, %f, %f)", x1, y1, x2, y2)

        # TODO: should really be text ht
        text_ht = self.thumb_vsep

        # calc in data coords
        thumb_height = self.thumb_width
        twd_vplus = thumb_height + text_ht + self.thumb_vsep
        # remember, Y-axis is flipped
        row1 = max(0, int(math.floor(y1 / twd_vplus) - 2))
        row2 = max(row1 + 1, int(math.ceil(y2 / twd_vplus) + 2))
        self.logger.debug("row1, row2 = %d, %d" % (row1, row2))
        return row1, row2

    def get_visible_thumbs(self):
        """Return the list of thumbkeys for the thumbs that should be
        visible in the Thumbs pane.
        """
        row1, row2 = self.get_visible_rows()
        i = max(0, row1 * self.thumb_num_cols)
        j = min(len(self.thumb_list) - 1, row2 * self.thumb_num_cols)
        self.logger.debug("i, j = %d, %d" % (i, j))
        thumbs = [self.thumb_list[n] for n in range(i, j + 1)]
        return thumbs

    def add_visible_thumbs(self):
        """Add the thumbs to the canvas that should be visible in the
        Thumbs pane and remove the others.
        """
        if not self.gui_up:
            return
        self.fv.assert_gui_thread()

        if self._updating_visible:
            # Re-entered from the update_pending() at the end of this
            # method: that services the GUI queue and lets backend timers
            # fire, and timer_update firing there queues another pass of
            # this one.  Rebuilding the canvas underneath the pass already
            # in flight would interleave the two -- and thumblock, being
            # reentrant, would not notice.  Ask for another pass instead.
            self._update_again = True
            return

        self._updating_visible = True
        try:
            self._add_visible_thumbs()

        finally:
            self._updating_visible = False

        if self._update_again:
            self._update_again = False
            # NOTE: another pass of *this*, not timer_update -- that timer
            # means "the thumb list changed", and a pan asks only for the
            # work that a pan needs.
            self.fv.gui_do_oneshot('thumbs-visible', self.add_visible_thumbs)

    def _add_visible_thumbs(self):
        # invoked via add_visible_thumbs(), which serializes us
        canvas = self.c_view.get_canvas()

        with self.thumblock:
            thumb_keys = set(self.get_visible_thumbs())
            old_thumb_keys = set(self._displayed_thumb_dict.keys())
            if old_thumb_keys == thumb_keys:
                # no need to do anything
                self.c_view.redraw(whence=0)
                return

            to_delete = old_thumb_keys - thumb_keys
            to_add = thumb_keys - old_thumb_keys

            # make a copy of these for potential building thumbs
            self._to_build = set(thumb_keys)

            # delete thumbs from canvas that are no longer visible
            canvas.delete_all_objects(redraw=False)
            ## for thumbkey in to_delete:
            ##     bnch = self._displayed_thumb_dict[thumbkey]
            ##     if 'widget' in bnch and canvas.has_object(bnch.widget):
            ##         canvas.delete_object(bnch.widget, redraw=False)

            # update displayed thumbs dict
            self._displayed_thumb_dict = {thumbkey: self.thumb_dict[thumbkey]
                                          for thumbkey in thumb_keys}

            # add newly-visible thumbs to canvas
            row1, row2 = self.get_visible_rows()
            row, col = row1, 0

            while row <= row2:
                i = row * self.thumb_num_cols + col
                if 0 <= i < len(self.thumb_list):
                    thumbkey = self.thumb_list[i]
                    bnch = self.thumb_dict[thumbkey]
                    bnch.setvals(row=row, col=col)

                    if 'widget' not in bnch:
                        # lazily make a canvas object for "empty" thumb entries
                        self._make_thumb(bnch, thumbkey)
                    else:
                        # update object positions for existing entries
                        xt, yt, xi, yi = self._calc_thumb_pos(row, col)
                        bnch.namelbl.x, bnch.namelbl.y = xt, yt
                        bnch.image.x, bnch.image.y = xi, yi

                    if not canvas.has_object(bnch.widget):
                        canvas.add(bnch.widget, redraw=False)

                col = (col + 1) % self.thumb_num_cols
                if col == 0:
                    row += 1

        self.c_view.redraw(whence=0)

        self.fv.update_pending()

        # load and create thumbnails for any placeholder icons
        self.autoload_serial = time.time()
        #self.fv.gui_do_oneshot('thumbs-autoload', self._autoload_thumbs)
        self.timer_autoload.set(self.autoload_interval)

    def update_thumbs(self):
        """This is called whenever the thumb list has changed.
        """
        self.fv.assert_gui_thread()

        with self.thumblock:
            n = len(self.thumb_list)
            row = n // self.thumb_num_cols
            col = n % self.thumb_num_cols

            # Consume any pending auto-scroll request.  Only a change of
            # the current image makes one: a new thumb, a resize, a removal,
            # a clear or another pass over the visible thumbs must leave the
            # user's scroll position where they put it.
            thumbkey = self._scroll_to_thumb
            self._scroll_to_thumb = None
            if thumbkey not in self.thumb_dict:
                thumbkey = None

        # update the visible limits (e.g. scroll bars)
        xm, ym, x_, y_ = self._calc_thumb_pos(0, 0)
        xt, yt, xi, yi = self._calc_thumb_pos(row, col)
        xi += self.thumb_width * 2
        self.c_view.set_limits([(xm, ym), (xi, yi)], coord='data')

        if thumbkey is not None:
            self.auto_scroll(thumbkey)

        # update the thumbs pane in the case that thumbs visibility
        # has changed
        self.add_visible_thumbs()

    def thumbs_pan_cb(self, thumbs_viewer, pan_vec):
        """This callback is called when the Thumbs pane is panned/scrolled.
        """
        self.fv.gui_do_oneshot('thumbs-pan', self.add_visible_thumbs)

    def _insert_lazy_thumb(self, thumbkey, chname, info, thumbpath):
        """This function gets called to create an initial entry for a
        thumb.
        """
        thumbname = info.name
        self.logger.debug("inserting an empty thumb %s" % (thumbname))

        # Make an initial entry for the thumbs in the tracking dict.
        # Nothing is actually plotted, because the thumb may be in a region
        # that is not visible.
        n = len(self.thumb_list)
        row = n // self.thumb_num_cols
        col = n % self.thumb_num_cols

        extras = info.setdefault('thumb_extras', Bunch.Bunch())
        bnch = Bunch.Bunch(info=info, extras=extras,
                           thumbname=thumbname, chname=chname,
                           thumbpath=thumbpath, row=row, col=col)

        self.thumb_dict[thumbkey] = bnch
        if thumbkey not in self.thumb_list:
            sort_order = self.settings.get('sort_order', None)
            if sort_order is not None:
                bisect.insort(self.thumb_list, thumbkey)
            else:
                self.thumb_list.append(thumbkey)

        self.timer_update.cond_set(self.update_interval)
        #self.timer_update.set(self.update_interval)

    def _make_thumb(self, bnch, thumbkey):
        """Called from inside add_visible_thumbs() to generate a placeholder
        thumb for thumbs that are not yet made manifest.
        """
        channel = self.fv.get_channel(bnch.chname)
        info = bnch.info
        image = None

        # Get any previously stored thumb information in the image info
        extras = bnch.extras

        thumbpath = self.get_thumbpath(info.path)
        thumb_image = extras.get('rgbimg', None)
        if thumb_image is None:
            thumb_image = self._get_thumb_image(channel, info, image, extras)

        # Get metadata for mouse-over tooltip
        metadata = self._get_tooltip_metadata(info, None)

        thumbname = info.name
        self.logger.debug("inserting thumb %s" % (thumbname))
        chname = bnch.chname

        # If there is no previously made tooltip, then generate one
        if 'tooltip' in extras:
            text = extras.tooltip
        else:
            text = self._mk_tooltip_text(metadata)
            extras.tooltip = text

        canvas = self.canvas
        fg = self.settings.get('label_font_color', 'white')
        bg = self.settings.get('label_bg_color', 'lightgreen')
        fontname = self.settings.get('label_font', 'sans condensed')
        fontsize = self.settings.get('label_font_size', 10)

        # Shorten thumbnail label, if requested
        label_length = self.settings.get('label_length', None)
        label_cutoff = self.settings.get('label_cutoff', None)

        if label_length is not None:
            if label_cutoff is not None:
                thumbname = iohelper.shorten_name(thumbname, label_length,
                                                  side=label_cutoff)
            else:
                thumbname = thumbname[:label_length]

        row, col = bnch.row, bnch.col

        xt, yt, xi, yi = self._calc_thumb_pos(row, col)
        l2 = []
        color = bg if thumbkey in self.re_hilite_set else fg
        namelbl = canvas.dc.Text(xt, yt, text=thumbname, color=color,
                                 font=fontname, fontsize=fontsize,
                                 coord='data')
        l2.append(namelbl)

        image = canvas.dc.Image(xi, yi, thumb_image, alpha=1.0,
                                linewidth=1, color='black', coord='data')
        l2.append(image)

        obj = canvas.dc.CompoundObject(*l2, coord='data')
        obj.pickable = True
        obj.opaque = True

        bnch.setvals(widget=obj, image=image, namelbl=namelbl,
                     thumbpath=thumbpath)

        # set the load callback
        obj.add_callback('pick-down',
                         lambda *args: self.load_file(thumbkey, chname,
                                                      info))
        # set callbacks for tool tips
        obj.add_callback('pick-enter', self.show_tt,
                         thumbkey, chname, info, True)
        obj.add_callback('pick-leave', self.show_tt,
                         thumbkey, chname, info, False)

    def _set_current_thumb(self, thumbkey):
        """Note the thumb of the current image of the active channel, and if
        it is a different one, ask to scroll to it.
        """
        if thumbkey != self._current_thumb:
            self._current_thumb = thumbkey
            self.scroll_to_current()

    def scroll_to_current(self):
        """Ask to scroll the Thumbs pane, if auto scroll is on, to show the
        thumb of the current image of the active channel.
        """
        if not self.gui_up:
            return
        self._scroll_to_thumb = self._current_thumb
        if self._current_thumb is not None:
            # NOTE: not directly, as the thumb may have been added just now,
            # and the limits of the pane not updated for it yet
            self.fv.gui_do_oneshot('thumbs-update', self.update_thumbs)

    def auto_scroll(self, thumbkey):
        """Scroll the Thumbs viewer, if auto scroll is on, just enough to
        show the thumb denoted by `thumbkey`.
        """
        if not self.gui_up:
            return
        scrollp = self.w.auto_scroll.get_state()
        if not scrollp:
            return

        with self.thumblock:
            i = self.thumb_list.index(thumbkey)

        row = i // self.thumb_num_cols
        col = i % self.thumb_num_cols

        # override X parameter because we only want to scroll vertically
        pan_x, pan_y = self.c_view.get_pan()
        xt, yt, xi, yi = self._calc_thumb_pos(row, col)

        # extent of the thumb, with its label (NOTE: Y axis is flipped, so
        # smaller values are further up)
        top, bottom = yt - self.thumb_vsep, yi + self.thumb_width
        _x1, y1, _x2, y2 = self.c_view.get_data_rect()
        if top < y1 or bottom - top > y2 - y1:
            self.c_view.panset_xy(pan_x, pan_y + (top - y1))
        elif bottom > y2:
            # leave a margin, if there is room for it: a scroll bar may
            # appear, which takes some of the height
            delta = min(bottom + self.thumb_vsep - y2, top - y1)
            self.c_view.panset_xy(pan_x, pan_y + delta)

    def clear_widget(self):
        """Clears the thumbnail viewer of all thumbnails, but does
        not remove them from the thumb_dict or thumb_list.
        """
        if not self.gui_up:
            return
        canvas = self.c_view.get_canvas()
        canvas.delete_all_objects()
        self.c_view.redraw(whence=0)

    def timer_update_cb(self, timer):
        if not self.gui_up:
            return
        self.fv.gui_do_oneshot('thumbs-update', self.update_thumbs)

    def _mk_tooltip_text(self, metadata):
        """Make a tooltip text from values related to interesting keywords
        in `metadata`.
        """
        result = []
        for kwd in self.keywords:
            try:
                text = kwd + ': ' + str(metadata[kwd])

            except Exception as e:
                self.logger.debug("Couldn't get keyword '%s' value: %s" % (
                    kwd, str(e)))
                text = "%s: N/A" % (kwd)
            result.append(text)

        return '\n'.join(result)

    def update_thumbnail(self, thumbkey, thumb_image, metadata):
        """Update the thumbnail denoted by `thumbkey` with a new thumbnail
        image (`thumb_image`) and new knowledge of dict `metadata`.
        """
        with self.thumblock:
            try:
                bnch = self.thumb_dict[thumbkey]
            except KeyError:
                self.logger.debug("No thumb found for %s; not updating "
                                  "thumbs" % (str(thumbkey)))
                return

            info = bnch.info
            # Get any previously stored thumb information in the image info
            extras = bnch.extras

            # Update the tooltip, in case of new or changed metadata
            if metadata is not None:
                text = self._mk_tooltip_text(metadata)
                extras.tooltip = text

            self.logger.debug("updating thumbnail '%s'" % (info.name))
            extras.rgbimg = thumb_image
            cvs_img = bnch.get('image', None)
            if cvs_img is not None:
                # TODO: figure out why set_image() causes corruption of the
                # redraw here.  Instead we force a manual redraw.
                #image.set_image(thumb_image)
                cvs_img.image = thumb_image
                # TODO: need to set width, height?

            if self.gui_up and thumbkey in self._displayed_thumb_dict:
                # redraw the thumbs viewer if the update was to a displayed
                # thumb
                self.c_view.redraw(whence=0)
            self.logger.debug("update finished.")

    def __str__(self):
        return 'thumbs'


# Append module docstring with config doc for auto insert by Sphinx.
from ginga.util.toolbox import generate_cfg_example  # noqa
from ginga.locale.localize import _tr
if __doc__ is not None:
    __doc__ += generate_cfg_example('plugin_Thumbs', package='ginga')

# END
