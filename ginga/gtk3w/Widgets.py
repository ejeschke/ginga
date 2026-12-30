#
# Widgets.py -- wrapped Gtk widgets and convenience functions
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#

import warnings
import contextlib
import os.path
import pathlib
import traceback
import weakref
from functools import reduce

from ginga.gtk3w import GtkHelp
from ginga.gtk3w.GtkHelp import Timer  # noqa
from ginga import colors
from ginga.util import treehelper
from ginga.util.paths import icondir as ginga_icon_dir
from ginga.misc import Callback, Bunch, Settings, LineHistory
from ginga.util.paths import icondir, app_icon_path
from ginga.fonts import font_asst
from ginga.gw.widget_helpers import (DIALOG_FLAGS_ONTOP, check_scroll_pos,
                                     check_title_pos, slider_digits,
                                     GridStretchMixin)
from ginga.gw import tab_dnd
from ginga.gw.dial import limits_for_marks
from ginga.gw.tab_dnd import TabDnDMixin
from ginga.util.syncops import Shelf
from ginga.locale.localize import translate_caption, _tr

from gi.repository import Gtk
from gi.repository import Gdk
from gi.repository import GdkPixbuf
from gi.repository import GLib
from gi.repository import GObject

__all__ = ['WidgetError', 'Widget', 'WidgetBase', 'TextEntry', 'TextEntrySet',
           'TextArea', 'Label', 'HSeparator', 'VSeparator',
           'Button', 'ComboBox', 'Timer',
           'SpinBox', 'Slider', 'Dial', 'ScrollBar', 'CheckBox', 'ToggleButton',
           'RadioButton', 'Image', 'ProgressBar', 'StatusBar', 'TreeView',
           'TableView', 'ContainerBase', 'Box', 'HBox', 'VBox', 'Frame',
           'ButtonBox', 'Expander', 'TabWidget', 'StackWidget', 'MDIWidget',
           'ScrollArea',
           'Splitter', 'FixedLayout', 'GridBox', 'Toolbar', 'MenuAction',
           'Menu', 'Menubar', 'TopLevelMixin', 'TopLevel', 'Application',
           'Dialog', 'SaveDialog', 'ColorDialog', 'FileDialog', 'MessageDialog',
           'DragPackage', 'WidgetMoveEvent', 'name_mangle', 'make_widget',
           'hadjust', 'build_info', 'wrap']


_TABLE_VIEW_ROW_NUM_KEY = '_row_num_'

# Recognised values for the ``widget`` field of a column descriptor
# — kept in sync with the same constant in the qtw / pgw / gtk4w
# wrappers.  The gtk3 backend records the field on the normalised
# column dict but doesn't act on it yet (phase 3 will wire it).
_CELL_WIDGETS = ('checkbox', 'combobox', 'progress', 'button')


def _coerce_bool(s):
    if isinstance(s, bool):
        return s
    if isinstance(s, (int, float)):
        return bool(s)
    if isinstance(s, str):
        return s.strip().lower() in ('1', 'true', 't', 'yes', 'y', 'on', '✓')
    return bool(s)


class WidgetError(Exception):
    """For errors thrown in this module."""
    pass


# (see TabWidget)
_widget_move_event = None
_app = None


# BASE

class WidgetBase(Callback.Callbacks):

    def __init__(self):
        super(WidgetBase, self).__init__()

        self.widget = None
        self._widget_name = f"W{id(self)}"
        # external data can be attached here
        self.extdata = Bunch.Bunch()

    def get_widget(self):
        return self.widget

    def batch(self):
        """Group a burst of updates so the backend can apply them as one.

        Backends that ship updates to a remote view (currently ``pg``,
        which drives a browser over a websocket) send everything done
        inside the block as a single message and redraw once, instead of
        one message and one redraw per call.  That makes a bulk update --
        rewriting a few hundred cells of a tree, say -- cost about what
        one update costs.

        On the desktop backends there is nothing to coalesce, so this is
        a no-op context manager.  It is defined on every backend so
        application code can use it unconditionally::

            with tree.batch():
                for path, col_key, value in changes:
                    tree.set_cell(path, col_key, value)
        """
        return contextlib.nullcontext()

    def set_tooltip(self, text):
        self.widget.set_tooltip_text(text)

    def set_bg(self, color):
        """Set the widget's background colour.  ``color`` is a CSS
        string (``'#rrggbb'``, ``'red'``, ``'rgba(...)'``, …) or
        ``None`` to clear the override.

        Implemented via ``GtkHelp.modify_bg``, which attaches a
        small per-widget ``CssProvider`` to the widget's style
        context with a class-scoped rule.  This means it works
        on transparent containers (``Gtk.Box``, ``Gtk.Grid``)
        too; the bg only shows in cell gaps where children don't
        paint their own bg.

        Themed widgets (Button, ComboBox, …) paint multi-state
        backgrounds; a generic ``set_bg`` may be partially
        overridden by hover / active states there."""
        GtkHelp.modify_bg(self.widget, color)

    def get_enabled(self):
        return self.widget.get_sensitive()

    def set_enabled(self, tf):
        self.widget.set_sensitive(tf)

    def set_margins(self, left, right, top, bottom):
        self.widget.set_margin_start(left)
        self.widget.set_margin_end(right)
        self.widget.set_margin_top(top)
        self.widget.set_margin_bottom(bottom)

    def set_padding(self, px):
        if isinstance(px, int):
            self.set_margins(px, px, px, px)
        else:
            self.set_margins(*px)

    def is_container(self):
        return False

    def get_size(self):
        try:
            rect = self.widget.get_allocation()
            # x, y = rect.x, rect.y
            wd, ht = rect.width, rect.height

        except Exception:
            # window maybe isn't realized yet--try other ways
            min_req, nat_req = self.widget.get_preferred_size()
            wd, ht = nat_req.width, nat_req.height
            # req = self.widget.get_size_request()
            # wd, ht = req

            # wd, ht = max(1, wd), max(1, ht)
        return wd, ht

    def get_pos(self):
        rect = self.widget.get_allocation()
        x, y = rect.x, rect.y
        return x, y

    def get_app(self):
        return _app

    def delete(self):
        self.widget.destroy()
        self.widget = None

    def show(self):
        # self.widget.show()
        self.widget.show_all()

    def hide(self):
        self.widget.hide()

    def is_visible(self):
        return self.widget.get_visible()

    def focus(self):
        self.widget.grab_focus()

    def resize(self, width, height):
        """Give this widget a size to start with.

        Once the widget was laid out with that size it can also become
        smaller, e.g. if the user resizes the window.  For a lasting lower
        limit use `set_min_size`.

        Parameters
        ----------
        width, height : int
            The size in pixels, or -1 for the natural one
        """
        self.widget.set_size_request(width, height)
        GtkHelp.release_size_request(self.widget)

    def set_min_size(self, wd, ht):
        if wd is None:
            # sentinal for unrestricted
            wd = -1
        if ht is None:
            # sentinal for unrestricted
            ht = -1
        self.widget.set_size_request(wd, ht)

    def set_max_size(self, wd, ht):
        # NOTE: no direct equivalent in Gtk
        pass

    def get_font(self, font_family, point_size):
        font = GtkHelp.get_font(font_family, point_size)
        return font

    def _set_name(self, obj):
        name = f"W{id(obj)}"
        self._widget_name = name
        obj.set_name(name)
        return name

    def _get_name(self):
        return self._widget_name

    def cfg_expand(self, horizontal='fixed', vertical='fixed'):
        # this is for compatibility with Qt widgets
        pass

    def set_expanding(self, horizontal=False, vertical=False):
        # NOTE: as with Qt, `False` leaves it as it is
        if horizontal:
            self.widget.set_hexpand(True)
        if vertical:
            self.widget.set_vexpand(True)

    def set_border_width(self, pix):
        if hasattr(self.widget, 'set_border_width'):
            self.widget.set_border_width(pix)
        else:
            # only containers have it
            self.set_margins(pix, pix, pix, pix)

    def get_rgb_array(self):
        return GtkHelp.get_rgb_array(self.widget)


Widget = WidgetBase

# BASIC WIDGETS


class TextEntry(WidgetBase):
    def __init__(self, text='', editable=True):
        super(TextEntry, self).__init__()

        w = Gtk.Entry()
        w.set_hexpand(True)
        w.set_halign(Gtk.Align.FILL)
        w.set_text(text)
        w.set_editable(editable)
        w.connect('key-press-event', self._key_press_event)
        w.connect('activate', self._cb_redirect)
        self.widget = w

        self.history = LineHistory.LineHistory()

        self.enable_callback('activated')

    def _cb_redirect(self, *args):
        self.history.append(self.get_text())
        self.make_callback('activated')

    def _key_press_event(self, widget, event):
        keyname = Gdk.keyval_name(event.keyval)
        if keyname == 'Up':
            try:
                text = self.history.prev()
                self.set_text(text)
                self.widget.set_position(len(text))
            except ValueError:
                pass
            return True
        elif keyname == 'Down':
            try:
                text = self.history.next()
                self.set_text(text)
                self.widget.set_position(len(text))
            except ValueError:
                pass
            return True
        return False

    def get_text(self):
        return self.widget.get_text()

    def set_text(self, text):
        self.widget.set_text(text)

    def set_editable(self, tf):
        self.widget.set_editable(tf)

    def set_font(self, font, size=10):
        if isinstance(font, str):
            font = self.get_font(font, size)
        GtkHelp.set_widget_font(self.widget, font)

    def set_length(self, numchars):
        # this only sets the visible length of the widget
        self.widget.set_width_chars(numchars)


class TextEntrySet(WidgetBase):
    def __init__(self, text='', editable=True):
        super(TextEntrySet, self).__init__()

        hbox = Gtk.HBox()
        hbox.set_spacing(4)
        w = Gtk.Entry()
        w.set_hexpand(True)
        w.set_halign(Gtk.Align.FILL)
        w.set_text(text)
        w.set_editable(editable)
        hbox.pack_start(w, True, True, 0)
        w.connect('activate', self._cb_redirect)
        self.entry = w
        w = Gtk.Button(label=_tr('Set'))
        w.connect('clicked', self._cb_redirect)
        hbox.pack_start(w, False, False, 0)
        self.btn = w
        self.widget = hbox

        self.enable_callback('activated')

    def _cb_redirect(self, *args):
        self.make_callback('activated')

    def get_text(self):
        return self.entry.get_text()

    def set_text(self, text):
        self.entry.set_text(text)

    def set_editable(self, tf):
        self.entry.set_editable(tf)

    def set_font(self, font, size=10):
        if isinstance(font, str):
            font = self.get_font(font, size)
        GtkHelp.set_widget_font(self.widget, font)

    def set_length(self, numchars):
        # this only sets the visible length of the entry
        self.entry.set_width_chars(numchars)

    def set_enabled(self, tf):
        super(TextEntrySet, self).set_enabled(tf)
        self.entry.set_sensitive(tf)


# name of the reusable gtk text mark used to scroll a TextArea
scroll_mark_name = 'ginga-scroll-to'


class TextArea(WidgetBase):
    def __init__(self, wrap=False, editable=False):
        super(TextArea, self).__init__()

        tw = Gtk.TextView()
        if wrap:
            tw.set_wrap_mode(Gtk.WrapMode.WORD)
        else:
            tw.set_wrap_mode(Gtk.WrapMode.NONE)
        tw.set_editable(editable)
        self.tw = tw

        # this widget has a built in ScrollArea to match Qt functionality
        sw = Gtk.ScrolledWindow()
        sw.set_border_width(2)
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sw.add(self.tw)
        self.widget = sw

        self.histlimit = 0

    def append_text(self, text, autoscroll=True):
        buf = self.tw.get_buffer()
        end = buf.get_end_iter()
        buf.insert(end, text)

        if self.histlimit > 0:
            self._history_housekeeping()
        if not autoscroll:
            return

        end = buf.get_end_iter()
        mark = buf.get_insert()
        # self.tw.scroll_to_iter(end, 0.5)
        # NOTE: this was causing a segfault if the text widget is
        # not mapped yet!  Seems to be fixed in recent versions of
        # gtk
        buf.move_mark(mark, end)
        res = self.tw.scroll_to_mark(mark, 0.2, False, 0.0, 0.0)  # noqa

    def get_text(self):
        buf = self.tw.get_buffer()
        # NOTE: gtk's buffer wants the range explicitly (and whether to
        # include hidden chars); there is no whole-buffer shorthand
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)

    def _history_housekeeping(self):
        # remove some lines to keep us within our history limit
        buf = self.tw.get_buffer()
        numlines = buf.get_line_count()
        if numlines > self.histlimit:
            rmcount = int(numlines - self.histlimit)
            start = buf.get_iter_at_line(0)
            end = buf.get_iter_at_line(rmcount)
            buf.delete(start, end)

    def clear(self):
        buf = self.tw.get_buffer()
        start = buf.get_start_iter()
        end = buf.get_end_iter()
        buf.delete(start, end)

    def set_text(self, text):
        self.clear()
        self.append_text(text)

    def set_limit(self, numlines):
        self.histlimit = numlines
        self._history_housekeeping()

    def set_editable(self, tf):
        self.tw.set_editable(tf)

    def set_font(self, font, size=10):
        if isinstance(font, str):
            font = self.get_font(font, size)
        GtkHelp.set_widget_font(self.tw, font)

    def set_wrap(self, kind):
        d = {'none': Gtk.WrapMode.NONE,
             'char': Gtk.WrapMode.CHAR,
             'word': Gtk.WrapMode.WORD,
             'full': Gtk.WrapMode.WORD_CHAR,
             }
        if isinstance(kind, bool):
            # <-- old API interface
            self.tw.set_wrap_mode(d['word' if kind else 'none'])
        else:
            self.tw.set_wrap_mode(d[kind])

    def set_scroll_pos(self, pos):
        """Scroll vertically to `pos`, from 0.0 (the start) to 1.0 (the
        end)."""
        pos = check_scroll_pos(pos)
        vadj = self.widget.get_vadjustment()
        vadj.set_value(pos * (vadj.get_upper() - vadj.get_page_size()))

    def scroll_to_lineno(self, lineno, align='nearest'):
        """Scroll so that line ``lineno`` (0-based) is visible.

        ``align`` says where it should end up: 'nearest' (scroll the least
        amount needed, the default), 'center' or 'top'.
        """
        if align not in ('nearest', 'center', 'top'):
            raise ValueError("align should be one of 'nearest', 'center' "
                             "or 'top'")
        buf = self.tw.get_buffer()
        lineno = max(0, min(lineno, buf.get_line_count() - 1))
        it = buf.get_iter_at_line(lineno)
        vadj = self.widget.get_vadjustment()
        page = vadj.get_page_size()
        if page <= 0:
            # not laid out yet: gtk's own scroll is queued until it is,
            # and it refers to the mark, so the mark has to outlive this
            # call -- one reusable mark per widget keeps that from leaking
            mark = buf.get_mark(scroll_mark_name)
            if mark is None:
                mark = buf.create_mark(scroll_mark_name, it, True)
            else:
                buf.move_mark(mark, it)
            yalign = dict(center=0.5, top=0.0, nearest=0.0)[align]
            self.tw.scroll_to_mark(mark, 0.0, align != 'nearest', 0.0, yalign)
            return

        # the view's adjustment is in the same (buffer) coordinates that
        # get_iter_location() reports, so we can place the line exactly
        rect = self.tw.get_iter_location(it)
        pos = vadj.get_value()
        if align == 'center':
            value = rect.y + rect.height / 2 - page / 2
        elif align == 'top':
            value = rect.y
        elif rect.y < pos:
            value = rect.y
        elif rect.y + rect.height > pos + page:
            value = rect.y + rect.height - page
        else:
            return
        vadj.set_value(max(vadj.get_lower(),
                           min(value, vadj.get_upper() - page)))

    def scroll_to_end(self):
        buf = self.tw.get_buffer()
        self.scroll_to_lineno(buf.get_line_count() - 1)


class Label(WidgetBase):
    # justification of the lines, and position of the text
    _haligns = dict(left=(Gtk.Justification.LEFT, 0.0),
                    center=(Gtk.Justification.CENTER, 0.5),
                    right=(Gtk.Justification.RIGHT, 1.0))

    def __init__(self, text='', halign='left', style='normal', menu=None):
        super(Label, self).__init__()

        label = Gtk.Label(label=text)
        pad = 2
        label.set_margin_start(pad)
        label.set_margin_end(pad)
        label.set_margin_top(1)
        label.set_margin_bottom(1)
        evbox = Gtk.EventBox()
        evbox.set_border_width(0)
        evbox.props.visible_window = False
        evbox.add(label)

        if halign in self._haligns:
            self._align_text(label, halign)

        evbox.connect("button_press_event", self._cb_redirect)
        self.enable_callback('activated')
        evbox.connect("button_release_event", self._cb_redirect2)
        self.enable_callback('released')

        self.label = label
        self.menu = menu
        self.evbox = evbox
        self.widget = evbox
        if style == 'clickable':
            fr = Gtk.Frame()
            fr.set_shadow_type(Gtk.ShadowType.OUT)
            evbox.props.visible_window = True
            fr.add(evbox)
            self.frame = fr
            self.widget = fr

    def _cb_redirect(self, widget, event):
        # event.button, event.x, event.y
        if event.button == 1:
            self.make_callback('activated')
            return True

        elif event.button == 3 and self.menu is not None:
            menu_w = self.menu.get_widget()
            if menu_w.get_sensitive():
                return menu_w.popup(None, None, None, None,
                                    event.button, event.time)
        return False

    def _cb_redirect2(self, widget, event):
        if event.button == 1:
            self.make_callback('released')
            return True

        return False

    def get_text(self):
        return self.label.get_text()

    def set_text(self, text):
        self.label.set_text(text)

    def set_font(self, font, size=10):
        if isinstance(font, str):
            font = self.get_font(font, size)
        GtkHelp.set_widget_font(self.label, font)

    def set_color(self, bg=None, fg=None):
        if bg is not None:
            # the EventBox is input-only by default (visible_window is
            # False), so it never paints a background; give it a real
            # window so the CSS background-color actually renders
            self.evbox.props.visible_window = True
            GtkHelp.modify_bg(self.evbox, bg)
        if fg is not None:
            # set the label text colour via CSS; the deprecated
            # modify_fg() no longer affects CSS-themed label text
            GtkHelp.modify_fg(self.label, fg)

    def set_halign(self, align):
        align = align.lower()
        if align not in self._haligns:
            raise ValueError(f"Don't understand alignment '{align}'")
        self._align_text(self.label, align)

    def _align_text(self, label, align):
        # NOTE: "justify" only aligns the lines of a text with each other
        justify, xalign = self._haligns[align]
        label.set_justify(justify)
        label.set_xalign(xalign)

    def set_valign(self, align):
        align = align.lower()
        # GtkWidget's valign property positions the label within
        # whatever vertical space the parent allocates — only
        # visible when the parent gives the label more height
        # than the text needs (e.g. inside a stretched Box cell).
        if align == 'top':
            gtk_align = Gtk.Align.START
        elif align == 'center':
            gtk_align = Gtk.Align.CENTER
        elif align == 'bottom':
            gtk_align = Gtk.Align.END
        else:
            raise ValueError(f"Don't understand alignment '{align}'")
        self.label.set_valign(gtk_align)


class HSeparator(WidgetBase):
    """A thin horizontal rule."""
    def __init__(self):
        super().__init__()
        self.widget = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)


class VSeparator(WidgetBase):
    """A thin vertical rule."""
    def __init__(self):
        super().__init__()
        self.widget = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)


class Button(WidgetBase):

    # Class-level default hover colors; a button snapshots these at
    # construction, so bracketing UI creation with set_hover_color(bg, fg)
    # ... set_hover_color(None, None) gives just those buttons a hover
    # highlight.  See set_hover_color().
    _hover_bg = None
    _hover_fg = None

    def __init__(self, text=None, iconpath=None, iconsize=None):
        super(Button, self).__init__()

        w = Gtk.Button()
        self.widget = w

        if iconpath is not None:
            self.set_icon(iconpath, iconsize=iconsize)

        if text is not None:
            self.widget.set_label(text)

        self._set_name(w)
        w.connect('clicked', self._cb_redirect)

        self._bg = None
        self._fg = None
        self._hover_bg = Button._hover_bg
        self._hover_fg = Button._hover_fg
        self._css_provider = None

        self.enable_callback('activated')

        self._apply_style()

    @classmethod
    def set_hover_color(cls, bg=None, fg=None):
        """Set the default hover background/foreground for buttons created
        *after* this call; pass ``(None, None)`` to clear it.  Bracket the
        creation of a group of buttons to give just those buttons a hover
        highlight."""
        cls._hover_bg = bg
        cls._hover_fg = fg

    def set_text(self, text):
        self.widget.set_label(text)

    def get_text(self):
        return self.widget.get_label()

    def set_icon(self, iconpath, iconsize=None):
        wd, ht = 24, 24
        if iconsize is not None:
            wd, ht = iconsize
        pixbuf = GtkHelp.get_icon(iconpath, size=(wd, ht))
        self.widget.set_image(Gtk.Image.new_from_pixbuf(pixbuf))
        # even if there is a label
        self.widget.set_always_show_image(True)

    def set_color(self, bg=None, fg=None):
        """Set this button's base background/foreground."""
        self._bg = bg
        self._fg = fg
        self._apply_style()

    def set_hover(self, bg=None, fg=None):
        """Override this button's hover background/foreground (independent of
        the class-level default); pass ``(None, None)`` to clear it."""
        self._hover_bg = bg
        self._hover_fg = fg
        self._apply_style()

    def _shaded_bg(self, color):
        # A subtle top-lighter / bottom-darker vertical gradient, so the fill
        # reads as shaded rather than flat.
        r, g, b = colors.resolve_color(color)[:3]
        top = colors.get_hex((min(1.0, r + 0.10), min(1.0, g + 0.10),
                              min(1.0, b + 0.10)))
        bot = colors.get_hex((max(0.0, r - 0.10), max(0.0, g - 0.10),
                              max(0.0, b - 0.10)))
        return "linear-gradient(to bottom, {} 0%, {} 100%)".format(top, bot)

    def _style_props(self, bg, fg):
        parts = []
        if bg is not None:
            parts.append("background-image: {};".format(self._shaded_bg(bg)))
        if fg is not None:
            parts.append("color: {};".format(
                colors.get_hex(colors.resolve_color(fg))))
        return " ".join(parts)

    def _apply_style(self):
        myname = self._get_name()
        rules = []
        base = self._style_props(self._bg, self._fg)
        if len(base) > 0:
            rules.append("*.%s { %s }" % (myname, base))
        hover = self._style_props(self._hover_bg, self._hover_fg)
        if len(hover) > 0:
            rules.append("*.%s:hover { %s }" % (myname, hover))
        if self._css_provider is None:
            if len(rules) == 0:
                return
            context = self.widget.get_style_context()
            context.add_class(myname)
            self._css_provider = Gtk.CssProvider()
            context.add_provider(self._css_provider,
                                 Gtk.STYLE_PROVIDER_PRIORITY_USER)
        css_data = "\n".join(rules) if len(rules) > 0 else "*.%s {}" % myname
        self._css_provider.load_from_data(css_data.encode())

    def _cb_redirect(self, *args):
        self.make_callback('activated')


class ComboBox(WidgetBase):
    def __init__(self, editable=False):
        super(ComboBox, self).__init__()

        cb = GtkHelp.ComboBox(has_entry=editable)
        liststore = Gtk.ListStore(GObject.TYPE_STRING)
        cb.set_model(liststore)
        cell = Gtk.CellRendererText()
        cb.pack_start(cell, True)
        cb.add_attribute(cell, 'text', 0)
        if editable:
            cb.set_entry_text_column(0)
            # ENTER in the entry commits the typed value (see
            # _entry_activate_cb); typing alone must not fire 'activated'
            cb.get_child().connect('activate', self._entry_activate_cb)
        self.widget = cb
        self.widget.sconnect('changed', self._cb_redirect)

        self.enable_callback('activated')

    def _cb_redirect(self, widget):
        idx = widget.get_active()
        # Only fire on a real selection.  For an editable combo box, typing
        # in the entry also emits 'changed' but leaves the active index at
        # -1; ENTER there is handled by _entry_activate_cb.
        if idx >= 0:
            self.make_callback('activated', idx)

    def _entry_activate_cb(self, entry):
        # ENTER in the editable entry commits the typed value: resolve it to
        # a model index, appending it (like the Qt backend) if it is a new
        # value, so the index reported to 'activated' is valid and
        # consistent with get_text()/get_index().  set_active() masks its
        # own 'changed' (GtkHelp.ComboBox), so this does not re-enter
        # _cb_redirect.
        idx = self.get_index()
        if idx < 0:
            self.append_text(entry.get_text())
            idx = len(self.widget.get_model()) - 1
        self.widget.set_active(idx)
        self.make_callback('activated', idx)

    def insert_alpha(self, text):
        model = self.widget.get_model()
        for i in range(len(model)):
            if model[i][0] > text:
                self.insert_text(i, text)
                return
        self.append_text(text)

    def append_text(self, text):
        self.insert_text(len(self.widget.get_model()), text)

    def set_dropdown_limit(self, numitems):
        """Show at most `numitems` items at a time in the drop-down list,
        which scrolls to show the rest (0: no limit).  (Does nothing
        here: GTK 3 sizes the list itself, to show all the items that fit
        on the screen, and it scrolls only if there are more.)"""
        pass

    def insert_text(self, idx, text):
        model = self.widget.get_model()
        model.insert(idx, (text, ))
        if len(model) == 1 and not self.widget.get_has_entry():
            # the first item is chosen, unless told otherwise (as in the
            # other widget sets)
            self.widget.set_active(0)

    def delete_alpha(self, text):
        model = self.widget.get_model()
        for i in range(len(model)):
            if model[i][0] == text:
                was_active = (self.widget.get_active() == i)
                del model[i]
                if (was_active and len(model) > 0 and
                        not self.widget.get_has_entry()):
                    # choose the item that takes its place
                    self.widget.set_active(min(i, len(model) - 1))
                return

    def get_alpha(self, idx):
        model = self.widget.get_model()
        text = model[idx][0]
        return text

    def clear(self):
        model = self.widget.get_model()
        model.clear()
        if self.widget.get_has_entry():
            entry = self.widget.get_child()
            entry.set_text('')

    def set_text(self, text):
        model = self.widget.get_model()
        for i in range(len(model)):
            if model[i][0] == text:
                self.widget.set_active(i)
                return

        if self.widget.get_has_entry():
            entry = self.widget.get_child()
            entry.set_text(text)

    # to be deprecated someday
    show_text = set_text

    def set_index(self, index):
        self.widget.set_active(index)

    def get_index(self):
        if self.widget.get_has_entry():
            # Return the index of the item matching the current (possibly
            # typed) text, or -1 if it is not one of the offerings -- e.g. a
            # new value typed but not committed with ENTER.
            text = self.get_text()
            model = self.widget.get_model()
            for i in range(len(model)):
                if model[i][0] == text:
                    return i
            return -1

        return self.widget.get_active()

    def get_text(self):
        if self.widget.get_has_entry():
            entry = self.widget.get_child()
            return entry.get_text()

        idx = self.get_index()
        if idx < 0:
            return ''
        return self.get_alpha(idx)


class SpinBox(WidgetBase):
    def __init__(self, dtype=int):
        super(SpinBox, self).__init__()

        self.dtype = dtype
        self.widget = GtkHelp.SpinButton()
        if dtype is float:
            # (as in Qt; the default is to show, and round to, integers)
            self.widget.set_digits(2)
        self.widget.sconnect('value-changed', self._cb_redirect)

        self.enable_callback('value-changed')

    def _cb_redirect(self, w):
        val = self.dtype(w.get_value())
        self.make_callback('value-changed', val)

    def get_value(self):
        return self.dtype(self.widget.get_value())

    def set_value(self, val):
        self.widget.set_value(val)

    def set_decimals(self, num):
        self.widget.set_digits(num)

    def set_limits(self, minval, maxval, incr_value=1):
        # NOTE: keeps the value, if it is within the limits
        value = min(max(self.widget.get_value(), minval), maxval)
        with self.widget.masked():
            self.widget.get_adjustment().configure(value, minval, maxval,
                                                   incr_value, incr_value, 0)
            # shows the value, even if it is the same as before
            self.widget.set_value(value)


class Slider(WidgetBase):
    def __init__(self, orientation='horizontal', dtype=int, track=False):
        super(Slider, self).__init__()

        self.dtype = dtype

        if orientation == 'horizontal':
            w = GtkHelp.HScale()
            # TEMP: hack because scales don't seem to expand as expected
            w.set_size_request(200, -1)
        else:
            w = GtkHelp.VScale()
            w.set_size_request(-1, 200)
        self.widget = w

        w.set_draw_value(True)
        w.set_value_pos(Gtk.PositionType.BOTTOM)
        # NOTE: what the user sets is rounded to this many decimals
        w.set_digits(0 if dtype is int else 2)
        self._tracking = track
        # the user is holding the mouse button (or touching the slider)
        self._held = False
        # there is a change that we haven't made the callback for
        self._changed = False
        w.sconnect('value-changed', self._cb_redirect)
        w.connect('event', self._event_cb)

        self.enable_callback('value-changed')

    def _cb_redirect(self, range):
        if self._held and not self._tracking:
            # wait until the user lets go of the slider
            self._changed = True
            return
        self.make_callback('value-changed', self.get_value())

    def _event_cb(self, widget, event):
        kind = event.type
        if kind in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType.TOUCH_BEGIN):
            self._held = True
        elif kind in (Gdk.EventType.BUTTON_RELEASE, Gdk.EventType.TOUCH_END,
                      Gdk.EventType.TOUCH_CANCEL, Gdk.EventType.GRAB_BROKEN):
            self._held = False
            if self._changed:
                self._changed = False
                self.make_callback('value-changed', self.get_value())
        return False

    def get_value(self):
        val = self.widget.get_value()
        return int(round(val)) if self.dtype is int else val

    def set_value(self, val):
        self.widget.set_value(val)

    def set_tracking(self, tf):
        """Set whether the callback is made while the user drags the slider
        (`True`) or when the user lets go of it (`False`)."""
        self._tracking = tf

    def set_limits(self, minval, maxval, incr_value=1):
        # NOTE: keeps the value, if it is within the limits
        value = min(max(self.widget.get_value(), minval), maxval)
        with self.widget.masked():
            if self.dtype is not int:
                self.widget.set_digits(slider_digits(incr_value))
            self.widget.get_adjustment().configure(value, minval, maxval,
                                                   incr_value, incr_value, 0)


class Dial(WidgetBase):
    """A knob to choose a number from a range.

    Parameters
    ----------
    dtype : type
        The type of the number: `int` or `float`

    wrap : bool
        Turning it further from one limit goes to the other one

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

    def __init__(self, dtype=float, wrap=False, track=False,
                 dial_value_pos='knob', marks=None, marks_only=False):
        super(Dial, self).__init__()

        w = GtkHelp.ValueDial()
        self.widget = w

        w.set_wrap(wrap)
        w.set_tracking(track)
        w.set_value_pos(dial_value_pos)
        self._marks_only = marks_only
        self._has_limits = False
        self.set_marks(marks)
        self._changed_id = w.connect('value-changed', self._cb_redirect)
        self.dtype = dtype

        self.enable_callback('value-changed')

    def _cb_redirect(self, dial, val):
        ext_val = self.dtype(val)
        self.make_callback('value-changed', ext_val)

    def get_value(self):
        int_val = self.widget.get_value()
        return self.dtype(int_val)

    def set_value(self, val):
        # as with the other widgets, only the user makes the callback
        with self.widget.handler_block(self._changed_id):
            self.widget.set_value(val)

    def set_tracking(self, tf):
        self.widget.set_tracking(tf)

    def set_font(self, font, size=10):
        """Set the font of the value and the marks.  They get larger than
        `size` if the dial is large."""
        if isinstance(font, str):
            font = self.get_font(font, size)
        self.widget.set_font_desc(font)

    def set_dial_value_pos(self, pos):
        """Set where to draw the value: 'none', 'top', 'knob' or 'bottom'."""
        self.widget.set_value_pos(pos)

    def set_marks(self, marks):
        """Mark values around the dial.

        Parameters
        ----------
        marks : list or None
            Values, or (value, label) tuples; `None` for plain ticks.  Those
            outside of the limits are not shown.
        """
        w = self.widget
        w.set_marks_only(False)
        w.set_marks(marks)
        if self._marks_only and len(w.marks) > 0:
            if not self._has_limits:
                w.set_limits(*limits_for_marks(w.marks, w.wrap), 1)
            w.set_marks_only(True)

    def set_limits(self, minval, maxval, incr_value=1):
        self._has_limits = True
        self.widget.set_limits(minval, maxval, incr_value)


class ScrollBar(WidgetBase):
    def __init__(self, orientation='horizontal'):
        super(ScrollBar, self).__init__()

        if orientation == 'horizontal':
            self.widget = Gtk.HScrollbar()
        else:
            self.widget = Gtk.VScrollbar()
        self.widget.set_range(0.0, 100.0)
        self._changed_id = self.widget.connect('value-changed',
                                               self._cb_redirect)

        self.enable_callback('activated')

    def set_value(self, value):
        flt_val = value * 100.0
        with self.widget.handler_block(self._changed_id):
            self.widget.set_value(flt_val)

    def get_value(self):
        return self.widget.get_value() / 100.0

    def _cb_redirect(self, range):
        val = range.get_value() / 100.0
        self.make_callback('activated', val)


class CheckBox(WidgetBase):
    def __init__(self, text=''):
        super(CheckBox, self).__init__()

        self.widget = GtkHelp.CheckButton(text)
        self.widget.sconnect('toggled', self._cb_redirect)

        self.enable_callback('activated')

    def _cb_redirect(self, widget):
        val = widget.get_active()
        self.make_callback('activated', val)

    def set_state(self, tf):
        self.widget.set_active(tf)

    def get_state(self):
        return self.widget.get_active()


class ToggleButton(WidgetBase):
    def __init__(self, text=''):
        super(ToggleButton, self).__init__()

        w = GtkHelp.ToggleButton(text)
        w.set_mode(True)
        self.widget = w
        self.widget.sconnect('toggled', self._cb_redirect)

        self.enable_callback('activated')

    def _cb_redirect(self, widget):
        val = widget.get_active()
        self.make_callback('activated', val)

    def set_state(self, tf):
        self.widget.set_active(tf)

    def get_state(self):
        return self.widget.get_active()


class RadioButton(WidgetBase):
    def __init__(self, text='', group=None):
        super(RadioButton, self).__init__()

        self.widget = GtkHelp.RadioButton(label=text)
        if group is not None:
            self.widget.join_group(group.get_widget())

        # all the buttons of the group
        self._group = weakref.WeakSet() if group is None else group._group
        self._group.add(self)
        self.widget.sconnect('toggled', self._cb_redirect)

        self.enable_callback('activated')

    def _cb_redirect(self, widget):
        val = widget.get_active()
        self.make_callback('activated', val)

    def set_state(self, tf):
        # as with the other widgets, only the user makes the callback.
        # NOTE: this may change another button of the group, too
        with contextlib.ExitStack() as stack:
            for button in list(self._group):
                stack.enter_context(button.widget.masked())
            self.widget.set_active(tf)

    def get_state(self):
        return self.widget.get_active()


class Image(WidgetBase):

    @classmethod
    def get_native_image_from_file(cls, iconpath, size=None, adjust_width=True):
        return GtkHelp.get_image(iconpath, size=size,
                                 adjust_width=adjust_width)

    def __init__(self, native_image=None, style='normal', menu=None):
        super(Image, self).__init__()

        self.image = Gtk.Image()
        if native_image is not None:
            self.image.set_from_pixbuf(native_image)
        self.image.set_property("has-tooltip", True)
        evbox = Gtk.EventBox()
        evbox.add(self.image)
        evbox.connect("button-press-event", self._cb_redirect1)
        evbox.connect("button-release-event", self._cb_redirect2)
        self._action = None
        self.menu = menu
        self.widget = evbox

        self.enable_callback('activated')

    def _cb_redirect1(self, widget, event):
        if event.type == Gdk.EventType.BUTTON_PRESS:
            if event.button == 1:
                self._action = 'click'

            elif event.button == 3 and self.menu is not None:
                menu_w = self.menu.get_widget()
                if menu_w.get_sensitive():
                    return menu_w.popup(None, None, None, None,
                                        event.button, event.time)

    def _cb_redirect2(self, widget, event):
        if event.type == Gdk.EventType.BUTTON_RELEASE:
            if (event.button == 1) and (self._action == 'click'):
                self._action = None
                self.make_callback('activated')

    def _set_image(self, native_image):
        # native_image may be a PixbufAnimation (animated) or something with
        # a get_pixbuf() (static)
        if isinstance(native_image, GdkPixbuf.PixbufAnimation):
            self.image.set_from_animation(native_image)
        else:
            self.image.set_from_pixbuf(native_image.get_pixbuf())

    def load_file(self, img_path, format=None):
        # format ignored at present.  Use an animation for multi-frame
        # (animated) images so they animate; fall back to a static pixbuf.
        anim = GdkPixbuf.PixbufAnimation.new_from_file(img_path)
        if anim.is_static_image():
            pixbuf = GtkHelp.pixbuf_new_from_file(img_path)
            self.image.set_from_pixbuf(pixbuf)
        else:
            self.image.set_from_animation(anim)


class ProgressBar(WidgetBase):
    def __init__(self):
        super(ProgressBar, self).__init__()

        w = Gtk.ProgressBar()
        # GTK3
        # w.set_orientation(Gtk.Orientation.HORIZONTAL)
        # w.set_inverted(False)
        w.set_show_text(True)
        self.widget = w

    def set_value(self, pct):
        pct = float(pct)
        self.widget.set_fraction(pct)
        self.widget.set_text("%d%%" % round(pct * 100.0))


class StatusBar(WidgetBase):
    def __init__(self):
        super(StatusBar, self).__init__()

        sbar = Gtk.Statusbar()
        self.ctx_id = None
        self.widget = sbar
        self.statustask = None

    def clear_message(self):
        self.statustask = None
        if self.ctx_id is not None:
            try:
                self.widget.remove_all(self.ctx_id)
            except Exception:
                pass
            self.ctx_id = None

    def set_message(self, msg_str, duration=10.0):
        try:
            if self.ctx_id is not None:
                self.widget.remove_all(self.ctx_id)
        except Exception:
            pass
        self.ctx_id = self.widget.get_context_id('status')
        self.widget.push(self.ctx_id, msg_str)

        # remove message in about `duration` seconds
        if self.statustask is not None:
            GLib.source_remove(self.statustask)
            self.statustask = None
        if duration > 0.0:
            self.statustask = GLib.timeout_add(int(1000 * duration),
                                               self.clear_message)


def _apply_color_to_cell_gtk(cell, fg, bg, bold=None):
    """Paint one cell renderer from resolved fg/bg/bold values.

    Shared by the TreeView and TableView data functions -- GTK draws
    cells through renderers, so a colour override is applied here at
    render time rather than stored on an item.
    """
    """Apply the resolved colour + weight to a single cell
    renderer.  ``foreground`` only makes sense on
    CellRendererText (icon / toggle cells ignore it);
    ``cell-background`` works on all renderer types."""
    if isinstance(cell, Gtk.CellRendererText):
        if fg is not None:
            cell.set_property('foreground', fg)
            cell.set_property('foreground-set', True)
        else:
            cell.set_property('foreground-set', False)
        # Pango weight: 700 == bold, 400 == normal.  Only set
        # the property when bold is explicitly True/False so
        # cells without a weight override keep theme defaults.
        if bold is True:
            cell.set_property('weight', 700)
            cell.set_property('weight-set', True)
        elif bold is False:
            cell.set_property('weight', 400)
            cell.set_property('weight-set', True)
        else:
            cell.set_property('weight-set', False)
    if bg is not None:
        cell.set_property('cell-background', bg)
        cell.set_property('cell-background-set', True)
    else:
        cell.set_property('cell-background-set', False)


class TreeView(WidgetBase):
    def __init__(self, auto_expand=False, sortable=False, selection='single',
                 use_alt_row_color=False, dragable=False):
        super(TreeView, self).__init__()

        self.auto_expand = auto_expand
        self.sortable = sortable
        self.selection = selection
        self.dragable = dragable
        self.levels = 1
        self.leaf_key = None
        self.leaf_idx = 0
        self.columns = []
        self.datakeys = []
        self.datatypes = []
        # shadow index
        self.shadow = {}
        # Per-cell / row / column / table colour overrides, matching
        # the pg and qt backends.  Rows are identified by their key
        # path, which -- unlike a tree path -- survives sorting.
        # Per-column editing / widget-cell configuration, filled in by
        # setup_table from the column descriptors.
        self.col_specs = []
        self._col_editable = set()
        self._col_widgets = {}
        self._button_press_id = None
        self._cell_styles = {}      # (path, col_key) -> dict(fg, bg, bold)
        self._row_styles = {}       # path -> dict(fg, bg, bold)
        self._column_styles = {}    # col_key -> dict(fg, bg, bold)
        self._table_style = None    # dict(fg, bg, bold) or None
        # id(row values dict) -> its key, so a row's key path can be
        # recovered inside the cell data function without using tree
        # paths, which a sort would invalidate
        self._row_keys = {}
        # a font_asst.Font(family, style, weight) tuple; we only need the
        # CSS attributes here, not a native font object
        self.font = font_asst.parse_font('sans')
        self.fontsize = 10.0
        self.cell_pad_px = 0
        # separate vertical (row) / horizontal (column) cell padding
        self.row_pad_px = 0
        self.col_pad_px = 0
        self.editable = False

        # this widget has a built in ScrollArea to match Qt functionality
        sw = Gtk.ScrolledWindow()
        sw.set_border_width(2)
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.widget = sw

        if self.dragable:
            tv = GtkHelp.MultiDragDropTreeView()
            # enable drag from this widget
            targets = [("text/plain", 0, GtkHelp.DND_TARGET_TYPE_TEXT),
                       ("text/uri-list", 0, GtkHelp.DND_TARGET_TYPE_URIS)]
            tv.enable_model_drag_source(Gdk.ModifierType.BUTTON1_MASK,
                                        targets, Gdk.DragAction.COPY)
            tv.connect("drag-data-get", self._start_drag)
        else:
            tv = GtkHelp.TreeView()

        self._set_name(tv)
        self.tv = tv
        sw.add(self.tv)
        tv.connect('row-activated', self._cb_redirect)
        tv.connect('row-collapsed', self._row_collapsed_cb)
        tv.connect('row-expanded', self._row_expanded_cb)
        # Alternating row colours.  ``set_rules_hint`` is what this used
        # to rely on, but it has been deprecated since GTK 3.14 and the
        # themes ignore it -- so the stripes are painted here, the way
        # the TableView below already does.
        self._alt_row_colors = bool(use_alt_row_color)
        self._alt_index = {}
        self._alt_index_dirty = True
        treeselection = tv.get_selection()
        treeselection.connect('changed', self._selection_cb)
        if self.selection == 'multiple':
            # enable multiple selection
            treeselection.set_mode(Gtk.SelectionMode.MULTIPLE)
        self._selection_shelf = Shelf()
        self._selection_stocker = self._selection_shelf.get_stocker()
        self._silent_expansion_depth = 0

        # Tracks the current sort direction per column index so
        # repeated clicks on the same header toggle ascending/
        # descending — matches qtw's QHeaderView behaviour.
        self._sort_ascending = {}

        for cbname in ('selected', 'activated', 'drag-start',
                       'collapsed', 'expanded', 'sorted',
                       'cell_edited', 'cell_action'):
            self.enable_callback(cbname)
        self.__set_style()

    def setup_table(self, columns, levels, leaf_key):
        self.clear()

        self.columns = columns
        self.levels = levels
        self.leaf_key = leaf_key

        # create the column headers
        specs = [treehelper.normalize_column(col, i)
                 for i, col in enumerate(columns)]
        self.col_specs = specs
        headers = [spec['label'] for spec in specs]
        datakeys = [spec['key'] for spec in specs]
        datatypes = [spec['type'] for spec in specs]

        # Per-column editing and widget cells, as the pg backend takes
        # them.  Tuple/str descriptors set neither, so a caller passing
        # those behaves exactly as before.
        self._col_editable = set(i for i, spec in enumerate(specs)
                                 if spec.get('editable'))
        self._col_widgets = {i: spec for i, spec in enumerate(specs)
                             if spec.get('widget') in _CELL_WIDGETS}
        # a widget column is interactive by nature
        self._col_editable |= set(i for i, spec in self._col_widgets.items()
                                  if spec['widget'] in ('checkbox',
                                                        'combobox'))

        self.datakeys = datakeys
        self.datatypes = datatypes
        self.leaf_idx = datakeys.index(self.leaf_key)
        # make sort functions
        self.cell_sort_funcs = []
        for i, kwd in enumerate(self.datakeys):
            self.cell_sort_funcs.append(self._mksrtfnN(kwd, self.datatypes[i]))

        # Remove old columns, if any
        for col in list(self.tv.get_columns()):
            self.tv.remove_column(col)

        # Set up headers
        for n in range(0, len(self.columns)):
            kwd = self.datakeys[n]
            datakey = self.datakeys[n]
            datatype = self.datatypes[n]
            spec = specs[n]
            wtype = spec.get('widget')
            if wtype == 'checkbox' or datatype == 'check':
                cell = Gtk.CellRendererToggle()
                cell.set_property("activatable", True)
                cell.connect("toggled", self._toggled_cb, datakey, n)
            elif wtype == 'combobox':
                # GTK has no per-cell widget embedding, so a combo
                # column is a CellRendererCombo: the dropdown appears
                # on click rather than sitting permanently in the cell.
                cell = Gtk.CellRendererCombo()
                store = Gtk.ListStore(str)
                for choice in (spec.get('choices') or []):
                    store.append([str(choice)])
                cell.set_property("model", store)
                cell.set_property("text-column", 0)
                cell.set_property("has-entry", False)
                cell.set_property("editable", True)
                cell.connect("edited", self._edited_cb, datakey, n)
            elif wtype == 'progress':
                cell = Gtk.CellRendererProgress()
            elif wtype == 'button':
                # GTK3 has no button cell renderer, so a button column
                # is drawn as centred text and clicks are picked up
                # from the tree's button-press handler below.
                cell = Gtk.CellRendererText()
                cell.set_property("xalign", 0.5)
            elif datatype == 'icon':
                cell = Gtk.CellRendererPixbuf()
            else:
                cell = Gtk.CellRendererText()
                # editability is decided per row in the data function,
                # since an interior's filler cells aren't content
                cell.set_property("editable",
                                  self.editable or n in self._col_editable)
                cell.connect("edited", self._edited_cb, datakey, n)

            cell.set_padding(self.col_pad_px, self.row_pad_px)
            header = headers[n]
            tvc = Gtk.TreeViewColumn(header, cell)
            tvc.set_resizable(True)
            # GtkTreeViewColumn clickability is per column, so a
            # column that opted out with ``sortable: False`` simply
            # never becomes clickable.
            if treehelper.column_is_sortable(spec, self.sortable):
                tvc.connect('clicked', self.sort_cb, n)
                tvc.set_clickable(True)
            fn_data = self._mkcolfnN(n, kwd, datatype)
            tvc.set_cell_data_func(cell, fn_data)
            self._pack_gate_filler(tvc, kwd, spec)
            self.tv.append_column(tvc)

        if any(spec.get('widget') == 'button'
               for spec in self._col_widgets.values()):
            self._connect_button_press()

        treemodel = Gtk.TreeStore(object)
        self.tv.set_model(treemodel)
        self.__set_style()

    def set_tree(self, tree_dict):
        self.clear()

        model = Gtk.TreeStore(object)
        self._add_tree(model, tree_dict)

    def add_tree(self, tree_dict, expand_new=False):
        model = self.tv.get_model()
        self._add_tree(model, tree_dict, expand_new=expand_new)

    def _add_tree(self, model, tree_dict, expand_new=False):
        # rows are about to change, so the stripe map is stale
        self._invalidate_alt_index()

        #self._del_subtree(1, self.shadow, model, tree_dict)
        self._add_subtree(1, self.shadow, model, None, tree_dict,
                          expand_new=expand_new)

        with self._selection_stocker:
            self.tv.set_model(model)

        # rows added just now aren't in the leaf-key index yet
        self._index_row_keys()

        # User wants auto expand?
        if self.auto_expand:
            self.expand_all(True)

    def update_tree(self, tree_dict, expand_new=False):
        model = self.tv.get_model()
        # NOTE: this can deselect items, which isn't the user's doing
        with self._selection_stocker:
            self._del_subtree(1, self.shadow, model, tree_dict)
            self._add_subtree(1, self.shadow, model, None, tree_dict,
                              expand_new=expand_new)
        # rows added just now aren't in the leaf-key index yet
        self._index_row_keys()

    def delete_tree(self, tree_dict, prune_empty=True):
        """Delete the nodes named by `tree_dict` from the TreeView.

        `tree_dict` is a nested dict of keys mirroring the loaded tree.  A
        key mapping to an empty dict (or None) removes that node together
        with its whole subtree; a key mapping to a non-empty dict is
        descended into so that only the named descendants are removed.
        Keys absent from the loaded tree are ignored.  When `prune_empty`
        is True, a branch left childless by the deletion is removed as well,
        cascading upward.

        Selection on surviving items is preserved.
        """
        self._invalidate_alt_index()
        before = [tuple(p) for p in self.get_selected_paths()]
        model = self.tv.get_model()
        treeselection = self.tv.get_selection()
        with self._selection_stocker:
            self._delete_subtree(1, self.shadow, model, tree_dict,
                                 prune_empty)
            survivors = [p for p in before if self._path_in_shadow(p)]
            # restore selection on the surviving previously-selected items
            for p in survivors:
                treeselection.select_iter(self._path_to_item(list(p)))

    def _delete_subtree(self, level, shadow, model, spec, prune_empty):
        """Remove the nodes named by `spec`; return the number removed."""
        count = 0
        for key, sub in spec.items():
            bnch = shadow.get(key)
            if bnch is None:
                continue                      # not loaded; nothing to delete
            if not sub or bnch.terminal:
                model.remove(bnch.item)       # removes the whole subtree
                del shadow[key]
                count += 1
            else:
                count += self._delete_subtree(level + 1, bnch.node, model,
                                              sub, prune_empty)
                if prune_empty and len(bnch.node) == 0:
                    model.remove(bnch.item)
                    del shadow[key]
                    count += 1
        return count

    def _path_in_shadow(self, path):
        """Return True if `path` still resolves in the shadow index."""
        if not path:
            return False
        s = self.shadow
        for name in path[:-1]:
            bnch = s.get(name)
            if bnch is None:
                return False
            s = bnch.node
        return path[-1] in s

    def _del_subtree(self, level, shadow, model, tree):
        """prune elements from widget that are not in the new tree"""

        for key in list(shadow.keys()):
            bnch = shadow[key]
            if key not in tree:
                item_iter = bnch.item
                del shadow[key]
                model.remove(item_iter)

            else:
                if level < self.levels:
                    # an interior's own column values are not rows
                    _, children = treehelper.split_node(tree[key])
                    self._del_subtree(level + 1, bnch.node, model, children)

    def _add_subtree(self, level, shadow, model, parent_item, tree,
                     expand_new=False):
        """add/update elements from widget that are in the new tree"""

        expand_paths = []

        for key in tree:
            node = tree[key]
            if level >= self.levels:
                # leaf node
                try:
                    bnch = shadow[key]
                    item_iter = bnch.item
                    # bnch.node = node
                    bnch.node.update(node)
                    bnch.supplied = treehelper.supplied_keys(bnch.node,
                                                             self.datakeys)

                except KeyError:
                    # new item
                    item_iter = model.append(parent_item, [node])
                    supplied = treehelper.supplied_keys(node,
                                                        self.datakeys)
                    shadow[key] = Bunch.Bunch(node=node, item=item_iter,
                                              terminal=True,
                                              supplied=supplied)

            else:
                # An interior node may carry column values of its own,
                # so a parent row can show data and not just its key.
                # Columns it says nothing about stay blank, and the
                # first falls back to the key -- which is what these
                # rows have always shown.
                values, children = treehelper.split_node(node)
                display = treehelper.row_values(values, self.datakeys,
                                                key=key)
                # carry any non-column fields too (visible_key and
                # friends name row fields that aren't columns)
                for field, value in values.items():
                    if field not in display:
                        display[field] = value
                try:
                    # shadow node already exists
                    bnch = shadow[key]
                    item = bnch.item
                    d = bnch.node
                    # update in place: the model holds this very dict,
                    # and its identity is how the row is recognised
                    bnch.display.clear()
                    bnch.display.update(display)
                    bnch.supplied = set(values.keys())

                except KeyError:
                    # new node.  NOTE: append under parent_item, not at
                    # the root -- a tree deeper than two levels used to
                    # put its middle rows at the top level.
                    item = model.append(parent_item, [display])
                    d = {}
                    shadow[key] = Bunch.Bunch(node=d, item=item,
                                              terminal=False,
                                              display=display,
                                              supplied=set(values.keys()))

                    if expand_new:
                        #self.tv.expand_row(model.get_path(item), True)
                        expand_paths.append(model.get_path(item))

                # recurse for non-leaf interior node
                self._add_subtree(level + 1, d, model, item, children)

        # NOTE: for some reason, we need to do the expansion of rows at
        # the end
        with self._silent_expansion():
            for path in expand_paths:
                self.tv.expand_row(path, False)

    def _selection_cb(self, treeselection):
        # NOTE: hack to get around recursive handling of selection
        # callback
        if self._selection_shelf.is_blocked():
            return

        model, paths = treeselection.get_selected_rows()
        iter_lst = []
        for path in paths:
            item = model.get_iter(path)
            if model.iter_has_child(item):
                continue
            else:
                iter_lst.append(item)

        res_dict = {}
        for item in iter_lst:
            self._get_item(res_dict, item)

        self.make_callback('selected', res_dict)

    def _cb_redirect(self, treeview, path, column):
        model = treeview.get_model()
        item = model.get_iter(path)
        res_dict = {}
        self._get_item(res_dict, item)
        self.make_callback('activated', res_dict)

    def _get_children(self, iter_list, model, item_iter, status='all'):
        child_iter = model.iter_children(item_iter)
        while child_iter is not None:
            if model.iter_has_child(child_iter):
                m_path = model.get_path(child_iter)
                if m_path is None:
                    continue
                if (status == 'all' or
                    (status == 'expanded' and self.tv.row_expanded(m_path)) or
                    (status == 'collapsed' and not self.tv.row_expanded(m_path))):
                    self._get_children(iter_list, model, child_iter)
            else:
                iter_list.append(child_iter)
            child_iter = model.iter_next(child_iter)

    def get_children(self, status='all'):
        item_list = []
        model = self.tv.get_model()
        for key, bnch in self.shadow.items():
            item = bnch.item
            m_path = model.get_path(item)
            if m_path is None:
                continue
            if (status == 'all' or
                (status == 'expanded' and self.tv.row_expanded(m_path)) or
                (status == 'collapsed' and not self.tv.row_expanded(m_path))):
                self._get_children(item_list, model, item, status=status)

        res_dict = {}
        for item in item_list:
            self._get_item(res_dict, item)
        return res_dict

    @contextlib.contextmanager
    def _silent_expansion(self):
        """While in this context, expanding or collapsing items doesn't make
        the 'expanded' and 'collapsed' callbacks.

        This is for changes made by the program: only the user's make them.
        """
        self._silent_expansion_depth += 1
        try:
            yield
        finally:
            self._silent_expansion_depth -= 1

    def _row_collapsed_cb(self, treeview, item_iter, path):
        self._invalidate_alt_index()
        if self._silent_expansion_depth == 0:
            self.make_callback('collapsed', self._get_path(item_iter))

    def _row_expanded_cb(self, treeview, item_iter, path):
        self._invalidate_alt_index()
        if self._silent_expansion_depth == 0:
            self.make_callback('expanded', self._get_path(item_iter))

    def get_expanded(self):
        """Returns a list of paths of all the expanded nodes."""
        return self._get_nodes_by_expansion(True)

    def get_collapsed(self):
        """Returns a list of paths of all the collapsed nodes."""
        return self._get_nodes_by_expansion(False)

    def _get_nodes_by_expansion(self, expanded):
        """Get the paths of the nodes that have children and are expanded
        (if `expanded` is `True`) or collapsed (otherwise)."""
        res_list = []

        def check(model, m_path, item):
            if (model.iter_has_child(item) and
                    bool(self.tv.row_expanded(m_path)) == expanded):
                res_list.append(self._get_path(item))
            return False

        model = self.tv.get_model()
        if model is not None:
            model.foreach(check)
        return res_list

    def expand_all(self, tf):
        with self._silent_expansion():
            if tf:
                self.tv.expand_all()
            else:
                self.tv.collapse_all()

    def _get_path(self, item):
        if item is None:
            return []

        model = self.tv.get_model()
        if not model.iter_has_child(item):
            # child node, so append my name to parent's path
            path_rest = self._get_path(model.iter_parent(item))
            d = model.get_value(item, 0)
            if isinstance(d, str):
                myname = d
            else:
                myname = d[self.leaf_key]
            path_rest.append(myname)
            return path_rest

        # non-leaf node case.  An interior row now holds its own values
        # dict, so its key comes from the row index rather than from
        # the stored value (which used to be the key string).
        value = model.get_value(item, 0)
        if isinstance(value, str):
            myname = value
        else:
            myname = self._row_keys.get(id(value), value)
        path_rest = self._get_path(model.iter_parent(item))
        path_rest.append(myname)
        return path_rest

    def _get_item(self, res_dict, item):
        # from the model iter `item`, return the item via a path
        # in the dictionary `res_dict`
        path = self._get_path(item)
        d, s = res_dict, self.shadow
        for name in path[:-1]:
            d = d.setdefault(name, {})
            s = s[name].node

        dst_key = path[-1]
        d[dst_key] = s[dst_key].node

    def get_selected(self):
        """Get a dict of selected items."""
        treeselection = self.tv.get_selection()
        model, pathlist = treeselection.get_selected_rows()
        res_dict = {}
        for path in pathlist:
            item = model.get_iter(path)
            if model.iter_has_child(item):
                # only leaf nodes can be selected
                continue
            self._get_item(res_dict, item)
        return res_dict

    def get_selected_paths(self):
        """Get a list of selected paths.
        NOTE: this returns both leaves and branches (leaf paths are
        longer)
        """
        treeselection = self.tv.get_selection()
        model, pathlist = treeselection.get_selected_rows()
        paths = []
        for path in pathlist:
            item = model.get_iter(path)
            paths.append(self._get_path(item))
        return paths

    def clear(self):
        model = Gtk.TreeStore(object)
        with self._selection_stocker:
            self.tv.set_model(model)
        self.shadow = {}
        self._invalidate_alt_index()
        # the rows those overrides referred to are gone; the column and
        # table layers aren't row-specific, so they survive (matching
        # the pg and qt backends)
        self._cell_styles = {}
        self._row_styles = {}
        self._row_keys = {}

    def clear_selection(self):
        treeselection = self.tv.get_selection()
        with self._selection_stocker:
            treeselection.unselect_all()

    def select_paths(self, paths, state=True):
        with self._selection_stocker:
            treeselection = self.tv.get_selection()
            model = self.tv.get_model()
            for path in paths:
                item = self._path_to_item(path)
                if state:
                    parent = model.iter_parent(item)
                    if parent is not None:
                        # NOTE: Gtk can't select a row that isn't shown
                        with self._silent_expansion():
                            self.tv.expand_to_path(model.get_path(parent))
                    treeselection.select_iter(item)
                else:
                    treeselection.unselect_iter(item)

    def select_path(self, path, state=True):
        self.select_paths([path], state=state)

    def set_selected(self, items):
        """Select exactly the rows named by ``items`` (key paths),
        replacing whatever was selected before."""
        self.clear_selection()
        self.select_paths(list(items or []), True)

    # ----- cell-level selection -----------------------------------
    #
    # A cell mode -- selecting individual cells rather than whole rows,
    # with a cell cursor and clipboard -- exists on the gtk4 and pg trees
    # and on every backend's TableView, but not here: this tree is a
    # GtkTreeView, which selects rows.  The methods are declared so a
    # caller that reaches for them is told what is going on rather than
    # meeting an AttributeError.

    _NO_CELL_MODE = ("gtk3's TreeView selects rows, not cells; "
                     "cell selection is available on its TableView, or "
                     "on the gtk4 and pg TreeView")

    def _no_cell_mode(self):
        raise NotImplementedError(self._NO_CELL_MODE)

    def select_cell(self, path, col_key, state=True):
        self._no_cell_mode()

    def select_cells(self, cells, state=True):
        self._no_cell_mode()

    def clear_cell_selection(self):
        self._no_cell_mode()

    def get_selected_cells(self):
        self._no_cell_mode()

    def copy_selection(self):
        self._no_cell_mode()

    def cut_selection(self):
        self._no_cell_mode()

    def paste_selection(self):
        self._no_cell_mode()

    def set_editable(self, tf):
        """Make every text column editable (or not).  Per-row gating --
        an interior's filler cells are never editable -- still applies,
        in the column data function."""
        self.editable = bool(tf)
        self._apply_editable_flags()

    def set_column_editable(self, col, tf):
        """Make one column editable, named by index or by key."""
        idx = col if isinstance(col, int) else self.datakeys.index(col)
        if tf:
            self._col_editable.add(idx)
        else:
            self._col_editable.discard(idx)
        self._apply_editable_flags()

    def _apply_editable_flags(self):
        """Push the table-wide / per-column flags onto the renderers.

        setup_table sets these when it builds the columns, so changing
        them afterwards has to reach the renderers that already exist.
        """
        for n, tvc in enumerate(self.tv.get_columns()):
            for cell in tvc.get_cells():
                if isinstance(cell, Gtk.CellRendererText):
                    cell.set_property("editable",
                                      self.editable or n in self._col_editable)
        self.tv.queue_draw()

    def select_all(self, state=True):
        treeselection = self.tv.get_selection()
        with self._selection_stocker:
            if not state:
                treeselection.unselect_all()
            else:
                treeselection.select_all()

    def highlight_path(self, path, onoff, font_color='green'):
        item = self._path_to_item(path)  # noqa
        # TODO

    def set_font(self, font, size=10):
        # This is a CSS-styled widget, so we need the font family/style/
        # weight, not a native font object.  A string spec ("family",
        # "family;style;weight") is parsed via font_asst into a Font tuple
        # (family, style, weight); a Font is used as-is.
        if isinstance(font, str):
            font = font_asst.parse_font(font)
        self.font = font
        self.fontsize = size
        self.__set_style()

    def set_cell_padding(self, px):
        self.cell_pad_px = int(px)
        self.row_pad_px = self.col_pad_px = int(px)
        self._apply_cell_padding()
        self.__set_style()

    def set_row_spacing(self, px):
        # vertical padding inside each cell (controls row height)
        self.row_pad_px = int(px)
        self._apply_cell_padding()

    def set_column_spacing(self, px):
        # horizontal padding inside each cell
        self.col_pad_px = int(px)
        self._apply_cell_padding()

    def _apply_cell_padding(self):
        # update the (xpad, ypad) on existing cell renderers so a spacing
        # change takes effect without rebuilding the table.  Note: the
        # columns live on the GtkTreeView (self.tv), not the
        # ScrolledWindow wrapper (self.widget).
        for column in self.tv.get_columns():
            for cell in column.get_cells():
                cell.set_padding(self.col_pad_px, self.row_pad_px)
        self.tv.queue_resize()

    def _path_to_item(self, path):
        s = self.shadow
        for name in path[:-1]:
            s = s[name].node
        item = s[path[-1]].item
        return item

    def scroll_to_path(self, path):
        item = self._path_to_item(path)
        model = self.tv.get_model()
        treepath = model.get_path(item)
        self.tv.scroll_to_cell(treepath, use_align=True, row_align=0.5)

    def scroll_to_end(self):
        model = self.tv.get_model()
        num_rows = model.iter_n_children()
        item = model.iter_nth_child(None, num_rows - 1)
        treepath = model.get_path(item)
        self.tv.scroll_to_cell(treepath, use_align=True, row_align=0.5)

    def sort_on_column(self, i):
        model = self.tv.get_model()
        model.set_sort_column_id(i, Gtk.SortType.ASCENDING)

    def set_column_width(self, i, width):
        col = self.tv.get_column(i)
        col.set_max_width(width)

    def set_column_widths(self, lwidths):
        for i, width in enumerate(lwidths):
            if width is not None:
                self.set_column_width(i, width)

    def set_optimal_column_widths(self):
        self.tv.columns_autosize()

    def get_column_widths(self):
        res = []
        for i, _ in enumerate(self.columns):
            col = self.tv.get_column(i)
            res.append(col.get_width())
        return res

    def set_path_background(self, path, bgcolor, alpha=1.0):
        # TODO
        pass

    def __set_style(self):
        myname = self._get_name()
        # expand the family to a CSS fallback list of registered
        # substitutes, since Pango/GTK can't resolve an alias like
        # 'fixed' from a single CSS font-family
        family = font_asst.get_css_family_list(self.font.family)
        style = f"""
        .{myname} {{
            font-family: {family};
            font-size: {self.fontsize}pt;
            font-style: {self.font.style};
            font-weight: {self.font.weight};
        }}
        """
        context = self.widget.get_style_context()
        context.add_class(myname)
        css_provider = Gtk.CssProvider()
        css_provider.load_from_data(style.encode())
        context.add_provider(css_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)

    def set_header_font(self, font, size=10):
        """Set the column-header font.  Headers use the default font unless
        set here; pass a bold font to embolden them.  Accepts a font spec
        string or a ``font_asst.Font``."""
        if isinstance(font, str):
            font = font_asst.parse_font(font)
        family = font_asst.get_css_family_list(font.family)
        myname = self._get_name()
        style = (".%s header button { font-family: %s; font-size: %spt; "
                 "font-style: %s; font-weight: %s; }" %
                 (myname, family, size, font.style, font.weight))
        context = self.widget.get_style_context()
        context.add_class(myname)
        old = getattr(self, '_header_css_provider', None)
        if old is not None:
            context.remove_provider(old)
        provider = Gtk.CssProvider()
        provider.load_from_data(style.encode())
        context.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        self._header_css_provider = provider

    def sort_cb(self, column, idx):
        treeview = column.get_tree_view()
        model = treeview.get_model()
        # Toggle direction if this column was already the active
        # sort target; otherwise default to ascending.
        ascending = not self._sort_ascending.get(idx, False)
        self._sort_ascending = {idx: ascending}
        order = (Gtk.SortType.ASCENDING if ascending
                 else Gtk.SortType.DESCENDING)
        fn = self.cell_sort_funcs[idx]
        model.set_sort_func(idx, fn)
        model.set_sort_column_id(idx, order)
        # Fire 'sorted' with the column key (not index), to match
        # the qtw / pgw TableView signature.
        col_key = (self.datakeys[idx]
                   if 0 <= idx < len(self.datakeys) else idx)
        self.make_callback('sorted', col_key, ascending)
        return True

    def _cmp(self, val1, val2, datatype='str'):
        # Empty strings always sort last regardless of direction —
        # matching the qtw TreeWidgetItem.__lt__ behaviour.
        a_empty = (isinstance(val1, str) and val1 == '')
        b_empty = (isinstance(val2, str) and val2 == '')
        if a_empty and not b_empty:
            return 1
        if b_empty and not a_empty:
            return -1

        if datatype in ('int', 'integer'):
            try:
                a, b = int(val1), int(val2)
                return (a > b) - (a < b)
            except (ValueError, TypeError):
                pass
        elif datatype in ('float', 'number'):
            try:
                a, b = float(val1), float(val2)
                return (a > b) - (a < b)
            except (ValueError, TypeError):
                pass
        elif datatype in ('bool', 'boolean', 'check'):
            a, b = _coerce_bool(val1), _coerce_bool(val2)
            return (a > b) - (a < b)

        # Default ('str' or unknown): preserve legacy "try numeric,
        # fall back to case-insensitive string" heuristic.
        if isinstance(val1, str):
            a, b = val1.lower(), val2.lower() if isinstance(val2, str) else val2
            try:
                a, b = float(a), float(b)
            except (ValueError, TypeError):
                pass
            return (a > b) - (a < b)
        # Non-string, non-typed: fall back to direct comparison.
        try:
            return (val1 > val2) - (val1 < val2)
        except TypeError:
            return 0

    def _mksrtfnN(self, kwd, datatype):
        def fn(*args):
            model, iter1, iter2 = args[:3]
            bnch1 = model.get_value(iter1, 0)
            bnch2 = model.get_value(iter2, 0)
            if isinstance(bnch1, str) or isinstance(bnch2, str):
                return self._cmp(bnch1, bnch2, datatype=datatype)
            val1 = bnch1.get(kwd, '')
            val2 = bnch2.get(kwd, '')
            return self._cmp(val1, val2, datatype=datatype)
        return fn

    # ----- per-cell / row / column / table colour overrides ---------
    #
    # Same API as the pg and qt backends.  GTK paints cells through a
    # per-column data function rather than per-item brushes, so the
    # overrides are resolved at render time in ``_mkcolfnN`` below.

    @staticmethod
    def _style_path(path):
        """Hashable form of a path, for use as a style-map key."""
        return tuple(path) if isinstance(path, (list, tuple)) else (path,)

    def _index_row_keys(self, shadow=None):
        """Map id(row object) -> key for every row currently loaded.

        The model holds a values dict per row, and that object's
        identity is how the cell data function recognises the row --
        tree paths would go stale the moment the view is sorted.  Both
        kinds are indexed: a leaf is stored as the caller's node dict,
        an interior as the display dict built for it.  Both are updated
        in place on refresh, so the identities survive.
        """
        if shadow is None:
            self._row_keys = {}
            shadow = self.shadow
        for key, bnch in shadow.items():
            if getattr(bnch, 'terminal', False):
                self._row_keys[id(getattr(bnch, 'node', None))] = key
                continue
            display = getattr(bnch, 'display', None)
            if display is not None:
                self._row_keys[id(display)] = key
            node = getattr(bnch, 'node', None)
            if isinstance(node, dict):
                self._index_row_keys(node)

    def _key_path_for_iter(self, model, iter):
        """The key path of a model row, built from the row itself and
        its ancestors.  Independent of tree paths, so it survives the
        reordering a sort does."""
        parts = []
        it = iter
        while it is not None:
            value = model.get_value(it, 0)
            if isinstance(value, (dict, Bunch.Bunch)):
                key = self._row_keys.get(id(value))
                if key is None:
                    return None
                parts.append(key)
            else:
                # a row from before interiors carried values
                parts.append(str(value))
            it = model.iter_parent(it)
        parts.reverse()
        return tuple(parts)

    def _resolve_style(self, path_key, col_key):
        """Merge the four layers for one cell, most specific first."""
        fg = bg = bold = None
        for layer in (self._cell_styles.get((path_key, col_key)),
                      self._row_styles.get(path_key),
                      self._column_styles.get(col_key),
                      self._table_style):
            if not layer:
                continue
            if fg is None:
                fg = layer.get('fg')
            if bg is None:
                bg = layer.get('bg')
            if bold is None:
                bold = layer.get('bold')
        return fg, bg, bold

    @staticmethod
    def _style_or_none(fg, bg, bold):
        if fg is None and bg is None and bold is None:
            return None
        return dict(fg=fg, bg=bg, bold=bold)

    def _has_styles(self):
        return bool(self._cell_styles or self._row_styles or
                    self._column_styles or self._table_style)

    def _redraw_cells(self):
        """Ask GTK to re-run the data functions."""
        self._index_row_keys()
        self.tv.queue_draw()

    def set_cell_color(self, path, col_key, fg=None, bg=None, bold=None):
        """Set the colour of a single cell.  Passing all of fg/bg/bold
        as None clears the cell-level override."""
        key = (self._style_path(path), col_key)
        style = self._style_or_none(fg, bg, bold)
        if style is None:
            self._cell_styles.pop(key, None)
        else:
            self._cell_styles[key] = style
        self._redraw_cells()

    def set_row_color(self, path, fg=None, bg=None, bold=None):
        """Set the colour of a whole row."""
        key = self._style_path(path)
        style = self._style_or_none(fg, bg, bold)
        if style is None:
            self._row_styles.pop(key, None)
        else:
            self._row_styles[key] = style
        self._redraw_cells()

    def set_column_color(self, col_key, fg=None, bg=None, bold=None):
        """Set the colour of a whole column."""
        style = self._style_or_none(fg, bg, bold)
        if style is None:
            self._column_styles.pop(col_key, None)
        else:
            self._column_styles[col_key] = style
        self._redraw_cells()

    def set_table_color(self, fg=None, bg=None, bold=None):
        """Set the colour of the whole tree (lowest-precedence layer)."""
        self._table_style = self._style_or_none(fg, bg, bold)
        self._redraw_cells()

    def clear_cell_color(self, path, col_key):
        self._cell_styles.pop((self._style_path(path), col_key), None)
        self._redraw_cells()

    def clear_row_color(self, path):
        self._row_styles.pop(self._style_path(path), None)
        self._redraw_cells()

    def clear_column_color(self, col_key):
        self._column_styles.pop(col_key, None)
        self._redraw_cells()

    def clear_all_colors(self):
        self._cell_styles = {}
        self._row_styles = {}
        self._column_styles = {}
        self._table_style = None
        self._redraw_cells()

    def set_colors(self, spec):
        """Apply many overrides at once, matching the pg backend's
        batch call.  See ``TreeView.set_colors`` there for the spec."""
        if not isinstance(spec, dict):
            return
        if spec.get('clear'):
            self._cell_styles = {}
            self._row_styles = {}
            self._column_styles = {}
            self._table_style = None
        for entry in (spec.get('cells') or []):
            key = (self._style_path(entry.get('path')), entry.get('col_key'))
            style = self._style_or_none(entry.get('fg'), entry.get('bg'),
                                        entry.get('bold'))
            if style is None:
                self._cell_styles.pop(key, None)
            else:
                self._cell_styles[key] = style
        for entry in (spec.get('rows') or []):
            key = self._style_path(entry.get('path'))
            style = self._style_or_none(entry.get('fg'), entry.get('bg'),
                                        entry.get('bold'))
            if style is None:
                self._row_styles.pop(key, None)
            else:
                self._row_styles[key] = style
        for entry in (spec.get('columns') or []):
            style = self._style_or_none(entry.get('fg'), entry.get('bg'),
                                        entry.get('bold'))
            if style is None:
                self._column_styles.pop(entry.get('col_key'), None)
            else:
                self._column_styles[entry.get('col_key')] = style
        if 'table' in spec:
            table = spec.get('table') or {}
            self._table_style = self._style_or_none(
                table.get('fg'), table.get('bg'), table.get('bold'))
        self._redraw_cells()

    def _mkcolfnN(self, idx, kwd, datatype):
        def fn(*args):
            column, cell, model, iter = args[:4]
            bnch = model.get_value(iter, 0)
            if isinstance(bnch, (Bunch.Bunch, dict)):
                # every row -- leaf or interior -- holds its column
                # values; ones it didn't supply render blank
                value = bnch.get(kwd, '')
            else:
                # a row stored before interiors carried values
                value = bnch if idx == 0 else ''

            if isinstance(cell, Gtk.CellRendererPixbuf):
                if datatype == 'icon':
                    # the 'pixbuf' property needs a GdkPixbuf (a GObject) or
                    # None; an empty/non-leaf cell value ('' or None) would
                    # raise "expected GObject but got ''", so coerce any
                    # non-GObject to None
                    if not isinstance(value, GObject.GObject):
                        value = None
                    cell.set_property('pixbuf', value)
            elif isinstance(cell, Gtk.CellRendererToggle):
                cell.set_property('active', bool(value))
            elif isinstance(cell, Gtk.CellRendererProgress):
                spec = self._col_widgets.get(idx, {})
                lo = spec.get('min', 0) or 0
                hi = spec.get('max', 100)
                hi = 100 if hi is None else hi
                try:
                    pct = (float(value) - lo) * 100.0 / (float(hi) - lo)
                except (TypeError, ValueError, ZeroDivisionError):
                    pct = 0.0
                cell.set_property('value', int(max(0, min(100, pct))))
            else:
                spec_w = self._col_widgets.get(idx, {})
                if spec_w.get('widget') == 'button':
                    label = spec_w.get('text') or ''
                    if value not in (None, ''):
                        label = str(value)
                    cell.set_property('text', label)
                else:
                    # text cell, by process of elimination
                    cell.set_property('text', str(value))

            # Per-row gating.  A renderer draws every row of its column,
            # so these have to be set for each one: a column the row
            # never supplied is filler rather than content and isn't
            # editable, and visible_key / enabled_key confine a control
            # to the rows it belongs on.
            spec = self._col_widgets.get(idx)
            supplied = self._row_supplied(bnch)
            if idx in self._col_editable or spec is not None:
                editable = kwd in supplied
                vis_key = (spec or {}).get('visible_key')
                if vis_key is not None:
                    editable = editable and bool(
                        self._row_field(bnch, vis_key))
                if isinstance(cell, Gtk.CellRendererToggle):
                    cell.set_property('activatable', editable)
                elif not isinstance(cell, (Gtk.CellRendererPixbuf,
                                           Gtk.CellRendererProgress)):
                    cell.set_property('editable', editable)
            if spec is not None:
                vis_key = spec.get('visible_key')
                if vis_key is not None:
                    cell.set_property(
                        'visible', bool(self._row_field(bnch, vis_key)))
                enabled_key = spec.get('enabled_key')
                if enabled_key is not None:
                    cell.set_property(
                        'sensitive',
                        bool(self._row_field(bnch, enabled_key, True)))

            # Per-cell / row / column / table colour overrides.  A
            # renderer is shared by every row of its column, so its
            # properties are always set -- to None when this cell has no
            # override -- or it would keep the previous row's colour.
            fg = bg = bold = None
            if self._has_styles():
                path_key = self._key_path_for_iter(model, iter)
                if path_key is not None:
                    fg, bg, bold = self._resolve_style(path_key, kwd)
            if bg is None and self._alt_row_colors:
                bg = self._alt_row_bg_for(model, iter)
            _apply_color_to_cell_gtk(cell, fg, bg, bold)
        return fn

    # Stripe palette, matching the TableView's.
    _ALT_ROW_BG_EVEN = '#ffffff'
    _ALT_ROW_BG_ODD = '#f4f4f4'

    def _alt_row_bg_for(self, model, iter):
        """The stripe colour for a row, by its position on screen.

        A tree stripes by *visible* row -- children included, and only
        while their parent is expanded -- so the index cannot come from
        the path the way a flat table's can.  The map is rebuilt when
        the rows or the expansion change, not per cell.
        """
        if self._alt_index_dirty:
            self._rebuild_alt_index(model)
        path = model.get_path(iter)
        if path is None:
            return None
        idx = self._alt_index.get(path.to_string())
        if idx is None:
            return None
        return self._ALT_ROW_BG_ODD if idx % 2 else self._ALT_ROW_BG_EVEN

    def _rebuild_alt_index(self, model):
        self._alt_index = {}
        counter = [0]

        def walk(parent_iter):
            child = model.iter_children(parent_iter)
            while child is not None:
                path = model.get_path(child)
                self._alt_index[path.to_string()] = counter[0]
                counter[0] += 1
                if (model.iter_has_child(child) and
                        self.tv.row_expanded(path)):
                    walk(child)
                child = model.iter_next(child)

        walk(None)
        self._alt_index_dirty = False

    def _invalidate_alt_index(self):
        self._alt_index_dirty = True
        if self._alt_row_colors and self.tv is not None:
            self.tv.queue_draw()

    def _start_drag(self, treeview, context, selection,
                    info, timestamp):
        res_dict = self.get_selected()
        drag_pkg = DragPackage(self.tv, selection)
        self.make_callback('drag-start', drag_pkg, res_dict)
        drag_pkg.start_drag()

    def _connect_button_press(self):
        """Watch for clicks so a button column can report them."""
        if getattr(self, '_button_press_id', None) is None:
            self._button_press_id = self.tv.connect(
                'button-press-event', self._on_tree_button_press)

    def _on_tree_button_press(self, treeview, event):
        """Fire cell_action when a button cell is clicked.

        GTK3 draws these as text, so there is no widget to connect to;
        the click has to be located in the view instead.
        """
        hit = treeview.get_path_at_pos(int(event.x), int(event.y))
        if hit is None:
            return False
        path, column, _cx, _cy = hit
        try:
            idx = treeview.get_columns().index(column)
        except ValueError:
            return False
        spec = self._col_widgets.get(idx)
        if spec is None or spec.get('widget') != 'button':
            return False

        model = treeview.get_model()
        item = model.get_iter(path)
        row = model.get_value(item, 0)
        col_key = self.datakeys[idx]
        if col_key not in self._row_supplied(row):
            return False
        vis_key = spec.get('visible_key')
        if vis_key is not None and not self._row_field(row, vis_key):
            return False
        enabled_key = spec.get('enabled_key')
        if enabled_key is not None and not self._row_field(row, enabled_key,
                                                           True):
            return False

        self.make_callback('cell_action', self._get_path(item), col_key)
        return True

    def _row_supplied(self, row):
        """The column keys a row actually provided."""
        if isinstance(row, (dict, Bunch.Bunch)):
            return set(row.keys())
        return set()

    def _pack_gate_filler(self, tvc, kwd, spec):
        """Pack a blank stand-in renderer into a gated widget column.

        A renderer switched off draws nothing at all -- not even its
        cell background -- so a row where ``visible_key`` hides the
        control would show an unpainted gap in an otherwise coloured
        row.  The stand-in takes the cell on exactly those rows (the
        two are never visible at once) and carries the colour.
        """
        if spec is None or spec.get('visible_key') is None:
            return
        filler = Gtk.CellRendererText()
        tvc.pack_start(filler, True)
        tvc.set_cell_data_func(filler,
                               self._mk_gate_filler_colfn(kwd, spec))

    def _mk_gate_filler_colfn(self, kwd, spec):
        """Cell-data-func for the stand-in packed by
        ``_pack_gate_filler``."""
        visible_key = spec['visible_key']

        def fn(column, cell, model, iter, _data=None):
            bnch = model.get_value(iter, 0)
            shown = bool(self._row_field(bnch, visible_key, True))
            cell.set_property('visible', not shown)
            cell.set_property('text', '')
            fg, bg, bold = self._filler_colors(model, iter, kwd)
            _apply_color_to_cell_gtk(cell, None, bg, None)
        return fn

    def _filler_colors(self, model, iter, kwd):
        """The colour the stand-in should paint -- the same cascade the
        column's own cell-data-func resolves."""
        fg = bg = bold = None
        if self._has_styles():
            path_key = self._key_path_for_iter(model, iter)
            if path_key is not None:
                fg, bg, bold = self._resolve_style(path_key, kwd)
        if bg is None and self._alt_row_colors:
            bg = self._alt_row_bg_for(model, iter)
        return fg, bg, bold

    def _row_field(self, row, field, default=None):
        """A row field that isn't a column -- visible_key and friends."""
        if isinstance(row, (dict, Bunch.Bunch)):
            return row.get(field, default)
        return default

    def _edited_cb(self, cell, path, new_text, datakey, col):
        model = self.tv.get_model()
        item = model.get_iter(path)
        tr_row = model[item]
        dct = tr_row[0]
        old_value = dct.get(datakey, '')
        if new_text == str(old_value):
            return
        dct[datakey] = new_text
        _path = self._get_path(item)
        self.make_callback('cell_edited', _path, datakey, old_value,
                           new_text)

    def _toggled_cb(self, cell, path, datakey, col):
        model = self.tv.get_model()
        item = model.get_iter(path)
        tr_row = model[item]
        dct = tr_row[0]
        old_value = bool(dct.get(datakey, False))
        tf = not old_value
        dct[datakey] = tf
        _path = self._get_path(item)
        self.make_callback('cell_edited', _path, datakey, old_value, tf)

    def get_rgb_array(self):
        return GtkHelp.get_rgb_array(self.tv)


class TableView(TreeView):
    """Flat tabular view, API-compatible with the qtw and pgw TableView.

    Backed by the same :class:`TreeView` machinery — a ``GtkTreeView``
    over a ``GtkTreeStore(object)`` storing one dict per row — but
    presents as a flat table (no hierarchy, no expand/collapse) with
    a row-oriented public API matching :class:`PGW.TableView`.

    See :class:`ginga.qtw.Widgets.TableView` for the full set of
    constructor options and callback signatures; this class mirrors
    them exactly.

    Callbacks emitted (in addition to those inherited from TreeView):

    * ``activated(table, row_dict, [row_index], col_key)``
    * ``selected(table, list_of_row_dicts)``
    * ``sorted(table, col_key, ascending)``
    * ``cell_edited(table, [row_index], col_key, old_value, new_value)``
    * ``scrolled(table, h_pct, v_pct)``
    """

    def __init__(self, columns=None, show_header=True,
                 selection_mode='single', alternate_row_colors=False,
                 show_grid=False, show_row_numbers=False,
                 sortable=False, allow_text_selection=False,
                 dragable=False):
        # GTK fallback: cell modes degrade to row-equivalents on this
        # backend (no native rectangular-cell support in GtkTreeView).
        # The public API (get_selected_cells, copy/cut/paste callbacks)
        # still works — selections just snap to whole rows.
        self._selection_mode_arg = selection_mode
        if selection_mode == 'single-cell':
            parent_mode = 'single'
        elif selection_mode == 'multiple-cell':
            parent_mode = 'multiple'
        else:
            parent_mode = selection_mode
        super().__init__(auto_expand=False, sortable=sortable,
                         selection=parent_mode,
                         use_alt_row_color=alternate_row_colors,
                         dragable=dragable)

        if not show_header:
            self.tv.set_headers_visible(False)

        # Per-column editable flags (user-space indices, excluding
        # the synthetic row-number column).
        self._editable_cols = set()
        # table-wide editable (set_editable); when True every text column
        # is editable regardless of its per-column flag
        self._editable_all = False
        # spreadsheet-editing state: _enter_mode True means the current edit
        # began by typing (so arrow keys commit-and-move, Excel-style);
        # _pending_prefill is the character to seed a type-started editor with
        self._enter_mode = False
        self._pending_prefill = None
        # User-supplied (normalised) column descriptors.
        self._user_columns = []
        self._show_row_numbers = bool(show_row_numbers)
        self._show_grid = False
        self._allow_text_selection = bool(allow_text_selection)  # noqa

        # Colour-override layers (cell > row > column > table).
        # Per-cell and per-row entries are keyed by ``id()`` of
        # the row dict that's stored in the TreeStore's column 0;
        # those entries survive sort but are dropped when the
        # row's dict goes away (clear() / delete_row).  Initialised
        # BEFORE super().__init__ runs setup_table so the
        # cell-data-func closure installed there can safely
        # consult these dicts.
        self._cell_colors = {}     # (id(row_dict), col_key) -> {fg,bg}
        self._row_colors = {}      # id(row_dict)            -> {fg,bg}
        self._col_colors = {}      # col_key                 -> {fg,bg}
        self._table_color = None   # {fg,bg} | None

        # Alternating-row stripe.  Applied in ``_mkcolfnN`` only
        # when no explicit bg is set at any override layer, so any
        # cell/row/column/table colour wins.  The stripe is painted
        # via the cell renderer's ``cell-background`` property, so
        # it survives ``show_grid`` (grid lines render on top).
        self._alternate_row_colors = bool(alternate_row_colors)

        # Additional callbacks beyond TreeView's set.
        # ``cell_action`` is reserved for ``widget``-shaped action
        # cells (phase 3 wires it on this backend).
        for cbname in ('cell_edited', 'scrolled',
                       'cell_selected', 'cell_action',
                       'copy', 'cut', 'paste'):
            self.enable_callback(cbname)

        # Hook scrolled-window adjustments for the 'scrolled' cb.
        sw = self.widget
        sw.get_hadjustment().connect('value-changed', self._scroll_cb)
        sw.get_vadjustment().connect('value-changed', self._scroll_cb)

        # Keyboard: Ctrl+C/X/V, cell-cursor navigation, Delete-clear and
        # type-to-edit (GTK3 key-press-event).
        self.tv.connect('key-press-event', self._on_key_press_clipboard)
        # Disable the built-in type-ahead search so typing a character starts
        # a cell edit instead of popping up the search entry.
        self.tv.set_enable_search(False)

        # Visible current-cell cursor.  GtkTreeView highlights the selected
        # row but not the current *cell*, so we paint the cursor cell's
        # background ourselves (see _mkcolfnN) and repaint on cursor moves.
        self._cursor_path_str = None
        self._cursor_column = None
        self._cursor_bg = '#93b8e8'
        self.tv.connect('cursor-changed', self._on_cursor_changed)

        # Spreadsheet-style selection (cell modes only): rather than letting
        # GtkTreeView highlight a whole row on any cell click (which hides the
        # cursor), we disable native selection and paint our own cell/row/
        # column selection -- a click selects the cell, a row-number click the
        # row, a header click the column.  Tracked as {(row_idx, col_key)}.
        self._sel_cells = set()
        self._sel_anchor = None          # (row_idx, user_col) for Shift-extend
        self._sel_bg = '#e3edfa'
        if self._is_cell_mode():
            self.tv.get_selection().set_mode(Gtk.SelectionMode.NONE)
            self.tv.connect('button-press-event', self._on_cell_select_press)

        if show_grid:
            self.set_show_grid(True)

        if columns is not None:
            self.set_columns(columns)

    # ----- internal helpers ------------------------------------

    @staticmethod
    def _normalise_columns(columns):
        out = []
        for i, col in enumerate(columns):
            if isinstance(col, dict):
                key = col.get('key') or col.get('label') or f'col{i}'
                widget = col.get('widget')
                if widget is not None and widget not in _CELL_WIDGETS:
                    raise WidgetError(
                        f"unknown column widget {widget!r} "
                        f"(expected one of {_CELL_WIDGETS})")
                d = {'label': col.get('label', key),
                     'key': key,
                     'type': col.get('type', 'string'),
                     'halign': col.get('halign'),
                     'editable': bool(col.get('editable', False)),
                     'widget': widget,
                     'choices': (list(col['choices'])
                                 if col.get('choices') is not None else None),
                     'min': col.get('min'),
                     'max': col.get('max'),
                     'text': col.get('text'),
                     'enabled_key': col.get('enabled_key'),
                     'visible_key': col.get('visible_key'),
                     'colwidth': col.get('colwidth'),
                     # False takes the column out of the header-click
                     # sort; see treehelper.column_is_sortable
                     'sortable': col.get('sortable', True)}
            elif isinstance(col, (tuple, list)):
                label = col[0]
                key = col[1] if len(col) > 1 else label
                dtype = col[2] if len(col) > 2 else 'string'
                d = {'label': label, 'key': key, 'type': dtype,
                     'halign': None, 'editable': False,
                     'widget': None, 'choices': None,
                     'min': None, 'max': None, 'text': None,
                     'enabled_key': None, 'visible_key': None,
                     'colwidth': None, 'sortable': True}
            elif isinstance(col, str):
                d = {'label': col, 'key': col, 'type': 'string',
                     'halign': None, 'editable': False,
                     'widget': None, 'choices': None,
                     'min': None, 'max': None, 'text': None,
                     'enabled_key': None, 'visible_key': None,
                     'colwidth': None, 'sortable': True}
            else:
                raise WidgetError(
                    f"unrecognised column descriptor: {col!r}")
            out.append(d)
        return out

    def _col_offset(self):
        return 1 if self._show_row_numbers else 0

    def _user_col_keys(self):
        return [c['key'] for c in self._user_columns]

    def _build_col_specs(self):
        # Everything else about a column -- editability, widget cells,
        # halign -- is re-applied in _post_setup_columns, so the parent
        # only needs label/key/type.  ``sortable`` is the exception: it
        # decides whether the parent wires the header's 'clicked'
        # signal to the sort at all, and a column that is wired cannot
        # usefully be un-wired afterwards.
        specs = [dict(label=c['label'], key=c['key'], type=c['type'],
                      sortable=c.get('sortable', True))
                 for c in self._user_columns]
        if self._show_row_numbers:
            specs = [dict(label='', key=_TABLE_VIEW_ROW_NUM_KEY,
                          type='str', sortable=False)] + specs
        return specs

    def _rebuild_table(self, rows=None):
        col_specs = self._build_col_specs()
        if not col_specs:
            return
        leaf_key = self._user_columns[0]['key']
        # Set editable=True at the renderer level if any column is
        # editable; per-column gating happens in _post_setup_columns.
        self.editable = bool(self._editable_cols)
        with self._selection_stocker:
            super().setup_table(col_specs, levels=1, leaf_key=leaf_key)
        self._post_setup_columns()
        if rows is not None:
            self.set_rows(rows)

    def _post_setup_columns(self):
        offset = self._col_offset()
        for n, tvc in enumerate(self.tv.get_columns()):
            user_idx = n - offset
            if 0 <= user_idx < len(self._user_columns) \
                    and self._user_columns[user_idx].get('widget'):
                # Swap the parent's default text renderer for the
                # right widget-cell renderer (checkbox / combobox /
                # progress / button).  See _swap_widget_cell_gtk.
                self._swap_widget_cell_gtk(
                    tvc, n, self._user_columns[user_idx])
                continue
            # Per-column editability for text cells.
            for cell in tvc.get_cells():
                if isinstance(cell, Gtk.CellRendererText):
                    cell.set_property(
                        "editable",
                        user_idx >= 0 and user_idx in self._editable_cols)
                    # Hook the inline editor (once) for prefill +
                    # commit-and-move; the column index is bound so the
                    # handler knows which cell is being edited.
                    if not getattr(cell, '_ginga_edit_hooked', False):
                        cell.connect('editing-started',
                                     self._editing_started_cb, n)
                        cell._ginga_edit_hooked = True
                    # Apply halign if specified for this column.
                    if 0 <= user_idx < len(self._user_columns):
                        halign = self._user_columns[user_idx].get('halign')
                        if halign == 'right':
                            cell.set_property('xalign', 1.0)
                        elif halign == 'center':
                            cell.set_property('xalign', 0.5)
                        elif halign == 'left':
                            cell.set_property('xalign', 0.0)
        if self._show_row_numbers:
            self._configure_row_number_column()
        self._apply_initial_colwidths()
        # Wire a single button-press handler the first time we get
        # here so per-row 'button'-widget cells can fire
        # ``cell_action`` on single click.  Idempotent: subsequent
        # rebuilds reuse the same handler.
        if not getattr(self, '_widget_btn_handler', False):
            self.tv.connect('button-press-event',
                            self._on_tv_button_press_for_widget_cells)
            self._widget_btn_handler = True
        # cell-mode: a header click selects the whole column, wherever
        # the click is not already answered by a sort -- the whole
        # table when it is not sortable, and otherwise the columns that
        # opted out with ``sortable: False``.
        if self._is_cell_mode():
            offset = self._col_offset()
            for i, tvc in enumerate(self.tv.get_columns()):
                n = i - offset
                spec = (self._user_columns[n]
                        if 0 <= n < len(self._user_columns) else {})
                if treehelper.column_is_sortable(spec, self.sortable):
                    continue
                if not getattr(tvc, '_ginga_hdr_sel', False):
                    tvc.set_clickable(True)
                    tvc.connect('clicked', self._on_header_clicked)
                    tvc._ginga_hdr_sel = True

    def _configure_row_number_column(self):
        tvc = self.tv.get_column(0)
        if tvc is None:
            return
        cells = tvc.get_cells()
        if not cells:
            return
        cell = cells[0]
        # Header-like styling: bold, right-aligned text.
        try:
            cell.set_property('weight', 700)
            cell.set_property('xalign', 1.0)
            cell.set_property('editable', False)
            # Theme-aware background for the row-header look.
            style_ctx = self.tv.get_style_context()
            bg = style_ctx.get_background_color(Gtk.StateFlags.NORMAL)
            cell.set_property('cell-background-rgba', bg)
        except Exception:
            pass

        def row_num_data(column, cell, model, it, _):
            path = model.get_path(it)
            indices = path.get_indices() if path is not None else [0]
            cell.set_property('text', str(indices[0] + 1))

        tvc.set_cell_data_func(cell, row_num_data, None)
        tvc.set_resizable(False)
        tvc.set_clickable(False)
        tvc.set_sizing(Gtk.TreeViewColumnSizing.AUTOSIZE)

    # ----- column management -----------------------------------

    def set_columns(self, columns):
        self._user_columns = self._normalise_columns(columns)
        # Pick up any ``editable: True`` flags baked into the
        # column dicts (matches the pgw side, where the JS reads
        # ``colDef.editable`` directly).
        self._editable_cols = {i for i, c in enumerate(self._user_columns)
                               if c.get('editable')}
        if self._editable_all:
            self._editable_cols = set(range(len(self._user_columns)))
        self._rebuild_table()

    def insert_column(self, idx, column):
        col, = self._normalise_columns([column])
        self._user_columns.insert(idx, col)
        rows = self.get_rows()
        for r in rows:
            r.setdefault(col['key'], '')
        self._rebuild_table(rows=rows)

    def append_column(self, column):
        self.insert_column(len(self._user_columns), column)

    def delete_column(self, idx):
        if not (0 <= idx < len(self._user_columns)):
            raise WidgetError(f"column index {idx} out of range")
        removed = self._user_columns.pop(idx)
        rows = self.get_rows()
        for r in rows:
            r.pop(removed['key'], None)
        self._rebuild_table(rows=rows)

    def set_column_editable(self, col, tf):
        """Make one column editable, named by index or by key."""
        # NOTE: there are no `_user_columns` after setup_table()
        keys = [c['key'] for c in self._user_columns] or self.datakeys
        col_idx = col if isinstance(col, int) else keys.index(col)
        if tf:
            self._editable_cols.add(col_idx)
        else:
            self._editable_cols.discard(col_idx)
        offset = self._col_offset()
        tvc = self.tv.get_column(col_idx + offset)
        if tvc is None:
            return
        for cell in tvc.get_cells():
            if isinstance(cell, Gtk.CellRendererText):
                cell.set_property("editable", tf)
        self.editable = bool(self._editable_cols)

    def set_editable(self, tf):
        """Make every text column editable (or revert to the per-column
        ``editable`` flags).  Icon/widget columns are unaffected."""
        self._editable_all = bool(tf)
        if self._editable_all:
            self._editable_cols = set(range(len(self._user_columns)))
        else:
            self._editable_cols = {i for i, c in enumerate(self._user_columns)
                                   if c.get('editable')}
        self.editable = bool(self._editable_cols)
        self._post_setup_columns()

    def get_column_count(self):
        return len(self._user_columns)

    def set_column_width(self, idx, width):
        col = self.tv.get_column(idx + self._col_offset())
        if col is None:
            return
        col.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        col.set_fixed_width(width)

    def _apply_initial_colwidths(self):
        """Apply any per-column ``colwidth`` declared on the
        column descriptors.  Pixel integers only — string forms
        (used by the pgw backend's grid track syntax) are ignored
        here."""
        for i, col in enumerate(self._user_columns):
            w = col.get('colwidth')
            if w is None:
                continue
            try:
                px = int(w)
            except (TypeError, ValueError):
                continue
            self.set_column_width(i, px)

    # ----- row management --------------------------------------

    def set_rows(self, rows):
        self.clear()
        for r in rows:
            self._append_one(r)

    def set_data(self, data):
        """Replace all rows.  Accepts the same row forms as :meth:`set_rows`,
        or a numpy array: a structured/record array becomes dict rows (keyed
        by field name), a 2-D array becomes positional rows."""
        from ginga.util import tablehelper
        if tablehelper.is_ndarray(data):
            data = tablehelper.rows_from_ndarray(data)
        self.set_rows(data)

    def set_table(self, table):
        """Populate the table from an astropy Table or pandas DataFrame:
        derive the columns from the table (name -> key/label, dtype -> type),
        then load its contents as rows."""
        from ginga.util import tablehelper
        self.set_columns(tablehelper.columns_from_table(table))
        self.set_rows(tablehelper.rows_from_table(table))

    def append_row(self, values):
        self._append_one(values)

    def insert_row(self, idx, values):
        d = self._row_to_dict(values)
        model = self.tv.get_model()
        n = model.iter_n_children(None)
        if idx < 0:
            idx = 0
        if idx > n:
            idx = n
        new_iter = model.insert(None, idx)
        model.set_value(new_iter, 0, d)

    def delete_row(self, idx):
        model = self.tv.get_model()
        n = model.iter_n_children(None)
        if not (0 <= idx < n):
            raise WidgetError(f"row index {idx} out of range")
        # Capture the row dict's id before removing the row so we
        # can purge dangling colour entries that referenced it.
        it = model.iter_nth_child(None, idx)
        d = model.get_value(it, 0)
        rid = id(d) if isinstance(d, dict) else None
        with self._selection_stocker:
            model.remove(it)
        if rid is not None:
            self._row_colors.pop(rid, None)
            for key in [k for k in self._cell_colors if k[0] == rid]:
                del self._cell_colors[key]

    def clear(self):
        # Drop per-cell / per-row colour entries — they reference
        # dict identities about to be discarded.  Column / table
        # layers persist across a clear.  The cell selection is keyed by
        # row index, so drop it too (rows are going away).
        self._cell_colors.clear()
        self._row_colors.clear()
        if getattr(self, '_sel_cells', None):
            self._sel_cells = set()
            self._sel_anchor = None
        super().clear()

    def get_row_count(self):
        model = self.tv.get_model()
        return model.iter_n_children(None) if model is not None else 0

    def get_row(self, idx):
        model = self.tv.get_model()
        n = model.iter_n_children(None) if model is not None else 0
        if not (0 <= idx < n):
            raise WidgetError(f"row index {idx} out of range")
        it = model.iter_nth_child(None, idx)
        d = model.get_value(it, 0)
        return dict(d) if isinstance(d, dict) else {}

    def get_rows(self):
        model = self.tv.get_model()
        if model is None:
            return []
        out = []
        for i in range(model.iter_n_children(None)):
            it = model.iter_nth_child(None, i)
            d = model.get_value(it, 0)
            out.append(dict(d) if isinstance(d, dict) else {})
        return out

    def set_cell(self, row, col, value):
        if not (0 <= col < len(self._user_columns)):
            raise WidgetError(f"column index {col} out of range")
        model = self.tv.get_model()
        n = model.iter_n_children(None) if model is not None else 0
        if not (0 <= row < n):
            raise WidgetError(f"row index {row} out of range")
        it = model.iter_nth_child(None, row)
        d = model.get_value(it, 0)
        if not isinstance(d, dict):
            d = {}
            model.set_value(it, 0, d)
        key = self._user_columns[col]['key']
        d[key] = value
        # Trigger a redraw.
        model.row_changed(model.get_path(it), it)

    def _row_to_dict(self, values):
        if isinstance(values, dict):
            return dict(values)
        if isinstance(values, (list, tuple)):
            return dict(zip(self._user_col_keys(), values))
        raise WidgetError(
            f"row must be a dict or sequence, got {type(values).__name__}")

    def _append_one(self, values):
        d = self._row_to_dict(values)
        model = self.tv.get_model()
        model.append(None, [d])

    # ----- selection -------------------------------------------

    def get_selected(self):
        if self._is_cell_mode():
            return [self.get_row(p[0]) for p in self.get_selected_paths()]
        treeselection = self.tv.get_selection()
        model, pathlist = treeselection.get_selected_rows()
        out = []
        for path in pathlist:
            it = model.get_iter(path)
            d = model.get_value(it, 0)
            if isinstance(d, dict):
                out.append(dict(d))
        return out

    def get_selected_paths(self):
        """Return selected rows as a list of ``[row_index]`` paths.  In cell
        modes a row counts as selected only when all its cells are."""
        if self._is_cell_mode():
            keys = set(self._sel_col_keys())
            byrow = {}
            for (r, k) in self._sel_cells:
                byrow.setdefault(r, set()).add(k)
            return [[r] for r in sorted(byrow) if byrow[r] >= keys]
        treeselection = self.tv.get_selection()
        _model, pathlist = treeselection.get_selected_rows()
        out = []
        for path in pathlist:
            indices = path.get_indices() if path is not None else []
            if indices:
                out.append([indices[0]])
        return out

    def set_selected(self, items):
        treeselection = self.tv.get_selection()
        with self._selection_stocker:
            treeselection.unselect_all()
            for it in items:
                idx = self._resolve_to_row_index(it)
                if idx is None or not (0 <= idx < self.get_row_count()):
                    continue
                model = self.tv.get_model()
                gtk_iter = model.iter_nth_child(None, idx)
                if gtk_iter is not None:
                    treeselection.select_iter(gtk_iter)

    def select_path(self, path, state=True):
        if not path:
            return
        idx = self._resolve_to_row_index(path)
        if idx is None or not (0 <= idx < self.get_row_count()):
            return
        model = self.tv.get_model()
        gtk_iter = model.iter_nth_child(None, idx)
        treeselection = self.tv.get_selection()
        with self._selection_stocker:
            if state:
                treeselection.select_iter(gtk_iter)
            else:
                treeselection.unselect_iter(gtk_iter)

    def select_paths(self, paths, state=True):
        for p in paths:
            self.select_path(p, state=state)

    def select_all(self, state=True):
        treeselection = self.tv.get_selection()
        with self._selection_stocker:
            if state:
                treeselection.select_all()
            else:
                treeselection.unselect_all()

    def _resolve_to_row_index(self, item):
        if isinstance(item, int):
            return item
        if isinstance(item, (list, tuple)) and item:
            head = item[0]
            if isinstance(head, int):
                return head
            if isinstance(head, str) and head.startswith('row'):
                try:
                    return int(head[3:])
                except ValueError:
                    return None
            try:
                return int(head)
            except (TypeError, ValueError):
                return None
        if isinstance(item, dict):
            leaf = self.leaf_key
            if leaf is None:
                return None
            want = item.get(leaf)
            for i in range(self.get_row_count()):
                if self.get_row(i).get(leaf) == want:
                    return i
        return None

    # ----- sort / scroll ---------------------------------------

    def set_sortable(self, tf):
        self.sortable = bool(tf)
        offset = self._col_offset()
        for i, tvc in enumerate(self.tv.get_columns()):
            n = i - offset
            if not (0 <= n < len(self._user_columns)):
                continue        # the row-number column never sorts
            tvc.set_clickable(treehelper.column_is_sortable(
                self._user_columns[n], self.sortable))

    def sort_by_column(self, col, ascending=True):
        n = col + self._col_offset()
        if not (0 <= n < len(self.cell_sort_funcs)):
            return
        model = self.tv.get_model()
        order = (Gtk.SortType.ASCENDING if ascending
                 else Gtk.SortType.DESCENDING)
        fn = self.cell_sort_funcs[n]
        model.set_sort_func(n, fn)
        model.set_sort_column_id(n, order)
        self._sort_ascending = {n: ascending}

    def scroll_to_path(self, path):
        idx = self._resolve_to_row_index(path)
        if idx is None or not (0 <= idx < self.get_row_count()):
            return
        model = self.tv.get_model()
        gtk_path = model.get_path(model.iter_nth_child(None, idx))
        self.tv.scroll_to_cell(gtk_path, None, True, 0.5, 0.0)

    def scroll_to_end(self):
        n = self.get_row_count()
        if not n:
            return
        model = self.tv.get_model()
        it = model.iter_nth_child(None, n - 1)
        self.tv.scroll_to_cell(model.get_path(it), None, True, 1.0, 0.0)

    def set_scroll_position(self, h_pct, v_pct):
        sw = self.widget
        for adj, pct in ((sw.get_hadjustment(), h_pct),
                         (sw.get_vadjustment(), v_pct)):
            lower = adj.get_lower()
            upper = adj.get_upper() - adj.get_page_size()
            adj.set_value(lower + pct * max(upper - lower, 0))

    def get_scroll_position(self):
        sw = self.widget
        out = []
        for adj in (sw.get_hadjustment(), sw.get_vadjustment()):
            lower = adj.get_lower()
            upper = adj.get_upper() - adj.get_page_size()
            rng = upper - lower
            out.append((adj.get_value() - lower) / rng if rng > 0 else 0.0)
        return tuple(out)

    # ----- display config --------------------------------------

    def set_show_grid(self, tf):
        self._show_grid = bool(tf)
        self.tv.set_grid_lines(
            Gtk.TreeViewGridLines.BOTH if self._show_grid
            else Gtk.TreeViewGridLines.NONE)
        # GTK paints grid lines using ``gtk_render_line``, which
        # picks up the style context's ``border-color`` for
        # ``treeview.view``.  Most light themes set that at
        # ~rgba(0,0,0,0.1) — invisible on white.  Add (idempotently)
        # a stronger CSS rule so the lines actually show up.
        self._apply_grid_css()

    _GRID_CSS = b"""
    treeview.view {
        border-color: #999999;
    }
    """

    def _apply_grid_css(self):
        if getattr(self, '_grid_css_provider', None) is not None:
            return
        provider = Gtk.CssProvider()
        try:
            provider.load_from_data(self._GRID_CSS)
        except Exception:
            return
        ctx = self.tv.get_style_context()
        ctx.add_provider(provider,
                         Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self._grid_css_provider = provider

    def set_show_row_numbers(self, tf):
        new = bool(tf)
        if new == self._show_row_numbers:
            return
        self._show_row_numbers = new
        if self._user_columns:
            rows = self.get_rows()
            self.set_columns(self._user_columns)
            self.set_rows(rows)

    # ----- overridden callback redirects -----------------------

    def _selection_cb(self, treeselection):
        if self._selection_shelf.is_blocked():
            return
        self.make_callback('selected', self.get_selected())

    def _cb_redirect(self, treeview, path, column):
        model = treeview.get_model()
        it = model.get_iter(path)
        d = model.get_value(it, 0)
        row_dict = dict(d) if isinstance(d, dict) else {}
        indices = path.get_indices() if path is not None else [0]
        # Resolve column key (user-space) from the clicked column.
        col_key = None
        try:
            col_idx = self.tv.get_columns().index(column)
            user_col = col_idx - self._col_offset()
            if 0 <= user_col < len(self._user_columns):
                col_key = self._user_columns[user_col]['key']
        except (ValueError, IndexError):
            pass
        self.make_callback('activated', row_dict, [indices[0]], col_key)

    def _edited_cb(self, cell, path, new_text, datakey, col):
        # Override because a table names the row by its index.
        model = self.tv.get_model()
        it = model.get_iter(path)
        d = model.get_value(it, 0)
        if not isinstance(d, dict):
            d = {}
            model.set_value(it, 0, d)
        old_value = d.get(datakey)
        if new_text == ('' if old_value is None else str(old_value)):
            return
        d[datakey] = new_text
        model.row_changed(model.get_path(it), it)
        try:
            idx = int(str(path).split(':')[0])
        except (ValueError, TypeError):
            idx = -1
        user_col = col - self._col_offset()
        col_key = (self._user_columns[user_col]['key']
                   if 0 <= user_col < len(self._user_columns) else datakey)
        self.make_callback('cell_edited', [idx], col_key,
                           old_value, new_text)

    def _toggled_cb(self, cell, path, datakey, col):
        model = self.tv.get_model()
        it = model.get_iter(path)
        d = model.get_value(it, 0)
        if not isinstance(d, dict):
            d = {}
            model.set_value(it, 0, d)
        old_value = d.get(datakey)
        new_value = not _coerce_bool(old_value)
        d[datakey] = new_value
        model.row_changed(model.get_path(it), it)
        try:
            idx = int(str(path).split(':')[0])
        except (ValueError, TypeError):
            idx = -1
        user_col = col - self._col_offset()
        col_key = (self._user_columns[user_col]['key']
                   if 0 <= user_col < len(self._user_columns) else datakey)
        self.make_callback('cell_edited', [idx], col_key,
                           old_value, new_value)

    def _scroll_cb(self, *args):
        h, v = self.get_scroll_position()
        self.make_callback('scrolled', h, v)

    def _on_key_press_clipboard(self, widget, event):
        # GDK Ctrl+C / X / V → widget-level clipboard shortcuts.
        ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        keyname = (Gdk.keyval_name(event.keyval) or '').lower()
        if ctrl:
            if keyname == 'c':
                self.copy_selection()
                return True
            if keyname == 'x':
                self.cut_selection()
                return True
            if keyname == 'v':
                self.paste_selection()
                return True
            return False

        # ----- spreadsheet cell cursor + editing (not while editing) -----
        path, tvcol = self.tv.get_cursor()
        if path is None:
            return False
        cols = self.tv.get_columns()
        try:
            cur = cols.index(tvcol) if tvcol is not None else self._col_offset()
        except ValueError:
            cur = self._col_offset()
        offset = self._col_offset()
        last = offset + len(self._user_columns) - 1

        if keyname in ('left', 'iso_left_tab'):
            self.tv.set_cursor(path, cols[max(offset, cur - 1)], False)
            return True
        if keyname in ('right', 'tab'):
            self.tv.set_cursor(path, cols[min(last, cur + 1)], False)
            return True
        if keyname in ('delete', 'backspace'):
            return self._clear_cursor_cell(path, cur)
        # a printable character opens the editor pre-filled with it (replace)
        ch = event.string
        if (ch and len(ch) == 1 and ch.isprintable() and
                keyname not in ('tab', 'iso_left_tab')):
            return self._begin_cell_edit(path, cur, prefill=ch)
        return False

    def _cell_is_editable(self, user_col):
        if not (0 <= user_col < len(self._user_columns)):
            return False
        col = self._user_columns[user_col]
        if col.get('widget') or col['type'] == 'icon':
            return False
        return user_col in self._editable_cols

    def _begin_cell_edit(self, path, col_idx, prefill=None):
        user_col = col_idx - self._col_offset()
        if not self._cell_is_editable(user_col):
            return False
        self._pending_prefill = prefill
        self._enter_mode = (prefill is not None)
        cols = self.tv.get_columns()
        # start_editing=True opens the inline editor; _editing_started_cb
        # then seeds the prefill and hooks the editor's keys.
        self.tv.set_cursor(path, cols[col_idx], True)
        return True

    def _clear_cursor_cell(self, path, col_idx):
        user_col = col_idx - self._col_offset()
        if not self._cell_is_editable(user_col):
            return False
        datakey = self._user_columns[user_col]['key']
        self._edited_cb(None, str(path), '', datakey, col_idx)
        return True

    def _editing_started_cb(self, renderer, editable, path_str, col_idx):
        """Seed a type-started editor with the pending character and hook its
        keys for Tab/Enter/arrow commit-and-move."""
        if not isinstance(editable, Gtk.Entry):
            return
        if self._pending_prefill is not None:
            editable.set_text(self._pending_prefill)
            editable.set_position(-1)
            self._pending_prefill = None
        editable.connect('key-press-event',
                         self._editor_key_press, col_idx)

    def _editor_key_press(self, entry, event, col_idx):
        keyname = (Gdk.keyval_name(event.keyval) or '').lower()
        if keyname in ('return', 'kp_enter'):
            self._commit_and_move(entry, col_idx, 1, 0)
            return True
        if keyname == 'tab':
            self._commit_and_move(entry, col_idx, 0, 1)
            return True
        if keyname == 'iso_left_tab':
            self._commit_and_move(entry, col_idx, 0, -1)
            return True
        if keyname == 'escape':
            self._enter_mode = False
            return False       # let GTK cancel the edit
        if self._enter_mode and keyname in ('up', 'down', 'left', 'right'):
            d = {'up': (-1, 0), 'down': (1, 0),
                 'left': (0, -1), 'right': (0, 1)}[keyname]
            self._commit_and_move(entry, col_idx, *d)
            return True
        return False

    def _commit_and_move(self, entry, col_idx, drow, dcol):
        path, _tvcol = self.tv.get_cursor()
        if path is None:
            return
        new_text = entry.get_text()
        user_col = col_idx - self._col_offset()
        datakey = (self._user_columns[user_col]['key']
                   if 0 <= user_col < len(self._user_columns) else None)
        # commit through the normal edit path (updates model + cell_edited)
        self._edited_cb(None, str(path), new_text, datakey, col_idx)
        # move the cursor; set_cursor also tears down the open editor
        cols = self.tv.get_columns()
        offset = self._col_offset()
        last = offset + len(self._user_columns) - 1
        new_col = min(last, max(offset, col_idx + dcol))
        rows = self.tv.get_model().iter_n_children(None)
        indices = path.get_indices()
        new_row = min(rows - 1, max(0, indices[0] + drow)) if rows else 0
        new_path = Gtk.TreePath.new_from_indices([new_row])
        self._enter_mode = False
        GLib.idle_add(self._set_cursor_after_commit, new_path, cols[new_col])

    def _set_cursor_after_commit(self, new_path, tvcol):
        self.tv.set_cursor(new_path, tvcol, False)
        self.tv.grab_focus()
        return False

    def _on_cursor_changed(self, tv):
        # 'cursor-changed' can fire mid-move with a transient cursor (e.g. the
        # row-number column) before the target column settles, so read the
        # cursor on the next idle when it's final.
        GLib.idle_add(self._update_cursor_cache)

    def _update_cursor_cache(self):
        path, col = self.tv.get_cursor()
        self._cursor_path_str = path.to_string() if path is not None else None
        self._cursor_column = col
        self.tv.queue_draw()
        return False

    # ----- spreadsheet cell/row/column selection (cell modes) --

    def _is_cell_mode(self):
        return self._selection_mode_arg in ('single-cell', 'multiple-cell')

    def _sel_col_keys(self):
        return [c['key'] for c in self._user_columns]

    def _on_cell_select_press(self, tv, event):
        if event.button != 1:
            return False
        res = tv.get_path_at_pos(int(event.x), int(event.y))
        if res is None:
            return False
        path, column, _cx, _cy = res
        cols = tv.get_columns()
        try:
            col_idx = cols.index(column)
        except ValueError:
            return False
        row_idx = path.get_indices()[0]
        ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)
        if self._show_row_numbers and col_idx == 0:
            self._select_row(row_idx, ctrl, shift)
            return True          # keep the cursor off the row-number gutter
        user_col = col_idx - self._col_offset()
        if not (0 <= user_col < len(self._user_columns)):
            return False
        self._select_cell(row_idx, user_col, ctrl, shift)
        return False             # let the default move the cursor here

    def _select_cell(self, row_idx, user_col, ctrl=False, shift=False):
        keys = self._sel_col_keys()
        key = (row_idx, keys[user_col])
        if shift and self._sel_anchor is not None:
            ar, ac = self._sel_anchor
            self._sel_cells = {(r, keys[c])
                               for r in range(min(ar, row_idx),
                                              max(ar, row_idx) + 1)
                               for c in range(min(ac, user_col),
                                              max(ac, user_col) + 1)}
        elif ctrl:
            self._sel_cells ^= {key}
            self._sel_anchor = (row_idx, user_col)
        else:
            self._sel_cells = {key}
            self._sel_anchor = (row_idx, user_col)
        self._after_selection_change()

    def _select_row(self, row_idx, ctrl=False, shift=False):
        keys = self._sel_col_keys()
        rowcells = {(row_idx, k) for k in keys}
        if shift and self._sel_anchor is not None:
            ar, _ac = self._sel_anchor
            self._sel_cells = {(r, k)
                               for r in range(min(ar, row_idx),
                                              max(ar, row_idx) + 1)
                               for k in keys}
        elif ctrl:
            if rowcells & self._sel_cells:
                self._sel_cells -= rowcells
            else:
                self._sel_cells |= rowcells
            self._sel_anchor = (row_idx, 0)
        else:
            self._sel_cells = rowcells
            self._sel_anchor = (row_idx, 0)
        self._after_selection_change()

    def _select_column(self, user_col, ctrl=False, shift=False):
        keys = self._sel_col_keys()
        col_key = keys[user_col]
        n = self.get_row_count()
        colcells = {(r, col_key) for r in range(n)}
        if shift and self._sel_anchor is not None:
            _ar, ac = self._sel_anchor
            self._sel_cells = {(r, keys[c])
                               for c in range(min(ac, user_col),
                                              max(ac, user_col) + 1)
                               for r in range(n)}
        elif ctrl:
            if colcells & self._sel_cells:
                self._sel_cells -= colcells
            else:
                self._sel_cells |= colcells
            self._sel_anchor = (0, user_col)
        else:
            self._sel_cells = colcells
            self._sel_anchor = (0, user_col)
        self._after_selection_change()

    def _after_selection_change(self):
        self.tv.queue_draw()
        self.make_callback('cell_selected', self.get_selected_cells())

    def _on_header_clicked(self, tvc):
        # In cell modes on a non-sortable table, a header click selects the
        # whole column.  (Sortable tables keep header-click-to-sort.)
        cols = self.tv.get_columns()
        try:
            col_idx = cols.index(tvc)
        except ValueError:
            return
        user_col = col_idx - self._col_offset()
        if 0 <= user_col < len(self._user_columns):
            self._select_column(user_col)

    def _clear_cell_sel(self):
        if self._sel_cells:
            self._sel_cells = set()
            self._sel_anchor = None
            self.tv.queue_draw()

    # ----- cell-selection API (row-only fallback on gtk) ------

    def get_selected_cells(self):
        """Return the selected cells as ``[{path, col_key, value}, ...]``.

        In cell modes this is the true per-cell selection; in row modes it
        falls back to expanding each selected row into one entry per column.
        """
        keys = self._sel_col_keys()
        if not self._is_cell_mode():
            out = []
            for path in self.get_selected_paths():
                row_dict = self.get_row(path[0])
                for key in keys:
                    out.append({'path': [path[0]], 'col_key': key,
                                'value': row_dict.get(key, '')})
            return out
        n = self.get_row_count()
        out = []
        for (r, col_key) in self._sel_cells:
            if 0 <= r < n and col_key in keys:
                out.append({'path': [r], 'col_key': col_key,
                            'value': self.get_row(r).get(col_key, '')})
        out.sort(key=lambda d: (d['path'][0], keys.index(d['col_key'])))
        return out

    def select_cell(self, path, col_key, state=True):
        if not self._is_cell_mode():
            self.select_path(path, state=state)
            return
        if not path or col_key not in self._sel_col_keys():
            return
        key = (path[0], col_key)
        if state:
            self._sel_cells.add(key)
        else:
            self._sel_cells.discard(key)
        self.tv.queue_draw()

    def select_cells(self, cells, state=True):
        for c in (cells or []):
            self.select_cell(c.get('path'), c.get('col_key'), state)

    def clear_cell_selection(self):
        if self._is_cell_mode():
            self._clear_cell_sel()
        else:
            self.clear_selection()

    # ----- colour overrides (per-cell / row / column / table) ---
    #
    # Implementation strategy: the cell-data-func already attached
    # to each column (via the parent's ``_mkcolfnN``) is invoked
    # by GTK on every paint of every cell.  We override the
    # factory to wrap the parent's value-setting logic with an
    # additional ``_apply_color_to_cell_gtk`` step that reads the
    # current colour state and sets the cell renderer's
    # ``foreground`` / ``foreground-set`` / ``cell-background`` /
    # ``cell-background-set`` properties.  GTK then paints the
    # cell with those props.  Mutators just update the storage
    # dicts and ``queue_draw`` the tree to force a fresh paint
    # pass — GTK calls the cell-data-func per cell, the func
    # consults the (now updated) dicts.

    # Stripe palette for ``alternate_row_colors=True``.  Even rows
    # get white, odd rows get a soft grey — both written explicitly
    # so the appearance is independent of theme rules-hint support.
    _ALT_ROW_BG_EVEN = '#ffffff'
    _ALT_ROW_BG_ODD = '#f4f4f4'

    def _mkcolfnN(self, idx, kwd, datatype):
        parent_fn = super()._mkcolfnN(idx, kwd, datatype)

        def fn(*args):
            parent_fn(*args)
            column, cell, model, iter = args[:4]
            bnch = model.get_value(iter, 0)
            if isinstance(bnch, dict):
                fg, bg, bold = self._resolve_cell_color_gtk(
                    id(bnch), kwd)
            else:
                fg, bg, bold = self._resolve_cell_color_gtk(None, kwd)
            if bg is None and self._alternate_row_colors:
                bg = self._alt_row_bg_for(model, iter)
            tpath = model.get_path(iter)
            row_idx = tpath.get_indices()[0]
            # Cell selection paints over content colours; the current-cell
            # cursor then wins over the selection so it's always visible.
            if (row_idx, kwd) in self._sel_cells:
                bg = self._sel_bg
            if (self._cursor_path_str is not None and
                    self._cursor_column is not None and
                    column == self._cursor_column and
                    tpath.to_string() == self._cursor_path_str):
                bg = self._cursor_bg
            self._apply_color_to_cell_gtk(cell, fg, bg, bold)
        return fn

    # ----- widget-cell support (gtk3) -------------------------
    #
    # GTK has no real "widget per cell" facility — cells are
    # drawn by ``CellRenderer`` subclasses, not by hosted widgets.
    # We approximate by swapping the renderer per column based on
    # the column's ``widget`` field:
    #
    #   checkbox  → CellRendererToggle
    #   combobox  → CellRendererCombo
    #   progress  → CellRendererProgress
    #   button    → CellRendererText (bold label, click handled by
    #              a TreeView-level button-press hook)
    #
    # Per-row gates (``enabled_key`` / ``visible_key``) and the
    # widget cell value are applied in a custom cell-data-func.

    def _swap_widget_cell_gtk(self, tvc, model_col_idx, col):
        """Replace the column's default text renderer with the
        renderer appropriate for ``col['widget']`` and re-attach
        a widget-aware cell-data-func."""
        wtype = col['widget']
        cell = self._make_widget_cell_gtk(col)
        tvc.clear()
        tvc.pack_start(cell, True)
        tvc.set_cell_data_func(
            cell,
            self._mk_widget_colfn(model_col_idx, col['key'], col))
        self._wire_widget_cell_signal_gtk(cell, col)
        self._pack_gate_filler(tvc, col['key'], col)

    def _filler_colors(self, model, iter, kwd):
        bnch = model.get_value(iter, 0)
        row_id = id(bnch) if isinstance(bnch, dict) else None
        fg, bg, bold = self._resolve_cell_color_gtk(row_id, kwd)
        if bg is None and self._alternate_row_colors:
            bg = self._alt_row_bg_for(model, iter)
        return fg, bg, bold

    def _make_widget_cell_gtk(self, col):
        wtype = col['widget']
        if wtype == 'checkbox':
            cell = Gtk.CellRendererToggle()
            cell.set_property('activatable', True)
            return cell
        if wtype == 'combobox':
            cell = Gtk.CellRendererCombo()
            cell.set_property('editable', True)
            cell.set_property('has-entry', False)
            choices = col.get('choices') or []
            store = Gtk.ListStore(str)
            for ch in choices:
                store.append([str(ch)])
            cell.set_property('model', store)
            cell.set_property('text-column', 0)
            return cell
        if wtype == 'progress':
            cell = Gtk.CellRendererProgress()
            return cell
        if wtype == 'button':
            cell = Gtk.CellRendererText()
            # Bold text + centered to look button-ish (GTK has no
            # true button cell).
            cell.set_property('weight', 700)
            cell.set_property('weight-set', True)
            cell.set_property('xalign', 0.5)
            return cell
        raise WidgetError(f"unknown widget cell type: {wtype!r}")

    def _mk_widget_colfn(self, idx, kwd, col):
        """Cell-data-func for a widget cell.  Pushes the row's
        value onto the right cell property, applies fg/bg/bold
        colour overrides, and honours ``enabled_key`` /
        ``visible_key`` per-row gates."""
        wtype = col['widget']
        enabled_key = col.get('enabled_key')
        visible_key = col.get('visible_key')
        default_text = col.get('text') or ''

        def fn(column, cell, model, iter, _data=None):
            bnch = model.get_value(iter, 0)
            row_id = id(bnch) if isinstance(bnch, dict) else None
            value = bnch.get(kwd) if isinstance(bnch, dict) else None
            # Per-row visibility / enabled gates.
            if visible_key is not None and isinstance(bnch, dict):
                cell.set_property('visible',
                                  bool(bnch.get(visible_key, True)))
            else:
                cell.set_property('visible', True)
            if enabled_key is not None and isinstance(bnch, dict):
                cell.set_property('sensitive',
                                  bool(bnch.get(enabled_key, True)))
            else:
                cell.set_property('sensitive', True)
            # Push value onto the right cell property per type.
            if wtype == 'checkbox':
                cell.set_property('active', bool(value))
            elif wtype == 'combobox':
                cell.set_property('text',
                                  '' if value is None else str(value))
            elif wtype == 'progress':
                lo = col.get('min', 0) or 0
                hi = col.get('max', 100) \
                    if col.get('max') is not None else 100
                try:
                    v = float(value) if value is not None else lo
                except (TypeError, ValueError):
                    v = lo
                span = max(1.0, float(hi - lo))
                pct = int(round(100.0 * (v - lo) / span))
                cell.set_property('value', max(0, min(100, pct)))
            elif wtype == 'button':
                cell.set_property(
                    'text',
                    str(value) if value is not None else default_text)
            # Colour / weight overrides (same cascade as text cells).
            fg, bg, bold = self._resolve_cell_color_gtk(row_id, kwd)
            if bg is None and self._alternate_row_colors:
                bg = self._alt_row_bg_for(model, iter)
            # ``foreground`` only applies to text-based renderers;
            # ``cell-background`` works for every renderer.
            if isinstance(cell, (Gtk.CellRendererText,)):
                if fg is not None:
                    cell.set_property('foreground', fg)
                    cell.set_property('foreground-set', True)
                else:
                    cell.set_property('foreground-set', False)
                # weight (bold) — Pango 700 / 400.
                if bold is True:
                    cell.set_property('weight', 700)
                    cell.set_property('weight-set', True)
                elif bold is False and wtype != 'button':
                    # Button cells keep the bold styling we set in
                    # _make_widget_cell_gtk; an explicit non-bold
                    # row-color override would undo that look.
                    cell.set_property('weight', 400)
                    cell.set_property('weight-set', True)
            if bg is not None:
                cell.set_property('cell-background', bg)
                cell.set_property('cell-background-set', True)
            else:
                cell.set_property('cell-background-set', False)
        return fn

    def _wire_widget_cell_signal_gtk(self, cell, col):
        """Connect the renderer's interaction signal to the
        framework callback (``cell_edited`` for checkbox/combobox
        — progress is read-only, button is wired separately via
        the TreeView's button-press handler)."""
        wtype = col['widget']
        col_key = col['key']
        if wtype == 'checkbox':
            cell.connect('toggled',
                         self._on_widget_toggle_gtk, col_key)
        elif wtype == 'combobox':
            cell.connect('edited',
                         self._on_widget_combo_edited_gtk, col_key)

    def _row_dict_at_path_str(self, path_str):
        """Look up the row dict stored in column 0 of the model
        for the path string ``path_str`` (the form GTK callbacks
        receive)."""
        model = self.tv.get_model()
        if model is None:
            return None, None
        it = model.get_iter_from_string(path_str)
        if it is None:
            return None, None
        d = model.get_value(it, 0)
        return (d if isinstance(d, dict) else None), it

    def _on_widget_toggle_gtk(self, cell, path_str, col_key):
        d, it = self._row_dict_at_path_str(path_str)
        if d is None:
            return
        # Honour enabled_key (treat insensitive cells as no-op).
        col = next((c for c in self._user_columns
                    if c['key'] == col_key), None)
        if col is None:
            return
        ekey = col.get('enabled_key')
        if ekey is not None and not d.get(ekey, True):
            return
        old_value = bool(d.get(col_key))
        new_value = not old_value
        d[col_key] = new_value
        self.tv.queue_draw()
        # Resolve the visible row index for the callback path.
        model = self.tv.get_model()
        path = model.get_path(it)
        idx = path.get_indices()[0] if path is not None else -1
        if idx < 0:
            return
        self.make_callback('cell_edited', [idx], col_key,
                           old_value, new_value)

    def _on_widget_combo_edited_gtk(self, cell, path_str,
                                    new_text, col_key):
        d, it = self._row_dict_at_path_str(path_str)
        if d is None:
            return
        old_value = d.get(col_key)
        if old_value == new_text:
            return
        d[col_key] = new_text
        self.tv.queue_draw()
        model = self.tv.get_model()
        path = model.get_path(it)
        idx = path.get_indices()[0] if path is not None else -1
        if idx < 0:
            return
        self.make_callback('cell_edited', [idx], col_key,
                           old_value, new_text)

    def _on_tv_button_press_for_widget_cells(self, tv, event):
        """Handle clicks on cells whose column has
        ``widget='button'`` — fire ``cell_action(table, row_dict,
        col_key)``.  Other widget cells (toggle / combo) handle
        their own clicks through their renderer's native signal."""
        if event.button != 1:
            return False
        info = tv.get_path_at_pos(int(event.x), int(event.y))
        if info is None:
            return False
        path, tvc, _cx, _cy = info
        # Find the matching user column for this TreeViewColumn.
        cols = tv.get_columns()
        try:
            n = cols.index(tvc)
        except ValueError:
            return False
        user_idx = n - self._col_offset()
        if not (0 <= user_idx < len(self._user_columns)):
            return False
        col = self._user_columns[user_idx]
        if col.get('widget') != 'button':
            return False
        # Check visibility gate.
        model = tv.get_model()
        if model is None:
            return False
        it = model.get_iter(path)
        if it is None:
            return False
        d = model.get_value(it, 0)
        if not isinstance(d, dict):
            return False
        vkey = col.get('visible_key')
        if vkey is not None and not d.get(vkey, True):
            return False
        ekey = col.get('enabled_key')
        if ekey is not None and not d.get(ekey, True):
            return False
        # Fire cell_action with the row dict (matches qtw).
        self.make_callback('cell_action', dict(d), col['key'])
        return True

    def _alt_row_bg_for(self, model, iter):
        """Return the stripe bg colour for the row at ``iter``,
        based on its visible (top-level) row index.  Returns None
        if the path can't be determined."""
        path = model.get_path(iter)
        if path is None:
            return None
        indices = path.get_indices()
        if not indices:
            return None
        return (self._ALT_ROW_BG_ODD if indices[0] % 2
                else self._ALT_ROW_BG_EVEN)

    def _resolve_cell_color_gtk(self, row_id, col_key):
        """Walk cell → row → column → table layers, merging fg,
        bg, and bold channels independently across levels."""
        fg = bg = bold = None

        def _absorb(d):
            nonlocal fg, bg, bold
            if not d:
                return
            if fg is None:
                fg = d.get('fg')
            if bg is None:
                bg = d.get('bg')
            if bold is None:
                bold = d.get('bold')

        if row_id is not None:
            _absorb(self._cell_colors.get((row_id, col_key)))
            _absorb(self._row_colors.get(row_id))
        _absorb(self._col_colors.get(col_key))
        _absorb(self._table_color)
        return fg, bg, bold

    @staticmethod
    def _apply_color_to_cell_gtk(cell, fg, bg, bold=None):
        _apply_color_to_cell_gtk(cell, fg, bg, bold)

    def _row_dict_at(self, idx):
        """Return the dict stored in the TreeStore's column 0 at
        visible row ``idx``, or None if the index is out of range."""
        model = self.tv.get_model()
        if model is None:
            return None
        if not (0 <= idx < model.iter_n_children(None)):
            return None
        it = model.iter_nth_child(None, idx)
        d = model.get_value(it, 0) if it is not None else None
        return d if isinstance(d, dict) else None

    # ----- public colour API ----------------------------------

    def set_cell_color(self, path, col_key, fg=None, bg=None, bold=None):
        idx = self._resolve_to_row_index(path)
        if idx is None:
            return
        d = self._row_dict_at(idx)
        if d is None:
            return
        key = (id(d), col_key)
        if fg is None and bg is None and bold is None:
            self._cell_colors.pop(key, None)
        else:
            self._cell_colors[key] = {'fg': fg, 'bg': bg, 'bold': bold}
        self.tv.queue_draw()

    def set_row_color(self, path, fg=None, bg=None, bold=None):
        idx = self._resolve_to_row_index(path)
        if idx is None:
            return
        d = self._row_dict_at(idx)
        if d is None:
            return
        rid = id(d)
        if fg is None and bg is None and bold is None:
            self._row_colors.pop(rid, None)
        else:
            self._row_colors[rid] = {'fg': fg, 'bg': bg, 'bold': bold}
        self.tv.queue_draw()

    def set_column_color(self, col_key, fg=None, bg=None, bold=None):
        if col_key not in (c['key'] for c in self._user_columns):
            return
        if fg is None and bg is None and bold is None:
            self._col_colors.pop(col_key, None)
        else:
            self._col_colors[col_key] = {'fg': fg, 'bg': bg,
                                         'bold': bold}
        self.tv.queue_draw()

    def set_table_color(self, fg=None, bg=None, bold=None):
        if fg is None and bg is None and bold is None:
            self._table_color = None
        else:
            self._table_color = {'fg': fg, 'bg': bg, 'bold': bold}
        self.tv.queue_draw()

    def clear_cell_color(self, path, col_key):
        self.set_cell_color(path, col_key, fg=None, bg=None)

    def clear_row_color(self, path):
        self.set_row_color(path, fg=None, bg=None)

    def clear_column_color(self, col_key):
        self.set_column_color(col_key, fg=None, bg=None)

    def clear_all_colors(self):
        self._cell_colors.clear()
        self._row_colors.clear()
        self._col_colors.clear()
        self._table_color = None
        self.tv.queue_draw()

    # ----- clipboard (system + widget-level callbacks) --------

    def _build_selection_tsv(self):
        cells = self.get_selected_cells()
        if not cells:
            return ''
        keys = self._sel_col_keys()
        keyed = {(c['path'][0], c['col_key']):
                 ('' if c['value'] is None else str(c['value']))
                 for c in cells}
        rows = sorted({r for (r, _) in keyed})
        cols_used = sorted({keys.index(k) for (_, k) in keyed if k in keys})
        if not cols_used:
            return ''
        cmin, cmax = cols_used[0], cols_used[-1]
        return '\n'.join(
            '\t'.join(keyed.get((r, keys[c]), '')
                      for c in range(cmin, cmax + 1))
            for r in rows)

    def _selection_top_left(self):
        cells = self.get_selected_cells()
        if not cells:
            return None
        keys = self._sel_col_keys()
        r_min = min(c['path'][0] for c in cells)
        c_min = min(keys.index(c['col_key'])
                    for c in cells if c['col_key'] in keys)
        return (r_min, c_min)

    def copy_selection(self):
        tsv = self._build_selection_tsv()
        if not tsv:
            return
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.set_text(tsv, -1)
        self.make_callback('copy', tsv)

    def cut_selection(self):
        tsv = self._build_selection_tsv()
        if not tsv:
            return
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.set_text(tsv, -1)
        keys = self._sel_col_keys()
        for c in self.get_selected_cells():
            col_key = c['col_key']
            if col_key not in keys:
                continue
            uc = keys.index(col_key)
            if uc not in self._editable_cols:
                continue
            r = c['path'][0]
            old = c['value']
            if old == '':
                continue
            self.set_cell(r, uc, '')
            self.make_callback('cell_edited', [r], col_key, old, '')
        self.make_callback('cut', tsv)

    def paste_selection(self):
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        text = clip.wait_for_text()
        if not text:
            return
        anchor = self._selection_top_left()
        if anchor is None:
            return
        anchor_row, anchor_col = anchor
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        rows = text.split('\n')
        while rows and rows[-1] == '':
            rows.pop()
        n_rows = self.get_row_count()
        n_cols = len(self._user_columns)
        for i, line in enumerate(rows):
            r = anchor_row + i
            if r >= n_rows:
                break
            for j, val in enumerate(line.split('\t')):
                c = anchor_col + j
                if c >= n_cols:
                    break
                if c not in self._editable_cols:
                    continue
                col_key = self._user_columns[c]['key']
                old = self.get_row(r).get(col_key, '')
                if old == val:
                    continue
                self.set_cell(r, c, val)
                self.make_callback('cell_edited', [r], col_key, old, val)
        self.make_callback('paste', text)


# CONTAINERS

class ContainerBase(WidgetBase):
    def __init__(self):
        super(ContainerBase, self).__init__()
        self.children = []

        for name in ['widget-added', 'widget-removed']:
            self.enable_callback(name)

    def add_ref(self, ref):
        # TODO: should this be a weakref?
        self.children.append(ref)

    def _remove(self, childw, delete=False):
        self.widget.remove(childw)
        if delete:
            childw.destroy()

    def remove(self, child, delete=False):
        if child not in self.children:
            raise KeyError("Widget is not a child of this container")
        self.children.remove(child)

        self._remove(child.get_widget(), delete=delete)
        self.make_callback('widget-removed', child)

    def remove_all(self, delete=False):
        for child in list(self.children):
            self.remove(child, delete=delete)

    def is_container(self):
        return True

    def get_children(self):
        return self.children

    def num_children(self):
        return len(self.children)

    def _get_native_children(self):
        return [child.get_widget() for child in self.children]

    def _get_native_index(self, nchild):
        l = self._get_native_children()
        return l.index(nchild)

    def set_tab_title(self, child, title):
        """Set the title of `child` (e.g. on its tab).  Containers that
        show titles (tabs, MDI windows) show the new one."""
        child.extdata.tab_title = title

    def _native_to_child(self, nchild):
        idx = self._get_native_index(nchild)
        return self.children[idx]


class Box(ContainerBase):
    def __init__(self, orientation='horizontal'):
        super(Box, self).__init__()

        self.orientation = orientation
        if orientation == 'horizontal':
            self.widget = Gtk.HBox()
        else:
            self.widget = Gtk.VBox()
        # Cross-axis alignment to apply to each child as it joins
        # the box (and to existing children when ``set_align`` is
        # called).  ``None`` means use Gtk's default (FILL).
        self._cross_align = None

    def set_spacing(self, val):
        self.widget.set_spacing(val)

    def insert_widget(self, idx, child, stretch=0.0):
        child_w = child.get_widget()
        # TODO: can this be made more accurate?
        expand = (float(stretch) > 0.0)
        # NOTE: a negative index means at the end
        if idx < 0 or idx > len(self.children):
            idx = len(self.children)
        self.widget.pack_start(child_w, expand, True, 0)
        self.widget.reorder_child(child_w, idx)
        self.children.insert(idx, child)
        self._apply_cross_align(child_w)
        self.widget.show_all()
        self.make_callback('widget-added', child)

    def add_widget(self, child, stretch=0.0):
        self.add_ref(child)
        child_w = child.get_widget()
        # TODO: can this be made more accurate?
        expand = (float(stretch) > 0.0)
        self.widget.pack_start(child_w, expand, True, 0)
        self._apply_cross_align(child_w)
        self.widget.show_all()
        self.make_callback('widget-added', child)

    def set_align(self, align):
        """Cross-axis alignment for children of this Box.  Accepts
        ``'top'`` / ``'center'`` / ``'bottom'`` on a horizontal
        box, ``'left'`` / ``'center'`` / ``'right'`` on a vertical
        box.  Mismatch raises ``ValueError``."""
        self._cross_align = self._resolve_align(align)
        for child in self.get_children():
            self._apply_cross_align(child.get_widget())

    def _resolve_align(self, align):
        align = align.lower()
        if self.orientation == 'horizontal':
            mapping = {'top': Gtk.Align.START,
                       'center': Gtk.Align.CENTER,
                       'bottom': Gtk.Align.END}
            expected = "'top' | 'center' | 'bottom'"
        else:
            mapping = {'left': Gtk.Align.START,
                       'center': Gtk.Align.CENTER,
                       'right': Gtk.Align.END}
            expected = "'left' | 'center' | 'right'"
        if align not in mapping:
            raise ValueError(
                f"{self.orientation} Box.set_align expects {expected}, "
                f"got {align!r}")
        return mapping[align]

    def _apply_cross_align(self, child_w):
        if self._cross_align is None:
            return
        if self.orientation == 'horizontal':
            child_w.set_valign(self._cross_align)
        else:
            child_w.set_halign(self._cross_align)


class VBox(Box):
    def __init__(self):
        super(VBox, self).__init__(orientation='vertical')


class HBox(Box):
    def __init__(self):
        super(HBox, self).__init__(orientation='horizontal')


class ButtonBox(HBox):
    """A horizontal row of buttons all sized to match the widest button, so
    they line up as a tidy uniform group.

    Parameters
    ----------
    min_button_width : int or None
        If given, buttons are never sized narrower than this, even when the
        widest button's natural size is smaller.
    halign : str
        Horizontal alignment of the button group within the box: 'left',
        'center' (default), or 'right'.
    """
    def __init__(self, min_button_width=None, halign='center'):
        super(ButtonBox, self).__init__()

        self.min_button_width = min_button_width
        self._halign = halign
        self._spacers = []
        self.set_border_width(4)
        # a SizeGroup makes all its widgets share the widest natural width
        self._sizegroup = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)

    def add_widget(self, child):
        w = child.get_widget()
        self._sizegroup.add_widget(w)
        if self.min_button_width is not None:
            w.set_size_request(self.min_button_width, -1)
        super(ButtonBox, self).add_widget(child, stretch=0)
        self._apply_align()

    def set_halign(self, halign):
        """Align the button group: 'left', 'center', or 'right'."""
        self._halign = halign
        self._apply_align()

    def _apply_align(self):
        """Position the button group with expanding spacers per halign."""
        box = self.get_widget()
        for sp in self._spacers:
            box.remove(sp)
        self._spacers = []
        if self._halign in ('right', 'center'):
            sp = Gtk.Label()
            box.pack_start(sp, True, True, 0)
            box.reorder_child(sp, 0)
            self._spacers.append(sp)
        if self._halign in ('left', 'center'):
            sp = Gtk.Label()
            box.pack_start(sp, True, True, 0)
            self._spacers.append(sp)
        box.show_all()


class Frame(ContainerBase):
    """A line around another widget, with an optional title in the top part.

    Parameters
    ----------
    title : str or None
        The title; `None` for an unbroken line

    title_pos : float
        Where to put the title: the part of the free space that is to the
        left of it, from 0.0 (title at the left) to 1.0 (at the right)
    """

    def __init__(self, title=None, title_pos=0.1):
        super(Frame, self).__init__()

        fr = Gtk.Frame(label=title or None)
        fr.set_shadow_type(Gtk.ShadowType.ETCHED_IN)
        self.widget = fr
        self._title_font = None
        self.set_title_pos(title_pos)

    def set_widget(self, child):
        self.remove_all()
        self.add_ref(child)
        self.widget.add(child.get_widget())
        self.widget.show_all()
        self.make_callback('widget-added', child)

    def set_text(self, text):
        """Set the title; `None` removes it."""
        lbl = self.widget.get_label_widget()
        if lbl is None or not text:
            # (this makes or removes the label)
            self.widget.set_label(text or None)
            self._update_font()
        else:
            lbl.set_text(text)

    def set_title_pos(self, pos):
        """Set where the title is, from 0.0 (at the left) to 1.0 (at the
        right)."""
        self.widget.set_label_align(check_title_pos(pos), 0.5)

    def set_font(self, font, size=10):
        """Set the font of the title."""
        if isinstance(font, str):
            font = self.get_font(font, size)
        self._title_font = font
        self._update_font()

    def _update_font(self):
        # (on the title label only: the contents would inherit it)
        lbl = self.widget.get_label_widget()
        if lbl is not None and self._title_font is not None:
            GtkHelp.set_widget_font(lbl, self._title_font)


class Expander(ContainerBase):
    r_arrow = None
    d_arrow = None

    def __init__(self, title=None, notoggle=False):
        super(Expander, self).__init__()

        vbox = VBox()
        vbox.set_margins(0, 0, 0, 0)
        vbox.set_spacing(0)
        self.widget = vbox.get_widget()
        self._vbox = vbox
        if Expander.r_arrow is None:
            iconpath = os.path.join(icondir, 'triangle-right.svg')
            Expander.r_arrow = GtkHelp.pixbuf_new_from_file_at_size(iconpath,
                                                                    12, 12)
        if Expander.d_arrow is None:
            iconpath = os.path.join(icondir, 'triangle-down.svg')
            Expander.d_arrow = GtkHelp.pixbuf_new_from_file_at_size(iconpath,
                                                                    12, 12)
        self._d_arrow = Gtk.Image.new_from_pixbuf(Expander.d_arrow)
        self._r_arrow = Gtk.Image.new_from_pixbuf(Expander.r_arrow)

        self.toggle = None
        if not notoggle:
            toggle = ToggleButton(title)
            self.toggle = toggle
            toggle_w = toggle.get_widget()
            toggle_w.set_always_show_image(True)
            self._set_arrow(self._r_arrow)
            toggle.add_callback('activated', self._toggle_widget)
            vbox.add_widget(toggle, stretch=0)

        self.content = None
        self._expanded = False

        for name in ('opened', 'closed'):
            self.enable_callback(name)

    def _set_arrow(self, image):
        toggle_w = self.toggle.get_widget()
        toggle_w.set_image(image)
        # The button's internal HBox (image + label) defaults to
        # centered inside the full-width toggle; halign=START on
        # that inner box pushes the arrow + title flush left to
        # match the gtk4 Expander styling.
        # NOTE: set_image() makes a new box each time
        inner = toggle_w.get_child()
        if inner is not None:
            inner.set_halign(Gtk.Align.START)

    def set_widget(self, child, stretch=1):
        self.remove_all()
        self.add_ref(child)
        self.content = child
        if self._expanded:
            self._vbox.add_widget(self.content, stretch=1)
        self.make_callback('widget-added', child)

    def _remove(self, childw, delete=False):
        # NOTE: our box holds the contents only while expanded
        if self.content in self._vbox.get_children():
            self._vbox.remove(self.content)
        self.content = None
        if delete:
            childw.destroy()

    def expand(self, tf):
        """Show (or hide) the contents, which can also be set later."""
        tf = bool(tf)
        if tf == self._expanded:
            return
        self._expanded = tf
        if self.toggle is not None:
            # NOTE: or else the user would have to click twice
            self.toggle.set_state(tf)
            self._set_arrow(self._d_arrow if tf else self._r_arrow)
        if self.content is not None:
            if tf:
                self._vbox.add_widget(self.content, stretch=1)
            else:
                self._vbox.remove(self.content)
        self.make_callback('opened' if tf else 'closed')

    def _toggle_widget(self, w, tf):
        self.expand(tf)

    def set_font(self, font, size=10):
        # set the font of the expander's toggle (title) button, if any;
        # the font on the button is inherited by its label child
        if self.toggle is not None:
            if isinstance(font, str):
                font = self.get_font(font, size)
            GtkHelp.set_widget_font(self.toggle.get_widget(), font)


class TabWidget(TabDnDMixin, ContainerBase):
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
        Tabs can be dragged out of the application to a new window
    group : int
        Tabs move only between TabWidgets of the same group
    closable : bool
        Tabs have a close button, which makes the 'page-close' callback
        (the application decides whether to remove the page)

    See `ginga.gw.tab_dnd` for the callbacks and how detached tabs are
    handled.  Dragging tabs is done by Gtk.Notebook itself; we keep our
    records in step with what it did.

    Under Wayland, `detachable` has no effect: GTK reports a tab dropped
    outside of the application as a cancelled drag, so the drag is simply
    cancelled.  Detaching works under X11 (e.g. ``GDK_BACKEND=x11``).
    """

    close_icon = None

    def __init__(self, tabpos='top', reorderable=False, movable=False,
                 detachable=False, group=0, closable=False):
        super(TabWidget, self).__init__()

        self.closable = closable
        nb = GtkHelp.Notebook()
        nb.set_show_border(False)
        nb.set_scrollable(True)
        nb.connect("create-window", self._tab_detach_cb)
        nb.connect("page-added", self._tab_insert_cb)
        nb.connect("page-removed", self._tab_remove_cb)
        # contrary to some other widgets, we want the "tab changed" event
        # when the index is switched programmatically as well as by user
        nb.connect("switch-page", self._cb_redirect)
        self.widget = nb

        self.enable_callback('page-switch')
        self.enable_callback('page-close')
        self._init_tab_dnd(tabpos=tabpos, reorderable=reorderable,
                           movable=movable, detachable=detachable,
                           group=group)
        # notebooks with the same group name accept each other's tabs
        nb.set_group_name(self.group_name())
        self.set_tab_position(tabpos)

    def set_tab_position(self, tabpos):
        nb = self.widget
        if tabpos == 'top':
            nb.set_tab_pos(Gtk.PositionType.TOP)
        elif tabpos == 'bottom':
            nb.set_tab_pos(Gtk.PositionType.BOTTOM)
        elif tabpos == 'left':
            nb.set_tab_pos(Gtk.PositionType.LEFT)
        elif tabpos == 'right':
            nb.set_tab_pos(Gtk.PositionType.RIGHT)

    def _tab_detach_cb(self, source, nchild_w, x, y):
        # Gtk calls this when a tab is dropped where nothing took it.
        # NOTE: we never return a notebook for Gtk to move the page to;
        # we detach the tab ourselves once the drag is over
        try:
            child = self._native_to_child(nchild_w)
        except ValueError:
            return None
        tab_dnd.debug(f"create-window from {self._dnd_id} at {x}, {y}")
        if self.detachable:
            if GtkHelp.is_wayland():
                # positions are not available
                x = y = None
            GLib.idle_add(self._detach_after_drag, child, x, y)
        return None

    def _detach_after_drag(self, child, x, y):
        if child in self.children:
            self.detach_tab(child, x=x, y=y)
        return False

    def _tab_insert_cb(self, nbw, nchild_w, page_num):
        global _widget_move_event
        if _widget_move_event is not None:
            event, _widget_move_event = _widget_move_event, None
            already_here = nchild_w in self._get_native_children()
            if not already_here and event.child.get_widget() == nchild_w:
                # Gtk moved a page here from another of our notebooks
                child = event.child
                self._setup_tab(child, child.extdata.get('tab_title', ''))
                self.adopt_tab(event.src_widget, child)

    def _tab_remove_cb(self, nbw, nchild_w, page_num):
        global _widget_move_event
        try:
            child = self._native_to_child(nchild_w)
            # a page we still list as ours was removed: Gtk is moving it
            _widget_move_event = WidgetMoveEvent(self, child)
        except ValueError:
            # we were triggered by a removal that is not a move
            pass

    def _cb_redirect(self, nbw, gptr, index):
        child = self.index_to_widget(index)
        if child is not None:
            self.make_callback('page-switch', child)

    def _cb_select(self, widget, event, child):
        if child in self.children:
            self.make_callback('page-switch', child)

    def _tab_close_cb(self, button, child):
        if child in self.children:
            self.make_callback('page-close', child)

    def _make_tab_label(self, child, title):
        label = Gtk.Label(label=title)
        evbox = Gtk.EventBox()
        evbox.props.visible_window = True
        if self.closable:
            if TabWidget.close_icon is None:
                iconpath = os.path.join(icondir, 'close.svg')
                TabWidget.close_icon = GtkHelp.pixbuf_new_from_file_at_size(
                    iconpath, 16, 16)
            button = Gtk.Button()
            button.set_image(Gtk.Image.new_from_pixbuf(TabWidget.close_icon))
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.set_focus_on_click(False)
            button.set_tooltip_text("Close")
            button.connect('clicked', self._tab_close_cb, child)
            hbox = Gtk.HBox(spacing=2)
            hbox.pack_start(label, True, True, 0)
            hbox.pack_start(button, False, False, 0)
            evbox.add(hbox)
        else:
            evbox.add(label)
        evbox.show_all()
        evbox.connect("button-press-event", self._cb_select, child)
        return evbox

    def _get_tab_text(self, child):
        """The Gtk.Label with the title on the tab of `child`, or None
        if the tab doesn't have a label of ours.
        """
        evbox = self.widget.get_tab_label(child.get_widget())
        inner = evbox.get_child() if evbox is not None else None
        if isinstance(inner, Gtk.Label):
            return inner
        if isinstance(inner, Gtk.Box):
            for w in inner.get_children():
                if isinstance(w, Gtk.Label):
                    return w
        return None

    def _setup_tab(self, child, title=None):
        """Give the page of `child` our drag settings and, if `title`
        is given, a tab label of ours.
        """
        child_w = child.get_widget()
        if title is not None:
            self.widget.set_tab_label(child_w,
                                      self._make_tab_label(child, title))
        self.widget.set_tab_reorderable(child_w, self.reorderable)
        self.widget.set_tab_detachable(child_w, self.can_start_drag())

    def add_widget(self, child, title=''):
        self.insert_widget(-1, child, title=title)

    def insert_widget(self, idx, child, title=''):
        self.add_ref(child)
        child_w = child.get_widget()
        self.widget.insert_page(child_w, self._make_tab_label(child, title),
                                idx)
        self._setup_tab(child)
        self.widget.show_all()
        # attach title to child
        child.extdata.tab_title = title
        self.make_callback('widget-added', child)

    def _make_toplevel(self, title):
        return TopLevel(title=title)

    def is_inside(self, widget):
        widget_w = widget.get_widget()
        if widget_w is None:
            return False
        # NOTE: unlike Qt, Gtk does not count a widget as its own ancestor
        return widget_w is self.widget or self.widget.is_ancestor(widget_w)

    def get_index(self):
        return self.widget.get_current_page()

    def set_index(self, idx):
        self.widget.set_current_page(idx)

    def index_of(self, child):
        widget = child.get_widget()
        if widget is None:
            return -1
        return self.widget.page_num(widget)

    def index_to_widget(self, idx):
        """Returns child corresponding to `idx`"""
        nchild = self.widget.get_nth_page(idx)
        if nchild is None:
            return None
        try:
            return self._native_to_child(nchild)
        except ValueError:
            return None

    def highlight_tab(self, idx, tf):
        nchild = self.widget.get_nth_page(idx)
        evbox = self.widget.get_tab_label(nchild)
        if tf:
            GtkHelp.modify_bg(evbox, 'palegreen')
        else:
            GtkHelp.modify_bg(evbox, None)

    def set_tab_title(self, child, title):
        if self.index_of(child) >= 0:
            label = self._get_tab_text(child)
            if label is not None:
                # (a label of ours, which keeps its highlight)
                label.set_text(title)
            else:
                self._setup_tab(child, title)
        child.extdata.tab_title = title


class StackWidget(TabWidget):
    def __init__(self):
        super(StackWidget, self).__init__()

        nb = self.widget
        # nb.set_scrollable(False)
        nb.set_show_tabs(False)
        nb.set_show_border(False)


class MDIWidget(ContainerBase):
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

    def __init__(self, tabpos='top', mode='tabs', closable=True):
        super(MDIWidget, self).__init__()

        self.mode = 'mdi'
        self.true_mdi = True
        self.closable = closable

        # TODO: currently scrollbars are only partially working
        sw = Gtk.ScrolledWindow()
        sw.set_border_width(2)
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.widget = sw
        w = GtkHelp.MDIWidget()
        self.mdi_w = w
        # Monkey patching the internal callbacks so that we can make
        # the correct callbacks
        w._move_page = w.move_page
        w.move_page = self._window_moved
        w._resize_page = w.resize_page
        w.resize_page = self._window_resized
        w._set_current_page = w.set_current_page
        w.set_current_page = self._set_current_page

        sw.set_hadjustment(self.mdi_w.get_hadjustment())
        sw.set_vadjustment(self.mdi_w.get_vadjustment())
        sw.add(self.mdi_w)
        for adj in (sw.get_hadjustment(), sw.get_vadjustment()):
            adj.connect('notify::page-size', self.mdi_w._view_resized_cb)

        for name in ('page-switch', 'page-close'):
            self.enable_callback(name)

    def get_mode(self):
        return self.mode

    def set_mode(self, mode):
        pass

    def add_widget(self, child, title=''):
        self.add_ref(child)
        subwin = MDIWindow(self, child, title=title)
        subwin.add_callback('close', self._window_close, child)

        self.make_callback('widget-added', child)
        return subwin

    def _remove(self, childw, delete=False):
        self.mdi_w.remove(childw)
        if delete:
            childw.destroy()

    def _window_resized(self, subwin, wd, ht):
        self.mdi_w._resize_page(subwin, wd, ht)

        # save size
        nchild = subwin.widget
        child = self._native_to_child(nchild)
        child.extdata.mdi_size = (wd, ht)
        return True

    def _window_moved(self, subwin, x, y):
        self.mdi_w._move_page(subwin, x, y)

        # save position
        nchild = subwin.widget
        child = self._native_to_child(nchild)
        child.extdata.mdi_pos = (x, y)
        return True

    def _window_close(self, subwin, child):
        return self.make_callback('page-close', child)

    def _set_current_page(self, idx):
        _idx = self.mdi_w.get_current_page()
        self.mdi_w._set_current_page(idx)
        if _idx != idx:
            child = self.index_to_widget(idx)
            self.make_callback('page-switch', child)

    def get_index(self):
        return self.mdi_w.get_current_page()

    def set_index(self, idx):
        self.mdi_w.set_current_page(idx)

    def index_of(self, child):
        return self.mdi_w.page_num(child.get_widget())

    def index_to_widget(self, idx):
        """Returns child corresponding to `idx`"""
        nchild = self.mdi_w.get_nth_page(idx)
        return self._native_to_child(nchild)

    def get_child_size(self, child):
        return self.mdi_w.get_widget_size(child.get_widget())

    def get_child_position(self, child):
        # the position of the window, not of the child inside it
        _, subwin = self.mdi_w._widget_to_index(child.get_widget())
        return subwin.x, subwin.y

    def set_tab_title(self, child, title):
        child_w = child.get_widget()
        for subwin in self.mdi_w.children:
            if subwin.widget is child_w:
                subwin.label.set_text(title)
        child.extdata.tab_title = title

    def tile_panes(self):
        self.mdi_w.tile_pages()

    def cascade_panes(self):
        self.mdi_w.cascade_pages()

    def use_tabs(self, tf):
        pass


class MDIWindow(WidgetBase):
    def __init__(self, parent, child, title='', iconpath=None):
        """NOTE: this widget is not meant to be instantiated except *inside*
        of MDIWidget implementation.
        """
        WidgetBase.__init__(self)
        self.parent = parent
        mdi_w = parent.mdi_w

        child_w = child.get_widget()
        label = Gtk.Label(label=title)
        if iconpath is None:
            iconpath = app_icon_path

        subwin = GtkHelp.MDISubWindow(child_w, label, iconpath=iconpath,
                                      closable=parent.closable)
        self.widget = subwin
        # attach title to child
        child.extdata.tab_title = title

        self.enable_callback('close')
        subwin.add_callback('close', self._window_close)

        # does child have a previously saved size?
        size = child.extdata.get('mdi_size', None)
        if size is not None:
            subwin.width, subwin.height = size
            mdi_w.size_frame(subwin, *size)

        # does child have a previously saved position?
        pos = child.extdata.get('mdi_pos', None)
        if pos is not None:
            subwin.x, subwin.y = pos
        else:
            subwin.x, subwin.y = mdi_w.get_initial_position()

        mdi_w.add_subwin(subwin)

    def get_pos(self):
        return self.widget.x, self.widget.y

    def raise_(self):
        self.widget.raise_()

    def lower(self):
        self.widget.lower()

    def focus(self):
        self.widget.focus()

    def move(self, x, y):
        self.parent.mdi_w.move_page(self.widget, x, y)

    def resize(self, wd, ht):
        self.parent.mdi_w.resize_page(self.widget, wd, ht)

    def maximize(self):
        self.parent.mdi_w.maximize_page(self.widget)

    def unmaximize(self):
        if self.is_maximized():
            self.parent.mdi_w.restore_page(self.widget)

    def is_maximized(self):
        return self.widget.state == 'maximized'

    def fullscreen(self):
        raise WidgetError("this call not available for MDIWindow")

    def unfullscreen(self):
        raise WidgetError("this call not available for MDIWindow")

    def is_fullscreen(self):
        raise WidgetError("this call not available for MDIWindow")

    def iconify(self):
        self.parent.mdi_w.minimize_page(self.widget)

    def uniconify(self):
        if self.widget.state == 'minimized':
            self.parent.mdi_w.restore_page(self.widget)

    def set_title(self, title):
        self.widget.label.set_text(title)

    def _window_close(self, subwin):
        return self.make_callback('close')


class ScrollArea(ContainerBase):
    def __init__(self):
        super(ScrollArea, self).__init__()

        sw = Gtk.ScrolledWindow()
        sw.set_border_width(2)
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.widget = sw
        self._viewport = Gtk.Viewport()
        sw.add(self._viewport)

        self.enable_callback('configure')
        sw.connect("size_allocate", self._resize_cb)

    def _resize_cb(self, widget, allocation):
        rect = widget.get_allocation()
        # x, y = rect.x, rect.y
        width, height = rect.width, rect.height
        self.make_callback('configure', width, height)
        return True

    def set_widget(self, child):
        self.remove_all()
        self.add_ref(child)
        self._viewport.add(child.get_widget())
        self.widget.show_all()
        self.make_callback('widget-added', child)

    def _remove(self, childw, delete=False):
        self._viewport.remove(childw)
        if delete:
            childw.destroy()

    def scroll_to_end(self, vertical=True, horizontal=False):
        if vertical:
            adj_w = self.widget.get_vadjustment()
            maxv = adj_w.get_upper()
            adj_w.set_value(maxv)
        if horizontal:
            adj_w = self.widget.get_hadjustment()
            maxv = adj_w.get_upper()
            adj_w.set_value(maxv)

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
        if vertical:
            adj_w = self.widget.get_vadjustment()
            adj_w.set_value(pct * (adj_w.get_upper() - adj_w.get_page_size()))
        if horizontal:
            adj_w = self.widget.get_hadjustment()
            adj_w.set_value(pct * (adj_w.get_upper() - adj_w.get_page_size()))


class Splitter(ContainerBase):
    def __init__(self, orientation='horizontal', thumb_px=8):
        super(Splitter, self).__init__()

        # thumb_px ignored in this version
        self.orientation = orientation
        self.widget = self._get_pane()
        self.panes = [self.widget]
        # child -> (pane, frame) holding it
        self._child_pane = {}

    def _get_pane(self):
        # ``background-color: transparent`` on the separator keeps
        # the custom dots image visible while letting the window's
        # chrome-grey background show through behind it — without
        # it the theme's default ``separator.wide`` colour wins,
        # which is usually a slightly lighter shade than the rest
        # of the window.
        if self.orientation == 'horizontal':
            w = GtkHelp.SplitterPane(orientation=Gtk.Orientation.HORIZONTAL)
            # NOTE: styling the separator doesn't seem to work in Gtk4
            iconfile = pathlib.Path(icondir) / 'vdots.png'
            content = ("background-image: url('file://%s'); "
                       "background-color: transparent; "
                       "background-repeat: no-repeat; "
                       "background-position: center center; "
                       "background-size: 10px 30px;" % (iconfile))
        else:
            w = GtkHelp.SplitterPane(orientation=Gtk.Orientation.VERTICAL)
            # NOTE: styling the separator doesn't seem to work in Gtk4
            iconfile = pathlib.Path(icondir) / 'hdots.png'
            content = ("background-image: url('file://%s'); "
                       "background-color: transparent; "
                       "background-repeat: no-repeat; "
                       "background-position: center center; "
                       "background-size: 30px 10px;" % (iconfile))
        w.set_wide_handle(True)
        context = w.get_style_context()
        css_data = "paned separator.wide { %s }" % (content)
        css_provider = Gtk.CssProvider()
        css_provider.load_from_data(css_data.encode())
        context.add_provider(css_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        return w

    def add_widget(self, child):
        self.add_ref(child)
        child_w = child.get_widget()

        # without a Frame it can be difficult to see the divider
        frame_w = Gtk.Frame()
        #frame_w.set_shadow_type(Gtk.ShadowType.ETCHED_IN)
        frame_w.set_shadow_type(Gtk.ShadowType.NONE)
        frame_w.add(child_w)

        if len(self.children) == 1:
            self._set_start_pane(self.widget, frame_w)
            self._child_pane[child] = (self.widget, frame_w)

        else:
            last = self.widget
            if len(self.panes) > 0:
                last = self.panes[-1]

            w = self._get_pane()
            self.panes.append(w)

            self._set_start_pane(w, frame_w)
            self._set_end_pane(last, w)
            self._child_pane[child] = (w, frame_w)

        self.widget.show_all()
        self.make_callback('widget-added', child)

    def remove(self, child, delete=False):
        if child not in self.children:
            raise KeyError("Widget is not a child of this container")
        idx = self.children.index(child)
        self.children.remove(child)

        # the frame, or something inside of it (see set_minimum_size)
        child_w = child.get_widget()
        child_w.get_parent().remove(child_w)
        _, frame_w = self._child_pane.pop(child)

        # NOTE: each child has a pane, whose other half is the pane of the
        # next child
        pane = self.panes[idx]
        pane.remove(frame_w)
        following = self.panes[idx + 1] if idx + 1 < len(self.panes) else None
        if following is not None:
            pane.remove(pane.get_child2())
        if idx > 0:
            self.panes.pop(idx)
            last = self.panes[idx - 1]
            last.remove(last.get_child2())
            if following is not None:
                self._set_end_pane(last, following)

        elif following is not None:
            # the first pane is our widget, so it needs to stay: it takes
            # over the contents of the next one
            next_child = self.children[0]
            _, frame_w = self._child_pane[next_child]
            shrink = following.child_get_property(frame_w, 'shrink')
            following.remove(frame_w)
            self._set_start_pane(pane, frame_w)
            pane.child_set_property(frame_w, 'shrink', shrink)
            self._child_pane[next_child] = (pane, frame_w)
            self.panes.pop(1)
            if len(self.panes) > 1:
                following.remove(following.get_child2())
                self._set_end_pane(pane, self.panes[1])

        if delete:
            child_w.destroy()
        self.make_callback('widget-removed', child)

    def _set_start_pane(self, pane, w):
        # NOTE: both sides need `resize`, otherwise only the last pane gets
        # smaller or larger with the splitter
        pane.pack1(w, resize=True, shrink=True)

    def _set_end_pane(self, pane, w):
        # don't let an earlier handle squeeze later panes below
        # their minimum sizes (see set_minimum_size)
        pane.pack2(w, resize=True, shrink=False)

    def _get_sizes(self, pane):
        rect = pane.get_allocation()
        if self.orientation == 'horizontal':
            total = rect.width
        else:
            total = rect.height
        pos = pane.get_position()
        return (pos, total)

    def get_sizes(self):
        res = []
        if len(self.panes) > 0:
            for pane in self.panes[:-1]:
                pos, total = self._get_sizes(pane)
                res.append(pos)
            pane = self.panes[-1]
            pos, total = self._get_sizes(pane)
            res.append(total)
        return res

    def set_sizes(self, sizes):
        """Set the sizes of the panes along the splitter's orientation.

        Parameters
        ----------
        sizes : list of int
            The size of each pane, in pixels.  They are scaled to fill the
            splitter.  (If there are fewer sizes than panes, they are not,
            and the last pane gets what is left.)
        """
        if len(sizes) < len(self.panes):
            for pane, pos in zip(self.panes, sizes):
                pane.set_position(pos)
            return
        # NOTE: each pane has the ones after it in its other half
        for i, pane in enumerate(self.panes[:-1]):
            pane.set_proportions(sizes[i], sum(sizes[i + 1:len(self.panes)]))

    def set_minimum_size(self, child, min_px):
        """Set the minimum size, in pixels, of the pane holding `child`
        along the splitter's orientation.  0 lets the pane be dragged
        closed, whatever size its contents ask for.
        """
        if child not in self._child_pane:
            raise KeyError("Widget is not a child of this splitter")
        pane, frame_w = self._child_pane[child]
        min_px = max(0, int(min_px))
        horizontal = (self.orientation == 'horizontal')
        if min_px > 0 and not isinstance(frame_w.get_child(),
                                         Gtk.ScrolledWindow):
            # a pane can't be made smaller than its contents' minimum;
            # this holder (with no scrollbars) clips them instead, so
            # that the minimum is the one given here
            child_w = frame_w.get_child()
            frame_w.remove(child_w)
            sw = Gtk.ScrolledWindow()
            sw.set_shadow_type(Gtk.ShadowType.NONE)
            ext, never = Gtk.PolicyType.EXTERNAL, Gtk.PolicyType.NEVER
            if horizontal:
                sw.set_policy(ext, never)
            else:
                sw.set_policy(never, ext)
            sw.add(child_w)
            vp = sw.get_child()
            if isinstance(vp, Gtk.Viewport):
                vp.set_shadow_type(Gtk.ShadowType.NONE)
            frame_w.add(sw)
            sw.show_all()
        req = min_px if min_px > 0 else -1
        if horizontal:
            frame_w.set_size_request(req, -1)
        else:
            frame_w.set_size_request(-1, req)
        # a pane that may shrink can go below its minimum, to 0
        pane.child_set_property(frame_w, 'shrink', min_px == 0)


class Splitter2(ContainerBase):
    def __init__(self, orientation='horizontal', thumb_px=8):
        super(Splitter, self).__init__()

        self.orientation = orientation
        self.widget = GtkHelp.Splitter(orientation=self.orientation,
                                       thumb_px=thumb_px)

    def add_widget(self, child):
        self.add_ref(child)
        child_w = child.get_widget()

        # without a Frame it can be difficult to see the divider
        frame_w = Gtk.Frame()
        #frame_w.set_shadow_type(Gtk.ShadowType.ETCHED_IN)
        frame_w.set_shadow_type(Gtk.ShadowType.NONE)
        frame_w.add(child_w)

        self.widget.add_widget(frame_w)
        self.widget.show_all()
        self.make_callback('widget-added', child)

    def get_sizes(self):
        return self.widget.get_sizes()

    def set_sizes(self, sizes):
        self.widget.set_sizes(sizes)


class FixedLayout(ContainerBase):
    """A container widget in which children can be placed at fixed
    positions.
    """
    def __init__(self):
        super().__init__()

        self.widget = Gtk.Fixed()

    def add_widget(self, child, x_px, y_px):
        """Place `child` with its upper left corner at (`x_px`, `y_px`)."""
        self.add_ref(child)
        child_w = child.get_widget()
        self.widget.put(child_w, x_px, y_px)
        child_w.show()
        self.make_callback('widget-added', child)


class GridBox(GridStretchMixin, ContainerBase):
    def __init__(self, rows=1, columns=1):
        super(GridBox, self).__init__()

        w = Gtk.Grid()
        self.widget = w
        self.tbl = {}
        self.num_rows = rows
        self.num_cols = columns
        # for the stretch: invisible widgets that make rows and columns
        # expand, and the settings of the children that we changed
        self._expanders = []
        self._saved_expand = {}

    def resize_grid(self, rows, columns):
        self.num_rows = rows
        self.num_cols = columns
        # No resize() for Gtk Grid widget
        #self.widget.resize(rows, columns)

    def set_row_spacing(self, val):
        self.widget.set_row_spacing(val)

    def set_column_spacing(self, val):
        self.widget.set_column_spacing(val)

    def set_spacing(self, val):
        self.set_row_spacing(val)
        self.set_column_spacing(val)

    def get_row_column_count(self):
        return self.num_rows, self.num_cols

    def _restore_expand(self, child):
        for axis in (0, 1):
            was_set, value = self._saved_expand.pop((child, axis),
                                                    (None, None))
            if was_set is not None:
                w = child.get_widget()
                if axis == 0:
                    w.set_vexpand(value)
                    w.set_vexpand_set(was_set)
                else:
                    w.set_hexpand(value)
                    w.set_hexpand_set(was_set)

    def _apply_stretch(self):
        # NOTE: a Gtk.Grid shares the extra space equally between the rows
        # (or columns) with a widget that expands; it can't be told to give
        # some of them more than others
        for expander in self._expanders:
            if expander.get_parent() is not None:
                self.widget.remove(expander)
        self._expanders = []
        for child in {child for child, axis in self._saved_expand}:
            self._restore_expand(child)

        for axis, size in enumerate((self.num_rows, self.num_cols)):
            stretch = [i for i in self._stretch[axis] if i < size]
            if len(stretch) == 0:
                continue
            for i in stretch:
                # (in the same cell as a child, if there is one)
                expander = Gtk.Box()
                expander.set_vexpand(axis == 0)
                expander.set_hexpand(axis == 1)
                expander.show()
                # NOTE: attach() specifies column, THEN row
                self.widget.attach(expander, *((0, i) if axis == 0
                                               else (i, 0)), 1, 1)
                self._expanders.append(expander)

            # the others don't get any of the extra space
            for cell, child in self.tbl.items():
                if cell[axis] in stretch:
                    continue
                w = child.get_widget()
                if axis == 0:
                    saved = (w.get_vexpand_set(), w.get_vexpand())
                    w.set_vexpand(False)
                else:
                    saved = (w.get_hexpand_set(), w.get_hexpand())
                    w.set_hexpand(False)
                self._saved_expand[(child, axis)] = saved

    def add_widget(self, child, row, col):
        # NOTE: rows and columns are counted from 0
        if row >= self.num_rows or col >= self.num_cols:
            self.resize_grid(max(self.num_rows, row + 1),
                             max(self.num_cols, col + 1))

        key = (row, col)
        if key in self.tbl:
            # take care of case where we are overwriting a child
            old_child = self.tbl[key]
            old_child.hide()
            self.remove(old_child)
        self.tbl[key] = child
        self.add_ref(child)
        w = child.get_widget()
        # NOTE: attach() specifies column, THEN row
        self.widget.attach(w, col, row, 1, 1)
        w.show_all()
        self._apply_stretch()
        self.make_callback('widget-added', child)

    def remove(self, child, delete=False):
        self._restore_expand(child)
        super().remove(child, delete=delete)

        # need to delete the child from self.tbl
        children = list(self.tbl.values())
        if child in children:
            keys = list(self.tbl.keys())
            idx = children.index(child)
            key = keys[idx]
            del self.tbl[key]

    def get_widget_at_cell(self, row, col):
        return self.tbl[(row, col)]

    def insert_row(self, index, widgets=None):
        if widgets is not None:
            if len(widgets) != self.num_cols:
                raise ValueError("Number of widgets ({}) != number of columns ({})".format(len(widgets), self.num_cols))

        index = min(index, self.num_rows)
        if index < self.num_rows:
            self._row_inserted(index)
        self.resize_grid(self.num_rows + 1, self.num_cols)

        # NOTE: this moves the widgets in the rows after it
        self.widget.insert_row(index)
        self.tbl = {(row + 1 if row >= index else row, col): child
                    for (row, col), child in self.tbl.items()}
        self._apply_stretch()

        if widgets is not None:
            for col, child in enumerate(widgets):
                self.add_widget(child, index, col)

    def append_row(self, widgets):
        num_rows, num_cols = self.get_row_column_count()
        return self.insert_row(num_rows, widgets)

    def delete_row(self, index):
        if index < 0 or index >= self.num_rows:
            raise ValueError("Index ({}) out of bounds ({})".format(index, self.num_rows))

        # remove widgets in row from table
        for j in range(self.num_cols):
            key = (index, j)
            if key in self.tbl:
                child = self.tbl.pop(key)
                self.remove(child)

        # NOTE: this moves the widgets in the rows after it
        self.widget.remove_row(index)
        self.tbl = {(row - 1 if row > index else row, col): child
                    for (row, col), child in self.tbl.items()}
        self.num_rows -= 1
        self._row_deleted(index)
        self._apply_stretch()


class Toolbar(ContainerBase):
    def __init__(self, orientation='horizontal'):
        super(Toolbar, self).__init__()

        w = Gtk.Toolbar()
        w.set_style(Gtk.ToolbarStyle.ICONS)
        if orientation == 'horizontal':
            w.set_orientation(Gtk.Orientation.HORIZONTAL)
        else:
            w.set_orientation(Gtk.Orientation.VERTICAL)
        # NOTE: the native menu for items that don't fit would only have
        # those that provide an entry for it, and ours don't.  Our holder
        # lets the toolbar be smaller than its contents and scrolls them
        w.set_show_arrow(False)
        self.toolbar_w = w
        self.widget = GtkHelp.ToolbarScroller(w)

    def add_action(self, text, toggle=False, iconpath=None, iconsize=None):
        if toggle:
            child = ToggleButton(text)
        else:
            child = Button(text)

        if iconpath is not None:
            if iconsize is not None:
                wd, ht = iconsize
            else:
                scale_f = _app.screen_res / 96.0
                px = int(scale_f * 24)
                wd, ht = px, px
            pixbuf = GtkHelp.pixbuf_new_from_file_at_size(iconpath, wd, ht)
            if pixbuf is not None:
                image = Gtk.Image.new_from_pixbuf(pixbuf)
                child.get_widget().set_image(image)

        self.add_widget(child)
        return child

    def add_widget(self, child):
        # gtk3 says to add a generic widget using ToolItem.new()
        tool_w = Gtk.ToolItem.new()
        w = child.get_widget()
        tool_w.add(w)
        w.show_all()
        tool = ContainerBase()
        tool.widget = tool_w
        tool_w.show()
        tool.add_ref(child)
        self.add_ref(tool)
        self.toolbar_w.insert(tool_w, -1)
        self.make_callback('widget-added', child)
        return tool

    def _remove(self, childw, delete=False):
        self.toolbar_w.remove(childw)
        if delete:
            childw.destroy()

    def remove(self, child, delete=False):
        # NOTE: our children are the items that hold the widgets, but
        # those that were added are what a program knows about
        for tool in self.children:
            if child in getattr(tool, 'children', []):
                break
        else:
            super().remove(child, delete=delete)
            return
        self.children.remove(tool)
        tool.remove(child, delete=delete)
        self.toolbar_w.remove(tool.get_widget())
        self.make_callback('widget-removed', child)

    def add_menu(self, text, menu=None, mtype='tool'):
        if menu is None:
            menu = Menu()
        if mtype == 'tool':
            child = self.add_action(text)
        else:
            child = Label(text, style='clickable', menu=menu)
            self.add_widget(child)

        child.add_callback('activated', lambda w: menu.popup())
        return menu

    def add_separator(self):
        sep_w = Gtk.SeparatorToolItem()
        sep = wrap(sep_w)
        self.toolbar_w.insert(sep_w, -1)
        self.add_ref(sep)

    def add_spacer(self):
        sep_w = Gtk.SeparatorToolItem()
        sep_w.set_draw(False)
        sep_w.set_expand(True)
        sep = wrap(sep_w)
        self.toolbar_w.insert(sep_w, -1)
        self.add_ref(sep)


# default (unscaled) pixel size for icons in menus/menubars
_menu_icon_size = 16


def _menuitem_set_content(item_w, text, iconpath, iconsize=None,
                          icon_only=False):
    """Give a ``Gtk.MenuItem`` a box child holding an optional icon and an
    optional label, so menu items can show text, an icon, or both.

    If ``icon_only`` is True and an icon is present, the label is omitted
    (but kept as a tooltip); if there is no icon the label is always shown,
    so text remains the graceful fallback.
    """
    old = item_w.get_child()
    if old is not None:
        item_w.remove(old)
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    have_icon = False
    if iconpath is not None:
        if iconsize is not None:
            wd, ht = iconsize
        else:
            scale_f = _app.screen_res / 96.0
            wd = ht = int(scale_f * _menu_icon_size)
        pixbuf = GtkHelp.pixbuf_new_from_file_at_size(iconpath, wd, ht)
        if pixbuf is not None:
            image = Gtk.Image.new_from_pixbuf(pixbuf)
            box.pack_start(image, False, False, 0)
            image.show()
            have_icon = True
    if text and not (icon_only and have_icon):
        label = Gtk.Label(label=text)
        label.set_xalign(0.0)
        box.pack_start(label, False, False, 0)
        label.show()
    if icon_only and have_icon and text:
        item_w.set_tooltip_text(text)
    item_w.add(box)
    box.show()


class MenuAction(WidgetBase):
    def __init__(self, text=None, checkable=False, iconpath=None,
                 iconsize=None, icon_only=False):
        super(MenuAction, self).__init__()

        self.text = text
        self.checkable = checkable
        self.iconpath = iconpath
        self.iconsize = iconsize
        self.icon_only = icon_only

        if checkable:
            widget = Gtk.CheckMenuItem() if iconpath is not None \
                else Gtk.CheckMenuItem(label=text)
            widget.connect('toggled', self._cb_redirect)
        else:
            widget = Gtk.MenuItem() if iconpath is not None \
                else Gtk.MenuItem(label=text)
            widget.connect('activate', self._cb_redirect)
        self.widget = widget
        if iconpath is not None:
            _menuitem_set_content(self.widget, text, iconpath, iconsize,
                                  icon_only=icon_only)
        self.widget.show()

        self.enable_callback('activated')

    def set_icon(self, iconpath, iconsize=None):
        self.iconpath = iconpath
        if iconsize is not None:
            self.iconsize = iconsize
        _menuitem_set_content(self.widget, self.text, iconpath, self.iconsize,
                              icon_only=self.icon_only)
        self.widget.show_all()

    def set_state(self, tf):
        if not self.checkable:
            raise ValueError("Not a checkable menu item")
        self.widget.set_active(tf)

    def get_state(self):
        return self.widget.get_active()

    def _cb_redirect(self, *args):
        if self.checkable:
            tf = self.widget.get_active()
            self.make_callback('activated', tf)
        else:
            self.make_callback('activated')


class Menu(ContainerBase):
    def __init__(self):
        super(Menu, self).__init__()

        self.widget = Gtk.Menu()
        self.menus = Bunch.Bunch(caseless=True)
        self.widget.show()

    def add_widget(self, child):
        menuitem_w = child.get_widget()
        self.widget.append(menuitem_w)
        self.add_ref(child)
        # self.widget.show_all()
        self.make_callback('widget-added', child)

    def add_name(self, name, checkable=False, iconpath=None, iconsize=None,
                 icon_only=False):
        child = MenuAction(text=name, checkable=checkable, iconpath=iconpath,
                           iconsize=iconsize, icon_only=icon_only)
        self.add_widget(child)
        return child

    def add_menu(self, name, iconpath=None, iconsize=None, icon_only=False):
        if iconpath is not None:
            item_w = Gtk.MenuItem()
            _menuitem_set_content(item_w, name, iconpath, iconsize,
                                  icon_only=icon_only)
        else:
            item_w = Gtk.MenuItem(label=name)
        child = Menu()
        self.add_ref(child)
        self.menus[name] = child
        item_w.set_submenu(child.get_widget())
        self.widget.append(item_w)
        item_w.show()
        return child

    def get_menu(self, name):
        return self.menus[name]

    def add_separator(self):
        sep = Gtk.SeparatorMenuItem()
        self.widget.append(sep)
        sep.show()

    def popup(self, widget=None):
        menu = self.widget
        menu.show_all()
        # NOTE: if a press opens the menu, Gtk needs to know, so that it
        # stays open when the button is released soon after
        event, button = Gtk.get_current_event(), 0
        if event is not None and event.type == Gdk.EventType.BUTTON_PRESS:
            button = event.button.button
        if menu.get_sensitive():
            menu.popup(None, None, None, None, button,
                       Gtk.get_current_event_time())


class Menubar(ContainerBase):
    def __init__(self):
        super(Menubar, self).__init__()

        self.widget = Gtk.MenuBar()
        self.menus = Bunch.Bunch(caseless=True)

    def add_widget(self, child, name, iconpath=None, iconsize=None,
                   icon_only=False):
        if not isinstance(child, Menu):
            raise ValueError("child widget needs to be a Menu object")
        if iconpath is not None:
            item_w = Gtk.MenuItem()
            _menuitem_set_content(item_w, name, iconpath, iconsize,
                                  icon_only=icon_only)
        else:
            item_w = Gtk.MenuItem(label=name)
        item_w.set_submenu(child.get_widget())
        self.add_ref(child)
        self.widget.append(item_w)
        self.menus[name] = child
        item_w.show()
        self.make_callback('widget-added', child)
        return child

    def add_name(self, name, iconpath=None, iconsize=None, icon_only=False):
        if iconpath is not None:
            item_w = Gtk.MenuItem()
            _menuitem_set_content(item_w, name, iconpath, iconsize,
                                  icon_only=icon_only)
        else:
            item_w = Gtk.MenuItem(label=name)
        child = Menu()
        self.add_ref(child)
        self.menus[name] = child
        item_w.set_submenu(child.get_widget())
        self.widget.append(item_w)
        item_w.show()
        return child

    def get_menu(self, name):
        return self.menus[name]


class TopLevelMixin:

    def __init__(self, title=None):
        self._fullscreen = False

        self.widget.connect("destroy", self._quit)
        self.widget.connect("delete_event", self._close_event)
        self.widget.connect("window_state_event", self._window_event)
        self.widget.connect("configure-event", self._configure_event)

        if title is not None:
            self.widget.set_title(title)

        self.enable_callback('close')

    def show(self):
        self.widget.show_all()

    def hide(self):
        self.widget.hide()

    def _quit(self, *args):
        self.close()

    def _close_event(self, widget, event):
        try:
            self.close()

        except Exception:
            # report, but don't let the exception escape the signal handler
            traceback.print_exc()

        # don't automatically destroy window
        return True

    def _window_event(self, widget, event):
        self._fullscreen = bool(event.new_window_state &
                                Gdk.WindowState.FULLSCREEN)

    def _configure_event(self, widget, event):
        x, y, width, height = event.x, event.y, event.width, event.height
        x, y = self.widget.translate_coordinates(self.widget, x, y)
        self.extdata.setvals(x=x, y=y, width=width, height=height)
        return False

    def close(self):
        # try:
        #     self.widget.destroy()
        # except Exception as e:
        #     pass
        # self.widget = None

        self.make_callback('close')

    def get_size(self):
        # NOTE: the allocation would include the shadow and title bar, if
        # GTK draws them, and resize() doesn't
        wd, ht = self.widget.get_size()
        return wd, ht

    def resize(self, width, height):
        """Resize the window.

        The user can still make it smaller (unlike with the size request
        that other widgets use).

        Parameters
        ----------
        width, height : int
            The size in pixels, or -1 to not change it
        """
        self._drop_contents_size(width, height)
        cur_width, cur_height = self.widget.get_size()
        self.widget.resize(width if width > 0 else cur_width,
                           height if height > 0 else cur_height)

    def _drop_contents_size(self, width, height):
        # the size that resize() gave the contents to start with would keep
        # the window from being smaller: the last call counts
        contents = self.widget.get_child()
        if contents is not None:
            GtkHelp.drop_start_size(contents, width=width > 0,
                                    height=height > 0)

    def get_pos(self):
        res = None
        window = self.widget.get_window()
        if window is not None:
            res = window.get_origin()
            if isinstance(res, tuple) and len(res) == 2:
                return res

        ed = self.extdata
        x, y = ed.get('x', None), ed.get('y', None)
        return x, y

    def raise_(self):
        window = self.widget.get_window()
        if window is not None:
            window.raise_()

    def lower(self):
        window = self.widget.get_window()
        if window is not None:
            window.lower()

    def focus(self):
        window = self.widget.get_window()
        if window is not None:
            window.focus()

    def move(self, x, y):
        window = self.widget.get_window()
        if window is not None:
            window.move(x, y)

    def maximize(self):
        window = self.widget.get_window()
        if window is not None:
            window.maximize()

    def unmaximize(self):
        window = self.widget.get_window()
        if window is not None:
            window.unmaximize()

    def is_maximized(self):
        return self.widget.is_maximized()

    def fullscreen(self):
        window = self.widget.get_window()
        if window is not None:
            window.fullscreen()

    def unfullscreen(self):
        window = self.widget.get_window()
        if window is not None:
            window.unfullscreen()

    def is_fullscreen(self):
        return self._fullscreen

    def iconify(self):
        window = self.widget.get_window()
        if window is not None:
            window.iconify()

    def uniconify(self):
        window = self.widget.get_window()
        if window is not None:
            window.deiconify()

    def set_title(self, title):
        self.widget.set_title(title)


class TopLevel(TopLevelMixin, ContainerBase):

    def __init__(self, title=None, iconpath=None, closeable=True):
        ContainerBase.__init__(self)

        self._fullscreen = False
        self.dialogs = []

        widget = GtkHelp.TopLevel()
        if not closeable:
            # drop the title bar's close button.  Whether it is honoured
            # is up to the window manager -- the 'close' callback should
            # still do something sane where it isn't.
            widget.set_deletable(False)
        if iconpath is None:
            iconpath = app_icon_path
        widget.set_icon(GtkHelp.get_icon(iconpath))
        self.widget = widget
        widget.set_border_width(0)

        TopLevelMixin.__init__(self, title=title)

    def set_widget(self, child):
        self.remove_all()
        self.add_ref(child)
        child_w = child.get_widget()
        self.widget.add(child_w)
        # (this doesn't show the window itself)
        child_w.show_all()
        self.make_callback('widget-added', child)

    def set_icon(self, iconpath):
        # NOTE: not guaranteed to work after the window is created because
        # this can be rendered by the window manager. Better to use the
        # constructor 'iconpath' parameter
        self.widget.set_icon(GtkHelp.get_icon(iconpath))

    def add_dialog(self, child):
        # for compatibility with Gtk4, eventually
        if child not in self.dialogs:
            self.dialogs.append(child)

    def remove_dialog(self, child):
        # for compatibility with Gtk4, eventually
        if child in self.dialogs:
            self.dialogs.remove(child)


class Application(Callback.Callbacks):

    def __init__(self, logger=None, settings=None, ws_sock=None):
        global _app
        super(Application, self).__init__()

        self.logger = logger
        if settings is None:
            settings = Settings.SettingGroup(logger=self.logger)
        self.settings = settings
        self.settings.add_defaults(font_scaling_factor=None)

        self.window_list = []
        self.window_dict = {}
        self.wincnt = 0

        try:
            # NOTE: avoid the deprecated Gdk.Screen monitor calls: besides
            # the warnings, with warnings turned into errors (as in our
            # tests) the error raised inside gi leaves the Gdk module unable
            # to look up any attribute it hasn't already
            display = Gdk.Display.get_default()
            screen = display.get_default_screen()
            monitor = display.get_primary_monitor()
            if monitor is None:
                monitor = display.get_monitor(0)

            g = monitor.get_geometry()
            self.screen_ht = g.height
            self.screen_wd = g.width

            self.screen_res = screen.get_resolution()

            scale = self.settings.get('font_scaling_factor', None)
            if scale is None:
                # hack for Gtk--scale fonts on HiDPI displays
                scale = self.screen_res / 72.0
            if self.logger is not None:
                self.logger.debug("setting default font_scaling_factor={}".format(scale))
            from ginga.fonts import font_asst
            font_asst.default_scaling_factor = scale
        except Exception:
            self.screen_wd = 1600
            self.screen_ht = 1200
            self.screen_res = 96
        # self.logger.debug("screen dimensions %dx%d" % (
        #     self.screen_wd, self.screen_ht))

        _app = self

        # NOTE: GObject.threads_init() used to be called here for
        # PyGObject < 3.10.2.  It has been a no-op ever since, and on
        # current versions it raises a deprecation warning -- which
        # turns into an error under this project's pytest settings.
        # self._time_save = time.time()

        for name in ('close', 'shutdown'):
            self.enable_callback(name)

        # Set up Gtk style
        GtkHelp.set_default_style()

    def get_screen_size(self):
        return (self.screen_wd, self.screen_ht)

    def process_events(self):

        while Gtk.events_pending():
            try:
                Gtk.main_iteration()
                # TEMP: to help solve the issue of gtk3 events getting
                # lost--we want to know whether the process_event loop
                # is running, so ping periodically if events are showing
                # up
                # cur_time = time.time()
                # if cur_time - self._time_save > 10.0:
                #     self.logger.info("process_events ping!")
                #     self._time_save = cur_time

            except Exception as e:
                self.logger.error("Exception in main_iteration() loop: %s" %
                                  (str(e)))

    def process_end(self):
        pass

    def add_window(self, window, wid=None):
        if wid is None:
            wid = 'win%d' % (self.wincnt)
            self.wincnt += 1
        window.wid = wid
        window.url = ''
        window.app = self

        self.window_dict[wid] = window

    def remove_window(self, window):
        wid = window.wid
        del self.window_dict[wid]

    def get_window(self, wid):
        return self.window_dict[wid]

    def has_window(self, wid):
        return wid in self.window_dict

    def get_wids(self):
        return list(self.window_dict.keys())

    def make_window(self, title=None, **kwargs):
        w = TopLevel(title=title, **kwargs)
        self.add_window(w)
        return w

    def make_timer(self):
        return GtkHelp.Timer()

    def get_url(self):
        return None

    def is_web_backend(self):
        return False

    def open_url(self, url):
        """Open *url* in the user's web browser (desktop backend)."""
        import webbrowser
        webbrowser.open(url, new=2)

    def register_font(self, family, path, weight='normal', style='normal'):
        # This is almost a no-op for Gtk3--no easy way to load a font
        # we'll just register it in case there is a way to do that in
        # the future
        f_key = font_asst.add_loadable_font(path, family, style=style,
                                            weight=weight)  # noqa

    def set_default_font(self, family, size=None, weight=None, style=None):
        font_asst.add_alias('sans', family.lower())

    def mainloop(self):
        Gtk.main()

    def close(self):
        """Called when someone is asking the application to close.
        Can register for this callback if you want an application-wide
        event to confirm closure.
        """
        self.make_callback('close')

    def quit(self):
        """Called when someone is forcibly quitting the application.
        Can register for this callback if you want an application-wide
        event to clean up before shutdown.
        """
        self.make_callback('shutdown')

        Gtk.main_quit()


class Dialog(TopLevelMixin, WidgetBase):

    def __init__(self, title='', flags=DIALOG_FLAGS_ONTOP, buttons=[],
                 parent=None, modal=False, autoclose=False):
        WidgetBase.__init__(self)
        self._fullscreen = False
        self.flags = flags if flags is not None else 0
        # NOTE: PyGObject deprecates the "flags" argument
        self.widget = Gtk.Dialog(destroy_with_parent=True)
        self.buttons = []
        self.parent = parent
        self.modal = modal

        self.widget.set_title(title)
        self.widget.connect('response', self._cb_redirect)
        # NOTE: not TopLevelMixin.__init__(), because it would also make the
        # 'close' callback when the dialog is deleted
        self.widget.connect('delete-event', self._cb_close)
        self.widget.connect('window-state-event', self._window_event)
        self.widget.connect('configure-event', self._configure_event)
        vbox = self.widget.get_content_area()
        self.content = VBox()
        self.content.widget = vbox

        for name, val in buttons:
            btn_w = self.widget.add_button(name, val)

        self.widget.set_modal(modal)

        for name in ['activated', 'close']:
            self.enable_callback(name)

        if autoclose:
            self.add_callback('close', lambda w: w.hide())

    def _cb_redirect(self, widget, val):
        if val == Gtk.ResponseType.DELETE_EVENT:
            # the user closed the dialog using the window manager; the
            # "delete-event" signal is also made, which is where we
            # handle it
            return

        self.make_callback('activated', val)

    def _cb_close(self, widget, val):
        self.make_callback('close')
        return True

    def get_content_area(self):
        return self.content

    def add_button(self, btn, val):
        """Add a button to the dialog.

        Parameters
        ----------
        btn : `Button`
            The button to add

        val : int
            The value passed to the 'activated' callback when the button
            is pressed
        """
        self.buttons.append(btn)
        btn_w = btn.get_widget()
        # NOTE: this also arranges for the 'response' signal
        self.widget.add_action_widget(btn_w, val)
        btn_w.show()

    def show(self):
        self.popup()

    def popup(self, parent=None):
        # An explicit parent passed here forces the transient-for
        # relationship; otherwise it is applied only when the on-top flag
        # is set (the default).
        force = parent is not None
        if parent is None:
            parent = self.parent
        if parent is not None and (force or (self.flags & DIALOG_FLAGS_ONTOP)):
            parent_w = parent.get_widget()
            if isinstance(parent_w, Gtk.Window):
                self.widget.set_transient_for(parent_w)

        self.widget.show()


class MessageDialog(Dialog):

    icon_dct = dict()

    @classmethod
    def set_category_icon(cls, category, iconpath, size=(64, 64)):
        native_img = Image.get_native_image_from_file(iconpath, size=size)
        cls.icon_dct[category] = native_img

    # NOTE: flags defaults to on-top, as Dialog's does -- a message
    # the user needs to see should not be able to fall behind the
    # window that raised it
    def __init__(self, title='', flags=DIALOG_FLAGS_ONTOP,
                 buttons=[("Dismiss", 0)],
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
                iconpath = os.path.join(ginga_icon_dir, iconfile)
                MessageDialog.set_category_icon(category, iconpath)

        vbox = self.get_content_area()
        vbox.set_margins(4, 4, 4, 4)

    def set_message(self, category, text, title=None):
        if title is not None:
            self.widget.set_title(title)
        vbox = self.get_content_area()
        vbox.remove_all()
        if category in self.icon_dct:
            hbox = HBox()
            hbox.set_border_width(4)
            hbox.add_widget(Label(""), stretch=1)
            img = Image(native_image=MessageDialog.icon_dct[category])
            hbox.add_widget(img, stretch=0)
            hbox.add_widget(Label(""), stretch=1)
            vbox.add_widget(hbox, stretch=1)

        tw = Label(text)
        # centered, as the icon is
        tw.label.set_xalign(0.5)
        vbox.add_widget(tw, stretch=1)


class ColorDialog(Dialog):
    """A color selection dialog."""
    def __init__(self, title='', initial_color='blue',
                 parent=None, modal=False, auto_close=True):
        buttons = [("Cancel", 0), ("OK", 1)]
        Dialog.__init__(self, title=title, buttons=buttons,
                        parent=parent, modal=modal)

        self.chooser = Gtk.ColorChooserWidget()
        self.chooser.set_use_alpha(False)
        vbox = self.get_content_area()
        vbox.add_widget(wrap(self.chooser), stretch=1)

        self.set_color(initial_color)
        self.chooser.connect('color_activated', self._cb_changed)

        self._chosen_color = self.get_color(format='tuple')
        self.auto_close = auto_close

        # TODO: pick callback does not currently work
        for name in ['activated', 'pick']:
            self.enable_callback(name)

    def _cb_redirect(self, widget, val):
        if self.auto_close:
            self.widget.hide()
        if val == 0:
            # Cancel
            return
        gc = self.chooser.get_rgba()
        self._chosen_color = (gc.red, gc.green, gc.blue, gc.alpha)
        self.make_callback('activated', self._chosen_color)

    def _cb_changed(self, *args):
        gc = self.chooser.get_rgba()
        self.make_callback('pick', (gc.red, gc.green, gc.blue, gc.alpha))

    def get_color(self, format='tuple'):
        if format == 'tuple':
            return self._chosen_color
        if format == 'hex':
            return colors.get_hex(self._chosen_color[:3])
        raise ValueError(f"bad format type: '{format}'; should be 'tuple' or 'hex'")

    def set_color(self, color):
        (r, g, b) = colors.resolve_color(color)
        self._chosen_color = (r, g, b)
        g_color = Gdk.RGBA(r, g, b, 1.0)
        self.chooser.set_rgba(g_color)


class FileDialog(Dialog):
    """A file/directory selection dialog."""
    def __init__(self, title='', parent=None, modal=False, auto_close=True):
        buttons = [("Cancel", 0), ("OK", 1)]
        Dialog.__init__(self, title=title, buttons=buttons,
                        parent=parent, modal=modal)

        self.chooser = Gtk.FileChooserWidget()
        self.chooser.connect('file-activated', self._cb_redirect2)

        vbox = self.get_content_area()
        vbox.add_widget(wrap(self.chooser), stretch=1)

        self.filter_dict = dict()
        self.auto_close = auto_close
        self.mode = 'file'

    def set_mode(self, mode):
        self.mode = mode
        if mode == 'save':
            self.chooser.set_action(Gtk.FileChooserAction.SAVE)
            self.chooser.set_select_multiple(False)
        elif mode == 'file':
            self.chooser.set_action(Gtk.FileChooserAction.OPEN)
            self.chooser.set_select_multiple(False)
        elif mode == 'files':
            self.chooser.set_action(Gtk.FileChooserAction.OPEN)
            self.chooser.set_select_multiple(True)
        elif mode == 'directory':
            # (the chooser can also make a new folder in this one)
            self.chooser.set_action(Gtk.FileChooserAction.SELECT_FOLDER)
            self.chooser.set_select_multiple(False)

    def set_directory(self, path):
        if not os.path.isdir(path):
            raise ValueError(f"{path} does not seem to be an existing directory")
        self.chooser.set_current_folder(path)

    def set_filename(self, path):
        if os.path.isdir(path):
            return self.set_directory(path)

        if os.path.exists(path):
            self.chooser.set_filename(path)
        else:
            _dir, filename = os.path.split(path)
            if len(_dir) > 0:
                if not os.path.isdir(_dir):
                    raise ValueError(f"{_dir} does not seem to be an existing directory")
                self.chooser.set_current_folder(_dir)
            self.chooser.set_current_name(filename)

    def clear_filters(self):
        self.filter_dict = dict()
        # (without a filter, all files are shown)
        for filt in self.chooser.list_filters():
            self.chooser.remove_filter(filt)

    def add_ext_filter(self, category, file_ext):
        exts = self.filter_dict.setdefault(category, [])
        if not file_ext.startswith('.'):
            file_ext = '.' + file_ext
        exts.append(f"*{file_ext}")

        # if several categories, one filter for all of them (the one shown
        # at first), then one for each, then one for all files
        choices = [(f"{category} ({','.join(exts)})", exts)
                   for category, exts in self.filter_dict.items()]
        if len(choices) > 1:
            choices.insert(0, (", ".join(name for name, exts in choices),
                               [ext for name, exts in choices
                                for ext in exts]))
        choices.append(("All files (*)", ["*"]))

        for filt in self.chooser.list_filters():
            self.chooser.remove_filter(filt)
        for name, exts in choices:
            filt = Gtk.FileFilter()
            filt.set_name(name)
            for ext in exts:
                # GTK's patterns are case-sensitive: match either case
                filt.add_pattern(''.join(
                    f"[{c.lower()}{c.upper()}]" if c.isalpha() else c
                    for c in ext))
            self.chooser.add_filter(filt)
        self.chooser.set_filter(self.chooser.list_filters()[0])

    def _cb_redirect(self, widget, val):
        if self.auto_close:
            self.widget.hide()
        if val == 0:
            # Cancel
            return
        paths = self.chooser.get_filenames()
        if len(paths) == 0 and self.mode == 'directory':
            # no folder selected in the list: the one being shown
            folder = self.chooser.get_current_folder()
            if folder is not None:
                paths = [folder]
        if len(paths) > 0:
            self.make_callback('activated', paths)

    def _cb_redirect2(self, widget):
        # double-click on a file, or pressed ENTER
        paths = self.chooser.get_filenames()
        if self.auto_close:
            self.widget.hide()
        if len(paths) > 0:
            self.make_callback('activated', paths)


class SaveDialog:
    """A dialog to choose a file to save to.

    .. deprecated:: 7.9
       Use `FileDialog` (with ``set_mode('save')``) instead.
    """
    def __init__(self, title='Save File', selectedfilter=None):
        warnings.warn("SaveDialog is deprecated and will be removed in a "
                      "future version: use ginga.gw.Widgets.FileDialog "
                      "(with set_mode('save')) instead",
                      DeprecationWarning, stacklevel=2)
        action = Gtk.FileChooserAction.SAVE
        buttons = (Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
                   Gtk.STOCK_SAVE, Gtk.ResponseType.OK)

        self.widget = Gtk.FileChooserDialog(title=title, action=action,
                                            buttons=buttons)
        self.selectedfilter = selectedfilter

        if selectedfilter is not None:
            self._add_filter(selectedfilter)

    def _add_filter(self, selectedfilter):
        filtr = Gtk.FileFilter()
        filtr.add_pattern(selectedfilter)
        if 'png' in selectedfilter:
            filtr.set_name('Image (*.png)')
            self.selectedfilter = '.png'
        elif 'avi' in selectedfilter:
            filtr.set_name('Movie (*.avi)')
            self.selectedfilter = '.avi'
        elif 'npz' in selectedfilter:
            filtr.set_name('Numpy Compressed Archive (*.npz)')
            self.selectedfilter = '.npz'
        self.widget.add_filter(filtr)

    def get_path(self):
        response = self.widget.run()

        if response == Gtk.ResponseType.OK:
            path = self.widget.get_filename()
            if (self.selectedfilter is not None and
                    not path.endswith(self.selectedfilter)):
                path += self.selectedfilter
            self.widget.destroy()
            return path
        elif response == Gtk.ResponseType.CANCEL:
            self.widget.destroy()
            return None


class DragPackage:
    def __init__(self, src_widget, selection):
        self.src_widget = src_widget
        self._selection = selection

    def set_uris(self, urls):
        self._selection.set_uris(urls)

    def set_text(self, text):
        self._selection.set_text(text, len(text))

    def start_drag(self):
        pass


class WidgetMoveEvent:
    def __init__(self, src_widget, child):
        self.src_widget = src_widget
        self.child = child
        self._result = False

    def accept(self):
        self._result = True

    def reject(self):
        self._result = False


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
        w = Label(title)
        w.label.set_alignment(0.95, 0.5)
    elif wtype == 'llabel':
        w = Label(title)
        w.label.set_alignment(0.05, 0.95)
    elif wtype in ('textentry', 'entry'):
        w = TextEntry()
        # w.get_widget().set_width_chars(12)
    elif wtype in ('textentryset', 'entryset'):
        w = TextEntrySet()
    elif wtype == 'combobox':
        w = ComboBox()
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
    if orientation != 'horizontal':
        return w
    # This currently does not seem to be needed for most plugins that are
    # coded to flow either vertically or horizontally and, in fact, reduces
    # the visual asthetic somewhat.
    ## spl = Splitter(orientation='vertical')
    ## spl.add_widget(w)
    ## spl.add_widget(Label(''))
    ## return spl
    return w


def build_info(captions, orientation='vertical'):
    box = Box(orientation=orientation)
    box.set_spacing(2)

    numrows = len(captions)
    numcols = reduce(lambda acc, tup: max(acc, len(tup)), captions, 0)
    if (numcols % 2) != 0:
        raise ValueError("Column spec is not an even number")
    numcols = int(numcols // 2)
    table = GridBox(rows=numrows, columns=numcols)
    table.set_row_spacing(2)
    table.set_column_spacing(4)
    box.add_widget(table, stretch=0)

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

    w = hadjust(box, orientation=orientation)

    return w, wb


def wrap(native_widget):
    wrapper = WidgetBase()
    wrapper.widget = native_widget
    return wrapper


# END
