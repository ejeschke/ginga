#
# ImageViewGtk.py -- a backend for Ginga using Gtk widgets and Cairo
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.

import math
import sys
import time
import numpy as np

from ginga.gtk3w import GtkHelp
from ginga import ImageView, Mixins, Bindings, events
from ginga.cursors import cursor_info
from ginga.canvas import render

from gi.repository import Gtk
from gi.repository import Gdk
from gi.repository import GdkPixbuf
import cairo

have_opengl = False
try:
    from ginga.opengl.GlHelp import get_transforms
    from ginga.opengl.glsl import req
    have_opengl = True
except ImportError:
    pass


class ImageViewGtkError(ImageView.ImageViewError):
    pass


class ImageViewGtk(ImageView.ImageViewBase):

    def __init__(self, logger=None, rgbmap=None, settings=None, render=None):
        ImageView.ImageViewBase.__init__(self, logger=logger,
                                         rgbmap=rgbmap,
                                         settings=settings)

        if render is None:
            render = self.t_.get('render_widget', 'widget')
        self.wtype = render
        self.needs_scrolledview = True
        self.surface = None
        if self.wtype == 'widget':
            imgwin = Gtk.DrawingArea()

            imgwin.connect("draw", self.draw_event)
            imgwin.connect("configure-event", self.configure_event)
            # According to some things I've read, this is not recommended
            # for Gtk 3+, but not confirmed that it is truly not needed
            imgwin.set_events(Gdk.EventMask.EXPOSURE_MASK)
            # prevents some flickering
            imgwin.set_double_buffered(True)
            imgwin.set_app_paintable(True)
            # prevents extra redraws, because we manually redraw on a size
            # change
            imgwin.set_redraw_on_allocate(False)

            renderers = ['cairo', 'agg', 'pil', 'opencv', 'vulkan']
            self.t_.set_defaults(renderer='cairo')
            if self.t_['renderer'] in (None, 'opengl'):
                # no preference (or opengl, which needs a GLArea) -> default
                self.t_.set(renderer='cairo')

            if sys.byteorder == 'little':
                self.rgb_order = 'BGRA'
            else:
                self.rgb_order = 'RGBA'

        elif self.wtype == 'opengl':
            if not have_opengl:
                raise ImageViewGtkError("Please install 'pyopengl' to use render: '%s'" % (render))
            # NOTE: See https://gitlab.gnome.org/GNOME/gtk/issues/1270 for
            # an issue regarding a buggy GLX/Mesa driver for X11 on Linux;
            # if you experience non-GL widgets flashing when using the
            # opengl renderer then try setting the following environment
            # variable:
            #   GDK_GL=software-draw-surface
            #
            imgwin = Gtk.GLArea()
            imgwin.set_required_version(req.major, req.minor)
            imgwin.set_has_depth_buffer(False)
            imgwin.set_has_stencil_buffer(False)
            imgwin.set_auto_render(False)

            imgwin.connect('realize', self.on_realize_cb)
            imgwin.connect('render', self.on_render_cb)
            imgwin.connect("resize", self.configure_glarea_cb)

            renderers = ['opengl']
            # currently can only use opengl renderer with GLArea
            #self.t_.set_defaults(renderer='opengl')
            self.t_.set(renderer='opengl')
            self.rgb_order = 'RGBA'

            # we replace some transforms in the catalog for OpenGL rendering
            self.tform = get_transforms(self)

        else:
            raise ImageViewGtkError("Undefined render type: '%s'" % (render))
        self.imgwin = imgwin
        self.imgwin.show_all()

        # see reschedule_redraw() method
        self._defer_task = GtkHelp.Timer()
        self._defer_task.add_callback('expired',
                                      lambda timer: self.delayed_redraw())
        self.msgtask = GtkHelp.Timer()
        self.msgtask.add_callback('expired',
                                  lambda timer: self.onscreen_message(None))

        self.renderer = None
        # Pick a renderer that can work with us
        preferred = self.t_['renderer']
        if preferred in renderers:
            renderers.remove(preferred)
        self.possible_renderers = [preferred] + renderers
        self.choose_best_renderer()

    def get_widget(self):
        return self.imgwin

    def choose_renderer(self, name):
        if self.wtype == 'opengl':
            if name != 'opengl':
                raise ValueError("Only possible renderer for this widget "
                                 "is 'opengl'")
        klass = render.get_render_class(name)
        self.renderer = klass(self)

        if self.imgwin.get_realized():
            # (a renderer chosen for a window that is on the screen; before
            # that, the widget's size is a placeholder (1x1), and the
            # configure event gives the real one)
            rect = self.imgwin.get_allocation()
            x, y, wd, ht = rect.x, rect.y, rect.width, rect.height
            self.configure_window(wd, ht)

    def choose_best_renderer(self):
        if self.choose_renderer_from(self.possible_renderers) is not None:
            return

        raise ImageViewGtkError("No valid renderers available: {}".format(str(self.possible_renderers)))

    def get_plain_image_as_pixbuf(self):
        arr = self.getwin_array(order='RGB', dtype=np.uint8)
        pixbuf = GtkHelp.pixbuf_new_from_array(arr,
                                               GdkPixbuf.Colorspace.RGB,
                                               8)
        return pixbuf

    def get_plain_image_as_widget(self):
        """Returns a Gtk.Image widget of the images displayed.
        Does not include overlaid graphics.
        """
        pixbuf = self.get_plain_image_as_pixbuf()
        image = Gtk.Image()
        image.set_from_pixbuf(pixbuf)
        image.show()
        return image

    def save_plain_image_as_file(self, filepath, format='png', quality=90):
        """Does not include overlaid graphics."""
        pixbuf = self.get_plain_image_as_pixbuf()
        options, values = [], []
        if format == 'jpeg':
            options.append('quality')
            values.append(str(quality))
        pixbuf.savev(filepath, format, options, values)

    def reschedule_redraw(self, time_sec):
        self._defer_task.stop()
        self._defer_task.start(time_sec)

    def _renderer_to_surface(self):

        if isinstance(self.renderer.surface, cairo.ImageSurface):
            # optimization when renderer is cairo:
            # the render already contains a surface we can copy from
            self.surface = self.renderer.surface

        else:
            # create a new surface from rendered array
            arr = self.renderer.get_surface_as_array(order=self.rgb_order)
            arr = np.ascontiguousarray(arr)

            daht, dawd, depth = arr.shape
            self.logger.debug("arr shape is %dx%dx%d" % (dawd, daht, depth))

            stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_ARGB32,
                                                                dawd)
            self.surface = cairo.ImageSurface.create_for_data(arr,
                                                              cairo.FORMAT_ARGB32,
                                                              dawd, daht, stride)

    def update_widget(self):
        if self.imgwin is None:
            return

        self.logger.debug("updating window")
        if self.wtype == 'opengl':
            self.imgwin.queue_render()
            return

        dims = self.renderer.dims[:2]
        if len(dims) == 0 or 0 in dims:
            # not configured yet: we get redrawn when the size is known
            return
        self._renderer_to_surface()

        win = self.imgwin.get_window()
        if win is not None and self.surface is not None:
            imgwin_wd, imgwin_ht = self.get_window_size()

            self.imgwin.queue_draw_area(0, 0, imgwin_wd, imgwin_ht)

            # Process expose events right away so window is responsive
            # to scrolling
            # NOTE: not under Wayland, where the widgets of a window are
            # painted into one buffer: doing it while the window is being
            # laid out can leave other widgets partly unpainted
            if 'Wayland' not in type(win.get_display()).__name__:
                win.process_updates(True)

    def draw_event(self, widget, cr):
        if self.surface is None:
            # window is not mapped/configured yet
            return
        #self.logger.debug("updating window from surface")
        # redraw the screen from backing surface
        cr.set_source_surface(self.surface, 0, 0)

        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.paint()
        return False

    def configure_window(self, width, height):
        self.logger.debug("window size reconfigured to %dx%d" % (
            width, height))
        self.configure(width, height)

    def configure_event(self, widget, event):
        # NOTE: this callback is only for the DrawingArea widget
        rect = widget.get_allocation()
        x, y, width, height = rect.x, rect.y, rect.width, rect.height

        if self.surface is not None:
            # This is a workaround for a strange bug in Gtk 3
            # where we get multiple configure callbacks even though
            # the size hasn't changed.  We avoid creating a new surface
            # if there is an old surface with the exact same size.
            # This prevents some flickering of the display on focus events.
            wwd, wht = self.get_window_size()
            if (wwd == width) and (wht == height):
                return True

        self.logger.debug("allocation is %d,%d %dx%d" % (
            x, y, width, height))

        g_event = events.ResizeEvent(width=width, height=height,
                                     viewer=self)
        return self.make_callback('resize', g_event)

    def configure_glarea_cb(self, widget, width, height):
        # NOTE: this callback is only for the GLArea (OpenGL) widget
        self.logger.debug("allocation is %dx%d" % (width, height))
        g_event = events.ResizeEvent(width=width, height=height,
                                     viewer=self)
        return self.make_callback('resize', g_event)

    def make_context_current(self):
        ctx = self.imgwin.get_context()
        if ctx is not None:
            ctx.make_current()
        return ctx

    def on_realize_cb(self, area):
        # NOTE: this callback is only for the GLArea (OpenGL) widget
        # TODO: do we need to issue a map callback here?
        self.renderer.gl_initialize()

    def on_render_cb(self, area, ctx):
        # NOTE: this callback is only for the GLArea (OpenGL) widget
        self.renderer.gl_paint()

    def prepare_image(self, cvs_img, cache, whence):
        self.renderer.prepare_image(cvs_img, cache, whence)

    def set_cursor(self, cursor):
        win = self.imgwin.get_window()
        if win is not None:
            win.set_cursor(cursor)

    def make_cursor(self, iconpath, x, y, size=None):
        if size is None:
            def_px_size = self.settings.get('default_cursor_length', 16)
            size = (def_px_size, def_px_size)
        cursor = GtkHelp.make_cursor(self.imgwin, iconpath, x, y, size=size)
        return cursor

    def center_cursor(self):
        if self.imgwin is None:
            return
        win = self.imgwin.get_window()
        if win is None:
            return
        win_x, win_y = self.get_center()
        _, scrn_x, scrn_y = win.get_origin()
        scrn_x, scrn_y = scrn_x + win_x, scrn_y + win_y

        # set the cursor position
        disp = win.get_display()
        screen = win.get_screen()
        disp.warp_pointer(screen, scrn_x, scrn_y)

    def position_cursor(self, data_x, data_y):
        if self.imgwin is None:
            return
        win = self.imgwin.get_window()
        if win is None:
            return
        win_x, win_y = self.get_canvas_xy(data_x, data_y)
        _, scrn_x, scrn_y = win.get_origin()
        scrn_x, scrn_y = scrn_x + win_x, scrn_y + win_y

        # set the cursor position
        disp = win.get_display()
        screen = win.get_screen()
        disp.warp_pointer(screen, scrn_x, scrn_y)

    def make_timer(self):
        return GtkHelp.Timer()

    def onscreen_message(self, text, delay=None, redraw=True):
        self.msgtask.stop()
        self.set_onscreen_message(text, redraw=redraw)
        if delay is not None:
            self.msgtask.start(delay)

    def take_focus(self):
        self.imgwin.grab_focus()


class GtkEventMixin:

    def __init__(self):
        imgwin = self.imgwin
        imgwin.set_can_focus(True)
        imgwin.connect("map_event", self.map_event)
        imgwin.connect("focus_in_event", self.focus_event, True)
        imgwin.connect("focus_out_event", self.focus_event, False)
        imgwin.connect("enter_notify_event", self.enter_notify_event)
        imgwin.connect("leave_notify_event", self.leave_notify_event)
        imgwin.connect("motion_notify_event", self.motion_notify_event)
        imgwin.connect("button_press_event", self.button_press_event)
        imgwin.connect("button_release_event", self.button_release_event)
        imgwin.connect("key_press_event", self.key_press_event)
        imgwin.connect("key_release_event", self.key_release_event)
        imgwin.connect("scroll_event", self.scroll_event)
        # touchpad pinch (zoom and twist); GTK3 needs these kept referenced
        self._gs_zoom = Gtk.GestureZoom.new(imgwin)
        self._gs_zoom.set_propagation_phase(Gtk.PropagationPhase.BUBBLE)
        self._gs_zoom.connect("begin", self.gs_pinch_begin)
        self._gs_zoom.connect("end", self.gs_pinch_end)
        self._gs_zoom.connect("scale-changed", self.gs_pinch_scale)
        self._gs_rotate = Gtk.GestureRotate.new(imgwin)
        self._gs_rotate.set_propagation_phase(Gtk.PropagationPhase.BUBBLE)
        self._gs_rotate.connect("begin", self.gs_pinch_begin)
        self._gs_rotate.connect("end", self.gs_pinch_end)
        self._gs_rotate.connect("angle-changed", self.gs_pinch_rotate)
        self._pinch = None
        mask = imgwin.get_events()
        imgwin.set_events(mask |
                          Gdk.EventMask.ENTER_NOTIFY_MASK |
                          Gdk.EventMask.LEAVE_NOTIFY_MASK |
                          Gdk.EventMask.FOCUS_CHANGE_MASK |
                          Gdk.EventMask.STRUCTURE_MASK |
                          Gdk.EventMask.BUTTON_PRESS_MASK |
                          Gdk.EventMask.BUTTON_RELEASE_MASK |
                          Gdk.EventMask.KEY_PRESS_MASK |
                          Gdk.EventMask.KEY_RELEASE_MASK |
                          Gdk.EventMask.POINTER_MOTION_MASK |
                          Gdk.EventMask.POINTER_MOTION_HINT_MASK |
                          Gdk.EventMask.SCROLL_MASK |
                          Gdk.EventMask.SMOOTH_SCROLL_MASK |
                          Gdk.EventMask.TOUCHPAD_GESTURE_MASK)

        # Set up widget as a drag and drop destination
        targets = Gtk.TargetList.new([])
        targets.add_text_targets(GtkHelp.DND_TARGET_TYPE_TEXT)
        targets.add_uri_targets(GtkHelp.DND_TARGET_TYPE_URIS)
        imgwin.drag_dest_set(Gtk.DestDefaults.ALL, [],
                             Gdk.DragAction.COPY)
        imgwin.drag_dest_set_target_list(targets)

        imgwin.connect("drag-data-received", self.drop_event_cb)
        imgwin.connect("drag-motion", self.drag_motion_cb)
        imgwin.connect("drag-drop", self.drag_drop_cb)

        # for gtk key handling
        self._keytbl = {
            'shift_l': 'shift_l',
            'shift_r': 'shift_r',
            'control_l': 'control_l',
            'control_r': 'control_r',
            'alt_l': 'alt_l',
            'alt_r': 'alt_r',
            'super_l': 'super_l',
            'super_r': 'super_r',
            'meta_right': 'meta_right',
            'asciitilde': '~',
            'grave': 'backquote',
            'exclam': '!',
            'at': '@',
            'numbersign': '#',
            'percent': '%',
            'asciicircum': '^',
            'ampersand': '&',
            'asterisk': '*',
            'dollar': '$',
            'parenleft': '(',
            'parenright': ')',
            'underscore': '_',
            'minus': '-',
            'plus': '+',
            'equal': '=',
            'braceleft': '{',
            'braceright': '}',
            'bracketleft': '[',
            'bracketright': ']',
            'bar': '|',
            'colon': ':',
            'semicolon': ';',
            'quotedbl': 'doublequote',
            'apostrophe': 'singlequote',
            'backslash': 'backslash',
            'less': '<',
            'greater': '>',
            'comma': ',',
            'period': '.',
            'question': '?',
            'slash': '/',
            'space': 'space',
            'escape': 'escape',
            'return': 'return',
            'tab': 'tab',
            'f1': 'f1',
            'f2': 'f2',
            'f3': 'f3',
            'f4': 'f4',
            'f5': 'f5',
            'f6': 'f6',
            'f7': 'f7',
            'f8': 'f8',
            'f9': 'f9',
            'f10': 'f10',
            'f11': 'f11',
            'f12': 'f12',
            'right': 'right',
            'left': 'left',
            'up': 'up',
            'down': 'down',
            'insert': 'insert',
            'delete': 'delete',
            'home': 'home',
            'end': 'end',
            'page_up': 'page_up',
            'page_down': 'page_down',
        }

        self._modifiers = frozenset([])

        # Define cursors
        cursor_names = cursor_info.get_cursor_names()
        def_px_size = self.settings.get('default_cursor_length', 16)
        for curname in cursor_names:
            curinfo = cursor_info.get_cursor_info(curname)
            wd_px = int(curinfo.scale_width * def_px_size)
            ht_px = int(curinfo.scale_height * def_px_size)
            pt_x = int(curinfo.point_x_pct * wd_px)
            pt_y = int(curinfo.point_y_pct * ht_px)
            cur = self.make_cursor(curinfo.path, pt_x, pt_y,
                                   size=(wd_px, ht_px))
            self.define_cursor(curinfo.name, cur)

        for name in ('motion', 'button-press', 'button-release',
                     'key-press', 'key-release', 'drag-drop',
                     'scroll', 'map', 'focus', 'enter', 'leave',
                     'pinch', 'pan',
                     ):
            self.enable_callback(name)

    def transkey(self, keyname):
        try:
            return self._keytbl[keyname.lower()]

        except KeyError:
            return keyname

    def get_key_table(self):
        return self._keytbl

    def map_event(self, widget, event):
        rect = widget.get_allocation()
        x, y, width, height = rect.x, rect.y, rect.width, rect.height

        self.switch_cursor('pick')

        g_event = events.MapEvent(state='mapped', width=width, height=height,
                                  viewer=self)
        return self.make_callback('map', g_event)

    def focus_event(self, widget, event, has_focus):
        g_event = events.FocusEvent(state='focus', mode=None,
                                    focus=has_focus, viewer=self)
        return self.make_callback('focus', g_event)

    def enter_notify_event(self, widget, event):
        self.last_win_x, self.last_win_y = event.x, event.y

        self.check_cursor_location()

        enter_focus = self.t_.get('enter_focus', False)
        if enter_focus:
            widget.grab_focus()
        g_event = events.EnterLeaveEvent(state='enter', mode=None,
                                         data_x=self.last_data_x,
                                         data_y=self.last_data_y,
                                         viewer=self)
        return self.make_callback('enter', g_event)

    def leave_notify_event(self, widget, event):
        self.logger.debug("leaving widget...")
        g_event = events.EnterLeaveEvent(state='leave', mode=None,
                                         data_x=self.last_data_x,
                                         data_y=self.last_data_y,
                                         viewer=self)
        return self.make_callback('leave', g_event)

    def key_press_event(self, widget, event):
        # without this we do not get key release events if the focus
        # changes to another window
        #Gdk.keyboard_grab(widget.get_window(), False, event.time)
        #widget.grab_add()
        keyname = Gdk.keyval_name(event.keyval)
        keyname = self.transkey(keyname)
        self.logger.debug("key press event, key=%s" % (keyname))
        g_event = events.KeyEvent(key=keyname, state='down', mode=None,
                                  modifiers=self._modifiers,
                                  data_x=self.last_data_x,
                                  data_y=self.last_data_y,
                                  viewer=self)
        return self.make_ui_callback_viewer(self, 'key-press', g_event)

    def key_release_event(self, widget, event):
        #Gdk.keyboard_ungrab(event.time)
        #widget.grab_remove()
        keyname = Gdk.keyval_name(event.keyval)
        keyname = self.transkey(keyname)
        self.logger.debug("key release event, key=%s" % (keyname))
        g_event = events.KeyEvent(key=keyname, state='up', mode=None,
                                  modifiers=self._modifiers,
                                  data_x=self.last_data_x,
                                  data_y=self.last_data_y,
                                  viewer=self)
        return self.make_ui_callback_viewer(self, 'key-release', g_event)

    def button_press_event(self, widget, event):
        # event.button, event.x, event.y
        x = event.x
        y = event.y
        self.last_win_x, self.last_win_y = x, y

        button = 0
        if event.button != 0:
            button |= 0x1 << (event.button - 1)
        self.logger.debug("button event at %dx%d, button=%x" % (x, y, button))

        data_x, data_y = self.check_cursor_location()
        g_event = events.PointEvent(button=button, state='down', mode=None,
                                    modifiers=self._modifiers,
                                    data_x=data_x, data_y=data_y,
                                    viewer=self)
        return self.make_ui_callback_viewer(self, 'button-press', g_event)

    def button_release_event(self, widget, event):
        # event.button, event.x, event.y
        x = event.x
        y = event.y
        self.last_win_x, self.last_win_y = x, y

        button = 0
        if event.button != 0:
            button |= 0x1 << (event.button - 1)
        self.logger.debug("button release at %dx%d button=%x" % (x, y, button))

        data_x, data_y = self.check_cursor_location()

        g_event = events.PointEvent(button=button, state='up', mode=None,
                                    modifiers=self._modifiers,
                                    data_x=data_x, data_y=data_y,
                                    viewer=self)
        return self.make_ui_callback_viewer(self, 'button-release', g_event)

    def motion_notify_event(self, widget, event):
        button = 0
        if event.is_hint:
            tup = event.window.get_pointer()
            xx, x, y, state = tup
        else:
            x, y, state = event.x, event.y, event.state
        self.last_win_x, self.last_win_y = x, y

        if state & Gdk.ModifierType.BUTTON1_MASK:
            button |= 0x1
        elif state & Gdk.ModifierType.BUTTON2_MASK:
            button |= 0x2
        elif state & Gdk.ModifierType.BUTTON3_MASK:
            button |= 0x4
        # self.logger.debug("motion event at %dx%d, button=%x" % (x, y, button))

        data_x, data_y = self.check_cursor_location()

        g_event = events.PointEvent(button=button, state='move', mode=None,
                                    modifiers=self._modifiers,
                                    data_x=data_x, data_y=data_y,
                                    viewer=self)
        return self.make_ui_callback_viewer(self, 'motion', g_event)

    def scroll_event(self, widget, event):
        # event.button, event.x, event.y
        x = event.x
        y = event.y
        self.last_win_x, self.last_win_y = x, y

        data_x, data_y = self.check_cursor_location()

        valid, dx, dy = event.get_scroll_deltas()
        if not valid:
            # discrete scroll (no smooth scrolling from this device)
            degrees, direction = GtkHelp.get_scroll_info(event)
            self.logger.debug("scroll deg=%f direction=%f" % (
                degrees, direction))
            return self._scroll_event(direction, degrees, data_x, data_y)

        # NOTE: GTK's smooth deltas are positive for down/right; Ginga
        # (following Qt) takes up/left as positive, so flip them
        dx, dy = -dx, -dy

        dev = event.get_source_device()
        if dev is not None and dev.get_source() == Gdk.InputSource.TOUCHPAD:
            # two-finger touchpad scroll: synthesize a pan gesture.
            # GTK reports a touchpad scroll in scroll units, of which a
            # wheel click is 1.0; Qt gives about 10 pixels for that much
            if event.is_scroll_stop_event() or (dx == 0.0 and dy == 0.0):
                return True
            dx, dy = dx * 10.0, dy * 10.0
            return self._synth_pan(dx, dy, data_x, data_y)

        # mouse wheel: 1.0 per click, which is 15 degrees of rotation
        num_degrees = 15.0 * math.sqrt(dx ** 2 + dy ** 2)
        if num_degrees == 0.0:
            return True
        direction = math.degrees(math.atan2(dy, dx)) - 90.0
        direction = math.fmod(direction + 360.0, 360.0)
        self.logger.debug("scroll deg=%f direction=%f" % (
            num_degrees, direction))

        return self._scroll_event(direction, num_degrees, data_x, data_y)

    # Low-level gesture events (see ginga.events)

    def _scroll_event(self, direction, amount, data_x, data_y):
        g_event = events.ScrollEvent(button=0, state='scroll', mode=None,
                                     modifiers=self._modifiers,
                                     direction=direction, amount=amount,
                                     data_x=data_x, data_y=data_y,
                                     viewer=self)
        return self.make_ui_callback_viewer(self, 'scroll', g_event)

    def _synth_pan(self, dx, dy, data_x, data_y):
        """Send a touchpad scroll as a pan gesture (start, move, stop)."""
        res = False
        for state, _dx, _dy in (('start', 0, 0), ('move', dx, dy),
                                ('stop', 0, 0)):
            g_event = events.PanEvent(button=0, state=state, mode=None,
                                      modifiers=self._modifiers,
                                      delta_x=_dx, delta_y=_dy,
                                      data_x=data_x, data_y=data_y,
                                      viewer=self)
            res = self.make_ui_callback_viewer(self, 'pan', g_event)
        return res

    def _pinch_event(self, state, rot_deg, scale):
        g_event = events.PinchEvent(button=0, state=state, mode=None,
                                    modifiers=self._modifiers,
                                    rot_deg=rot_deg, scale=scale,
                                    data_x=self.last_data_x,
                                    data_y=self.last_data_y,
                                    viewer=self)
        return self.make_ui_callback_viewer(self, 'pinch', g_event)

    # GTK reports a touchpad pinch as separate zoom and rotate gestures,
    # each with its value measured from the start of the pinch.  Ginga's
    # pinch callback takes an incremental scale factor and a rotation (deg)
    # from the start, as Qt's QPinchGesture reports them.

    def gs_pinch_begin(self, gesture, sequence):
        if self._pinch is None:
            self._pinch = dict(scale=1.0, rot=0.0)
            self._pinch_event('start', 0.0, 1.0)

    def gs_pinch_end(self, gesture, sequence):
        if self._pinch is not None:
            rot = self._pinch['rot']
            self._pinch = None
            self._pinch_event('stop', rot, 1.0)

    def gs_pinch_scale(self, gesture, scale):
        if self._pinch is None or scale <= 0.0:
            return
        factor = scale / self._pinch['scale']
        self._pinch['scale'] = scale
        self.logger.debug("pinch scale=%f" % (factor))
        self._pinch_event('move', self._pinch['rot'], factor)

    def gs_pinch_rotate(self, gesture, angle, angle_delta):
        if self._pinch is None:
            return
        # angle (radians) is from the start of the gesture; keep it
        # within +/- 180 deg
        rot = math.degrees(math.remainder(angle, 2.0 * math.pi))
        self._pinch['rot'] = rot
        self.logger.debug("pinch rot=%f" % (rot))
        self._pinch_event('move', rot, 1.0)

    def drag_drop_cb(self, widget, context, x, y, time):
        self.logger.debug("drag_drop_cb initiated")
        # initiates a drop
        success = False
        targets = context.list_targets()
        for mimetype in targets:
            if str(mimetype) in ("text/thumb", "text/plain", "text/uri-list"):
                Gdk.drop_reply(context, True, time)
                success = True
                return success

        self.logger.debug("dropped format type did not match known types")
        Gdk.drop_reply(context, False, time)
        return True

    def drag_motion_cb(self, widget, context, x, y, time):
        self.logger.debug("drag_motion_cb initiated")
        # checks whether a drop is possible
        targets = context.list_targets()
        for mimetype in targets:
            if str(mimetype) in ("text/thumb", "text/plain", "text/uri-list"):
                Gdk.drag_status(context, Gdk.DragAction.COPY, time)
                return True

        Gdk.drag_status(context, 0, time)
        self.logger.debug("drag_motion_cb done")
        return False

    def drop_event_cb(self, widget, context, x, y, selection, info, _time):
        self.logger.debug("drop event initiated")

        if selection is None or selection.get_length() == 0:
            return

        # common elements for a drop
        drop = events.DropEvent()
        data_x, data_y = self.check_cursor_location()
        drop.set(timestamp=time.time(), x=x, y=y, data_x=data_x, data_y=data_y)

        paths = []
        if info == GtkHelp.DND_TARGET_TYPE_TEXT:
            # selection contains text
            buf = selection.get_text().strip()
            if '\r\n' in buf:
                # windows
                buf = '\n'.join(buf.split('\r\n'))
            drop.set_text(buf)
            drop.set(types='text/plain')
            self.logger.debug("dropped text")
        elif info == GtkHelp.DND_TARGET_TYPE_URIS:
            # selection contains URIs
            uris = selection.get_uris()
            drop.set_uris(uris)
            self.logger.debug("dropped filename(s): %s" % (str(uris)))
        else:
            self.logger.error("Dropped selection type ({}) is not recognized!".format(info))
            return

        if len(paths) > 0:
            self.make_ui_callback_viewer(self, 'drag-drop', drop)

        return True


class ImageViewEvent(Mixins.UIMixin, GtkEventMixin, ImageViewGtk):

    def __init__(self, logger=None, rgbmap=None, settings=None, render=None):
        ImageViewGtk.__init__(self, logger=logger, rgbmap=rgbmap,
                              settings=settings, render=render)
        Mixins.UIMixin.__init__(self)
        GtkEventMixin.__init__(self)


class ImageViewZoom(ImageViewEvent):

    # class variables for binding map and bindings can be set
    bindmapClass = Bindings.BindingMapper
    bindingsClass = Bindings.ImageViewBindings

    @classmethod
    def set_bindingsClass(cls, klass):
        cls.bindingsClass = klass

    @classmethod
    def set_bindmapClass(cls, klass):
        cls.bindmapClass = klass

    def __init__(self, logger=None, rgbmap=None, settings=None,
                 render=None, bindmap=None, bindings=None):
        ImageViewEvent.__init__(self, logger=logger, rgbmap=rgbmap,
                                settings=settings, render=render)

        self.ui_set_active(True, viewer=self)

        if bindmap is None:
            bindmap = ImageViewZoom.bindmapClass(self.logger)
        self.bindmap = bindmap
        bindmap.register_for_events(self)

        if bindings is None:
            bindings = ImageViewZoom.bindingsClass(self.logger)
        self.set_bindings(bindings)

    def get_bindmap(self):
        return self.bindmap

    def get_bindings(self):
        return self.bindings

    def set_bindings(self, bindings):
        self.bindings = bindings
        bindings.set_bindings(self)


class CanvasView(ImageViewZoom):
    """A Ginga viewer for viewing 2D slices of image data."""

    def __init__(self, logger=None, settings=None, rgbmap=None,
                 render=None, bindmap=None, bindings=None):
        ImageViewZoom.__init__(self, logger=logger, settings=settings,
                               rgbmap=rgbmap, render=render,
                               bindmap=bindmap, bindings=bindings)

        # Needed for UIMixin to propagate events correctly
        self.objects = [self.private_canvas]

    def set_canvas(self, canvas, private_canvas=None):
        super(CanvasView, self).set_canvas(canvas,
                                           private_canvas=private_canvas)

        self.objects[0] = self.private_canvas


class ScrolledView(Gtk.Table):
    """A class that can take a viewer as a parameter and add scroll bars
    that respond to the pan/zoom levels.
    """

    def __init__(self, viewer, parent=None):
        self.viewer = viewer
        super(ScrolledView, self).__init__(n_rows=2, n_columns=2)

        self.set_border_width(0)
        self.set_row_spacings(0)
        self.set_col_spacings(0)

        self._adjusting = False
        self._scrolling = False
        self.pad = 0
        self.sb_thickness = 20
        self.rng_x = 100.0
        self.rng_y = 100.0
        self._bar_status = dict(horizontal='on', vertical='on')

        xoptions = Gtk.AttachOptions.EXPAND | Gtk.AttachOptions.FILL
        yoptions = Gtk.AttachOptions.EXPAND | Gtk.AttachOptions.FILL

        # reparent the viewer widget
        self.v_w = viewer.get_widget()
        self.attach(self.v_w, 0, 1, 0, 1,
                    xoptions=xoptions, yoptions=yoptions,
                    xpadding=0, ypadding=0)

        self.hsb = Gtk.HScrollbar()
        self.hsb.set_round_digits(4)
        self.hsb.set_size_request(-1, self.sb_thickness)
        self.hsb.connect('value-changed', self._scroll_contents)
        self.vsb = Gtk.VScrollbar()
        self.vsb.set_round_digits(4)
        self.vsb.set_size_request(self.sb_thickness, -1)
        self.vsb.connect('value-changed', self._scroll_contents)

        self.viewer.add_callback('redraw', self._calc_scrollbars)
        self.viewer.add_callback('limits-set',
                                 lambda v, l: self._calc_scrollbars(v, 0))

        self._calc_scrollbars(self.viewer, 0)

    def get_widget(self):
        return self

    def _calc_scrollbars(self, viewer, whence):
        """Calculate and set the scrollbar handles from the pan and
        zoom positions.
        """
        if self._scrolling or whence > 0:
            return

        # flag that suppresses a cyclical callback
        self._adjusting = True
        try:
            res = self.viewer.calc_pan_pct(pad=self.pad)
            if res is None:
                return

            page_x, page_y = (float(res.thm_pct_x * 100),
                              float(res.thm_pct_y * 100))
            self.rng_x, self.rng_y = 100 - page_x, 100 - page_y
            val_x, val_y = (float(res.scr_pct_x * self.rng_x),
                            float((1.0 - res.scr_pct_y) * self.rng_y))

            upper_x, upper_y = 100.0, 100.0

            adj = self.hsb.get_adjustment()
            adj.configure(val_x, 0.0, upper_x, 1.0, page_x, page_x)
            self.hsb.set_adjustment(adj)
            adj = self.vsb.get_adjustment()
            adj.configure(val_y, 0.0, upper_y, 1.0, page_y, page_y)
            self.vsb.set_adjustment(adj)

        finally:
            self._adjusting = False
        return True

    def _scroll_contents(self, adj):
        """Called when the scroll bars are adjusted by the user.
        """
        if self._adjusting:
            return True

        self._scrolling = True
        try:
            pos_x = self.hsb.get_value()
            pos_y = self.vsb.get_value()

            # (an axis with no travel keeps its position)
            res = self.viewer.calc_pan_pct(pad=self.pad)
            pct_x, pct_y = res.scr_pct_x, res.scr_pct_y
            if self.rng_x > 0:
                pct_x = pos_x / float(self.rng_x)
            if self.rng_y > 0:
                # invert Y pct because of orientation of scrollbar
                pct_y = 1.0 - (pos_y / float(self.rng_y))

            self.viewer.pan_by_scroll_pct(pct_x, pct_y, pad=self.pad)

            # This shouldn't be necessary, but seems to be
            self.viewer.redraw(whence=0)

        finally:
            self._scrolling = False

        return True

    def scroll_bars(self, horizontal='on', vertical='on'):
        self._bar_status.update(dict(horizontal=horizontal,
                                     vertical=vertical))
        if horizontal in ('on', 'auto'):
            self.attach(self.hsb, 0, 1, 1, 2,
                        xoptions=Gtk.AttachOptions.FILL, yoptions=0,
                        xpadding=0, ypadding=0)
            self.hsb.show()
        elif horizontal == 'off':
            self.remove(self.hsb)
        else:
            raise ValueError("Bad scroll bar option: '%s'; should be one of ('on', 'off' or 'auto')" % (horizontal))

        if vertical in ('on', 'auto'):
            self.attach(self.vsb, 1, 2, 0, 1,
                        xoptions=0, yoptions=Gtk.AttachOptions.FILL,
                        xpadding=0, ypadding=0)
            self.vsb.show()
        elif vertical == 'off':
            self.remove(self.vsb)
        else:
            raise ValueError("Bad scroll bar option: '%s'; should be one of ('on', 'off' or 'auto')" % (vertical))

    def get_scroll_bars_status(self):
        return self._bar_status
