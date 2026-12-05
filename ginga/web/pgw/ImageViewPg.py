#
# ImageViewPg.py -- a backend for Ginga using javascript and
#      HTML5 canvas and optionally via websockets
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import math
import threading
import base64

from ginga import ImageView, Mixins, Bindings, events
from ginga.canvas import render
from ginga.cursors import cursor_info
# from ginga.web.pgw import PgHelp

in_situ_web = False
try:
    from pgwidgets_js.pyodide import Widgets
    # <-- we are being imported from pyodide/pyscript
    in_situ_web = True
except ImportError:
    # <-- we are being imported from python
    from pgwidgets.sync import Widgets

default_html_fmt = 'jpeg'


class ImageViewPgError(ImageView.ImageViewError):
    pass


class ImageViewPg(ImageView.ImageViewBase):

    def __init__(self, logger=None, rgbmap=None, settings=None, render=None):
        ImageView.ImageViewBase.__init__(self, logger=logger,
                                         rgbmap=rgbmap, settings=settings)
        self.needs_scrolledview = True
        self.pgcanvas = None

        # format for rendering image on HTML5 canvas
        # NOTE: 'jpeg' has much better performance than 'png', but can show
        # some artifacts, especially noticeable with small text
        self.t_.set_defaults(html5_canvas_format=default_html_fmt,
                             renderer='cairo')

        self.rgb_order = 'RGBA'
        # this should already be so, but just in case...
        self.defer_redraw = True

        self._timer_resize_lock = threading.RLock()
        self._delayed_size = (0, 0)
        # these will be assigned in set_widget()
        self.timer_resize = None
        self.timer_redraw = None
        self.timer_msg = None

        self.renderer = None
        # Pick a renderer that can work with us.  'vulkan' is only usable in
        # the native (e.g. websocket-server) mode; under Pyodide/in-situ the
        # binding isn't importable, so choose_best_renderer() falls back.
        renderers = ['cairo', 'pil', 'opencv', 'agg', 'vulkan']
        preferred = self.t_['renderer']
        if preferred in (None, 'opengl'):
            # no preference (or opengl, unsupported here) -> default
            preferred = 'cairo'
        if preferred in renderers:
            renderers.remove(preferred)
        self.possible_renderers = [preferred] + renderers
        self.choose_best_renderer()

        for name in ['map']:
            self.enable_callback(name)

    def make_timer(self):
        # NOTE: called from ImageView's constructor (for the refresh timer
        # used to play video), before there is a canvas widget, so the
        # timer goes with the default session
        from ginga.web.pgw.Widgets import Timer as GingaTimer
        return GingaTimer()

    def set_widget(self, canvas_w):
        """Call this method with the widget that will be used
        for the display.
        """
        self.logger.debug("set widget canvas_w=%s" % canvas_w)
        self.pgcanvas = canvas_w
        canvas_w.add_callback('map', self.canvas_map_cb)
        canvas_w.add_callback('resize', self.canvas_resize_cb)

        # Use Ginga's Timer wrapper (not the raw pgwidgets one): for the
        # websocket backend it is a *server-side* timer that fires on the GUI
        # thread regardless of browser state, instead of a browser JS timer
        # whose start() is lost if issued before the browser connects.
        from ginga.web.pgw.Widgets import Timer as GingaTimer
        if in_situ_web:
            self.timer_resize = GingaTimer()
            self.timer_redraw = GingaTimer()
            self.timer_msg = GingaTimer()
        else:
            self.timer_resize = GingaTimer(canvas_w.session)
            self.timer_redraw = GingaTimer(canvas_w.session)
            self.timer_msg = GingaTimer(canvas_w.session)

        self.timer_resize.add_callback('expired',
                                       lambda *args: self.delayed_resize_cb())
        self.timer_redraw.add_callback('expired',
                                       lambda *args: self.delayed_redraw())
        self.timer_msg.add_callback('expired',
                                    lambda *args: self.clear_onscreen_message())
        canvas_w.set_expanding(True, True)

        wd, ht = canvas_w.get_size()
        self.configure_window(wd, ht)

    def get_widget(self):
        return self.pgcanvas

    def choose_renderer(self, name):
        klass = render.get_render_class(name)
        self.renderer = klass(self)

        if self.pgcanvas is not None:
            wd, ht = self.pgcanvas_w.get_size()
            self.configure_window(wd, ht)

    def choose_best_renderer(self):
        for name in self.possible_renderers:
            try:
                self.choose_renderer(name)
                self.logger.info("best renderer available is '{}'".format(name))
                return
            except Exception:
                # uncomment to troubleshoot
                ## self.logger.error("Error choosing renderer '{}': {}".format(name, e),
                ##                   exc_info=True)
                continue

        raise ImageViewPgError("No valid renderers available: {}".format(str(self.possible_renderers)))

    def update_widget(self):
        self.logger.debug("update_widget pgcanvas=%s" % self.pgcanvas)
        if self.pgcanvas is None:
            return

        try:
            self.logger.debug("getting image as buffer...")
            format = self.t_.get('html5_canvas_format', default_html_fmt)

            buf = self.renderer.get_surface_as_rgb_format_bytes(
                format=format, quality=90)
            self.logger.debug("got '%s' RGB image buffer, len=%d" % (
                format, len(buf)))

            # Now using an image by default
            # data_uri = PgHelp.get_image_src_from_buffer(buf, imgtype=format)
            # self.pgcanvas.set_image(data_uri)
            self.pgcanvas.set_binary_image(buf, format)

        except Exception as e:
            self.logger.error("Couldn't update canvas: %s" % (str(e)))

    def reschedule_redraw(self, time_sec):
        if self.pgcanvas is not None:
            self.timer_redraw.stop()
            self.timer_redraw.start(time_sec)
        else:
            self.delayed_redraw()

    def get_plain_image_as_widget(self):
        """Does not include overlaid graphics."""
        image_buf = self.renderer.get_surface_as_rgb_format_buffer()
        return image_buf.getvalue()

    def save_plain_image_as_file(self, filepath, format='png', quality=90):
        """Does not include overlaid graphics."""
        pass

    def set_cursor(self, name):
        if self.pgcanvas is None:
            return
        #self.pgcanvas.config(cursor=cursor)
        self.pgcanvas.set_cursor(name)

    def onscreen_message(self, text, delay=None, redraw=True):
        if self.pgcanvas is None:
            return
        self.timer_msg.stop()
        self.set_onscreen_message(text, redraw=redraw)
        if delay is not None:
            self.timer_msg.start(delay)

    def clear_onscreen_message(self):
        self.logger.debug("clearing message...")
        self.onscreen_message(None)

    def configure_window(self, width, height):
        # Not quite ready for prime-time--browser seems to mess with the
        # aspect ratio
        self.logger.info("canvas resized to %dx%d" % (width, height))
        self.configure(width, height)
        g_event = events.ResizeEvent(width=width, height=height, viewer=self)
        self.make_callback('resize', g_event)

    def canvas_map_cb(self, canvas_w, event):
        self.logger.debug("window mapped to %dx%d" % (
            event.width, event.height))
        g_event = events.MapEvent(state='mapped',
                                  width=event.width, height=event.height,
                                  viewer=self)
        self.make_callback('map', g_event)

        self.configure_window(event.width, event.height)

    def canvas_resize_cb(self, canvas_w, event):
        with self._timer_resize_lock:
            self._delayed_size = (event['width'], event['height'])
            self.timer_resize.cond_set(0.25)

    def delayed_resize_cb(self):
        with self._timer_resize_lock:
            wd, ht = self._delayed_size
            self.logger.debug("canvas resized to %dx%d" % (wd, ht))
            self.configure_window(wd, ht)
            self.redraw(whence=0)

    def resize(self, width, height):
        """Manual call to resize our window to width x height.
        May not work---depending on how the HTML5 canvas is embedded.
        """
        self.pgcanvas.resize(width, height)


class PgEventMixin:

    def __init__(self):
        self._button = 0

        # @$%&^(_)*&^ javascript!!
        # table mapping javascript key codes to ginga key names
        # see key_down_event() and key_up_event()
        #
        # this table is used to map special characters to character names
        # see key_down_event()
        self._keytbl = {
            '"': 'doublequote',
            "'": 'singlequote',
        }

        self._keytbl2 = {
            'Backslash': 'backslash',
            "Backquote": 'backquote',
            "Backspace": 'backspace',
            "ShiftLeft": 'shift_l',
            "ShiftRight": 'shift_r',
            "ControlLeft": 'control_l',
            "ControlRight": 'control_r',
            "AltLeft": 'alt_l',
            "AltRight": 'alt_r',
            "CapsLock": 'caps_lock',
            "ArrowUp": 'up',
            "ArrowDown": 'down',
            "ArrowLeft": 'left',
            "ArrowRight": 'right',
            "Tab": 'tab',
            "Space": 'space',
            "Escape": 'escape',
            "Enter": 'enter',
            "Insert": 'insert',
            "Delete": 'delete',
            "PageUp": 'page_up',
            "PageDown": 'page_down',
            "Home": 'home',
            "End": 'end',
            "Pause": 'break',
            "ScrollLock": 'scroll_lock',
            "Numpad0": 'numpad_0',
            "Numpad1": 'numpad_1',
            "Numpad2": 'numpad_2',
            "Numpad3": 'numpad_3',
            "Numpad4": 'numpad_4',
            "Numpad5": 'numpad_5',
            "Numpad6": 'numpad_6',
            "Numpad7": 'numpad_7',
            "Numpad8": 'numpad_8',
            "Numpad9": 'numpad_9',
            "NumpadDecimal": 'numpad_.',
            "NumpadAdd": 'numpad_+',
            "NumpadSubtract": 'numpad_-',
            "NumpadDivide": 'numpad_/',
            "NumpadMultiply": 'numpad_*',
        }

        self._modifiers = frozenset([])
        # cursor asked for before set_widget(), when the cursors are built
        self._pending_cursor = None

        for name in ['motion', 'button-press', 'button-release',
                     'key-press', 'key-release', 'drag-drop',
                     'scroll', 'map', 'focus', 'enter', 'leave',
                     'pinch', 'rotate', 'pan', 'swipe', 'tap']:
            self.enable_callback(name)

    def set_widget(self, canvas_w):
        super().set_widget(canvas_w)

        # event binding setup
        canvas_w.add_callback('pointer-down',
                              lambda w, e: self.button_press_event(e))
        canvas_w.add_callback('pointer-move',
                              lambda w, e: self.motion_notify_event(e))
        canvas_w.add_callback('pointer-up',
                              lambda w, e: self.button_release_event(e))
        canvas_w.add_callback('scroll',
                              lambda w, e: self.scroll_event(e))
        canvas_w.add_callback('pinch',
                              lambda w, e: self.pinch_event(e))
        canvas_w.add_callback('focus-in',
                              lambda w, e: self.focus_event(e, True))
        canvas_w.add_callback('focus-out',
                              lambda w, e: self.focus_event(e, False))
        canvas_w.add_callback('key-down',
                              lambda w, e: self.key_down_event(e))
        canvas_w.add_callback('key-up',
                              lambda w, e: self.key_up_event(e))
        canvas_w.add_callback('enter',
                              lambda w, e: self.enter_notify_event(e))
        canvas_w.add_callback('leave',
                              lambda w, e: self.leave_notify_event(e))
        canvas_w.add_callback('drop-progress',
                              lambda w, e: self.drop_progress_event(e))
        canvas_w.add_callback('drop-end',
                              lambda w, e: self.drop_event(e))

        # Define cursors
        cursor_names = cursor_info.get_cursor_names()
        for curname in cursor_names:
            curinfo = cursor_info.get_cursor_info(curname)
            self.build_cursor(canvas_w, curinfo)
            self.define_cursor(curinfo.name, curinfo.name)

        # a mode may have asked for its cursor before we had a widget
        cname = self._pending_cursor or 'pick'
        self._pending_cursor = None
        self.switch_cursor(cname)

        # see event binding setup in Viewers.py
        wd, ht = canvas_w.get_size()
        g_event = events.MapEvent(state='mapped', width=wd, height=ht,
                                  viewer=self)
        return self.make_callback('map', g_event)

    def switch_cursor(self, cname):
        """Switch the viewer's cursor to the one defined under a name.

        The cursors are built on the canvas widget in set_widget(), since
        it isn't known before then.  A cursor asked for before that (e.g.
        by a mode started while setting up the viewer) is remembered and
        set when the widget is.
        """
        if cname not in self.cursor:
            self._pending_cursor = cname
            return
        super().switch_cursor(cname)

    def build_cursor(self, canvas_w, curinfo):
        size_px = 16
        wd = int(curinfo.scale_width * size_px)
        ht = int(curinfo.scale_height * size_px)
        hotspot_x = int(curinfo.point_x_pct * wd)
        hotspot_y = int(curinfo.point_y_pct * ht)
        path = curinfo.path
        if in_situ_web:
            with open(path, 'rb') as svg_f:
                buf = svg_f.read()
            b64 = base64.b64encode(buf).decode("ascii")
            path = f"data:image/svg+xml;base64,{b64}"

        canvas_w.add_cursor(curinfo.name, path,
                            hotspot_x, hotspot_y, [wd, ht])

    def set_cursor(self, name):
        if self.pgcanvas is not None:
            self.logger.debug(f"set cursor {name}")
            self.pgcanvas.set_cursor(name)

    def transkey(self, key_js, keycode):
        self.logger.debug("key in js '%s'" % (key_js))
        if key_js in self._keytbl:
            key = self._keytbl[key_js]
        elif keycode in self._keytbl2:
            key = self._keytbl2[keycode]
        else:
            key = key_js

        self.logger.debug("key name in ginga '%s'" % (key))
        return key

    def get_key_table(self):
        return self._keytbl

    def focus_event(self, event, has_focus):
        self.logger.debug("focus event: focus=%s" % (has_focus))
        g_event = events.FocusEvent(state='focus', mode=None,
                                    focus=has_focus, viewer=self)
        return self.make_callback('focus', g_event)

    def enter_notify_event(self, event):
        self.logger.debug("entering widget...")
        ## enter_focus = self.t_.get('enter_focus', False)
        ## if enter_focus:
        ##     self.pgcanvas.set_focus()
        g_event = events.EnterLeaveEvent(state='enter', mode=None,
                                         data_x=self.last_data_x,
                                         data_y=self.last_data_y,
                                         viewer=self)
        return self.make_callback('enter', g_event)

    def leave_notify_event(self, event):
        self.logger.debug("leaving widget...")
        g_event = events.EnterLeaveEvent(state='leave', mode=None,
                                         data_x=self.last_data_x,
                                         data_y=self.last_data_y,
                                         viewer=self)
        return self.make_callback('leave', g_event)

    def key_press_event(self, event):
        # For key_press_events, javascript reports the actual printable
        # key name.  We use a special keymap to just handle the few
        # characters for which we have special names
        keyname = event['key']
        self.logger.debug("key press event, keyname=%s" % (keyname))
        if keyname in self._keytbl3:
            keyname = self._keytbl3[keyname]
        self.logger.debug("making key-press cb, key=%s" % (keyname))
        g_event = events.KeyEvent(key=keyname, state='down', mode=None,
                                  modifiers=self._modifiers,
                                  data_x=self.last_data_x,
                                  data_y=self.last_data_y,
                                  viewer=self)
        return self.make_ui_callback_viewer(self, 'key-press', g_event)

    def key_down_event(self, event):
        # For key down events, javascript only validly reports a key code.
        # We look up the code to determine the key name
        keycode = event['keycode']
        self.logger.debug("key down event, key='%s', keycode=%s" % (event['key'],
                                                                    keycode))
        keyname = self.transkey(event['key'], keycode)
        self.logger.debug("keyname=%s" % (keyname))

        if keyname in self._browser_problem_keys:
            # JS doesn't report key press callbacks for certain keys
            # so we synthesize one here for those
            self.logger.debug("making key-press cb, key=%s" % (keyname))
            g_event = events.KeyEvent(key=keyname, state='down', mode=None,
                                      modifiers=self._modifiers,
                                      data_x=self.last_data_x,
                                      data_y=self.last_data_y,
                                      viewer=self)
            return self.make_ui_callback_viewer(self, 'key-press', g_event)
        return False

    def key_up_event(self, event):
        keycode = event['keycode']
        self.logger.debug("key release event, keycode=%s" % (keycode))
        keyname = self.transkey(event['key'], keycode)

        self.logger.debug("making key-release cb, key=%s" % (keyname))
        g_event = events.KeyEvent(key=keyname, state='up', mode=None,
                                  modifiers=self._modifiers,
                                  data_x=self.last_data_x,
                                  data_y=self.last_data_y,
                                  viewer=self)
        return self.make_ui_callback_viewer(self, 'key-release', g_event)

    def button_press_event(self, event):
        x, y = event['x'], event['y']
        self.last_win_x, self.last_win_y = x, y
        button = 0
        button |= 0x1 << event['button_trigger'] - 1
        self._button = button
        self.logger.debug("button event at %dx%d, button=%x" % (x, y, button))

        data_x, data_y = self.check_cursor_location()
        g_event = events.PointEvent(button=button, state='down', mode=None,
                                    modifiers=self._modifiers,
                                    data_x=data_x, data_y=data_y,
                                    viewer=self)
        return self.make_ui_callback_viewer(self, 'button-press', g_event)

    def button_release_event(self, event):
        x, y = event['x'], event['y']
        self.last_win_x, self.last_win_y = x, y
        button = 0
        button |= 0x1 << event['button_trigger'] - 1
        self._button = 0
        self.logger.debug("button release at %dx%d button=%x" % (x, y, button))

        data_x, data_y = self.check_cursor_location()
        g_event = events.PointEvent(button=button, state='up', mode=None,
                                    modifiers=self._modifiers,
                                    data_x=data_x, data_y=data_y,
                                    viewer=self)
        return self.make_ui_callback_viewer(self, 'button-release', g_event)

    def motion_notify_event(self, event):
        #button = 0
        button = self._button
        x, y = event['x'], event['y']
        self.last_win_x, self.last_win_y = x, y

        self.logger.debug("motion event at %dx%d, button=%x" % (x, y, button))

        data_x, data_y = self.check_cursor_location()

        g_event = events.PointEvent(button=button, state='move', mode=None,
                                    modifiers=self._modifiers,
                                    data_x=data_x, data_y=data_y,
                                    viewer=self)
        return self.make_ui_callback_viewer(self, 'motion', g_event)

    def scroll_event(self, event):
        x, y = event['x'], event['y']
        self.last_win_x, self.last_win_y = x, y
        data_x, data_y = self.check_cursor_location()

        # NOTE: browser deltas are positive for down/right; Ginga (following
        # Qt) takes up/left as positive, so flip them
        dx, dy = -event.get('delta_x', 0.0), -event.get('delta_y', 0.0)

        # pgwidgets guesses whether a scroll came from a touchpad or a
        # mouse wheel (browsers don't say); older versions don't
        source = event.get('source', 'wheel')
        if source == 'touchpad' and self.t_.get('scroll_touchpad_pan', True):
            # two-finger touchpad scroll: synthesize a pan gesture, as the
            # Qt and Gtk backends do; deltas are in CSS pixels
            if dx == 0.0 and dy == 0.0:
                return True
            return self._synth_pan(dx, dy, data_x, data_y)

        # Count wheel clicks.  Browsers differ in the units of the deltas
        # (Chrome: ~100-120 pixels a click, Firefox: 3 or more lines), but
        # the legacy wheelDelta is 120 a click in all of them.
        wdx, wdy = event.get('wheel_delta_x'), event.get('wheel_delta_y')
        if wdx is not None and wdy is not None and (wdx != 0 or wdy != 0):
            clicks_x, clicks_y = wdx / 120.0, wdy / 120.0
        else:
            mode = event.get('delta_mode', 0)
            per_click = {0: 100.0, 1: 3.0}.get(mode, 1.0)
            clicks_x, clicks_y = dx / per_click, dy / per_click

        # 15 deg is standard 1-click turn for a wheel mouse
        num_degrees = 15.0 * math.sqrt(clicks_x ** 2 + clicks_y ** 2)
        if num_degrees == 0.0:
            return True
        direction = math.degrees(math.atan2(clicks_y, clicks_x)) - 90.0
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

    def pinch_event(self, event):
        """A pinch gesture from the browser (pgwidgets 'pinch' callback).

        `scale` is the change in scale since the last update of the
        gesture and `rotation` (deg) the rotation since it started,
        which is what Ginga's pinch callback takes.
        """
        if 'x' in event:
            self.last_win_x, self.last_win_y = event['x'], event['y']
            self.check_cursor_location()
        state = dict(start='start', move='move', end='stop').get(
            event.get('state'), 'move')
        scale = event.get('scale', 1.0)
        rot = event.get('rotation', 0.0)
        self.logger.debug("pinch state=%s scale=%f rot=%f" % (
            state, scale, rot))
        return self._pinch_event(state, rot, scale)

    def drop_progress_event(self, event):
        pass

    def drop_event(self, event):
        if event['type'] != 'drop':
            return

        drop = events.DropEvent()
        # common elements for a drop
        data_x, data_y = self.check_cursor_location()
        drop.set(timestamp=event['time_stamp'], types=event['types'],
                 x=event['x'], y=event['y'], data_x=data_x, data_y=data_y)

        if len(event["files"]) > 0:
            f_lst = event["files"]
            drop.set_blobs(f_lst)
            # mimetypes are more accurate in the 'files' list
            drop.set(types=[dct['type'] for dct in f_lst])

        elif len(event["text"]) > 0:
            drop.set_text(event["text"])

        elif len(event["html"]) > 0:
            drop.set_html(event["html"])

        elif event["url"] is not None:
            drop.set_uris([event["url"]])

        return self.make_ui_callback_viewer(self, 'drag-drop', drop)


class ImageViewEvent(Mixins.UIMixin, PgEventMixin, ImageViewPg):

    def __init__(self, logger=None, rgbmap=None, settings=None, render=None):
        ImageViewPg.__init__(self, logger=logger, rgbmap=rgbmap,
                             settings=settings, render=render)
        Mixins.UIMixin.__init__(self)
        PgEventMixin.__init__(self)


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
                 render='widget',
                 bindmap=None, bindings=None):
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

    def center_cursor(self):
        # NOP
        pass

    def position_cursor(self, data_x, data_y):
        # NOP
        pass


class CanvasView(ImageViewZoom):

    def __init__(self, logger=None, settings=None, rgbmap=None,
                 render='widget',
                 bindmap=None, bindings=None):
        ImageViewZoom.__init__(self, logger=logger, settings=settings,
                               rgbmap=rgbmap, render=render,
                               bindmap=bindmap, bindings=bindings)

        # Needed for UIMixin to propagate events correctly
        self.objects = [self.private_canvas]

    def set_canvas(self, canvas, private_canvas=None):
        super().set_canvas(canvas, private_canvas=private_canvas)

        self.objects[0] = self.private_canvas


class ScrolledViewPg(Widgets.AbstractScrollArea):
    """A class that can take a viewer as a parameter and add scroll bars
    that respond to the pan/zoom levels.
    """

    def __init__(self, *args):
        # ScrolledView always passes (session, viewer); the in-situ path
        # has no session (it is None), so take the viewer as the last arg
        # rather than args[0] (which would be the None session).
        if in_situ_web:
            session, viewer = None, args[-1]
            super().__init__()
        else:
            session, viewer = args
            super().__init__(session)
        self.viewer = viewer

        self._bar_status = dict(horizontal='on', vertical='on')
        # the window jiggles annoyingly as the scrollbar is alternately
        # shown and hidden if we use the default "as needed" policy, so
        # default to always showing them (user can change this after
        # calling the constructor, if desired)
        self.scroll_bars(horizontal='on', vertical='on')

        self._adjusting = False
        self._scrolling = False
        self.pad = 0
        self.viewer_w = None

        # we parent the viewer widget
        w = viewer.get_widget()
        if w is None or not isinstance(w, Widgets.Image):
            # <-- viewer has not had a widget set yet--let's create one
            if in_situ_web:
                self.viewer_w = Widgets.Image(interactive=True,
                                              use_animation_frame=True)
            else:
                self.viewer_w = Widgets.Image(session, interactive=True,
                                              use_animation_frame=True)
            viewer.set_widget(self.viewer_w)
        else:
            # <-- viewer already had a widget
            self.viewer_w = w

        # and embed it in our scroll area
        self.set_widget(self.viewer_w)

        self.set_expanding(True, True)

        self.timer_scroll_lock = threading.RLock()
        from ginga.web.pgw.Widgets import Timer as GingaTimer
        if in_situ_web:
            self.timer_scroll = GingaTimer()
        else:
            self.timer_scroll = GingaTimer(session)
        self.timer_scroll.add_callback('expired', self.delayed_scrolled_cb)

        # callback when the user scrolls
        self.add_callback('scrolled', self._scrolled_cb)
        # callback when the user maps our scroll area
        # NOTE: does not appear to be needed with the latest pgwidgets
        # self.add_callback('map', self._map_cb)
        # callback when the user resizes our scroll area
        # NOTE: does not appear to be needed with the latest pgwidgets
        # self.add_callback('area-resize', self._resize_cb)

        # callback when the viewer redraws
        self.viewer.add_callback('redraw', self._calc_scrollbars)
        # callback when the viewer limits are set
        self.viewer.add_callback('limits-set',
                                 lambda v, l: self._calc_scrollbars(v, 0))

        self._calc_scrollbars(viewer, 0)

    # def _map_cb(self, mywidget, event):
    #     """Resize the viewer widget when the ScrolledView is mapped."""
    #     wd, ht = event['width'], event['height']
    #     if self.viewer_w is not None:
    #         self.viewer_w.resize(wd, ht)

    # def _resize_cb(self, mywidget, wd, ht, v_thmb_wd, h_thmb_wd):
    #     """Resize the viewer widget when the ScrolledView is resized."""
    #     if self.viewer_w is not None:
    #         self.viewer_w.resize(wd, ht)

    def _scrolled_cb(self, mywidget, scroll_h_pct, scroll_v_pct):
        """Gets called when our scroll bars are manipulated."""
        if self._adjusting:
            return

        with self.timer_scroll_lock:
            self.timer_scroll.cond_set(0.15)

    def delayed_scrolled_cb(self, timer, *args):
        """Gets called when our scroll bars are manipulated."""
        if self._adjusting:
            return

        self._scrolling = True
        try:
            scroll_h_pct, scroll_v_pct = self.get_scroll_percent()
            pct_x = scroll_h_pct
            # invert Y pct because of orientation of scrollbar
            pct_y = 1.0 - scroll_v_pct

            self.viewer.pan_by_scroll_pct(pct_x, pct_y, pad=self.pad)

            # This shouldn't be necessary, but seems to be
            self.viewer.redraw(whence=0)

        finally:
            self._scrolling = False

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

            self.set_thumb_percent(res.thm_pct_x, res.thm_pct_y)
            pct_x, pct_y = res.scr_pct_x, 1.0 - res.scr_pct_y
            self.set_scroll_percent(pct_x, pct_y)

        finally:
            self._adjusting = False

    def scroll_bars(self, horizontal='on', vertical='on'):
        self._bar_status.update(dict(horizontal=horizontal,
                                     vertical=vertical))
        self.set_scroll_bar_visibility(horizontal, vertical)

    def get_scroll_bars_status(self):
        return self._bar_status


class ScrolledView(ScrolledViewPg):
    def __init__(self, viewer, parent=None):
        from ginga.web.pgw import Widgets as Ginga_Widgets
        super().__init__(Ginga_Widgets._session, viewer)
