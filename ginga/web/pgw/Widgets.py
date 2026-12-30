#
# Widgets.py -- wrapped HTML widgets and convenience functions
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
from functools import reduce
import contextlib
import os.path
import time

in_situ_web = False
try:
    from pgwidgets_js.pyodide import Widgets as PGW
    from pgwidgets_js.pyodide.widget import Widget
    # <-- we are being imported from pyodide/pyscript
    in_situ_web = True
except ImportError:
    # <-- we are being imported from python
    from pgwidgets.sync import Widgets as PGW
    from pgwidgets.sync.widget import Widget
    from pgwidgets.sync.application import Application as PGW_Application
    from pgwidgets.extras.file_browser import FileBrowser

from ginga.misc.Callback import Callbacks
from ginga.gw import tab_dnd
from ginga.gw.dial import VALUE_POSITIONS, limits_for_marks, parse_marks
from ginga.gw.tab_dnd import TabDnDMixin
from ginga.gw.widget_helpers import (check_scroll_pos, check_stretch,
                                     check_title_pos)
from ginga import colors
from ginga.misc import Bunch, Settings
from ginga.web.pgw import PgHelp
from ginga.util import treehelper
from ginga.util.paths import icondir, app_icon_path
from ginga.fonts import font_asst
from ginga.locale.localize import translate_caption, _tr

__all__ = ['WidgetError', 'Widget', 'WidgetBase', 'TextEntry', 'TextEntrySet',
           'TextArea', 'TextSource', 'Dial', 'Label', 'HSeparator',
           'VSeparator', 'Button', 'ComboBox',
           'SpinBox', 'Slider', 'ScrollBar', 'CheckBox', 'ToggleButton',
           'RadioButton', 'Image', 'Canvas', 'ProgressBar', 'StatusBar',
           'TreeView', 'TableView', 'Box', 'HBox', 'VBox', 'ButtonBox',
           'FixedLayout', 'Frame', 'Expander', 'TabWidget', 'StackWidget',
           'MDIWidget', 'ScrollArea', 'Splitter', 'GridBox',
           'ToolbarAction', 'Toolbar', 'MenuAction', 'Menu', 'Menubar',
           'Page', 'TopLevel', 'Dialog', 'FileDialog', 'BrowserFileDialog',
           'ColorDialog', 'MessageDialog', 'Timer', 'Application',
           'name_mangle', 'make_widget', 'hadjust', 'build_info', 'wrap']


class WidgetError(Exception):
    """For errors thrown in this module."""
    pass


# reference to the created application
_app = None
# reference to the created session
_session_id = 1
_session = None


# BASE
class CallbackMixin(Callbacks):

    def __init__(self):
        Callbacks.__init__(self)

    def _enable_callback(self, name):
        if name not in self.cb:
            self.clear_callback(name)

    def _make_callback(self, name, *args, **kwargs):
        return Callbacks.make_callback(self, name, *args, **kwargs)

    def enable_callback(self, name):
        self._enable_callback(name)

    def has_callback(self, name):
        if name in self.cb:
            return True
        if not hasattr(self, '_defn') or self._defn is None:
            return False
        return name in self._defn.get("callbacks", [])

    def add_callback(self, name, cb_fn, *args, **kwargs):
        if Callbacks.has_callback(self, name):
            Callbacks.add_callback(self, name, cb_fn, *args, **kwargs)
        else:
            # ``Widget`` is the pgwidgets base class imported at module
            # top (sync or pyodide variant).  ``PGW`` is the *namespace*
            # of concrete widget classes and has no ``Widget`` attribute
            # in the in-situ/pyodide build, so use the imported class.
            Widget.add_callback(self, name, cb_fn, *args, **kwargs)


class WidgetMixin(CallbackMixin):

    def __init__(self):
        CallbackMixin.__init__(self)

        # for storing extra data that the user wants to associate
        # with a widget
        self.extdata = Bunch.Bunch()

    def get_app(self):
        return _app

    def get_widget(self):
        return self

    def batch(self):
        """Group a burst of updates into a single message to the browser.

        Everything done inside the block is buffered and sent as one
        batch on exit, which the browser applies with rendering
        suspended -- so a bulk update costs one round-trip and one
        redraw instead of one of each per call.  Batching is per
        session, so updates to other widgets inside the block ride
        along.

        Running *in-situ* (Pyodide) there is no wire to batch, so this
        is a no-op; the desktop backends define it as a no-op too, so
        application code can use it unconditionally::

            with tree.batch():
                for path, col_key, value in changes:
                    tree.set_cell(path, col_key, value)
        """
        batch = getattr(super(), 'batch', None)
        if batch is None:
            return contextlib.nullcontext()
        return batch()

    def get_size(self):
        res = super().get_size()
        if res is None:
            # pgwidgets can return None for the size of a widget
            # if it hasn't been realized
            return 10, 10
        return res

    def get_pos(self):
        # get_pos() => get_position() in pgwidgets, which can return None
        # (e.g. if the widget hasn't been realized, or the browser can't
        # say): (None, None) then, as callers expect
        get_position = getattr(super(), 'get_position', None)
        res = get_position() if get_position is not None else None
        if res is None:
            return None, None
        x, y = res
        return x, y

    def focus(self):
        # focus() => set_focus() in pgwidgets
        self.set_focus()

    def delete(self):
        # delete() => destroy() in pgwidgets
        self.destroy()

    def get_font(self, font_family, point_size):
        """Get a font that can be given to `set_font()`."""
        return PgHelp.get_font(font_family, point_size)

    def set_font(self, font, size=10):
        # The pgwidgets-js ``set_font`` is positional —
        # ``set_font(family, size, weight, style)`` setting the
        # corresponding CSS properties on the element.  Unpack the
        # Ginga-style font here so the JS side gets a CSS
        # family string rather than a dict object that stringifies
        # to "[object Object]" (which the browser then falls back
        # to its default serif font for).
        # PgHelp.get_font accepts a str spec or a font_asst.Font and returns
        # a CSS-style dict (family/size/weight/style); a dict is used as-is.
        font_info = font
        if isinstance(font_info, (str, font_asst.Font)):
            font_info = PgHelp.get_font(font_info, size)
        family = font_info.get('family', 'sans-serif')
        pts = font_info.get('size', size)
        weight = font_info.get('weight', 'normal')
        style = font_info.get('style', 'normal')
        super().set_font(family, pts, weight, style)

    def set_margins(self, l, r, t, b):
        # used interchangably with the idea of border width in Ginga
        # widgets
        self.set_padding([l, r, t, b])

    def set_border_width(self, px):
        self.set_padding(px)

    def cfg_expand(self, horizontal='fixed', vertical='fixed'):
        # this is for compatibility with Qt widgets
        pass


class ContainerWidgetMixin(WidgetMixin):

    def __init__(self):
        WidgetMixin.__init__(self)

        for name in ('widget-added', 'widget-removed'):
            self._enable_callback(name)
        # Python-side list of child *wrappers*.  The JS side only knows the
        # JS widgets, so its get_children() returns JsProxy objects with no
        # get_widget()/extdata; ginga (e.g. Desktop.get_configuration)
        # expects the ginga wrappers, like the qt/gtk backends.  Track them
        # here so get_children() can return them.
        self.children = []

    def add_widget(self, child, *args, **kwargs):
        self.add_ref(child)
        res = super().add_widget(child, *args, **kwargs)
        self._make_callback('widget-added', child)
        return res

    def add_ref(self, ref):
        self.children.append(ref)

    def get_children(self):
        return self.children

    def num_children(self):
        return len(self.children)

    def remove(self, child, delete=False):
        super().remove(child, destroy=delete)
        if child in self.children:
            self.children.remove(child)
        self._make_callback('widget-removed', child)

    def remove_all(self, delete=False):
        super().remove_all(destroy=delete)
        children, self.children = self.children, []
        for child in children:
            self._make_callback('widget-removed', child)

    def set_tab_title(self, child, title):
        """Set the title of `child` (e.g. on its tab, or its MDI window)."""
        child.extdata.tab_title = title
        # the pgwidgets containers that show titles (TabWidget,
        # StackWidget and MDIWidget) can change one
        pg_set_tab_title = getattr(super(), 'set_tab_title', None)
        if pg_set_tab_title is not None and child in self.children:
            pg_set_tab_title(child, title)


class SingleChildMixin(ContainerWidgetMixin):
    """For the containers that have one child, set with set_widget()."""

    def set_widget(self, child, *args, **kwargs):
        # (this replaces the current child, if there is one)
        replaced, self.children = self.children, [child]
        res = super().set_widget(child, *args, **kwargs)
        for old_child in replaced:
            self._make_callback('widget-removed', old_child)
        self._make_callback('widget-added', child)
        return res


class BoxMixin(ContainerWidgetMixin):
    """For the containers that have their children in a row or column."""

    def insert_widget(self, idx, child, stretch=0.0):
        """Insert `child` at position `idx` (-1 appends)."""
        if not 0 <= idx <= len(self.children):
            idx = len(self.children)
        self.children.insert(idx, child)
        super().insert_widget(idx, child, stretch)
        self._make_callback('widget-added', child)


# for compatibility
class WidgetBase(WidgetMixin):
    pass


# NOTE (parked): assigning ``WidgetBase = WidgetMixin`` makes Desktop's
# ``isinstance(widget, WidgetBase)`` checks match pg widgets, so layout
# width/height size directives get applied to the top-level content.
# However that currently leaves the TopLevel content not resizing with
# the window, so it is disabled for now.  Revisit together with the
# pgwidgets-js TopLevel / get_size sizing work.
# WidgetBase = WidgetMixin


class ApplicationBase(Callbacks):
    """Base application class for Ginga-wrapped PG Widgets

    This is subclassed depending on whether we are running completely
    within the browser (Pyodide/PyScript) or externally using the web
    socket interface (pgwidgets-python).
    """
    def __init__(self, logger=None, host='localhost', port=9909, ws_port=None,
                 settings=None):
        global _app
        Callbacks.__init__(self)
        self.logger = logger

        # module-level assignments!
        self._windows = []
        _app = self

        # server-side timer heap (created lazily; used by the websocket
        # backend's Timer -- in-situ/Pyodide uses browser JS timers instead)
        self._timer_heap = None

        if settings is None:
            settings = Settings.SettingGroup(logger=self.logger)
        self.settings = settings

        for name in ['close', 'shutdown']:
            self.enable_callback(name)

    def get_screen_size(self):
        # subclass should override this
        return (1000, 1000)

    def get_url(self):
        # subclass should override this
        return None

    def is_web_backend(self):
        return True

    def is_in_situ(self):
        """Return True when running *in-situ* in the browser (Pyodide/
        PyScript) -- i.e. Python itself is executing in the browser --
        as opposed to driving a remote browser over a web socket.

        Combine with is_web_backend() to decide, e.g., whether network
        I/O must go through the browser (subject to CORS / needing a
        proxy) vs. a normal server-side request.
        """
        return in_situ_web

    def make_window(self, title=None, **kwargs):
        # NOTE: pgwidgets' TopLevel draws its own title bar, so options
        # like closeable=False take effect here rather than being a hint
        # to a window manager
        kwargs.setdefault('moveable', True)
        kwargs.setdefault('resizable', True)
        win = TopLevel(title=title, **kwargs)
        self.add_window(win)
        return win

    def add_window(self, win):
        if win not in self._windows:
            self._windows.append(win)

    def remove_window(self, win):
        if win in self._windows:
            self._windows.remove(win)

    def make_timer(self):
        return Timer()

    def get_timer_heap(self):
        """Return this application's server-side timer heap, creating it on
        first use.  Only the websocket (non-in-situ) ``Timer`` schedules on
        it; in-situ/Pyodide uses browser JS timers and never calls this.

        In async mode (a single event loop -- e.g. ``--task-pool=async``,
        signalled by the GwMain mixin's ``async_mode``) use the asyncio heap,
        which drives expirations via ``loop.call_later`` on that one loop
        rather than spawning ``threading.Timer`` threads.
        """
        if self._timer_heap is None:
            if getattr(self, 'async_mode', False):
                from ginga.util.heaptimer_aio import TimerHeap
            else:
                from ginga.util.heaptimer import TimerHeap
            self._timer_heap = TimerHeap(desc="pg app timer heap",
                                         logger=self.logger)
        return self._timer_heap

    def process_events(self, timeout=0.0):
        # In the browser (in-situ) there is nothing to pump: the JS event
        # loop dispatches widget events directly.  Provided so the GUI
        # event pump (GwMain.update_pending) can call it unconditionally.
        # The websocket Application overrides this with a real impl.
        pass

    def process_end(self):
        # Hook invoked by GwMain.gui_quit() during shutdown.  The pg backends
        # have no separate toolkit event loop to stop here (GwMain owns the
        # mainloop via ev_quit; gtk/qt implement this to stop their native
        # loop).  We do use it to cancel any pending server-side timers so
        # their (non-daemon) heap threads don't linger past shutdown.
        if self._timer_heap is not None:
            self._timer_heap.quit()
            self._timer_heap = None

    def close(self):
        """Called when someone is asking the application to close.
        Can register for this callback if you want an application-wide
        event to confirm closure.
        """
        self.make_callback('close')

    def quit(self):
        """Terminate the application and break out of its mainloop.

        Concrete Ginga apps mix :class:`ginga.gw.GwMain.GwMain` into the
        Application; its ``gui_quit()`` sets ``ev_quit`` to stop the
        mainloop, fires the ``'shutdown'`` callback, and calls
        :meth:`process_end`.  Delegate to it so sync, async, and in-situ all
        shut down the same way -- and, since ``gui_quit`` fires the
        ``'shutdown'`` callback itself, we don't repeat it here.
        """
        gui_quit = getattr(self, 'gui_quit', None)
        if gui_quit is not None:
            gui_quit()
        else:
            # Application used standalone, without a GwMain mixin.
            self.make_callback('shutdown')
            self.process_end()

    def mainloop(self, timeout=None):
        self.start()
        self.run()


if in_situ_web:
    # <-- Pyodide/Pyscript

    class Application(ApplicationBase):
        """Application class when we are running *in-situ* in the browser."""

        def __init__(self, logger=None, host='localhost', port=9909,
                     ws_port=None, ws_sock=None, settings=None, token=None):
            ApplicationBase.__init__(self, logger=logger, host=host, port=port,
                                     ws_port=ws_port, settings=settings)

        def open_url(self, url):
            """Open *url* in a new browser tab.  We are *in* the browser,
            so call window.open directly."""
            from js import window
            window.open(url, '_blank')

    def register_font(self, family, path, weight='normal', style='normal'):
        # no-op for now
        pass

    def set_default_font(self, family, size=None, weight=None, style=None):
        font_asst.add_alias('sans', family.lower())

    FileBrowser = PGW.FileDialog  # noqa

else:
    # <-- Running on a host and using the web socket interface

    class Application(PGW_Application, ApplicationBase):
        """Application class when only the GUI is in the browser."""

        def __init__(self, logger=None, host='localhost', port=9909,
                     http_server=None, ws_port=None, ws_sock=None,
                     max_sessions=1, token=None, settings=None):
            global _session
            ApplicationBase.__init__(self, logger=logger, host=host, port=port,
                                     ws_port=ws_port, settings=settings)
            if ws_port is None:
                ws_port = port + 1
            if http_server is None:
                http_server = self.settings.get('http_server', False)
            # NOTE: set unconditionally so get_url()/mainloop() work even
            # when ``http_server`` is passed explicitly (not via settings)
            self.use_http_server = http_server
            if token is None:
                token = self.settings.get('token', None)

            PGW_Application.__init__(self, ws_port=ws_port, ws_sock=ws_sock,
                                     http_port=port, host=host,
                                     http_server=http_server,
                                     max_sessions=max_sessions,
                                     concurrency_handling='serialized')

            # we create a default session that is used by the widgets
            self.default_session = self.create_session(session_id=_session_id,
                                                       token=token)
            _session = self.default_session

            if self.settings.get('load_bundled_fonts', False):
                # add bundled fonts
                for key in font_asst.get_loadable_fonts():
                    finfo = font_asst.get_font_info(key)
                    self.register_font(finfo.name, finfo.font_path,
                                       style=finfo.style, weight=finfo.weight)

        def get_screen_size(self):
            return self.default_session.get_screen_size()

        def get_url(self):
            if not self.use_http_server:
                return None
            base_url = f"http://{self._host}:{self._http_port}/?session={_session_id}&token={_session.token}"
            return base_url

        def mainloop(self, timeout=None):
            super().start()
            super().run()

        def start(self):
            super().start()

        def process_events(self, timeout=0.1):
            super().process_events(timeout=timeout)

        def make_timer(self):
            # Override PGW_Application.make_timer (earlier in the MRO), which
            # would hand back a raw browser-side pgwidgets timer, so callers
            # (e.g. plugins via ``fv.make_timer()``) get Ginga's server-side
            # Timer -- same reason process_events() is overridden above.
            return Timer()


# BASIC WIDGETS

def get_args(args):
    """Return the argument tuple appropriate for how we are running."""
    if args is None:
        return tuple([])
    if in_situ_web:
        return args
    # <--- we are running externally, so we need to prepend the default
    #       session
    if len(args) == 0:
        return (_session,)
    return (_session,) + args


class TextEntry(WidgetMixin, PGW.TextEntry):
    def __init__(self, *args, **kwargs):
        WidgetMixin.__init__(self)
        PGW.TextEntry.__init__(self, *get_args(args), **kwargs)

        # remapping pgwidgets 'activated' to ours
        self.on('activated', self._cb_redirect)
        self._enable_callback('activated')

    def _cb_redirect(self, value):
        # our 'activated' callback has a slightly different callback
        self._make_callback('activated')


class TextEntrySet(WidgetMixin, PGW.TextEntrySet):
    def __init__(self, *args, **kwargs):
        WidgetMixin.__init__(self)
        # translate the default "Set" button label (a declared option)
        kwargs.setdefault('label', _tr('Set'))
        PGW.TextEntrySet.__init__(self, *get_args(args), **kwargs)

        # remapping pgwidgets 'activated' to ours
        self.on('activated', self._cb_redirect)
        self._enable_callback('activated')

    def _cb_redirect(self, value):
        # our 'activated' callback has a slightly different callback
        self._make_callback('activated')


class TextArea(WidgetMixin, PGW.TextArea):
    def __init__(self, *args, **kwargs):
        WidgetMixin.__init__(self)
        PGW.TextArea.__init__(self, *get_args(args), **kwargs)

    def append_text(self, text, autoscroll=True):
        # if text.endswith('\n'):
        #     text = text[:-1]
        super().append_text(text)
        if autoscroll:
            super().set_scroll_position(0.0, 1.0)

    def set_scroll_pos(self, pos):
        """Scroll vertically to `pos`, from 0.0 (the start) to 1.0 (the
        end)."""
        self.set_scroll_position(0.0, check_scroll_pos(pos))


class TextSource(WidgetMixin, PGW.TextSource):
    """Ginga wrapper over the pgwidgets TextSource.  The pgwidgets side is
    Python-authoritative (its local text model works before the browser
    connects); this wrapper adds the Ginga TextSource API names that differ
    from pgwidgets (show_line_numbers, append_text, ...) and relays
    callbacks.  Most methods (get_text, insert_text, create_ref, tags,
    find, get_ref_*, ...) are inherited unchanged from PGW.TextSource."""

    def __init__(self, *args, **kwargs):
        WidgetMixin.__init__(self)
        # ginga uses a boolean (or 'char'/'word'/...) for wrap; pgwidgets
        # wants a mode string ('none'/'word'/'hard').
        if 'wrap' in kwargs:
            kwargs['wrap'] = self._wrap_mode(kwargs['wrap'])
        PGW.TextSource.__init__(self, *get_args(args), **kwargs)

        for name in ['tooltip', 'changed', 'cursor_moved', 'key-press',
                     'line-clicked']:
            self._enable_callback(name)

        # Relay the pgwidgets/model callbacks out through this wrapper.
        self.on('changed', lambda *a: self._make_callback('changed'))
        self.on('cursor_moved',
                lambda *a: self._make_callback('cursor_moved'))
        self.on('line_clicked',
                lambda lineno, *a: self._make_callback('line-clicked', lineno))
        self.on('tooltip', self._tt_cb)

    # -- Ginga TextSource API names that differ from pgwidgets --
    def append_text(self, text, autoscroll=True, tags=None):
        end = self.get_ref_end()
        self.insert_text(end, text, tags=tags)
        self.remove_ref(end)
        if autoscroll:
            self.scroll_to_end()

    # Batched formatting: the Qt widget coalesces format pushes inside a
    # batch; here changes are already shipped as messages, so these are
    # accepted for API parity and do nothing.
    def begin_batch(self):
        pass

    def end_batch(self):
        pass

    def batch_update(self):
        return contextlib.nullcontext(self)

    @staticmethod
    def _wrap_mode(kind):
        """Translate ginga's wrap value to a pgwidgets wrap mode."""
        if kind in ('none', 'word', 'hard'):
            return kind
        # bool (or anything truthy/falsey): False/none -> 'none', else 'word'
        return 'word' if kind else 'none'

    def set_wrap(self, kind):
        return PGW.TextSource.set_wrap(self, self._wrap_mode(kind))

    def set_limit(self, numlines):
        # matches the qt backend, which also does not cap the buffer here
        pass

    def set_font(self, font, size=10):
        if isinstance(font, dict):
            # <-- from get_font()
            family, size = font['family'], font['size']
        else:
            family = font if isinstance(font, str) else getattr(
                font, 'family', str(font))
        return PGW.TextSource.set_font(self, family, size)

    def set_scroll_pos(self, pos):
        """Scroll vertically to `pos`, from 0.0 (the start) to 1.0 (the
        end)."""
        self.set_scroll_position(0.0, check_scroll_pos(pos))

    def show_line_numbers(self, tf):
        return self.set_line_numbers(tf)

    def enable_line_icons(self, tf):
        return PGW.TextSource.set_icon_gutter(self, tf)

    def enable_tooltips(self, tf):
        return self.set_tooltips_enabled(tf)

    def _tt_cb(self, line_no, pos_in_line, text, x, y):
        # Mirror the qt backend: give the page a chance to supply a tooltip
        # string by appending to `res`; show it (or hide, when empty).
        res = []
        self._make_callback('tooltip', res, line_no, pos_in_line, text)
        self.show_tooltip(res[0] if len(res) > 0 else '', x, y)

    def set_icon_gutter(self, tf, pad_px=24):
        return PGW.TextSource.set_icon_gutter(self, tf)


class Label(WidgetMixin, PGW.Label):
    def __init__(self, *args, style='normal', **kwargs):
        WidgetMixin.__init__(self)
        # A 'clickable' label is interactive, so pgwidgets emits pointer
        # events ('click'/'dblclick'/...) on it.  Plain labels are not
        # interactive and only have base callbacks.
        interactive = kwargs.pop('interactive', style == 'clickable')
        PGW.Label.__init__(self, *get_args(args), interactive=interactive,
                           **kwargs)

        # Enable these unconditionally (mirroring the qt backend); for a
        # non-interactive label they simply never fire.
        for name in ['activated', 'released']:
            self._enable_callback(name)

        # Bridge pgwidgets pointer events to ours, but only for an
        # interactive label (a non-interactive one has no 'click').
        if interactive:
            self.on('click', self._cb_redirect_activated)
            self.on('pointer-up', self._cb_redirect_released)

    def _cb_redirect_activated(self, *args):
        self._make_callback('activated')

    def _cb_redirect_released(self, *args):
        self._make_callback('released')


class HSeparator(WidgetMixin, PGW.Separator):
    """A thin horizontal rule (like an HTML <hr>)."""
    def __init__(self, *args, **kwargs):
        WidgetMixin.__init__(self)
        PGW.Separator.__init__(self, *get_args(('horizontal',)), **kwargs)


class VSeparator(WidgetMixin, PGW.Separator):
    """A thin vertical rule."""
    def __init__(self, *args, **kwargs):
        WidgetMixin.__init__(self)
        PGW.Separator.__init__(self, *get_args(('vertical',)), **kwargs)


class Button(WidgetMixin, PGW.Button):

    # Class-level default hover colors.  Each button snapshots these at
    # construction, so bracketing UI creation with set_hover_color(bg, fg)
    # ... set_hover_color(None, None) gives just those buttons a hover
    # highlight.  Mirrors the qt/gtk backends.  See set_hover_color().
    _hover_bg = None
    _hover_fg = None

    def __init__(self, text=None, iconpath=None, iconsize=None, **kwargs):
        WidgetMixin.__init__(self)
        args = () if text is None else (text,)
        PGW.Button.__init__(self, *get_args(args), **kwargs)

        # icon given at construction (like the qt backend)
        if iconpath is not None:
            self.set_icon(iconpath, iconsize=iconsize)

        # apply the class-level hover default in effect when this button
        # was created (pgwidgets Button.set_hover installs the highlight)
        if Button._hover_bg is not None or Button._hover_fg is not None:
            self.set_hover(Button._hover_bg, Button._hover_fg)

    @classmethod
    def set_hover_color(cls, bg=None, fg=None):
        """Set the default hover background/foreground for buttons created
        *after* this call; pass ``(None, None)`` to clear it."""
        cls._hover_bg = bg
        cls._hover_fg = fg

    def set_icon(self, iconpath, iconsize=None):
        wd, ht = 24, 24
        if iconsize is not None:
            wd, ht = iconsize
        icon_uri = None
        if iconpath is not None:
            icon_uri = PgHelp.get_icon(iconpath, size=(wd, ht))
        super().set_icon(icon_uri, (wd, ht))


class ComboBox(WidgetMixin, PGW.ComboBox):
    def __init__(self, *args, **kwargs):
        WidgetMixin.__init__(self)
        PGW.ComboBox.__init__(self, *get_args(args), **kwargs)

        # remapping pgwidgets 'activated' to ours
        self.on('activated', self._cb_redirect)
        self._enable_callback('activated')

    def _cb_redirect(self, index, value):
        # our 'activated' callback only returns the index of the chosen thing
        self._make_callback('activated', index)

    def show_text(self, text):
        """Show the item `text`, as set_text() does (as in the other widget
        sets)."""
        # NOTE: pgwidgets' show_text() changes the browser only, so
        # get_text() and get_index() would go on giving the item shown
        # before (e.g. Operations then starting a plugin in the channel
        # shown before); set_text() keeps them
        self.set_text(text)

    def set_dropdown_limit(self, numitems):
        """Show at most `numitems` items at a time in the drop-down list,
        which scrolls to show the rest (0: no limit).  (Does nothing
        here: the list scrolls when it is over 200 pixels high.)"""
        pass


class SpinBox(WidgetMixin, PGW.SpinBox):
    def __init__(self, *args, dtype=int, **kwargs):
        WidgetMixin.__init__(self)
        _dtype = 'float' if dtype is float else 'int'
        PGW.SpinBox.__init__(self, *get_args(args), dtype=_dtype, **kwargs)

        # remapping 'activated' to 'value-changed'
        self.on('activated', self._cb_redirect)
        self._enable_callback('value-changed')

    def _cb_redirect(self, value):
        self._make_callback('value-changed', value)

    def set_limits(self, minval, maxval, incr_value=1):
        PGW.SpinBox.set_limits(self, minval, maxval, incr_value)


class Slider(WidgetMixin, PGW.Slider):
    def __init__(self, *args, dtype=int, **kwargs):
        WidgetMixin.__init__(self)
        _dtype = 'float' if dtype is float else 'int'
        # start at the minimum, as in the other widget sets
        kwargs.setdefault('value', kwargs.get('min', 0))
        PGW.Slider.__init__(self, *get_args(args), dtype=_dtype, **kwargs)

        # remapping 'activated' to 'value-changed'
        self.on('activated', self._cb_redirect)
        self._enable_callback('value-changed')

    def _cb_redirect(self, value):
        self._make_callback('value-changed', value)

    def set_limits(self, minval, maxval, incr_value=1):
        PGW.Slider.set_limits(self, minval, maxval, incr_value)


class Dial(WidgetMixin, PGW.Dial):
    """A knob to choose a number from a range.

    Parameters
    ----------
    dtype : type
        The type of the number: `int` or `float`

    wrap : bool
        The knob can be turned past the end of the range to the start

    track : bool
        Make the 'value-changed' callback while the knob is dragged, and not
        only when it is let go

    dial_value_pos : str
        Where to draw the value: 'none', 'top', 'knob' or 'bottom'

    marks : list or None
        The values to mark around the dial (see `set_marks()`)

    marks_only : bool
        If `True`, the dial only goes to the values in `marks`, and shows
        their labels.  The limits come from the marks, unless they are set.
    """

    def __init__(self, *args, dtype=float, dial_value_pos='knob', marks=None,
                 marks_only=False, **kwargs):
        WidgetMixin.__init__(self)
        self._dtype = dtype
        _dtype = 'float' if dtype is float else 'int'
        # start at the minimum, as in the other widget sets
        kwargs.setdefault('value', kwargs.get('min', 0))
        self._wrap = kwargs.get('wrap', False)
        self._marks_only = marks_only
        self._has_limits = 'min' in kwargs or 'max' in kwargs
        self._check_value_pos(dial_value_pos)
        if dial_value_pos != 'none':
            kwargs.setdefault('show_value', True)
            # NOTE: pgwidgets-js 0.5.3 can only show it at the bottom
            kwargs.setdefault('show_value_position',
                              dial_value_pos[0]
                              if hasattr(PGW.Dial, 'set_marks') else 'b')
        if marks_only:
            kwargs['marks_only'] = True
        PGW.Dial.__init__(self, *get_args(args), dtype=_dtype, **kwargs)
        if marks is not None:
            self.set_marks(marks)

        # remapping 'activated' to 'value-changed'
        self.on('activated', self._cb_redirect)
        self._enable_callback('value-changed')

    def _check_value_pos(self, pos):
        if pos not in VALUE_POSITIONS:
            raise ValueError("position '{}' should be one of {}".format(
                pos, VALUE_POSITIONS))

    def set_dial_value_pos(self, pos):
        """Set where to draw the value: 'none', 'top', 'knob' or 'bottom'."""
        self._check_value_pos(pos)
        self.set_value_position(pos)

    def set_marks(self, marks):
        """Mark values around the dial.

        Parameters
        ----------
        marks : list or None
            Values, or (value, label) tuples; `None` for plain ticks.  Those
            outside of the limits are not shown.
        """
        marks = parse_marks(marks)
        if self._marks_only and len(marks) > 0 and not self._has_limits:
            PGW.Dial.set_limits(self, *limits_for_marks(marks, self._wrap), 1)
        super().set_marks(marks)

    def _cb_redirect(self, value):
        self._make_callback('value-changed', self._dtype(value))

    def get_value(self):
        # NOTE: the browser sends e.g. 2.0 as 2
        return self._dtype(super().get_value())

    def set_limits(self, minval, maxval, incr_value=1):
        self._has_limits = True
        PGW.Dial.set_limits(self, minval, maxval, incr_value)

    def set_icon(self, iconpath, size=None):
        wd, ht = 24, 24
        if size is not None:
            wd, ht = size
        icon_uri = None
        if iconpath is not None:
            icon_uri = PgHelp.get_icon(iconpath, size=(wd, ht))
        super().set_icon(icon_uri, (wd, ht))


class ScrollBar(WidgetMixin, PGW.ScrollBar):
    def __init__(self, *args, **kwargs):
        WidgetMixin.__init__(self)
        PGW.ScrollBar.__init__(self, *get_args(args), **kwargs)

    def set_value(self, pct):
        self.set_scroll_percent(pct)

    def get_value(self):
        return self.get_scroll_percent()


class CheckBox(WidgetMixin, PGW.CheckBox):
    def __init__(self, *args, **kwargs):
        WidgetMixin.__init__(self)
        PGW.CheckBox.__init__(self, *get_args(args), **kwargs)


class ToggleButton(WidgetMixin, PGW.ToggleButton):
    def __init__(self, *args, **kwargs):
        WidgetMixin.__init__(self)
        PGW.ToggleButton.__init__(self, *get_args(args), **kwargs)


class RadioButton(WidgetMixin, PGW.RadioButton):
    def __init__(self, *args, **kwargs):
        WidgetMixin.__init__(self)
        PGW.RadioButton.__init__(self, *get_args(args), **kwargs)


class Image(WidgetMixin, PGW.Image):
    def __init__(self, native_image=None, style='normal', menu=None,
                 **kwargs):
        WidgetMixin.__init__(self)
        # As with a Label, only an interactive image gets pointer events
        interactive = kwargs.pop('interactive', (style == 'clickable' or
                                                 menu is not None))
        PGW.Image.__init__(self, *get_args(()), interactive=interactive,
                           **kwargs)

        self._enable_callback('activated')
        self.menu = menu
        if interactive:
            self.on('click', self._cb_redirect_activated)
        if menu is not None:
            self.on('contextmenu', self._cb_context_menu)

        if native_image is not None:
            self.set_image(native_image)

    def _cb_redirect_activated(self, *args):
        self._make_callback('activated')

    def _cb_context_menu(self, event):
        self.menu.popup(event['viewport_x'], event['viewport_y'])

    def load_file(self, path, format=None):
        # NOTE: `format` is accepted for parity; the browser finds it out
        # Build a ``data:`` URI from the file's bytes and hand it to the
        # browser <img>.  SVG is kept scalable; raster formats keep their
        # native resolution.  (There is no ``to_data_uri`` method -- this
        # used to reference one that never existed.)
        ext = os.path.splitext(path)[1].lower().lstrip('.')
        imgtype = 'svg+xml' if ext == 'svg' else (ext or 'png')
        with open(path, 'rb') as in_f:
            data_uri = PgHelp.get_image_src_from_buffer(in_f.read(),
                                                        imgtype=imgtype)
        self.set_image(data_uri)


class ProgressBar(WidgetMixin, PGW.ProgressBar):
    def __init__(self, *args, **kwargs):
        WidgetMixin.__init__(self)
        PGW.ProgressBar.__init__(self, *get_args(args), **kwargs)


class StatusBar(WidgetMixin, PGW.StatusBar):
    def __init__(self, *args, **kwargs):
        WidgetMixin.__init__(self)
        PGW.StatusBar.__init__(self, *get_args(args), **kwargs)

    def clear_message(self):
        super().clear()


# Recognised values for the ``widget`` field of a column
# descriptor — kept in sync with the same constant in the qtw /
# gtk3w / gtk4w wrappers.
_CELL_WIDGETS = ('checkbox', 'combobox', 'progress', 'button')


def _treedata_to_plain(obj):
    """Recursively convert a tree/row data structure into plain JSON-/JS-
    serializable Python types for transport to the browser.

    Ginga plugins commonly build tree rows out of ``Bunch`` (and use
    ``Bunch.caselessDict`` for the tree itself), occasionally stash a
    ``set`` in a row, and frequently store numpy scalars/arrays (e.g. a
    value computed from image data) -- none of which serialize.  Convert
    Bunch/caselessDict -> dict, set -> list, and numpy scalars/0-d arrays
    -> Python scalars (numpy arrays -> list) so the pg backend can ship
    them.  Without the numpy coercion such a value would cross to the
    browser as an opaque object and a TreeView would mistake it for a
    nested child row.  The caller's original structure is left untouched
    (a copy is returned).
    """
    if isinstance(obj, dict):
        return {k: _treedata_to_plain(v) for k, v in obj.items()}
    # Bunch and caselessDict are the usual ones, but anything mapping-
    # like can appear in one of these trees (catalog.Star, for one)
    if treehelper.is_mapping(obj):
        return {k: _treedata_to_plain(obj[k]) for k in obj.keys()}
    if isinstance(obj, (set, frozenset)):
        return [_treedata_to_plain(v) for v in obj]
    if isinstance(obj, (list, tuple)):
        return [_treedata_to_plain(v) for v in obj]
    # numpy scalars / 0-d arrays -> Python scalar; larger numpy arrays ->
    # list (duck-typed, mirroring the websocket JsonEncoder, so no hard
    # numpy dependency here).
    item = getattr(obj, 'item', None)
    if callable(item):
        try:
            return item()
        except (TypeError, ValueError):
            pass
    tolist = getattr(obj, 'tolist', None)
    if callable(tolist):
        try:
            return _treedata_to_plain(tolist())
        except (TypeError, ValueError):
            pass
    return obj


def _treedata_to_bunch(obj):
    """Recursively wrap the dicts returned from the browser back into
    ``Bunch`` objects, so the pg TreeView honors the same "Bunch in, Bunch
    out" contract as the qt/gtk backends -- i.e. callers can read results
    with either attribute (``row.NAME``) or item (``row['NAME']``) syntax.
    """
    if isinstance(obj, dict):
        return Bunch.Bunch({k: _treedata_to_bunch(v) for k, v in obj.items()})
    if isinstance(obj, (list, tuple)):
        return [_treedata_to_bunch(v) for v in obj]
    return obj


class TreeView(WidgetMixin, PGW.TreeView):
    """Hierarchical tree/table view.

    Callback signatures emitted here:

    * ``activated(tree, subtree)``
    * ``selected(tree, subtree)``
    * ``expanded(tree, path)`` / ``collapsed(tree, path)``
    * ``changed(tree)``
    * ``cell_edited(tree, path, col_key, old_value, new_value)``
    * ``cell_action(tree, row_dict, col_key)``
    * ``cell_selected(tree, list_of_cell_dicts)``
    * ``sorted(tree, col_key, ascending)``
    * ``scrolled(tree, h_pct, v_pct)``
    * ``copy(tree, tsv)`` / ``cut(tree, tsv)`` / ``paste(tree, tsv)``

    ``path`` is a list of the tree's own string keys, so unlike the
    flat :class:`TableView` -- whose paths are integer row indices --
    nothing needs translating at this boundary.
    """

    def __init__(self, *args, auto_expand=False, sortable=False,
                 selection='single', use_alt_row_color=False,
                 dragable=False, cell_cursor=False):
        WidgetMixin.__init__(self)

        # ``cell_cursor`` turns on spreadsheet-style keyboard navigation
        # and editing (pg backend only): worth enabling on a tree that
        # has editable columns, since dblclick is otherwise the only way
        # to start an edit.
        PGW.TreeView.__init__(self, *get_args(args),
                              selection_mode=selection, sortable=sortable,
                              alternate_row_colors=use_alt_row_color,
                              cell_cursor=cell_cursor)
        self.levels = 1
        self.datakeys = []
        # Presence of this attribute marks a backend that accepts full
        # column descriptors (dicts) as well as the portable tuples.
        self.col_specs = []

        # remapping 'collapsed'
        self.on('collapsed', self._cb_redirect_collapsed)
        self._enable_callback('collapsed')
        self.on('expanded', self._cb_redirect_expanded)
        self._enable_callback('expanded')
        self.on('selected', self._cb_redirect_selected)
        self._enable_callback('selected')
        self.on('activated', self._cb_redirect_activated)
        self._enable_callback('activated')
        # Cell-level callbacks.  These were previously left unwired, so
        # ``add_callback`` fell through to the raw pgwidgets registration;
        # redirecting them here puts them on the same footing as the rest
        # (and as the TableView wrapper's).  The signatures are unchanged
        # by the wrapping -- a tree's paths are already key lists.
        self.on('cell_edited', self._cb_redirect_cell_edited)
        self._enable_callback('cell_edited')
        self.on('cell_action', self._cb_redirect_cell_action)
        self._enable_callback('cell_action')
        self.on('cell_selected', self._cb_redirect_cell_selected)
        self._enable_callback('cell_selected')
        self.on('sorted', self._cb_redirect_sorted)
        self._enable_callback('sorted')
        self.on('scrolled', self._cb_redirect_scrolled)
        self._enable_callback('scrolled')
        for name in ('copy', 'cut', 'paste'):
            self.on(name, self._cb_redirect_clipboard, name)
            self._enable_callback(name)

    def _cb_redirect_collapsed(self, node_vals, path):
        self._make_callback('collapsed', path)

    def _cb_redirect_expanded(self, node_vals, path):
        self._make_callback('expanded', path)

    def _cb_redirect_selected(self, sel_lst):
        subtree = _treedata_to_bunch(super().get_subtree(status='selected'))
        self._make_callback('selected', subtree)

    def _cb_redirect_activated(self, node_vals, path, col_key=None):
        # pgwidgets-js sends ``col_key`` as a 3rd arg on newer
        # builds; older builds send only two.  TreeView's
        # public ``activated`` signature stays ``(widget, subtree)``,
        # so col_key is accepted but not surfaced here.
        subtree = _treedata_to_bunch(super().get_subtree(status=path))
        self._make_callback('activated', subtree)

    def _cb_redirect_cell_edited(self, path, col_key, old_value, new_value):
        self._make_callback('cell_edited', path, col_key,
                            old_value, new_value)

    def _cb_redirect_cell_action(self, path, row_values, col_key):
        """JS fires ``cell_action(path, row_values, col_key)`` when the
        user clicks a button-shaped widget cell.  A tree names the
        clicked row by its path, as the qt and gtk trees do, so the
        values are dropped here -- the table subclass keeps them
        instead."""
        self._make_callback('cell_action', path, col_key)

    def _cb_redirect_cell_selected(self, cells):
        # each cell is ``{path, col_key, value}``; a tree's paths need
        # no conversion, so pass them straight through
        self._make_callback('cell_selected', cells)

    def _cb_redirect_sorted(self, col_key, ascending):
        self._make_callback('sorted', col_key, ascending)

    def _cb_redirect_scrolled(self, h_pct, v_pct):
        self._make_callback('scrolled', h_pct, v_pct)

    def _cb_redirect_clipboard(self, tsv, name):
        self._make_callback(name, tsv)

    def set_column_widths(self, lwidths):
        """Set the column widths positionally, as the qt and gtk trees
        take them; pgwidgets names a column by its key."""
        for i, width in enumerate(lwidths):
            if width is None or i >= len(self.datakeys):
                continue
            self.set_column_width(self.datakeys[i], width)

    def sort_on_column(self, i):
        """Sort by column index, ascending (the qt/gtk spelling of
        ``sort_by_column``, which names the column by key)."""
        if 0 <= i < len(self.datakeys):
            self.sort_by_column(self.datakeys[i], True)

    def set_path_background(self, path, bgcolor, alpha=1.0):
        """Fill one row's background.  Kept for the qt/gtk spelling;
        ``set_row_color`` is the portable form and takes a foreground
        too.  ``alpha`` is accepted but unused, as it is there."""
        self.set_row_color(path, bg=bgcolor)

    def setup_table(self, columns, levels, leaf_key):
        """Define the columns and the depth of the tree.

        ``columns`` is a sequence of either ``(label, key)`` /
        ``(label, key, type)`` tuples -- the portable form the qt/gtk
        backends also accept -- or full descriptor dicts, which pass
        through to pgwidgets untouched so that ``editable``, ``widget``,
        ``choices``, ``sortable``, ``halign``, ``colwidth`` and friends
        can be set without a second ``set_columns()`` call.

        ``sortable: False`` takes a column out of the header-click
        sort on an otherwise sortable tree -- see
        ``treehelper.column_is_sortable``.
        """
        self.levels = levels

        # create the column headers
        col_defs = []
        # columns specifies a mapping
        for i, col in enumerate(columns):
            if isinstance(col, dict):
                col_def = dict(col)
                key = (col_def.get('key') or col_def.get('label') or
                       f'col{i}')
                col_def['key'] = key
                col_def.setdefault('label', key)
                if col_def.get('type', None) in (None, 'str'):
                    col_def['type'] = ('icon' if key == 'icon'
                                       else 'string')
                col_defs.append(col_def)
                continue

            col_def = dict(label=col[0], key=col[1])
            if len(col) > 2:
                col_def['type'] = 'string' if col[2] == 'str' else col[2]
            else:
                # detect an icon column by its data *key* (col[1]), matching
                # the qt/gtk convention -- not the column label (col[0]).
                col_def['type'] = 'icon' if col[1] == 'icon' else 'string'
            col_defs.append(col_def)
        self.datakeys = [col_def['key'] for col_def in col_defs]
        self.col_specs = col_defs
        self.leaf_key = leaf_key

        try:
            super().set_columns(col_defs)
        except Exception as e:
            self.logger.error(f"error setting columns: {e}")

    def set_cell_padding(self, px):
        # convenience matching the desktop backends: set both the row
        # (vertical) and column (horizontal) cell spacing.  The
        # set_row_spacing/set_column_spacing primitives are inherited
        # from the underlying pgwidgets TreeView.
        self.set_row_spacing(px)
        self.set_column_spacing(px)

    def set_header_font(self, font, size=10):
        """Set the column-header font.  Headers are non-bold by default;
        pass a bold font to embolden them.  Accepts a font spec string, a
        ``font_asst.Font``, or a CSS-style dict (family/size/weight/style)."""
        font_info = font
        if isinstance(font_info, (str, font_asst.Font)):
            font_info = PgHelp.get_font(font_info, size)
        family = font_info.get('family', 'sans-serif')
        pts = font_info.get('size', size)
        weight = font_info.get('weight', 'normal')
        style = font_info.get('style', 'normal')
        super().set_header_font(family, pts, weight, style)

    def set_tree(self, tree_dict):
        super().set_tree(_treedata_to_plain(tree_dict))

    def add_tree(self, tree_dict, expand_new=False, parent=None):
        """Merge `tree_dict` into the tree under `parent`.

        `parent` is a path (list of keys) naming the node to merge
        under; None (the default) merges at the root.  Keys that
        already exist there are replaced subtree-deep.
        """
        super().add_tree(_treedata_to_plain(tree_dict), parent)

    def update_tree(self, tree_dict, expand_new=False):
        super().update_tree(_treedata_to_plain(tree_dict))

    def delete_tree(self, tree_dict, prune_empty=True):
        """Delete the nodes named by `tree_dict` from the TreeView.

        See the qt/gtk backends for the semantics.  The deletion, prune
        and selection preservation are all performed by the pgwidgets JS
        TreeView.
        """
        super().delete_tree(_treedata_to_plain(tree_dict), prune_empty)

    def expand_all(self, tf):
        if tf:
            super().expand_all()
        else:
            super().collapse_all()

    def highlight_path(self, path, onoff, font_color='green'):
        # TODO?
        super().select_path(path, onoff)

    def get_children(self, status='all'):
        return _treedata_to_bunch(super().get_subtree(status=status))

    def get_expanded(self):
        """Returns a list of paths of all the expanded nodes."""
        return super().get_expanded()

    def get_collapsed(self):
        """Returns a list of paths of all the collapsed nodes."""
        return super().get_collapsed()

    def get_selected(self):
        return _treedata_to_bunch(super().get_subtree(status='selected'))

    def get_selected_paths(self):
        return super().get_selected()

    # NOTE: these five only restate the portable signature -- `state`
    # defaults to True, as it does in the qtw TreeView, so that
    # `select_path(path)` selects.  Without them the call falls through to
    # the pgwidgets proxy, which forwards just the arguments it was given;
    # the browser side then sees an undefined `state` and the call does
    # nothing at all.  (The TableView wrapper below has always spelled
    # them out for the same reason.)

    def select_path(self, path, state=True):
        super().select_path(path, state)

    def select_paths(self, paths, state=True):
        super().select_paths(paths, state)

    def select_all(self, state=True):
        super().select_all(state)

    def select_cell(self, path, col_key, state=True):
        super().select_cell(path, col_key, state)

    def select_cells(self, cells, state=True):
        super().select_cells(cells, state)


class TableView(WidgetMixin, PGW.TableView):
    """Flat tabular view, API-compatible with the qtw TableView.

    Thin wrapper over :class:`pgwidgets.PGW.TableView` (which is in
    turn a flat-display subclass of the underlying TreeView) that
    normalises the constructor signature and callback shapes so a
    single piece of caller code works under either pgw or qtw.

    Constructor signature, callbacks, and method names mirror
    ``ginga.qtw.Widgets.TableView`` — see that class's docstring
    for the full API.  Callback signatures emitted here:

    * ``activated(table, row_dict, path, col_key)``
    * ``selected(table, list_of_row_dicts)``
    * ``sorted(table, col_key, ascending)``
    * ``cell_edited(table, path, col_key, old_value, new_value)``
    * ``scrolled(table, h_pct, v_pct)``

    ``path`` is ``[row_index]`` (a length-1 list) for a flat
    table, matching the qtw side.  ``col_key`` on ``activated``
    reflects the clicked cell's column key on a row dblclick, or
    ``None`` when activation came from the Enter key (no specific
    column) — matching qtw/gtk behaviour.
    """

    def __init__(self, *args, columns=None, show_header=True,
                 selection_mode='single', alternate_row_colors=False,
                 show_grid=False, show_row_numbers=False,
                 sortable=False, allow_text_selection=False,
                 dragable=False):
        WidgetMixin.__init__(self)

        # Build the underlying PGW.TableView with the options it
        # understands.  ``dragable`` has no equivalent on the pgw
        # side today; accepted for signature parity and ignored.
        pgw_kwargs = dict(
            show_header=show_header,
            selection_mode=selection_mode,
            alternate_row_colors=alternate_row_colors,
            show_grid=show_grid,
            show_row_numbers=show_row_numbers,
            sortable=sortable,
            allow_text_selection=allow_text_selection,
        )
        if columns is not None:
            pgw_kwargs['columns'] = self._normalise_columns(columns)
        PGW.TableView.__init__(self, *get_args(args), **pgw_kwargs)

        # Stash for callback redirects (path → row_dict lookup).
        self._user_columns = list(pgw_kwargs.get('columns', []) or [])
        # Shadow copy of row data so get_rows / get_row can answer
        # without a round-trip to the JS side (mirrors what the qtw
        # wrapper does by reading from QTreeWidget items).  Kept in
        # sync by the data-mutating method overrides below.
        self._rows = []
        # Parallel mirror of the JS-side row keys, in visible order.
        # After ``set_rows`` these are ``['row0', 'row1', ...]``;
        # ``insert_row`` / ``delete_row`` keep them in lockstep with
        # JS's auto-keying algorithm so ``_to_pgw_path`` /
        # ``_from_pgw_path`` can translate between integer visible
        # positions and JS row keys after arbitrary mutations.
        self._row_keys = []

        # Wire callback redirects so a single handler signature
        # works regardless of widget set.
        self.on('selected', self._cb_redirect_selected)
        self._enable_callback('selected')
        self.on('activated', self._cb_redirect_activated)
        self._enable_callback('activated')
        self.on('sorted', self._cb_redirect_sorted)
        self._enable_callback('sorted')
        self.on('cell_edited', self._cb_redirect_cell_edited)
        self._enable_callback('cell_edited')
        self.on('scrolled', self._cb_redirect_scrolled)
        self._enable_callback('scrolled')
        # Cell-selection + clipboard callbacks (cell modes).
        self.on('cell_selected', self._cb_redirect_cell_selected)
        self._enable_callback('cell_selected')
        # Action-shaped widget cells (currently: button) fire
        # cell_action(table, row_dict, col_key) on click.
        self.on('cell_action', self._cb_redirect_cell_action)
        self._enable_callback('cell_action')
        for name in ('copy', 'cut', 'paste'):
            self.on(name, self._cb_redirect_clipboard, name)
            self._enable_callback(name)

    # ----- column descriptor normalisation -------------------

    @staticmethod
    def _normalise_columns(columns):
        """Accept dicts, tuples, or strings (same forms as the qtw
        wrapper) and return a list of dicts the underlying
        pgwidgets-js TableView understands.

        Optional dict keys: ``halign``, ``editable``, ``sortable``,
        ``widget`` (one of ``_CELL_WIDGETS`` or None) and
        widget-specific extras: ``choices``, ``min``, ``max``,
        ``text``.
        """
        out = []
        for i, col in enumerate(columns):
            if isinstance(col, dict):
                key = col.get('key') or col.get('label') or f'col{i}'
                widget = col.get('widget')
                if widget is not None and widget not in _CELL_WIDGETS:
                    raise ValueError(
                        f"unknown column widget {widget!r} "
                        f"(expected one of {_CELL_WIDGETS})")
                d = {
                    'label': col.get('label', key),
                    'key': key,
                    'type': col.get('type', 'string'),
                }
                if 'halign' in col:
                    d['halign'] = col['halign']
                if 'editable' in col:
                    d['editable'] = bool(col['editable'])
                if 'sortable' in col:
                    # False takes the column out of the header-click
                    # sort; see treehelper.column_is_sortable
                    d['sortable'] = bool(col['sortable'])
                if 'colwidth' in col:
                    d['colwidth'] = col['colwidth']
                if widget is not None:
                    d['widget'] = widget
                    if 'choices' in col:
                        d['choices'] = list(col['choices'])
                    for opt in ('min', 'max', 'text',
                                'enabled_key', 'visible_key'):
                        if opt in col:
                            d[opt] = col[opt]
            elif isinstance(col, (tuple, list)):
                label = col[0]
                key = col[1] if len(col) > 1 else label
                dtype = col[2] if len(col) > 2 else 'string'
                d = {'label': label, 'key': key, 'type': dtype}
            elif isinstance(col, str):
                d = {'label': col, 'key': col, 'type': 'string'}
            else:
                raise ValueError(
                    f"unrecognised column descriptor: {col!r}")
            out.append(d)
        return out

    # ----- column / row API (delegated, with normalisation) --

    def set_columns(self, columns):
        norm = self._normalise_columns(columns)
        self._user_columns = norm
        super().set_columns(norm)

    def append_column(self, column):
        norm, = self._normalise_columns([column])
        self._user_columns.append(norm)
        super().append_column(norm)

    def insert_column(self, idx, column):
        norm, = self._normalise_columns([column])
        self._user_columns.insert(idx, norm)
        super().insert_column(idx, norm)

    def delete_column(self, idx):
        if 0 <= idx < len(self._user_columns):
            del self._user_columns[idx]
        super().delete_column(idx)

    # ----- row data (mutators shadow _rows for get_rows) -----

    def _col_keys(self):
        return [c['key'] for c in self._user_columns]

    def _normalise_row(self, row):
        if isinstance(row, dict):
            return dict(row)
        # any sequence of values, e.g. a numpy array (PixTable), but not
        # a string
        if (hasattr(row, '__len__') and hasattr(row, '__getitem__') and
                not isinstance(row, (str, bytes))):
            return dict(zip(self._col_keys(), row))
        raise ValueError(
            f"row must be a dict or sequence, got {type(row).__name__}")

    def _next_row_key(self):
        """Compute the next free ``rowN`` key, matching JS's
        auto-keying algorithm: start at the current row count and
        walk forward past any collisions.  Must be called *before*
        appending the new row to ``_row_keys``."""
        used = set(self._row_keys)
        i = len(self._row_keys)
        while f'row{i}' in used:
            i += 1
        return f'row{i}'

    def set_rows(self, rows):
        self._rows = [self._normalise_row(r) for r in rows]
        self._row_keys = [f'row{i}' for i in range(len(self._rows))]
        super().set_rows(rows)

    def set_data(self, data):
        """Replace all rows.  Accepts the same row forms as :meth:`set_rows`,
        or a numpy array: a structured/record array becomes dict rows (keyed
        by field name), a 2-D array becomes positional rows."""
        from ginga.util import tablehelper
        if tablehelper.is_ndarray(data):
            data = tablehelper.rows_from_ndarray(data)
        self._rows = [self._normalise_row(r) for r in data]
        self._row_keys = [f'row{i}' for i in range(len(self._rows))]
        super().set_data(data)

    def set_table(self, table):
        """Populate the table from an astropy Table or pandas DataFrame:
        derive the columns from the table (name -> key/label, dtype -> type),
        then load its contents as rows."""
        from ginga.util import tablehelper
        self.set_columns(tablehelper.columns_from_table(table))
        self.set_rows(tablehelper.rows_from_table(table))

    def set_cell_padding(self, px):
        # convenience matching the desktop backends: set both the row
        # (vertical) and column (horizontal) cell spacing.  The
        # set_row_spacing/set_column_spacing primitives are inherited
        # from the underlying pgwidgets TableView (a TreeView subclass).
        self.set_row_spacing(px)
        self.set_column_spacing(px)

    def set_header_font(self, font, size=10):
        """Set the column-header font.  Headers are non-bold by default;
        pass a bold font to embolden them.  Accepts a font spec string, a
        ``font_asst.Font``, or a CSS-style dict (family/size/weight/style)."""
        font_info = font
        if isinstance(font_info, (str, font_asst.Font)):
            font_info = PgHelp.get_font(font_info, size)
        family = font_info.get('family', 'sans-serif')
        pts = font_info.get('size', size)
        weight = font_info.get('weight', 'normal')
        style = font_info.get('style', 'normal')
        super().set_header_font(family, pts, weight, style)

    def append_row(self, row):
        key = self._next_row_key()
        self._rows.append(self._normalise_row(row))
        self._row_keys.append(key)
        super().append_row(row)

    def insert_row(self, idx, row):
        key = self._next_row_key()
        self._rows.insert(idx, self._normalise_row(row))
        self._row_keys.insert(idx, key)
        super().insert_row(idx, row)

    def delete_row(self, idx):
        if 0 <= idx < len(self._rows):
            del self._rows[idx]
            del self._row_keys[idx]
        super().delete_row(idx)

    def set_cell(self, row, col, value):
        if 0 <= row < len(self._rows):
            if isinstance(col, int):
                if 0 <= col < len(self._user_columns):
                    self._rows[row][self._user_columns[col]['key']] = value
            else:
                self._rows[row][col] = value
        super().set_cell(row, col, value)

    def clear(self):
        self._rows = []
        self._row_keys = []
        super().clear()

    def get_rows(self):
        """Return all rows as a list of dicts.  Mirrors the qtw
        wrapper's method so the same caller code works either way."""
        return [dict(r) for r in self._rows]

    def get_row(self, idx):
        if not (0 <= idx < len(self._rows)):
            raise IndexError(f"row index {idx} out of range")
        return dict(self._rows[idx])

    def set_column_editable(self, col, tf):
        """Mark a column as editable.

        ``col`` may be either an integer user-space column index
        (matching qtw/gtk) or a string column key (matching the
        native pgwidgets-js API).  We accept both so the same
        caller code works under any backend.
        """
        if isinstance(col, int):
            if not (0 <= col < len(self._user_columns)):
                return
            col_key = self._user_columns[col]['key']
        else:
            col_key = col
        # Keep the local _user_columns descriptor in sync so a
        # later set_columns() round-trip preserves the flag.
        for c in self._user_columns:
            if c['key'] == col_key:
                c['editable'] = bool(tf)
                break
        super().set_column_editable(col_key, bool(tf))

    # get_row_count, get_column_count, select_*, sort_by_column,
    # scroll_*, set_show_grid, set_show_row_numbers, set_sortable,
    # set_column_editable, set_column_width,
    # set_optimal_column_widths, set_scroll_position, and
    # get_scroll_position are all inherited from PGW.TableView
    # unchanged.

    # ----- selection conversion ------------------------------

    # ---- path normalisation ---------------------------------
    #
    # pgwidgets-js's TableView.set_data tags each row internally
    # with a string key ``"row0"``, ``"row1"``, ..., and surfaces
    # paths as ``["row0"]`` style lists.  The qtw wrapper, in
    # contrast, uses bare integer row indices (``[0]``, ``[1]``).
    # We convert at the boundary so portable caller code can use
    # integer paths uniformly under either widget set.

    def _to_pgw_path(self, path):
        """Convert a wrapper-style integer-index path (``[2]``) to
        a JS-side key path (``["row5"]``).  Uses our ``_row_keys``
        mirror — naïvely formatting ``'row{N}'`` would be wrong
        after any insert/delete, since JS auto-keys past collisions
        rather than reusing position numbers."""
        # tolerate a bare row index (``2``) in place of a path (``[2]``),
        # matching the qtw wrapper's _resolve_to_row_index
        if isinstance(path, int):
            path = [path]
        out = []
        for i, k in enumerate(path):
            if i == 0 and isinstance(k, int):
                if 0 <= k < len(self._row_keys):
                    out.append(self._row_keys[k])
                else:
                    out.append(f'row{k}')  # best-effort fallback
            elif isinstance(k, int):
                out.append(f'row{k}')
            else:
                out.append(k)
        return out

    def _from_pgw_path(self, path):
        """Inverse of ``_to_pgw_path``: convert ``["row5"]`` to
        ``[2]`` by looking the key up in our mirror.  Falls back
        to ``int(key[3:])`` only when the key isn't tracked — that
        preserves behaviour for paths from a tree we never set
        through ``set_rows`` (rare; mostly defensive)."""
        out = []
        for i, k in enumerate(path or ()):
            if i == 0 and isinstance(k, str):
                if k in self._row_keys:
                    out.append(self._row_keys.index(k))
                    continue
                if k.startswith('row'):
                    try:
                        out.append(int(k[3:]))
                        continue
                    except ValueError:
                        pass
            out.append(k)
        return out

    def get_selected(self):
        """Return selected rows as a list of dicts.

        The underlying ``PGW.TableView.get_selected`` returns a
        list of ``{path, values}`` records; we project to just the
        row dicts for parity with the qtw wrapper.
        """
        raw = super().get_selected()
        out = []
        for entry in raw or []:
            if isinstance(entry, dict) and 'values' in entry:
                out.append(entry['values'])
            else:
                out.append(entry)
        return out

    def get_selected_paths(self):
        """Return rows containing the current selection as a list
        of ``[row_index]`` paths.  Works for both row-mode and
        cell-mode selections — in cell mode the underlying row-
        level selection is empty, so we fall back to deriving row
        indices from the union of selected cells (matching what
        the qtw side returns from ``selectedItems()``)."""
        raw = super().get_selected()
        out = [self._from_pgw_path(entry['path'])
               for entry in (raw or [])
               if isinstance(entry, dict) and 'path' in entry]
        if out:
            return out
        # Cell-mode fallback: derive unique row paths from the
        # cell selection.
        seen = set()
        for c in self.get_selected_cells():
            path = c.get('path')
            if not path:
                continue
            key = tuple(path)
            if key in seen:
                continue
            seen.add(key)
            out.append(list(path))
        out.sort()
        return out

    def select_path(self, path, state=True):
        super().select_path(self._to_pgw_path(path), state)

    def select_paths(self, paths, state=True):
        super().select_paths([self._to_pgw_path(p) for p in paths],
                             state)

    def scroll_to_path(self, path):
        super().scroll_to_path(self._to_pgw_path(path))

    # ----- callback redirects --------------------------------

    def _cb_redirect_selected(self, sel_lst):
        # PGW emits the raw [{path, values}, ...] list; the
        # wrapper's get_selected projects to row dicts.
        self._make_callback('selected', self.get_selected())

    def _cb_redirect_activated(self, values, path, col_key=None):
        # PGW signature: (values_dict, path, col_key).  Re-emit as
        # (row_dict, path, col_key) so it matches qtw/gtk, with path
        # normalised to integer row indices.  ``col_key`` defaults
        # to None for older pgwidgets-js builds that don't yet send
        # the clicked column, and is also None when activation came
        # from the Enter key rather than a cell dblclick.
        self._make_callback('activated', values,
                            self._from_pgw_path(path), col_key)

    def _cb_redirect_sorted(self, col_key, ascending):
        self._make_callback('sorted', col_key, ascending)

    def _cb_redirect_cell_edited(self, path, col_key,
                                 old_value, new_value):
        self._make_callback('cell_edited',
                            self._from_pgw_path(path), col_key,
                            old_value, new_value)

    def _cb_redirect_scrolled(self, h_pct, v_pct):
        self._make_callback('scrolled', h_pct, v_pct)

    def _cb_redirect_cell_action(self, path, row_values, col_key):
        """JS fires ``cell_action(path, row_values, col_key)`` when the
        user clicks a button-shaped widget cell.  A table names the
        clicked row by its values, as the qt and gtk tables do, so the
        path is dropped here -- the tree base class keeps it instead.
        """
        self._make_callback('cell_action', dict(row_values or {}), col_key)

    def _cb_redirect_cell_selected(self, cells):
        # JS sends ``[{path, col_key, value}, ...]`` with pgw-style
        # paths.  Normalise paths to integer row indices to match
        # the qtw side.
        out = []
        for c in (cells or []):
            if isinstance(c, dict):
                d = dict(c)
                if 'path' in d:
                    d['path'] = self._from_pgw_path(d['path'])
                out.append(d)
        self._make_callback('cell_selected', out)

    def _cb_redirect_clipboard(self, tsv, name):
        # ``copy``/``cut``/``paste`` carry the TSV (or pasted text)
        # exactly as the JS produced it.  Re-emit unchanged.
        self._make_callback(name, tsv)

    # ----- cell-selection API (matches the qtw wrapper) -------

    def get_selected_cells(self):
        """Return ``[{path, col_key, value}, ...]`` for the current
        cell selection, with paths normalised to integer row
        indices."""
        raw = super().get_selected_cells()
        out = []
        for c in (raw or []):
            if isinstance(c, dict):
                d = dict(c)
                if 'path' in d:
                    d['path'] = self._from_pgw_path(d['path'])
                out.append(d)
        return out

    def select_cell(self, path, col_key, state=True):
        super().select_cell(self._to_pgw_path(path), col_key, bool(state))

    def select_cells(self, cells, state=True):
        converted = []
        for c in (cells or []):
            converted.append({
                'path': self._to_pgw_path(c.get('path', [])),
                'col_key': c.get('col_key'),
            })
        super().select_cells(converted, bool(state))

    def clear_cell_selection(self):
        super().clear_cell_selection()

    # ``copy_selection`` / ``cut_selection`` / ``paste_selection``
    # are exposed by pgwidgets-js as auto-dispatched action methods
    # (see ``pgwidgets_js/defs.py``).  pgwidgets-python's class
    # factory generates the matching Python methods automatically,
    # so the inherited ones forward the call into the browser and
    # fire the ``copy`` / ``cut`` / ``paste`` callbacks once the
    # JS-side clipboard work completes.  No wrapper override
    # needed.

    # ----- per-cell / row / column / table colour overrides --
    #
    # ``set_column_color`` / ``set_table_color`` / ``clear_column_color``
    # / ``clear_all_colors`` don't need path translation and so are
    # auto-generated from defs.py without further help here.  The
    # path-taking methods need our integer-index ↔ pgw-row-key
    # boundary conversion.

    def set_colors(self, spec):
        """Apply many colour overrides in one call (one round-trip, one
        re-render).  See the pgwidgets TreeView.set_colors docs for the
        spec shape; the ``path`` of each cell/row entry takes the same
        integer row indices as the single-cell calls here."""
        if isinstance(spec, dict):
            spec = dict(spec)
            for key in ('cells', 'rows'):
                entries = spec.get(key)
                if entries:
                    spec[key] = [dict(e, path=self._to_pgw_path(
                        e.get('path', []))) for e in entries]
        super().set_colors(spec)

    def set_cell_color(self, path, col_key, fg=None, bg=None, bold=None):
        super().set_cell_color(self._to_pgw_path(path), col_key,
                               fg=fg, bg=bg, bold=bold)

    def set_row_color(self, path, fg=None, bg=None, bold=None):
        super().set_row_color(self._to_pgw_path(path),
                              fg=fg, bg=bg, bold=bold)

    def clear_cell_color(self, path, col_key):
        super().clear_cell_color(self._to_pgw_path(path), col_key)

    def clear_row_color(self, path):
        super().clear_row_color(self._to_pgw_path(path))


class Canvas(WidgetMixin, PGW.Canvas):
    def __init__(self, *args, **kwargs):
        WidgetMixin.__init__(self)
        PGW.Canvas.__init__(self, *get_args(args), **kwargs)


class Box(BoxMixin, PGW.Box):
    def __init__(self, *args, **kwargs):
        BoxMixin.__init__(self)
        PGW.Box.__init__(self, *get_args(args), **kwargs)


class HBox(BoxMixin, PGW.HBox):
    def __init__(self, *args, **kwargs):
        BoxMixin.__init__(self)
        PGW.HBox.__init__(self, *get_args(args), **kwargs)


class VBox(BoxMixin, PGW.VBox):
    def __init__(self, *args, **kwargs):
        BoxMixin.__init__(self)
        PGW.VBox.__init__(self, *get_args(args), **kwargs)


class ButtonBox(BoxMixin, PGW.ButtonBox):
    def __init__(self, *args, **kwargs):
        BoxMixin.__init__(self)
        PGW.ButtonBox.__init__(self, *get_args(args), **kwargs)


class FixedLayout(ContainerWidgetMixin, PGW.FixedLayout):
    def __init__(self, *args, **kwargs):
        ContainerWidgetMixin.__init__(self)
        PGW.FixedLayout.__init__(self, *get_args(args), **kwargs)


class Frame(SingleChildMixin, PGW.Frame):
    """A line around another widget, with an optional title in the top part.

    Parameters
    ----------
    title : str or None
        The title; `None` for an unbroken line

    title_pos : float
        Where to put the title: the part of the free space that is to the
        left of it, from 0.0 (title at the left) to 1.0 (at the right)
    """

    def __init__(self, title=None, title_pos=0.1, **kwargs):
        SingleChildMixin.__init__(self)
        if title:
            kwargs['title'] = title
        PGW.Frame.__init__(self, *get_args(()), **kwargs)
        self.set_title_pos(title_pos)

    def set_text(self, text):
        """Set the title; `None` removes it."""
        super().set_text(text or '')

    def set_title_pos(self, pos):
        """Set where the title is, from 0.0 (at the left) to 1.0 (at the
        right)."""
        pos = check_title_pos(pos)
        # NOTE: pgwidgets-js 0.5.3 doesn't have it
        if hasattr(PGW.Frame, 'set_title_pos'):
            super().set_title_pos(pos)


class Expander(SingleChildMixin, PGW.Expander):
    def __init__(self, *args, notoggle=False, **kwargs):
        SingleChildMixin.__init__(self)
        PGW.Expander.__init__(self, *get_args(args),
                              collapsible=not notoggle, **kwargs)

        self._is_open = False
        for name in ('opened', 'closed'):
            self._enable_callback(name)
        self.on('toggled', self._cb_redirect)

        if notoggle:
            # start closed, like the other backends
            self.expand(False)

    def _cb_redirect(self, collapsed):
        is_open = not collapsed
        if is_open != self._is_open:
            self._is_open = is_open
            self._make_callback('opened' if is_open else 'closed')

    def expand(self, tf):
        self.set_collapsed(not tf)


class TabWidget(TabDnDMixin, ContainerWidgetMixin, PGW.TabWidget):
    """Tabbed container.

    Parameters
    ----------
    tabpos : str
        Position of the tabs: 'top', 'bottom', 'left' or 'right'
    reorderable : bool
        Tabs can be dragged to a new position within this widget
    movable : bool
        Tabs can be dragged to another TabWidget of the same `group`
    detachable : bool
        Tabs can be dragged to the page background, to a new window
    closable : bool
        Tabs have a close button, which makes the 'page-close' callback
        (the application decides whether to remove the page)
    group : int
        Tabs move only between TabWidgets of the same group

    See `ginga.gw.tab_dnd` for the callbacks and how detached tabs are
    handled.  Dragging tabs is done in the browser; we keep our records
    in step with what it did.  In the browser, the "desktop" a tab is
    detached to is the page background, outside of any window.
    """

    def __init__(self, *args, tabpos='top', reorderable=False,
                 movable=False, detachable=False, closable=False, group=0):
        ContainerWidgetMixin.__init__(self)
        PGW.TabWidget.__init__(self, *get_args(args), closable=closable,
                               reorderable=reorderable, movable=movable,
                               detachable=detachable, group=group,
                               tab_position=tabpos)
        self._init_tab_dnd(tabpos=tabpos, reorderable=reorderable,
                           movable=movable, detachable=detachable,
                           group=group)

        # remapping 'page_switch'
        self.on('page-switch', self._cb_redirect)
        self._enable_callback('page-switch')

        # tabs dragged in the browser
        self.on('page-move', self._page_move_cb)
        self.on('page-reorder', self._page_reorder_cb)
        # NOTE: the browser lets a tab be dropped on the page background
        # only if someone listens for 'page-detach'; we listen once
        # someone has registered for our 'page-detach'
        self._detach_listening = False

    def add_callback(self, name, cb_fn, *args, **kwargs):
        super().add_callback(name, cb_fn, *args, **kwargs)
        if name == 'page-detach' and not self._detach_listening:
            self._detach_listening = True
            self.on('page-detach', self._page_detach_cb)

    def add_widget(self, child, title=''):
        self.insert_widget(-1, child, title=title)

    def insert_widget(self, idx, child, title=''):
        if idx < 0 or idx > len(self.children):
            idx = len(self.children)
        self.children.insert(idx, child)
        child.extdata.tab_title = title
        # pgwidgets' insert_widget takes (index, child, options); pack
        # the tab title into the options object it expects
        PGW.TabWidget.insert_widget(self, idx, child, dict(title=title))
        self.make_callback('widget-added', child)

    def _cb_redirect(self, child, index):
        self._make_callback('page-switch', child)

    def _page_move_cb(self, src, child, index):
        tab_dnd.debug(f"page-move {child} from {src} at {index}")
        if not isinstance(src, TabWidget) or child not in src.children:
            return
        self.adopt_tab(src, child, index=index)

    def _page_reorder_cb(self, child, index):
        if child in self.children:
            self.children.remove(child)
            self.children.insert(index, child)

    def _page_detach_cb(self, child, x, y):
        tab_dnd.debug(f"page-detach {child} at {x}, {y}")
        if self.detachable and child in self.children:
            self.detach_tab(child, x, y)

    def _make_toplevel(self, title):
        app = self.get_app()
        if app is not None:
            return app.make_window(title=title)
        return TopLevel(title=title, moveable=True, resizable=True)

    def is_inside(self, widget):
        parent = self
        while parent is not None:
            if parent is widget:
                return True
            parent = getattr(parent, '_parent', None)
        return False


class StackWidget(ContainerWidgetMixin, PGW.StackWidget):
    def __init__(self, *args, **kwargs):
        ContainerWidgetMixin.__init__(self)
        PGW.StackWidget.__init__(self, *get_args(args), **kwargs)

        # remapping 'page_switch'
        self.on('page-switch', self._cb_redirect)
        self._enable_callback('page-switch')

    def add_widget(self, child, title=''):
        # pgwidgets' add_widget takes (child, options); pack the tab
        # title into the options object it expects
        return super().add_widget(child, dict(title=title))

    def _cb_redirect(self, child, index):
        self._make_callback('page-switch', child)


class MDIWidget(ContainerWidgetMixin, PGW.MDIWidget):
    """Multiple document interface container.

    Parameters
    ----------
    tabpos : str
        (not used)
    mode : str
        (not used: always 'mdi')
    closable : bool
        Subwindows have a close button, which makes the 'page-close'
        callback (the application decides whether to remove the page)
    """

    def __init__(self, *args, tabpos='top', mode='mdi', closable=True,
                 **kwargs):
        ContainerWidgetMixin.__init__(self)
        PGW.MDIWidget.__init__(self, *get_args(args), closable=closable,
                               **kwargs)

        self.true_mdi = True
        self.icon_data_uri = PgHelp.get_icon(app_icon_path, size=(16, 16))
        # the subwindows of our children
        self._subwins = {}

        self.on('page-close', self._page_close_cb)
        self._enable_callback('page-close')

    def _page_close_cb(self, child):
        subwin = self._subwins.get(child)
        if subwin is not None:
            subwin.close()

    def add_widget(self, child, title=''):
        """Add `child` in a subwindow, which is returned."""
        subwin = MDIWindow(self, child)
        self._subwins[child] = subwin
        child.extdata.tab_title = title
        # pgwidgets' add_widget takes (child, options); pack the title
        # and window icon into the options object it expects
        super().add_widget(child, dict(title=title,
                                       icon_url=self.icon_data_uri))
        return subwin

    def remove(self, child, delete=False):
        self._subwins.pop(child, None)
        super().remove(child, delete=delete)

    def remove_all(self, delete=False):
        self._subwins.clear()
        super().remove_all(delete=delete)

    def tile_panes(self):
        super().tile_windows()

    def cascade_panes(self):
        super().cascade_windows()


class MDIWindow(CallbackMixin):
    """A subwindow of an `MDIWidget`.

    NOTE: this is not meant to be instantiated except *inside* of the
    MDIWidget implementation.

    The subwindow in the browser is replaced by another one if the page is
    reloaded, so this doesn't refer to it: it asks the MDIWidget for what it
    does to the subwindow of `child`.
    """

    def __init__(self, parent, child):
        CallbackMixin.__init__(self)
        self.parent = parent
        self.child = child
        self.extdata = Bunch.Bunch()

        self.enable_callback('close')

    def get_app(self):
        return _app

    def get_widget(self):
        return self

    def get_pos(self):
        # (None if there is no browser)
        pos = self.parent.get_child_position(self.child)
        return (None, None) if pos is None else tuple(pos)

    def get_size(self):
        size = self.parent.get_child_size(self.child)
        return (10, 10) if size is None else tuple(size)

    def move(self, x, y):
        self.parent.move_child(self.child, x, y)

    def resize(self, wd, ht):
        self.parent.resize_child(self.child, wd, ht)

    def raise_(self):
        idx = self.parent.index_of(self.child)
        if idx >= 0:
            self.parent.set_index(idx)

    def lower(self):
        self.parent.lower_child(self.child)

    def focus(self):
        self.raise_()
        self.child.focus()

    def maximize(self):
        self.parent.set_child_state(self.child, 'maximized')

    def unmaximize(self):
        if self.is_maximized():
            self.parent.set_child_state(self.child, 'normal')

    def is_maximized(self):
        return self.parent.get_child_state(self.child) == 'maximized'

    def fullscreen(self):
        raise WidgetError("this call not available for MDIWindow")

    def unfullscreen(self):
        raise WidgetError("this call not available for MDIWindow")

    def is_fullscreen(self):
        raise WidgetError("this call not available for MDIWindow")

    def iconify(self):
        self.parent.set_child_state(self.child, 'minimized')

    def uniconify(self):
        if self.parent.get_child_state(self.child) == 'minimized':
            self.parent.set_child_state(self.child, 'normal')

    def set_title(self, title):
        self.parent.set_tab_title(self.child, title)

    def close(self):
        """Ask to close the subwindow: this makes the 'close' callback, and
        'page-close' of the MDIWidget, as when the user closes it."""
        self.make_callback('close')
        self.parent.make_callback('page-close', self.child)


class ScrollArea(SingleChildMixin, PGW.ScrollArea):
    def __init__(self, *args, **kwargs):
        SingleChildMixin.__init__(self)
        PGW.ScrollArea.__init__(self, *get_args(args), **kwargs)

    def scroll_to_end(self, vertical=True, horizontal=False):
        h_pct, v_pct = self.get_scroll_position()
        if vertical:
            v_pct = 1.0
        if horizontal:
            h_pct = 1.0
        self.set_scroll_position(h_pct, v_pct)

    def scroll_to_pct(self, pct, vertical=True, horizontal=False):
        """Scroll to a relative position.

        Parameters
        ----------
        pct : float
            A fraction from 0.0 (top or left) to 1.0 (bottom or right)

        vertical : bool (optional, defaults to True)
            If `True`, scroll vertically

        horizontal : bool (optional, defaults to False)
            If `True`, scroll horizontally
        """
        pct = max(0.0, min(1.0, float(pct)))
        h_pct, v_pct = self.get_scroll_position()
        if vertical:
            v_pct = pct
        if horizontal:
            h_pct = pct
        self.set_scroll_position(h_pct, v_pct)


class AbstractScrollArea(SingleChildMixin, PGW.AbstractScrollArea):
    def __init__(self, *args, **kwargs):
        SingleChildMixin.__init__(self)
        PGW.AbstractScrollArea.__init__(self, *get_args(args), **kwargs)


class Splitter(ContainerWidgetMixin, PGW.Splitter):
    def __init__(self, *args, **kwargs):
        ContainerWidgetMixin.__init__(self)
        PGW.Splitter.__init__(self, *get_args(args), **kwargs)


class GridBox(ContainerWidgetMixin, PGW.GridBox):
    def __init__(self, *args, **kwargs):
        ContainerWidgetMixin.__init__(self)
        PGW.GridBox.__init__(self, *get_args(args), **kwargs)

    def resize_grid(self, rows, columns):
        pass

    def set_row_stretch(self, row, stretch):
        """Set the share of the extra height that a row gets (0 for none)."""
        check_stretch(row, stretch)
        # NOTE: pgwidgets-js 0.5.3 doesn't have it
        if hasattr(PGW.GridBox, 'set_row_stretch'):
            super().set_row_stretch(row, stretch)

    def set_column_stretch(self, col, stretch):
        """Set the share of the extra width that a column gets (0 for
        none)."""
        check_stretch(col, stretch)
        if hasattr(PGW.GridBox, 'set_column_stretch'):
            super().set_column_stretch(col, stretch)

    def add_widget(self, child, row, col):
        super().add_widget(child, row, col)
        # (it takes the place of a widget that was in the cell)
        self._update_children()

    def _update_children(self):
        # pgwidgets keeps track of the widgets that are in the cells
        if in_situ_web:
            self.children = list(PGW.GridBox.get_children(self))
        else:
            self.children = [entry[0] for entry in self._children]

    def insert_row(self, index, widgets=None):
        super().insert_row(index, widgets)
        self._update_children()

    def append_row(self, widgets):
        super().append_row(widgets)
        self._update_children()

    def delete_row(self, index):
        super().delete_row(index)
        self._update_children()


class ToolbarAction(WidgetMixin, PGW.ToolBarAction):
    def __init__(self, *args, **kwargs):
        WidgetMixin.__init__(self)
        PGW.ToolBarAction.__init__(self, *get_args(args), **kwargs)


class Toolbar(ContainerWidgetMixin, PGW.ToolBar):
    def __init__(self, *args, **kwargs):
        ContainerWidgetMixin.__init__(self)
        PGW.ToolBar.__init__(self, *get_args(args), **kwargs)

    def add_menu(self, text, menu=None, mtype='tool'):
        if menu is None:
            menu = Menu()
        if mtype != 'tool':
            child = self.add_action(text, menu=menu)
        else:
            child = Button(text)
            self.add_widget(child)
            child.add_callback('activated', self._popup_menu, menu)

        return menu

    def _popup_menu(self, child, menu):
        x, y = child.get_position()
        menu.popup(x + 20, y + 20)

    def add_action(self, text, toggle=False, iconpath=None, iconsize=None,
                   menu=None):
        icon_uri = None
        if iconpath is not None:
            icon_uri = PgHelp.get_icon(iconpath, size=iconsize)

        # pgwidgets' add_action takes a single ``options`` object
        options = dict(text=text, icon_url=icon_uri, toggle=toggle)
        if menu is not None:
            options['menu'] = menu
        return super().add_action(options)


class MenuAction(WidgetMixin, PGW.MenuAction):
    def __init__(self, *args, **kwargs):
        WidgetMixin.__init__(self)
        PGW.MenuAction.__init__(self, *get_args(args), **kwargs)


class Menu(ContainerWidgetMixin, PGW.Menu):
    def __init__(self, *args, **kwargs):
        ContainerWidgetMixin.__init__(self)
        PGW.Menu.__init__(self, *get_args(args), **kwargs)

    def add_name(self, name, checkable=False, iconpath=None, iconsize=None,
                 icon_only=False):
        kwargs = dict(text=name, checkable=checkable)
        if iconpath is not None:
            # forwarded to pgwidgets; icon rendering in menus depends on
            # pgwidgets-js/-python support for these options.  When icons are
            # not rendered, the text is shown (graceful fallback).
            kwargs['icon_url'] = PgHelp.get_icon(iconpath, size=iconsize)
            kwargs['icon_only'] = icon_only
        child = MenuAction(**kwargs)
        self.add_widget(child)
        return child

    def add_menu(self, name, menu=None, iconpath=None, iconsize=None,
                 icon_only=False):
        if menu is None:
            menu = Menu()
        # NOTE: iconpath/iconsize/icon_only accepted for API parity; submenu-
        # item icons depend on pgwidgets support
        super().add_menu(name, menu)
        return menu

    def get_menu(self, name):
        menu = super().get_menu(name)
        if menu is None:
            raise KeyError(name)
        return menu

    def popup(self, *args):
        if len(args) == 0:
            x, y = 0, 0
        elif len(args) == 1:
            widget = args[0]
            x, y = widget.get_position()
            # offset a bit from popup widget
            x, y = x + 20, y + 20
        elif len(args) == 2:
            x, y = args
        super().popup(x, y)


class Menubar(ContainerWidgetMixin, PGW.MenuBar):
    def __init__(self, *args, **kwargs):
        ContainerWidgetMixin.__init__(self)
        PGW.MenuBar.__init__(self, *get_args(args), **kwargs)

    def add_name(self, name, iconpath=None, iconsize=None, icon_only=False):
        child = Menu()
        if iconpath is not None:
            options = dict(icon_url=PgHelp.get_icon(iconpath, size=iconsize),
                           icon_only=icon_only)
            # only send iconsize when set: under Pyodide a None value can
            # cross the boundary as a non-null proxy and break the JS side
            if iconsize is not None:
                options['iconsize'] = iconsize
            self.add_menu(child, name, options)
        else:
            self.add_menu(child, name)
        return child

    def get_menu(self, name):
        menu = super().get_menu(name)
        if menu is None:
            raise KeyError(name)
        return menu


class Page(SingleChildMixin, PGW.Page):
    def __init__(self, *args, **kwargs):
        SingleChildMixin.__init__(self)
        PGW.Page.__init__(self, *get_args(args), **kwargs)


class WindowMixin:
    """The state and position of a window on the web page."""

    # the state to go back to from being an icon
    _uniconified_state = 'normal'

    def move(self, x, y):
        # move() => set_position() in pgwidgets
        self.set_position(x, y)

    def maximize(self):
        self.set_window_state('maximized')

    def unmaximize(self):
        if self.is_maximized():
            self.set_window_state('normal')

    def is_maximized(self):
        return self.get_window_state() == 'maximized'

    def fullscreen(self):
        """Fill the web page with the window, without its title bar."""
        self.set_window_state('fullscreen')

    def unfullscreen(self):
        if self.is_fullscreen():
            self.set_window_state('normal')

    def is_fullscreen(self):
        return self.get_window_state() == 'fullscreen'

    def iconify(self):
        """Minimize the window to the bottom of the web page."""
        state = self.get_window_state()
        if state != 'minimized':
            self._uniconified_state = state
            self.set_window_state('minimized')

    def uniconify(self):
        """Give the window the state that it had before `iconify()`."""
        if self.get_window_state() == 'minimized':
            self.set_window_state(self._uniconified_state)


class TopLevel(WindowMixin, SingleChildMixin, PGW.TopLevel):
    def __init__(self, *args, **kwargs):
        SingleChildMixin.__init__(self)
        PGW.TopLevel.__init__(self, *get_args(args), **kwargs)

        self.on('close', self._close_cb)
        self._enable_callback('close')

    def _close_cb(self, *args):
        self.close()

    def close(self):
        """Ask to close the window: this makes the 'close' callback, as when
        the user closes it."""
        self._make_callback('close')


class Dialog(WindowMixin, ContainerWidgetMixin, PGW.Dialog):
    def __init__(self, *args, parent=None, flags=None, **kwargs):
        # `parent` and `flags` are accepted for API parity with the qt/gtk
        # backends but are not needed here: a browser Dialog is a DOM overlay
        # that already renders on top of the page content, so there is no
        # window stacking to manage (cf. DIALOG_FLAGS_ONTOP).
        ContainerWidgetMixin.__init__(self)
        PGW.Dialog.__init__(self, *get_args(args), **kwargs)
        self._autoclose = kwargs.get('autoclose', False)

        self.on('close', self._close_cb)
        self._enable_callback('close')

    def _close_cb(self, *args):
        # (if `autoclose` was given, the browser has hidden it)
        self._make_callback('close')

    def close(self):
        """Ask to close the dialog: this makes the 'close' callback, as when
        the user closes it."""
        if self._autoclose:
            self.hide()
        self._make_callback('close')

    def get_content_area(self):
        # NOTE: this is a bit of a hack--get_content_area is not directly
        # supported via the Python interface. But many of the same methods
        # will work on the Dialog itself
        return self

    def delete(self):
        super().destroy()


class ColorDialog(ContainerWidgetMixin, PGW.ColorDialog):
    """A color selection dialog."""
    # NOTE: `parent` is accepted for parity, as for Dialog
    def __init__(self, title='', initial_color='blue', parent=None,
                 modal=False, **kwargs):
        ContainerWidgetMixin.__init__(self)
        PGW.ColorDialog.__init__(self, *get_args(()), title=title,
                                 modal=modal, **kwargs)

        self.set_color(initial_color)

        # pgwidgets passes the color as a hex string
        for name in ('activated', 'pick'):
            self._enable_callback(name)
        self.on('activated', self._cb_redirect)
        self.on('pick', self._cb_changed)

    def _cb_redirect(self, hex_color):
        self._chosen_color = colors.resolve_color(hex_color) + (1.0,)
        self._make_callback('activated', self._chosen_color)

    def _cb_changed(self, hex_color):
        self._make_callback('pick', colors.resolve_color(hex_color) + (1.0,))

    def get_color(self, format='tuple'):
        if format == 'tuple':
            return self._chosen_color
        if format == 'hex':
            return colors.get_hex(self._chosen_color[:3])
        raise ValueError(f"bad format type: '{format}'; should be 'tuple' or 'hex'")

    def set_color(self, color):
        self._chosen_color = tuple(colors.resolve_color(color))
        super().set_color(colors.get_hex(self._chosen_color))


class FileDialog(ContainerWidgetMixin, FileBrowser):
    """File browser for accessing files locally."""
    def __init__(self, *args, title='', parent=None, mode='file', **kwargs):
        ContainerWidgetMixin.__init__(self)
        # NOTE: in 'directory' mode, accepting with no folder selected in
        # the list chooses the one being shown, as the qt/gtk backends do
        # (pgwidgets-python >= 0.5.1)
        FileBrowser.__init__(self, *get_args(args), title=title, mode=mode)

        # the browser is a dialog of its own, which reports this
        self._enable_callback('close')
        self._dialog.on('close', lambda *args: self._make_callback('close'))

    def _close_and_fire(self, result):
        # The pgwidgets FileBrowser fires 'activated' with a single path
        # string (mode='file'/'directory') or a list (mode='files').  The
        # Ginga contract (matching the qt/gtk backends) is always a list of
        # paths, so callers can index ``filepaths[0]``.  Normalize here.
        if not isinstance(result, (list, tuple)):
            result = [result]
        super()._close_and_fire(result)


class BrowserFileDialog(ContainerWidgetMixin, PGW.FileDialog):
    """File browser for uploading files to a remote instance.

    This is the web browser's own file picker.  `mode` is 'file' or
    'files', and `accept` the types of files to offer, as a string of
    comma-separated extensions and/or MIME types (e.g. ".csv,.ope"); by
    default, all files.
    """
    # NOTE: `title` and `parent` are accepted for parity with FileDialog,
    # but there is no way to set them in the browser's picker
    def __init__(self, *args, title='', parent=None, mode='file', accept='',
                 **kwargs):
        ContainerWidgetMixin.__init__(self)
        PGW.FileDialog.__init__(self, *get_args(args), mode=mode,
                                accept=accept)
        # NOTE: accepted, but the browser's picker doesn't report it
        self._enable_callback('close')

    def popup(self, *args):
        self.show()


class MessageDialog(Dialog):

    icon_dct = dict()

    @classmethod
    def set_category_icon(cls, category, iconpath, size=(64, 64)):
        cls.icon_dct[category] = iconpath

    # NOTE: flags mirrors Dialog's above -- unused here, as a browser
    # dialog is a DOM overlay that already renders over the page
    def __init__(self, title='', flags=None, buttons=[("Dismiss", 0)],
                 parent=None, modal=False, autoclose=False):
        Dialog.__init__(self, title=title, flags=flags, buttons=buttons,
                        parent=parent, modal=modal, autoclose=autoclose)

        # initialize default icons for certain categories
        if 'warning' not in MessageDialog.icon_dct:
            for category, iconfile in [('warning', "warning.svg"),
                                       #('critical', "critical.svg"),
                                       #('denied', "denied.svg"),
                                       ('error', "error.svg"),
                                       ('info', "information.svg"),
                                       ('question', "question.svg")]:
                iconpath = os.path.join(icondir, iconfile)
                MessageDialog.set_category_icon(category, iconpath)

        vbox = self.get_content_area()
        vbox.set_margins(4, 4, 4, 4)

    def set_message(self, category, text, title=None):
        if title is not None:
            self.set_title(title)
        vbox = self.get_content_area()
        vbox.remove_all()
        if category in self.icon_dct:
            hbox = HBox()
            hbox.set_border_width(4)
            hbox.add_widget(Label(""), stretch=1)
            img = Image()
            img.load_file(self.icon_dct[category])
            hbox.add_widget(img, stretch=0)
            hbox.add_widget(Label(""), stretch=1)
            vbox.add_widget(hbox, stretch=1)

        tw = Label(text)
        vbox.add_widget(tw, stretch=1)
        vbox.add_widget(tw)


if in_situ_web:

    class Timer(CallbackMixin, PGW.Timer):
        """Browser-side timer (in-situ / Pyodide).

        Under Pyodide the Python interpreter *is* the browser, so the
        pgwidgets JS timer fires on the single browser event loop -- which
        is also the GUI thread -- and is the natural mechanism.
        """
        def __init__(self, *args, **kwargs):
            CallbackMixin.__init__(self)
            PGW.Timer.__init__(self, **kwargs)

            # for storing random data in a timer
            self.data = Bunch.Bunch()

            # remapping 'expired'
            for name in ['expired', 'cancelled']:
                self.on(name, self._cb_redirect, name)
                self._enable_callback(name)

        def _cb_redirect(self, value, name):
            self._make_callback(name)

        def set(self, val):
            self.start(val)

        def clear(self):
            self.cancel()

else:

    from ginga.util.heaptimer import Timer as HeapTimer

    # Fallback heap for the (unusual) case of creating a Timer before any
    # Application exists; normally the heap is owned by the Application
    # (``_app.get_timer_heap()``).
    _fallback_timer_heap = None

    def _get_timer_heap():
        # prefer the application's heap so its lifetime is tied to the app
        if _app is not None:
            return _app.get_timer_heap()
        global _fallback_timer_heap
        if _fallback_timer_heap is None:
            from ginga.util.heaptimer import TimerHeap
            _fallback_timer_heap = TimerHeap(desc="pg server-side timers")
        return _fallback_timer_heap

    class Timer(Callbacks):
        """Server-side timer for the websocket (remote-browser) pg backend.

        pgwidgets JS timers are browser-side: they only fire while a browser
        is connected, every tick round-trips the websocket, and they are
        ambiguous with more than one client.  Instead we schedule on a
        shared, thread-driven heap on the *server*.  The expiration fires on
        the heap's background thread and is marshaled onto the GUI/dispatch
        thread via the session's ``gui_do`` -- the same thread that
        ``GwMain.update_pending`` (or a standalone ``Application.run``)
        drains callbacks on -- so the callback runs where it is safe to
        touch widgets and push frames.  This matches the toolkit-native
        timers of the qt/gtk/tk backends (callbacks on the GUI thread) and
        lets timers work regardless of whether a browser is attached.
        """
        def __init__(self, session=None, duration=0.0):
            super().__init__()
            if session is None:
                session = _session
            self.session = session
            self.duration = duration
            # for storing arbitrary data with the timer
            self.data = Bunch.Bunch()
            self.start_time = 0.0

            self._timer = HeapTimer(_get_timer_heap(), 0, self._expired)

            for name in ('expired', 'canceled'):
                self.enable_callback(name)

        def _expired(self):
            # In async mode the (asyncio) heap fires us on the single event
            # loop, which is the GUI thread, so call back directly.  In
            # threaded mode we run on a heap background thread, so marshal
            # onto the GUI thread via the session.
            app = _app
            if (app is not None and getattr(app, 'async_mode', False)) \
                    or self.session is None:
                self.make_callback('expired')
            else:
                self.session.gui_do(self.make_callback, 'expired')

        def set(self, duration):
            self.start_time = time.time()
            self._timer.start(duration)

        def start(self, duration=None):
            if duration is None:
                duration = self.duration
            self.set(duration)

        def stop(self):
            self._timer.stop()

        def cancel(self):
            # cancel() is invoked by the caller (on the GUI thread), not fired
            # from the heap, so make the callback directly -- like the
            # qt/gtk/misc Timer implementations.
            self.stop()
            self.make_callback('canceled')

        clear = cancel

        def is_set(self):
            return self._timer.is_scheduled()

        def cond_set(self, duration):
            self._timer.cond_start(duration)

        def elapsed_time(self):
            return self._timer.elapsed_time()

        def time_left(self):
            return self._timer.remaining_time()

        def get_deadline(self):
            return time.time() + self.time_left()

        def set_duration(self, duration):
            self.duration = duration

        def get_duration(self):
            return self.duration


# MODULE FUNCTIONS

def name_mangle(name, pfx=''):
    newname = []
    for c in name.lower():
        if not (c.isalpha() or c.isdigit() or (c == '_')):
            newname.append('_')
        else:
            newname.append(c)
    return pfx + ''.join(newname)


def make_widget(title, wtype):
    if wtype == 'label':
        w = Label(title, halign='right')
    elif wtype == 'llabel':
        w = Label(title, halign='left')
    elif wtype in ('textentry', 'entry'):
        w = TextEntry()
        w.set_length(12)
    elif wtype in ('textentryset', 'entryset'):
        w = TextEntrySet()
        w.set_length(12)
    elif wtype == 'combobox':
        w = ComboBox()
        w.set_length(12)
    elif wtype == 'comboboxedit':
        w = ComboBox(editable=True)
    elif wtype in ('spinbox', 'spinbutton'):
        w = SpinBox(dtype=int)
    elif wtype == 'spinfloat':
        w = SpinBox(dtype=float)
    elif wtype == 'vbox':
        w = VBox()
    elif wtype == 'hbox':
        w = HBox()
    elif wtype in ('hslider', 'hscale'):
        w = Slider(orientation='horizontal')
    elif wtype in ('vslider', 'vscale'):
        w = Slider(orientation='vertical')
    elif wtype in ('checkbox', 'checkbutton'):
        w = CheckBox(title)
    elif wtype == 'radiobutton':
        w = RadioButton(title)
    elif wtype == 'togglebutton':
        w = ToggleButton(title)
    elif wtype == 'button':
        w = Button(title)
    elif wtype == 'spacer':
        w = Label('')
    elif wtype == 'textarea':
        w = TextArea(editable=True)
    elif wtype == 'toolbar':
        w = Toolbar()
    elif wtype == 'progress':
        w = ProgressBar()
    elif wtype == 'menubar':
        w = Menubar()
    elif wtype == 'dial':
        w = Dial()
    else:
        raise ValueError("Bad wtype=%s" % wtype)
    return w


def hadjust(w, orientation):
    """Ostensibly, a function to reduce the vertical footprint of a widget
    that is normally used in a vertical stack (usually a Splitter), when it
    is instead used in a horizontal orientation.
    """
    return w


def build_info(captions, orientation='vertical'):
    numrows = len(captions)
    numcols = reduce(lambda acc, tup: max(acc, len(tup)), captions, 0)
    if (numcols % 2) != 0:
        raise ValueError("Column spec is not an even number")
    numcols = int(numcols // 2)

    table = GridBox(rows=numrows, columns=numcols)

    wb = Bunch.Bunch()
    row = 0
    for tup in captions:
        col = 0
        while col < numcols:
            idx = col * 2
            if idx < len(tup):
                title, wtype = tup[idx:idx + 2]
                title, disp = translate_caption(title, wtype)
                if not title.endswith(':'):
                    name = name_mangle(title)
                else:
                    name = name_mangle('lbl_' + title[:-1])
                w = make_widget(disp, wtype)
                table.add_widget(w, row, col)
                wb[name] = w
            col += 1
        row += 1

    w = hadjust(table, orientation=orientation)

    return w, wb


def wrap(native_widget):
    return native_widget


# END
