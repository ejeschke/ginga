#
# Widgets.py -- wrapped Qt widgets and convenience functions
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import contextlib
import math
import threading
import os.path
import pathlib
from functools import reduce

from ginga.qtw.QtHelp import (QtGui, QtCore, QTextCursor, QIcon, QPixmap,
                              QTextOption, QCursor, QFont, QMovie, SaveDialog)
from ginga.qtw import QtHelp
from ginga.qtw.QtHelp import Timer  # noqa

from ginga import colors
from ginga.util.paths import icondir as ginga_icon_dir
from ginga.util import treehelper

# Role used to stash a tree node's shadow key on its item.  An
# interior row's first column may now display the node's own
# value rather than its key, so the key can't be recovered from
# the text any more.
_TREE_KEY_ROLE = 0x0100 + 1     # Qt.UserRole + 1
# Columns a row actually supplied, as opposed to the blanks an
# interior row is padded with.  Only supplied cells are editable.
_TREE_SUPPLIED_ROLE = 0x0100 + 2
# The state of a check box, as last set by the program or reported by us
_TREE_CHECK_ROLE = 0x0100 + 3
from ginga.misc import Callback, Bunch, Settings, LineHistory
from ginga.util.paths import icondir, app_icon_path
from ginga.fonts import font_asst
from ginga.gw.widget_helpers import (DIALOG_FLAGS_ONTOP, check_scroll_pos,
                                     check_title_pos, slider_digits,
                                     GridStretchMixin)
from ginga.gw import tab_dnd
from ginga.gw.dial import (format_by_step, limits_for_marks, nearest_mark,
                           parse_marks)
from ginga.gw.mdi import MDI_BACKGROUND
from ginga.gw.tab_dnd import TabDnDMixin
from ginga.locale.localize import translate_caption, _tr

__all__ = ['WidgetError', 'Widget', 'WidgetBase', 'TextEntry', 'TextEntrySet',
           'TextArea', 'TextSource', 'Label', 'HSeparator', 'VSeparator',
           'Button', 'ComboBox', 'Timer',
           'SpinBox', 'Slider', 'Dial', 'ScrollBar', 'CheckBox', 'ToggleButton',
           'RadioButton', 'Image', 'ProgressBar', 'StatusBar', 'TreeView',
           'TableView', 'ContainerBase', 'Box', 'HBox', 'VBox',
           'ButtonBox', 'Frame', 'Expander',
           'FixedLayout', 'TabWidget', 'StackWidget', 'MDIWidget',
           'ScrollArea', 'Splitter', 'GridBox', 'ToolbarAction', 'Toolbar',
           'MenuAction', 'Menu', 'Menubar', 'TopLevelMixin', 'TopLevel',
           'Application', 'Dialog', 'SaveDialog', 'ColorDialog', 'FileDialog',
           'MessageDialog', 'DragPackage',
           'name_mangle', 'make_widget', 'hadjust', 'build_info', 'wrap']


class WidgetError(Exception):
    """For errors thrown in this module."""
    pass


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
        self.widget.setToolTip(text)

    def set_bg(self, color):
        """Set the widget's background colour.  ``color`` is a CSS
        string (``'#rrggbb'``, ``'red'``, ``'rgba(...)'``, …) or
        ``None`` to clear the override.

        Uses ``setAutoFillBackground(True)`` + palette ``Window``
        role — the reliable mechanism that paints plain
        ``QWidget`` (Box / HBox / VBox containers) as well as
        every other widget class.  Stylesheets on plain QWidget
        are ignored without ``WA_StyledBackground`` *and* a
        ``paintEvent`` override, so palette is the simpler path.

        Themed widgets (Button, ComboBox, …) paint their own
        multi-state backgrounds via the platform style; on those,
        a generic ``set_bg`` may be partially overridden by hover /
        active states.  For uniform styling on themed widgets,
        use their widget-specific style API instead."""
        if color is None:
            self.widget.setAutoFillBackground(False)
            # Reset to the application default palette so any
            # previously applied Window colour goes away.
            self.widget.setPalette(QtGui.QApplication.palette(self.widget))
        else:
            self.widget.setAutoFillBackground(True)
            pal = self.widget.palette()
            pal.setColor(QtHelp.QPalette.Window, QtHelp.QColor(color))
            self.widget.setPalette(pal)

    def get_enabled(self):
        return self.widget.isEnabled()

    def set_enabled(self, tf):
        self.widget.setEnabled(tf)

    def set_padding(self, px):
        """Set the widget's inner padding.  ``px`` is a single value for all
        sides, or a (left, top, right, bottom) sequence.  Applies to the
        layout for container widgets and to the widget's contents margins
        otherwise (e.g. a plain Button)."""
        if isinstance(px, (int, float)):
            margins = (int(px),) * 4
        else:
            # (left, top, right, bottom)
            margins = tuple(int(v) for v in px)
        layout = self.widget.layout()
        if layout is not None:
            layout.setContentsMargins(*margins)
        else:
            self.widget.setContentsMargins(*margins)

    def set_margins(self, left, right, top, bottom):
        """Set the widget's margins.  Applies to the layout for container
        widgets and to the widget's contents margins otherwise (e.g. a
        plain Button)."""
        layout = self.widget.layout()
        if layout is not None:
            layout.setContentsMargins(left, right, top, bottom)
        else:
            self.widget.setContentsMargins(left, right, top, bottom)

    def is_container(self):
        return False

    def get_size(self):
        wd, ht = self.widget.width(), self.widget.height()
        return (wd, ht)

    def get_pos(self):
        x, y = self.widget.x(), self.widget.y()
        return (x, y)

    def get_app(self):
        return _app

    def delete(self):
        w, self.widget = self.widget, None
        QtHelp.delete_widget(w)
        #w.deleteLater()

    def focus(self):
        self.widget.activateWindow()
        self.widget.setFocus()
        # self.widget.raise_()

    def resize(self, width, height):
        _wd, _ht = self.get_size()
        if width < 0:
            width = _wd
        if height < 0:
            height = _ht
        self.widget.resize(int(width), int(height))

    def set_min_size(self, wd, ht):
        if wd is None:
            # sentinal for unrestricted
            wd = QtHelp.QWIDGETSIZE_MAX
        if ht is None:
            # sentinal for unrestricted
            ht = QtHelp.QWIDGETSIZE_MAX
        self.widget.setMinimumSize(wd, ht)

    def set_max_size(self, wd, ht):
        if wd is None:
            # sentinal for unrestricted
            wd = QtHelp.QWIDGETSIZE_MAX
        if ht is None:
            # sentinal for unrestricted
            ht = QtHelp.QWIDGETSIZE_MAX
        self.widget.setMaximumSize(wd, ht)

    def show(self):
        self.widget.show()

    def hide(self):
        self.widget.hide()

    def is_visible(self):
        return self.widget.isVisible()

    def get_font(self, font_family, point_size):
        font = QtHelp.get_font(font_family, point_size)
        return font

    def _set_name(self, obj):
        name = obj.objectName()
        if name is None or len(name) == 0:
            name = f"W{id(obj)}"
        obj.setObjectName(name)
        self._widget_name = name
        return name

    def _get_name(self):
        return self._widget_name

    def cfg_expand(self, horizontal='fixed', vertical='fixed'):
        """WARNING: this call has specific effects dependent on the back
        end. It is not recommended to use it unless you cannot achieve the
        proper layout without it.
        """
        policy_dict = dict(fixed=QtGui.QSizePolicy.Fixed,
                           minimum=QtGui.QSizePolicy.Minimum,
                           maximum=QtGui.QSizePolicy.Maximum,
                           preferred=QtGui.QSizePolicy.Preferred,
                           expanding=QtGui.QSizePolicy.Expanding,
                           minimumexpanding=QtGui.QSizePolicy.MinimumExpanding,
                           ignored=QtGui.QSizePolicy.Ignored)
        h_policy = QtGui.QSizePolicy.Policy(policy_dict[horizontal])
        v_policy = QtGui.QSizePolicy.Policy(policy_dict[vertical])
        self.widget.setSizePolicy(QtGui.QSizePolicy(h_policy, v_policy))

    def set_expanding(self, horizontal=False, vertical=False):
        # a simple version of cfg_expand that is more cross platform
        policy = self.widget.sizePolicy()
        hpolicy = policy.horizontalPolicy()
        vpolicy = policy.verticalPolicy()
        if horizontal:
            hpolicy = QtGui.QSizePolicy.Expanding
        if vertical:
            vpolicy = QtGui.QSizePolicy.Expanding
        self.widget.setSizePolicy(QtGui.QSizePolicy(hpolicy, vpolicy))

    def get_rgb_array(self):
        return QtHelp.get_rgb_array(self.widget)


Widget = WidgetBase

# BASIC WIDGETS


class TextEntry(WidgetBase):
    def __init__(self, text='', editable=True):
        super(TextEntry, self).__init__()

        self.widget = QtHelp.LineEdit()
        self.widget.setText(text)
        self.widget.setReadOnly(not editable)
        self.widget.returnPressed.connect(self._cb_redirect)
        self.widget.keyPressEvent_org = self.widget.keyPressEvent
        self.widget.keyPressEvent = self._key_press_event

        self.history = LineHistory.LineHistory()

        self.enable_callback('activated')

    def _cb_redirect(self, *args):
        self.history.append(self.get_text())
        self.make_callback('activated')

    def _key_press_event(self, event):
        keycode = event.key()
        if keycode in [QtCore.Qt.Key_Up]:
            try:
                self.set_text(self.history.prev())
            except ValueError:
                pass
        elif keycode in [QtCore.Qt.Key_Down]:
            try:
                self.set_text(self.history.next())
            except ValueError:
                pass
        else:
            self.widget.keyPressEvent_org(event)

    def get_text(self):
        return self.widget.text()

    def set_text(self, text):
        self.widget.setText(text)

    def set_editable(self, tf):
        self.widget.setReadOnly(not tf)

    def set_font(self, font, size=10):
        if not isinstance(font, QFont):
            font = self.get_font(font, size)
        self.widget.setFont(font)

    def set_length(self, numchars):
        # this only sets the visible length of the widget
        self.widget.set_visible_length(numchars)


class TextEntrySet(WidgetBase):
    def __init__(self, text='', editable=True):
        super(TextEntrySet, self).__init__()

        self.widget = QtHelp.HBox()
        self.entry = QtHelp.LineEdit()
        self.entry.setText(text)
        self.entry.setReadOnly(not editable)
        layout = self.widget.layout()
        layout.addWidget(self.entry, stretch=1)
        self.btn = QtGui.QPushButton(_tr('Set'))
        self.entry.returnPressed.connect(self._cb_redirect)
        self.btn.clicked.connect(self._cb_redirect)
        layout.addWidget(self.btn, stretch=0)

        self.enable_callback('activated')

    def _cb_redirect(self, *args):
        self.make_callback('activated')

    def get_text(self):
        return self.entry.text()

    def set_text(self, text):
        self.entry.setText(text)

    def set_editable(self, tf):
        self.entry.setReadOnly(not tf)

    def set_font(self, font, size=10):
        if not isinstance(font, QFont):
            font = self.get_font(font, size)
        self.widget.setFont(font)

    def set_length(self, numchars):
        # this only sets the visible length of the entry
        self.entry.set_visible_length(numchars)

    def set_enabled(self, tf):
        super(TextEntrySet, self).set_enabled(tf)
        self.entry.setEnabled(tf)


class TextArea(WidgetBase):
    def __init__(self, wrap=False, editable=False):
        super(TextArea, self).__init__()

        tw = QtGui.QTextEdit()
        #tw = QtHelp.QGrowingTextEdit()
        tw.setReadOnly(not editable)
        if wrap:
            tw.setLineWrapMode(QtGui.QTextEdit.WidgetWidth)
        else:
            tw.setLineWrapMode(QtGui.QTextEdit.NoWrap)
        self.tw = tw
        self.widget = tw

    def append_text(self, text, autoscroll=True):
        # NOTE: QTextEdit.append() would always start a new line
        cursor = QTextCursor(self.tw.document())
        cursor.movePosition(QTextCursor.End)
        cursor.insertText(text, self.tw.currentCharFormat())
        if not autoscroll:
            return

        self.tw.moveCursor(QTextCursor.End)
        self.tw.moveCursor(QTextCursor.StartOfLine)
        self.tw.ensureCursorVisible()

    def get_text(self):
        return self.tw.document().toPlainText()

    def clear(self):
        self.tw.clear()

    def set_text(self, text):
        self.clear()
        self.append_text(text)

    def set_editable(self, tf):
        self.tw.setReadOnly(not tf)

    def set_limit(self, numlines):
        # NOTE: 0 means no limit, as in the other backends
        self.tw.document().setMaximumBlockCount(max(0, numlines))

    def set_font(self, font, size=10):
        if not isinstance(font, QFont):
            font = self.get_font(font, size)
        # NOTE: setCurrentFont() would be lost after clear()
        self.tw.setFont(font)

    def set_wrap(self, kind):
        if isinstance(kind, bool):
            # <-- old API
            kind = 'full' if kind else 'none'

        if kind == 'none':
            self.tw.setLineWrapMode(QtGui.QTextEdit.NoWrap)
        else:
            self.tw.setLineWrapMode(QtGui.QTextEdit.WidgetWidth)
            if kind in ('char', 'full'):
                self.tw.setWordWrapMode(QTextOption.WrapAnywhere)
            elif kind == 'word':
                self.tw.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)

    def set_scroll_pos(self, pos):
        """Scroll vertically to `pos`, from 0.0 (the start) to 1.0 (the
        end)."""
        pos = check_scroll_pos(pos)
        vsb = self.tw.verticalScrollBar()
        vsb.setValue(round(pos * vsb.maximum()))

    def scroll_to_lineno(self, lineno, align='nearest'):
        """Scroll so that line ``lineno`` (0-based) is visible.

        ``align`` says where it should end up: 'nearest' (scroll the least
        amount needed, the default), 'center' or 'top'.
        """
        offset = QtHelp.offset_of_lineno(self.tw, lineno)
        QtHelp.scroll_to_offset(self.tw, offset, align=align)

    def scroll_to_end(self):
        vsb = self.tw.verticalScrollBar()
        vsb.setValue(vsb.maximum())


class TextSource(WidgetBase):
    """Ginga widget wrapping the numbered, tag-aware Qt text editor
    (``QtHelp.QTextSource``), which realizes the toolkit-neutral
    ``ginga.gw.text_model.TextModel``."""

    def __init__(self, wrap=False, editable=False):
        super().__init__()

        self.widget = QtHelp.QTextSource()
        tw = self.widget.get_internal_text_widget()
        tw.setReadOnly(not editable)
        self.widget.set_wrap(wrap)
        self.tw = tw

        for name in ['tooltip', 'changed', 'cursor_moved', 'key-press',
                     'line-clicked']:
            self.enable_callback(name)

        # Relay the inner widget's callbacks out through this wrapper.  The
        # inner widget calls these with itself as the first argument.
        self.widget.add_callback('changed',
                                 lambda w: self.make_callback('changed'))
        self.widget.add_callback('cursor-moved',
                                 lambda w: self.make_callback('cursor_moved'))
        self.widget.add_callback('key-press', self._key_pressed)
        self.widget.add_callback(
            'line-clicked',
            lambda w, lineno: self.make_callback('line-clicked', lineno))

    def _key_pressed(self, w, event):
        # Point the event at this (ginga) widget and relay it.  The return
        # value propagates back to QTextSource.eventFilter: truthy means a
        # page handler consumed the key.
        event.viewer = self
        return self.make_callback('key-press', event)

    def append_text(self, text, autoscroll=True, tags=None):
        end = self.widget.get_ref_end()
        self.widget.insert_text(end, text, tags=tags)
        self.widget.remove_ref(end)
        if autoscroll:
            self.widget.scroll_to_end()

    def get_text(self):
        return self.widget.get_text()

    def get_text_range(self, start_ref, end_ref):
        return self.widget.get_text_range(start_ref, end_ref)

    def can_undo(self):
        return self.widget.can_undo()

    def can_redo(self):
        return self.widget.can_redo()

    def undo(self):
        return self.widget.undo()

    def redo(self):
        return self.widget.redo()

    def clear(self):
        self.widget.clear()

    def set_text(self, text):
        self.widget.set_text(text)

    def set_editable(self, tf):
        self.widget.set_editable(tf)

    def set_limit(self, numlines):
        pass

    def set_font(self, font, size=10):
        if not isinstance(font, QFont):
            font = self.get_font(font, size)
        self.widget.set_font(font)

    def set_wrap(self, kind):
        self.widget.set_wrap(kind)

    def set_scroll_pos(self, pos):
        self.widget.set_scroll_pos(pos)

    def show_line_numbers(self, tf):
        return self.widget.show_line_numbers(tf)

    def enable_line_icons(self, tf):
        self.widget.set_icon_gutter(tf)

    def enable_tooltips(self, tf):
        self.tw.set_tooltip_callback(self._tt_cb if tf else None)

    def _tt_cb(self, event):
        cur = self.tw.cursorForPosition(event.pos())
        pos_in_line = cur.positionInBlock()
        block = cur.block()
        line_no = block.firstLineNumber()
        text = block.text()
        res = []
        self.make_callback('tooltip', res, line_no, pos_in_line, text)
        if len(res) > 0:
            QtGui.QToolTip.showText(event.globalPos(), res[0])
        return True

    def get_modified(self):
        return self.widget.get_modified()

    def get_end_lineno(self):
        return self.widget.get_end_lineno()

    def scroll_to_lineno(self, lineno, align='nearest'):
        return self.widget.scroll_to_lineno(lineno, align=align)

    def scroll_to_end(self):
        return self.widget.scroll_to_end()

    def set_cursor_style(self, style='line', color=None):
        return self.widget.set_cursor_style(style, color=color)

    def get_cursor_style(self):
        return self.widget.get_cursor_style()

    def get_length(self):
        return self.widget.get_length()

    def create_ref(self, offset, gravity='right'):
        return self.widget.create_ref(offset, gravity=gravity)

    def remove_ref(self, ref):
        return self.widget.remove_ref(ref)

    def create_named_ref(self, name, offset, gravity='right'):
        return self.widget.create_named_ref(name, offset, gravity=gravity)

    def get_named_ref(self, name):
        return self.widget.get_named_ref(name)

    def remove_named_ref(self, name):
        return self.widget.remove_named_ref(name)

    def get_ref_start(self):
        return self.widget.get_ref_start()

    def get_ref_end(self):
        return self.widget.get_ref_end()

    def get_ref_bounds(self):
        return self.widget.get_ref_bounds()

    def get_ref_line_start(self, lineno):
        return self.widget.get_ref_line_start(lineno)

    def get_ref_line_end(self, lineno):
        return self.widget.get_ref_line_end(lineno)

    def insert_text(self, ref, text, tags=None):
        return self.widget.insert_text(ref, text, tags=tags)

    def delete_range(self, start_ref, end_ref):
        return self.widget.delete_range(start_ref, end_ref)

    def create_tag(self, name, attrs=None, **kwdargs):
        return self.widget.create_tag(name, attrs=attrs, **kwdargs)

    def remove_tag_def(self, name):
        return self.widget.remove_tag_def(name)

    def has_tag(self, name):
        return self.widget.has_tag(name)

    def apply_tag(self, name, start_ref, end_ref):
        return self.widget.apply_tag(name, start_ref, end_ref)

    def begin_batch(self):
        return self.widget.begin_batch()

    def end_batch(self):
        return self.widget.end_batch()

    def batch_update(self):
        """Context manager: coalesce tag/format changes into one repaint."""
        return self.widget.batch_update()

    def remove_tag(self, name, start_ref, end_ref):
        return self.widget.remove_tag(name, start_ref, end_ref)

    def get_tags_at(self, ref):
        return self.widget.get_tags_at(ref)

    def get_tags_range(self, start_ref, end_ref):
        return self.widget.get_tags_range(start_ref, end_ref)

    def get_tag_region(self, name):
        return self.widget.get_tag_region(name)

    def get_tag_regions(self, name):
        return self.widget.get_tag_regions(name)

    def get_cursor(self):
        return self.widget.get_cursor()

    def set_cursor(self, ref):
        return self.widget.set_cursor(ref)

    def has_selection(self):
        return self.widget.has_selection()

    def get_selection_range(self):
        return self.widget.get_selection_range()

    def get_selection_bounds(self):
        return self.widget.get_selection_bounds()

    def set_selection_range(self, start_ref, end_ref):
        return self.widget.set_selection_range(start_ref, end_ref)

    def find(self, query, start=None, case_insensitive=False):
        return self.widget.find(query, start=start,
                                case_insensitive=case_insensitive)

    def find_all(self, query, start=None, case_insensitive=False):
        return self.widget.find_all(query, start=start,
                                    case_insensitive=case_insensitive)

    def replace(self, query, replacement, all=False, start=None,
                case_insensitive=False):
        return self.widget.replace(query, replacement, all=all, start=start,
                                   case_insensitive=case_insensitive)

    def set_icon(self, ref, image):
        return self.widget.set_icon(ref, image)

    def set_icon_gutter(self, tf, pad_px=24):
        return self.widget.set_icon_gutter(tf, pad_px=pad_px)

    def clear_icons(self):
        return self.widget.clear_icons()

    def scroll_to_ref(self, ref, align='nearest'):
        return self.widget.scroll_to_ref(ref, align=align)


class Label(WidgetBase):
    def __init__(self, text='', halign='left', style='normal', menu=None):
        super(Label, self).__init__()

        lbl = QtGui.QLabel(text)
        if halign == 'left':
            lbl.setAlignment(QtCore.Qt.AlignLeft)
        elif halign == 'center':
            lbl.setAlignment(QtCore.Qt.AlignHCenter)
        elif halign == 'right':
            lbl.setAlignment(QtCore.Qt.AlignRight)

        self.widget = lbl
        self._set_name(self.widget)
        lbl.mousePressEvent = self._cb_redirect
        lbl.mouseReleaseEvent = self._cb_redirect2

        if style == 'clickable':
            lbl.setSizePolicy(QtGui.QSizePolicy.Minimum,
                              QtGui.QSizePolicy.Minimum)
            lbl.setFrameStyle(QtGui.QFrame.Box | QtGui.QFrame.Raised)

        if menu is not None:
            lbl.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
            menu_w = menu.get_widget()

            def on_context_menu(point):
                if hasattr(menu_w, 'exec_'):
                    # PySide2
                    menu_w.exec_(lbl.mapToGlobal(point))
                else:
                    menu_w.exec(lbl.mapToGlobal(point))

            lbl.customContextMenuRequested.connect(on_context_menu)

        # Enable highlighting for copying
        # lbl.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)

        for name in ['activated', 'released']:
            self.enable_callback(name)

    def _cb_redirect(self, event):
        buttons = event.buttons()
        if buttons & QtCore.Qt.LeftButton:
            self.make_callback('activated')

    def _cb_redirect2(self, event):
        # NOTE: buttons() has only those that are still down
        if event.button() == QtCore.Qt.LeftButton:
            self.make_callback('released')

    def get_text(self):
        return self.widget.text()

    def set_text(self, text):
        self.widget.setText(text)

    def set_font(self, font, size=10):
        if not isinstance(font, QFont):
            font = self.get_font(font, size)
        self.widget.setFont(font)

    def set_color(self, bg=None, fg=None):
        content = ""
        if bg is not None:
            bg_tup = colors.resolve_color(bg)
            bg_hex = colors.get_hex(bg_tup)
            content = f"background-color: {bg_hex};"
        if fg is not None:
            fg_tup = colors.resolve_color(fg)
            fg_hex = colors.get_hex(fg_tup)
            content = f"{content} color: {fg_hex};"
        if len(content) > 0:
            myname = self._get_name()
            self.widget.setStyleSheet(
                "#%s { %s }" % (myname, content))

    def set_halign(self, align):
        align = align.lower()
        # Mask the horizontal-alignment bits out of the current
        # value and OR in the new flag, so the existing vertical
        # bits (set via ``set_valign``) survive.
        cur = self.widget.alignment() & ~QtCore.Qt.AlignHorizontal_Mask
        if align == 'left':
            cur |= QtCore.Qt.AlignLeft
        elif align == 'center':
            cur |= QtCore.Qt.AlignHCenter
        elif align == 'right':
            cur |= QtCore.Qt.AlignRight
        else:
            raise ValueError(f"Don't understand alignment '{align}'")
        self.widget.setAlignment(cur)

    def set_valign(self, align):
        align = align.lower()
        cur = self.widget.alignment() & ~QtCore.Qt.AlignVertical_Mask
        if align == 'top':
            cur |= QtCore.Qt.AlignTop
        elif align == 'center':
            cur |= QtCore.Qt.AlignVCenter
        elif align == 'bottom':
            cur |= QtCore.Qt.AlignBottom
        else:
            raise ValueError(f"Don't understand alignment '{align}'")
        self.widget.setAlignment(cur)


class HSeparator(WidgetBase):
    """A thin horizontal rule (like an HTML <hr>)."""
    def __init__(self):
        super().__init__()
        self.widget = QtGui.QFrame()
        self.widget.setFrameShape(QtGui.QFrame.HLine)
        self.widget.setFrameShadow(QtGui.QFrame.Sunken)
        self._set_name(self.widget)


class VSeparator(WidgetBase):
    """A thin vertical rule."""
    def __init__(self):
        super().__init__()
        self.widget = QtGui.QFrame()
        self.widget.setFrameShape(QtGui.QFrame.VLine)
        self.widget.setFrameShadow(QtGui.QFrame.Sunken)
        self._set_name(self.widget)


class Button(WidgetBase):

    # Class-level default hover colors.  A button snapshots these at
    # construction, so bracketing a region of UI construction with
    # ``set_hover_color(bg, fg)`` ... ``set_hover_color(None, None)`` gives
    # just those buttons a hover highlight.  See set_hover_color().
    _hover_bg = None
    _hover_fg = None

    def __init__(self, text=None, iconpath=None, iconsize=None):
        super(Button, self).__init__()

        self.widget = QtGui.QPushButton()

        if iconpath is not None:
            self.set_icon(iconpath, iconsize=iconsize)

        if text is not None:
            self.widget.setText(text)

        self.widget.clicked.connect(self._cb_redirect)
        self._set_name(self.widget)

        # base color (set via set_color) and hover color (snapshotted from
        # the class-level default in effect when this button was created)
        self._bg = None
        self._fg = None
        self._hover_bg = Button._hover_bg
        self._hover_fg = Button._hover_fg

        self.enable_callback('activated')

        self._apply_style()

    @classmethod
    def set_hover_color(cls, bg=None, fg=None):
        """Set the default hover background/foreground for buttons created
        *after* this call; pass ``(None, None)`` to clear it.

        Because each button snapshots the value in effect when it is
        constructed, you can bracket the creation of a group of buttons to
        give just those buttons a hover highlight::

            Button.set_hover_color('forestgreen', 'yellow')
            ...create the buttons that should highlight...
            Button.set_hover_color(None, None)
        """
        cls._hover_bg = bg
        cls._hover_fg = fg

    def set_text(self, text):
        self.widget.setText(text)

    def get_text(self):
        return self.widget.text()

    def set_icon(self, iconpath, iconsize=None):
        wd, ht = 24, 24
        if iconsize is not None:
            wd, ht = iconsize
        iconw = QtHelp.get_icon(iconpath, size=(wd, ht))
        self.widget.setIcon(iconw)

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
        return ("qlineargradient(x1:0, y1:0, x2:0, y2:1, "
                "stop:0 {}, stop:1 {})".format(top, bot))

    def _style_rule(self, selector, bg, fg):
        # background/foreground only (no border or padding) so the styling
        # never changes the button's geometry (no jitter between the normal
        # and :hover states).
        parts = []
        if bg is not None:
            parts.append("background: {};".format(self._shaded_bg(bg)))
        if fg is not None:
            parts.append("color: {};".format(
                colors.get_hex(colors.resolve_color(fg))))
        if len(parts) == 0:
            return None
        return "%s { %s }" % (selector, " ".join(parts))

    def _apply_style(self):
        name = self._get_name()
        rules = []
        base = self._style_rule("#%s" % name, self._bg, self._fg)
        if base is not None:
            rules.append(base)
        hover = self._style_rule("#%s:hover" % name,
                                 self._hover_bg, self._hover_fg)
        if hover is not None:
            rules.append(hover)
        self.widget.setStyleSheet("\n".join(rules))

    def _cb_redirect(self, *args):
        self.make_callback('activated')


class ComboBox(WidgetBase):
    def __init__(self, editable=False):
        super(ComboBox, self).__init__()

        self.widget = QtHelp.ComboBox()
        self.widget.setSizeAdjustPolicy(QtGui.QComboBox.AdjustToContents)
        self.widget.setEditable(editable)
        self.widget.activated.connect(self._cb_redirect)

        self.enable_callback('activated')

    def _cb_redirect(self, *args):
        idx = self.widget.currentIndex()
        self.make_callback('activated', idx)

    def insert_alpha(self, text):
        index = 0
        while True:
            itemText = self.widget.itemText(index)
            if len(itemText) == 0:
                break
            if itemText > text:
                self.widget.insertItem(index, text)
                return
            index += 1
        self.widget.addItem(text)

    def delete_alpha(self, text):
        index = self.widget.findText(text)
        self.widget.removeItem(index)

    def get_alpha(self, idx):
        return self.widget.itemText(idx)

    def clear(self):
        self.widget.clear()

    def set_text(self, text):
        self.widget.blockSignals(True)
        index = self.widget.findText(text)
        if index >= 0:
            self.set_index(index)
        else:
            self.widget.setEditText(text)
        self.widget.blockSignals(False)

    # to be deprecated someday
    show_text = set_text

    def get_text(self):
        # NOTE: use currentText() rather than the item at the current index
        # so that, for an editable combo box, we return what the user has
        # typed into the entry even if they have not pressed ENTER (which
        # would leave the current index -- and thus the item text -- stale).
        # For a non-editable combo box this still returns the selected item.
        return self.widget.currentText()

    def append_text(self, text):
        self.widget.addItem(text)

    def set_dropdown_limit(self, numitems):
        """Show at most `numitems` items at a time in the drop-down list,
        which scrolls to show the rest (0: no limit)."""
        # most styles show the list as a menu of all the items, ignoring
        # maxVisibleItems; this makes it a scrolling list
        self.widget.setStyleSheet("QComboBox { combobox-popup: %d; }" % (
            0 if numitems > 0 else 1))
        self.widget.setMaxVisibleItems(numitems if numitems > 0 else 10)

    def set_index(self, index):
        self.widget.blockSignals(True)
        self.widget.setCurrentIndex(index)
        self.widget.blockSignals(False)

    def get_index(self):
        # Return the index of the item matching the current text, or -1 if
        # the text is not one of the offerings (e.g. a new value typed into
        # an editable combo but not yet committed with ENTER).  The native
        # currentIndex() would instead return the stale last selection.
        return self.widget.findText(self.get_text())


class SpinBox(WidgetBase):
    def __init__(self, dtype=int):
        super(SpinBox, self).__init__()

        if dtype is float:
            w = QtGui.QDoubleSpinBox()
        else:
            w = QtGui.QSpinBox()
        w.valueChanged.connect(self._cb_redirect)
        # should values wrap around
        w.setWrapping(False)
        self.widget = w

        self.enable_callback('value-changed')

    def _cb_redirect(self, val):
        self.make_callback('value-changed', val)

    def get_value(self):
        return self.widget.value()

    def set_value(self, val):
        self.widget.blockSignals(True)
        self.widget.setValue(val)
        self.widget.blockSignals(False)

    def set_decimals(self, num):
        if hasattr(self.widget, 'setDecimals'):
            # only for QDoubleSpinBox
            self.widget.setDecimals(num)

    def set_limits(self, minval, maxval, incr_value=1):
        # NOTE: this changes a value that is outside of the limits; as with
        # set_value(), only the user makes the callback
        self.widget.blockSignals(True)
        self.widget.setRange(minval, maxval)
        self.widget.setSingleStep(incr_value)
        self.widget.blockSignals(False)


class Slider(WidgetBase):
    """A slider to choose a number between two limits.

    Parameters
    ----------
    orientation : str
        'horizontal' or 'vertical'
    dtype : type
        `int` or `float`: the type of the values
    track : bool
        If `True` the callback is made while the user drags the slider,
        otherwise when the user lets go of it
    """
    def __init__(self, orientation='horizontal', dtype=int, track=False):
        super(Slider, self).__init__()

        self.dtype = dtype
        # NOTE: a QSlider has only integers: for float values, it has the
        # number of steps from the minimum
        self._minval, self._maxval, self._incr = 0.0, 99.0, 1.0
        # the exact value, which can be between two steps if it was set by
        # the program
        self._value = 0.0

        if orientation == 'horizontal':
            w = QtGui.QSlider(QtCore.Qt.Horizontal)
            w.setTickPosition(QtGui.QSlider.TicksBelow)
        else:
            w = QtGui.QSlider(QtCore.Qt.Vertical)
            w.setTickPosition(QtGui.QSlider.TicksRight)
        # w.setTickPosition(QtGui.QSlider.NoTicks)
        # this controls whether the callbacks are made *as the user
        # moves the slider* or afterwards
        w.setTracking(track)
        self.widget = w
        w.valueChanged.connect(self._cb_redirect)

        self.enable_callback('value-changed')

    def _cb_redirect(self, val):
        if self.dtype is float:
            val = min(self._minval + val * self._incr, self._maxval)
            # (no 0.30000000000000004)
            self._value = val = round(val, slider_digits(self._incr))
        self.make_callback('value-changed', val)

    def _set_float(self, val):
        # NOTE: signals should be blocked
        self._value = min(max(float(val), self._minval), self._maxval)
        self.widget.setValue(round((self._value - self._minval) / self._incr))

    def get_value(self):
        if self.dtype is float:
            return self._value
        return self.widget.value()

    def set_value(self, val):
        self.widget.blockSignals(True)
        if self.dtype is float:
            self._set_float(val)
        else:
            self.widget.setValue(val)
        self.widget.blockSignals(False)

    def set_tracking(self, tf):
        self.widget.setTracking(tf)

    def set_limits(self, minval, maxval, incr_value=1):
        # NOTE: this changes a value that is outside of the limits; as with
        # set_value(), only the user makes the callback
        self.widget.blockSignals(True)
        if self.dtype is float:
            self._minval, self._maxval = float(minval), float(maxval)
            self._incr = float(incr_value)
            # (the last step can be a shorter one)
            num_steps = (self._maxval - self._minval) / self._incr
            self.widget.setRange(0, math.ceil(round(num_steps, 6)))
            self.widget.setSingleStep(1)
            self._set_float(self._value)
        else:
            self.widget.setRange(minval, maxval)
            self.widget.setSingleStep(incr_value)
        self.widget.blockSignals(False)


class Dial(WidgetBase):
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

    def __init__(self, dtype=float, wrap=False, track=False,
                 dial_value_pos='knob', marks=None, marks_only=False):
        super(Dial, self).__init__()

        self.dtype = dtype
        self.min_val = dtype(0)
        self.max_val = dtype(100)
        self.inc_val = dtype(1)
        # the value that was set, until the user changes it: it may be
        # between two steps
        self._set_val = self.min_val

        self._marks_only = marks_only
        self._has_limits = False
        # the marks to go to, if `marks_only`
        self._stops = []

        # NOTE: the integer value of the QDial is a number of steps, or the
        # index of a mark
        w = QtHelp.LabeledDial()
        w.format_value = self._format_value
        w.setWrapping(wrap)
        w.setNotchesVisible(True)
        w.set_value_pos(dial_value_pos)
        # this controls whether the callbacks are made *as the user
        # moves the slider* or afterwards
        w.setTracking(track)
        self.widget = w
        self._marks = []
        self._set_limits(self.min_val, self.max_val, self.inc_val)
        self.set_marks(marks)
        w.valueChanged.connect(self._cb_redirect)

        self.enable_callback('value-changed')

    def _cb_redirect(self, steps):
        self._set_val = None
        self.make_callback('value-changed', self.get_value())

    def _steps_to_value(self, steps):
        if len(self._stops) > 0:
            # (after the last one comes the first one again, with wrapping)
            return self.dtype(self._stops[steps % len(self._stops)][0])
        if steps >= self.widget.maximum():
            # (needn't be a number of steps from the smallest value)
            val = self.max_val
        else:
            # without the error of calculating with e.g. 0.1
            val = float("%.15g" % (self.min_val + steps * self._step))
        return self.dtype(val)

    def _format_value(self):
        # (while dragging, the position is ahead of the value)
        steps = self.widget.sliderPosition()
        if steps == self.widget.value():
            val = self.get_value()
        else:
            val = self._steps_to_value(steps)
        for mark, label in self._stops:
            if self.dtype(mark) == val:
                return label
        return format_by_step(val, self.min_val, self._step)

    def get_value(self):
        if self._set_val is not None:
            return self.dtype(self._set_val)
        return self._steps_to_value(self.widget.value())

    def set_value(self, val):
        if val < self.min_val or val > self.max_val:
            raise ValueError("Value '{}' is out of range".format(val))
        w = self.widget
        if len(self._stops) > 0:
            values = [mark for mark, _ in self._stops]
            if val not in values:
                raise ValueError("Value '{}' is not one of the marks".format(val))
            self._show_steps(values.index(val), val)
            return
        steps = (w.maximum() if val == self.max_val else
                 int(round((val - self.min_val) / self._step)))
        self._show_steps(steps, val)

    def _show_steps(self, steps, val):
        w = self.widget
        w.blockSignals(True)
        w.setValue(steps)
        w.blockSignals(False)
        self._set_val = val
        w.update()

    def set_tracking(self, tf):
        self.widget.setTracking(tf)

    def set_limits(self, minval, maxval, incr_value=1):
        self._has_limits = True
        self._set_limits(minval, maxval, incr_value)

    def _set_limits(self, minval, maxval, incr_value):
        # NOTE: keeps the value, if it is within the limits
        val = min(max(self.get_value(), minval), maxval)
        self.min_val = minval
        self.max_val = maxval
        self.inc_val = incr_value

        marks = [tup for tup in self._marks if minval <= tup[0] <= maxval]
        self._stops = sorted(marks) if self._marks_only else []

        rng = maxval - minval
        # (no more steps than a QDial can have)
        self._step = max(incr_value, rng / 1e9) if incr_value > 0 else rng / 1e4
        num = max(int(math.ceil(rng / self._step - 1e-6)), 1) if rng > 0 else 1
        w = self.widget
        if len(self._stops) > 0:
            values = [mark for mark, _ in self._stops]
            val = values[nearest_mark(values, val)]
            num = len(values) - (0 if w.wrapping() else 1)
        w.blockSignals(True)
        w.setRange(0, num)
        w.blockSignals(False)
        w.set_marks([((mark - minval) / (rng or 1), label)
                     for mark, label in marks], marks_only=self._marks_only)
        self.set_value(val)

    def set_font(self, font, size=10):
        """Set the font of the value and the marks.  They get larger than
        `size` if the dial is large."""
        if not isinstance(font, QFont):
            font = self.get_font(font, size)
        self.widget.setFont(font)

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
        self._marks = parse_marks(marks)
        lo, hi = self.min_val, self.max_val
        if self._marks_only and len(self._marks) > 0 and not self._has_limits:
            lo, hi = limits_for_marks(self._marks, self.widget.wrapping())
        self._set_limits(lo, hi, self.inc_val)


class ScrollBar(WidgetBase):
    def __init__(self, orientation='horizontal'):
        super(ScrollBar, self).__init__()

        if orientation == 'horizontal':
            self.widget = QtGui.QScrollBar(QtCore.Qt.Horizontal)
        else:
            self.widget = QtGui.QScrollBar(QtCore.Qt.Vertical)
        # NOTE: the default maximum is 99
        self.widget.setRange(0, 100)
        self.widget.valueChanged.connect(self._cb_redirect)

        self.enable_callback('activated')

    def set_value(self, value):
        int_val = int(round(value * 100.0))
        self.widget.blockSignals(True)
        try:
            self.widget.setValue(int_val)
        finally:
            self.widget.blockSignals(False)

    def get_value(self):
        return self.widget.value() / 100.0

    def _cb_redirect(self):
        val = self.widget.value() / 100.0
        self.make_callback('activated', val)


class CheckBox(WidgetBase):
    def __init__(self, text=''):
        super(CheckBox, self).__init__()

        self.widget = QtGui.QCheckBox(text)
        self.widget.stateChanged.connect(self._cb_redirect)

        self.enable_callback('activated')

    def _cb_redirect(self, *args):
        val = self.get_state()
        self.make_callback('activated', val)

    def set_state(self, tf):
        self.widget.blockSignals(True)
        self.widget.setChecked(tf)
        self.widget.blockSignals(False)

    def get_state(self):
        val = self.widget.checkState()
        # returns 0 (unchecked) or 2 (checked)
        return (val == QtCore.Qt.CheckState.Checked)


class ToggleButton(WidgetBase):
    def __init__(self, text=''):
        super(ToggleButton, self).__init__()

        self.widget = QtGui.QPushButton(text)
        self.widget.setCheckable(True)
        self.widget.clicked.connect(self._cb_redirect)

        self.enable_callback('activated')

    def _cb_redirect(self, val):
        self.make_callback('activated', val)

    def set_state(self, tf):
        self.widget.blockSignals(True)
        self.widget.setChecked(tf)
        self.widget.blockSignals(False)

    def get_state(self):
        return self.widget.isChecked()


class RadioButton(WidgetBase):
    def __init__(self, text='', group=None):
        super(RadioButton, self).__init__()

        self.widget = QtGui.QRadioButton(text)
        # Qt only makes radio buttons mutually exclusive when they share a
        # parent widget (the default ``autoExclusive`` behavior).  To honor
        # the ``group`` kwarg regardless of which container each button lives
        # in, grouped buttons are placed in a shared QButtonGroup, and their
        # parent-based auto-exclusivity is turned off so the explicit group
        # is the sole authority (and doesn't bleed into other radios that
        # happen to share a container).
        self.group = None
        if group is not None:
            if group.group is None:
                group.group = QtGui.QButtonGroup()
                group.group.addButton(group.widget)
                group.widget.setAutoExclusive(False)
            self.group = group.group
            self.group.addButton(self.widget)
            self.widget.setAutoExclusive(False)

        self.widget.toggled.connect(self._cb_redirect)

        self.enable_callback('activated')

    def _cb_redirect(self, val):
        self.make_callback('activated', val)

    def set_state(self, tf):
        if self.widget.isChecked() == tf:
            return
        # toggled only fires when the value is toggled; this may change
        # another button of the group, too
        buttons = [self.widget]
        if self.group is not None:
            buttons = self.group.buttons()
        for button in buttons:
            button.blockSignals(True)
        if not tf and self.group is not None:
            # can't directly uncheck the checked button of an exclusive
            # QButtonGroup; drop exclusivity, uncheck, then restore
            self.group.setExclusive(False)
            self.widget.setChecked(False)
            self.group.setExclusive(True)
        elif not tf and self.widget.autoExclusive():
            # Qt won't let us uncheck the currently-checked radio in
            # an autoExclusive group; flip the flag, uncheck, then
            # restore.  Matches what gtk's set_active(False) does
            # natively and what cross-backend callers expect.
            self.widget.setAutoExclusive(False)
            self.widget.setChecked(False)
            self.widget.setAutoExclusive(True)
        else:
            self.widget.setChecked(tf)
        for button in buttons:
            button.blockSignals(False)

    def get_state(self):
        return self.widget.isChecked()


class Image(WidgetBase):

    @classmethod
    def get_native_image_from_file(cls, iconpath, size=None, adjust_width=True):
        return QtHelp.get_image(iconpath, size=size,
                                adjust_width=adjust_width)

    def __init__(self, native_image=None, style='normal', menu=None):
        super(Image, self).__init__()

        lbl = QtGui.QLabel()
        self.widget = lbl
        # holds a QMovie while displaying an animated image, so it is not
        # garbage-collected (which would stop the animation)
        self._movie = None
        if native_image is not None:
            self._set_image(native_image)

        lbl.mousePressEvent = self._cb_redirect

        if style == 'clickable':
            lbl.setSizePolicy(QtGui.QSizePolicy.Minimum,
                              QtGui.QSizePolicy.Minimum)
            # lbl.setFrameStyle(QtGui.QFrame.Box | QtGui.QFrame.Raised)

        if menu is not None:
            lbl.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
            menu_w = menu.get_widget()

            def on_context_menu(point):
                if hasattr(menu_w, 'exec_'):
                    # PySide2
                    menu_w.exec_(lbl.mapToGlobal(point))
                else:
                    menu_w.exec(lbl.mapToGlobal(point))

            lbl.customContextMenuRequested.connect(on_context_menu)

        self.enable_callback('activated')

    def _cb_redirect(self, event):
        buttons = event.buttons()
        if buttons & QtCore.Qt.LeftButton:
            self.make_callback('activated')

    def _set_image(self, native_image):
        # native_image may be a QMovie (animated) or a QImage (static)
        if isinstance(native_image, QMovie):
            self._movie = native_image
            self.widget.setMovie(native_image)
            native_image.start()
            return
        self._movie = None
        pixmap = QPixmap.fromImage(native_image)
        self.widget.setPixmap(pixmap)

    def load_file(self, img_path, format=None):
        # Use a QMovie for multi-frame (animated) images so they animate;
        # fall back to a static pixmap otherwise.
        movie = QMovie(img_path)
        if movie.isValid() and movie.frameCount() > 1:
            self._movie = movie
            self.widget.setMovie(movie)
            movie.start()
            return
        self._movie = None
        pixmap = QPixmap()
        pixmap.load(img_path, format=format)
        self.widget.setPixmap(pixmap)


class ProgressBar(WidgetBase):
    def __init__(self):
        super(ProgressBar, self).__init__()

        w = QtGui.QProgressBar()
        w.setRange(0, 100)
        w.setTextVisible(True)
        self.widget = w

    def set_value(self, pct):
        self.widget.setValue(int(pct * 100.0))


class StatusBar(WidgetBase):
    def __init__(self):
        super(StatusBar, self).__init__()

        sbar = QtGui.QStatusBar()
        sbar.setSizeGripEnabled(True)
        self.widget = sbar

    def clear_message(self):
        self.widget.showMessage('', 0)

    def set_message(self, msg_str, duration=10.0):
        # remove message in about `duration` seconds
        self.widget.showMessage(msg_str, int(duration * 1000))


def _coerce_bool(s):
    """Best-effort string → bool conversion for sort keys."""
    if isinstance(s, bool):
        return s
    if isinstance(s, (int, float)):
        return bool(s)
    if isinstance(s, str):
        return s.strip().lower() in ('1', 'true', 't', 'yes', 'y',
                                     'on', '✓')
    return bool(s)


class TreeWidgetItem(QtGui.QTreeWidgetItem):
    """``QTreeWidgetItem`` subclass with type-aware sort comparison.

    Looks up the column's declared type on the parent ``QTreeWidget``
    (set by :meth:`TreeView.setup_table` as ``_datatypes``) and
    compares accordingly.  Mirrors the pgw TreeView's type-aware
    sort behaviour so a column of integers sorts numerically,
    a column of booleans by truth value, and so on.  Falls back to
    case-insensitive string comparison for unknown types.
    """
    def __init__(self, *args, **kwargs):
        QtGui.QTreeWidgetItem.__init__(self, *args, **kwargs)

    def __lt__(self, other):
        tv = self.treeWidget()
        col = tv.sortColumn()
        dtype = getattr(tv, '_datatypes', None)
        kind = dtype[col] if dtype and 0 <= col < len(dtype) else 'str'

        a, b = self.text(col), other.text(col)

        # Empty strings always sort last (consistent both ways) so
        # missing values don't muddle the order.
        if a == '' and b != '':
            return False
        if b == '' and a != '':
            return True

        if kind in ('int', 'integer'):
            try:
                return int(a) < int(b)
            except (ValueError, TypeError):
                pass  # fall through to string compare
        elif kind in ('float', 'number'):
            try:
                return float(a) < float(b)
            except (ValueError, TypeError):
                pass
        elif kind in ('bool', 'boolean'):
            return _coerce_bool(a) < _coerce_bool(b)
        elif kind == 'check':
            return self.checkState(col) < other.checkState(col)
        # 'str', 'icon', 'widget', or unknown — try numeric first
        # (preserves the old TreeView heuristic where un-typed
        # numeric strings sort numerically), then fall back to
        # case-insensitive string compare.
        try:
            return float(a) < float(b)
        except (ValueError, TypeError):
            return a.lower() < b.lower()


def _build_cell_widget(col, value, on_changed=None, on_action=None):
    """Create the control for a ``widget`` column's cell.

    Shared by the TreeView and TableView so the two can't diverge on
    what a ``checkbox`` / ``combobox`` / ``progress`` / ``button``
    column looks like.  ``on_changed`` is called when the user alters a
    value-bearing control; ``on_action`` when a button is clicked.
    """
    wtype = col['widget']
    if wtype == 'checkbox':
        w = QtGui.QCheckBox()
        w.setChecked(bool(value))
        w.setStyleSheet('background: transparent;')
        if on_changed is not None:
            w.stateChanged.connect(lambda _state: on_changed())
        return w
    if wtype == 'combobox':
        w = QtGui.QComboBox()
        choices = col.get('choices') or []
        w.addItems([str(c) for c in choices])
        text = '' if value is None else str(value)
        pos = w.findText(text)
        w.setCurrentIndex(max(pos, 0))
        if on_changed is not None:
            w.currentIndexChanged.connect(lambda _i: on_changed())
        return w
    if wtype == 'progress':
        w = QtGui.QProgressBar()
        lo = col.get('min', 0) or 0
        hi = col.get('max', 100) if col.get('max') is not None else 100
        w.setRange(int(lo), int(hi))
        try:
            w.setValue(int(value) if value is not None else int(lo))
        except (TypeError, ValueError):
            w.setValue(int(lo))
        return w
    if wtype == 'button':
        # NOTE: an empty value falls back to the column's own text, as
        # the gtk backends do -- a row that carries no value for a
        # button column would otherwise render a blank button
        label = col.get('text') or ''
        if value not in (None, ''):
            label = str(value)
        w = QtGui.QPushButton(label)
        if on_action is not None:
            w.clicked.connect(lambda _checked=False: on_action())
        return w
    raise WidgetError(f"unknown cell widget type: {wtype!r}")


def _read_cell_widget(col, w):
    """The current value of a cell control built by _build_cell_widget."""
    wtype = col['widget']
    if wtype == 'checkbox':
        return bool(w.isChecked())
    if wtype == 'combobox':
        return w.currentText()
    if wtype == 'progress':
        return int(w.value())
    if wtype == 'button':
        # No persistent value -- the label, so a round-trip through
        # get_row() preserves it.
        return w.text()
    return None


def _normalize_column(col, index):
    """Normalise a TreeView column descriptor (see treehelper)."""
    return treehelper.normalize_column(col, index)


class _TreeItemDelegate(QtGui.QStyledItemDelegate):
    """Gives the TreeView per-column editing, which plain item flags
    can't express -- ``ItemIsEditable`` is per item, so without this a
    row is editable in every column or none.

    Refusing to create an editor is what makes a column read-only, and
    it is also where an interior row's blank filler cells are refused:
    only a column the node actually supplied can be edited.
    """

    def __init__(self, tree, parent=None):
        super(_TreeItemDelegate, self).__init__(parent)
        self._tree = tree

    def createEditor(self, parent, option, index):
        tree = self._tree
        col = index.column()
        if col not in tree._col_editable:
            return None
        item = tree.widget.itemFromIndex(index)
        if item is not None and not tree._cell_is_supplied(item, col):
            # a blank filler cell on an interior row, not real content
            return None
        if tree.widget.itemWidget(item, col) is not None:
            # a live control already occupies the cell
            return None
        if col in tree._col_widgets:
            # served by a live control in the cell
            return None
        return super(_TreeItemDelegate, self).createEditor(
            parent, option, index)

    def setEditorData(self, editor, index):
        if isinstance(editor, QtGui.QComboBox):
            value = index.data(QtCore.Qt.DisplayRole)
            pos = editor.findText('' if value is None else str(value))
            editor.setCurrentIndex(max(pos, 0))
            return
        super(_TreeItemDelegate, self).setEditorData(editor, index)

    def setModelData(self, editor, model, index):
        tree = self._tree
        item = tree.widget.itemFromIndex(index)
        col = index.column()
        old_value = item.text(col) if item is not None else None

        if isinstance(editor, QtGui.QComboBox):
            new_value = editor.currentText()
            if item is not None:
                item.setText(col, new_value)
        else:
            super(_TreeItemDelegate, self).setModelData(editor, model, index)
            new_value = item.text(col) if item is not None else None

        if item is not None and new_value != old_value:
            tree._fire_cell_edited(item, col, old_value, new_value)


class TreeView(WidgetBase):
    def __init__(self, auto_expand=False, sortable=False,
                 selection='single', use_alt_row_color=False,
                 dragable=False):
        super(TreeView, self).__init__()

        self.auto_expand = auto_expand
        self.sortable = sortable
        self.dragable = dragable
        self.selection = selection
        self.levels = 1
        self.leaf_key = None
        self.leaf_idx = 0
        self.columns = []
        self.datakeys = []
        self.datatypes = []
        # shadow index
        self.shadow = {}
        # Per-cell / row / column / table colour overrides, matching the
        # pg backend's API.  Kept as maps (rather than only painted onto
        # the items) so they can be re-applied to rows added later, and
        # so the cascade cell > row > column > table can be resolved per
        # channel -- a row-level fg composes with a column-level bg.
        # Per-column editing / widget-cell configuration, filled in by
        # setup_table from the column descriptors.
        self.col_specs = []
        self._col_editable = set()
        self._col_widgets = {}      # col index -> column spec
        self._cell_widgets = {}     # (id(item), col_key) -> control
        self._delegate = None
        # The active sort, as (column index, ascending), or None.  Qt's
        # own click-to-sort is switched off -- see
        # _header_section_clicked -- so this is where it lives, and
        # _apply_sort() is what puts it back after rows are added.
        self._sort_col = None
        self._sort_ascending = True
        self._cell_styles = {}      # (path, col_key) -> dict(fg, bg, bold)
        self._row_styles = {}       # path -> dict(fg, bg, bold)
        self._column_styles = {}    # col_key -> dict(fg, bg, bold)
        self._table_style = None    # dict(fg, bg, bold) or None
        # native backend font (QFont).  Aliases like "fixed" are resolved
        # to a loadable shipped font by QtHelp/font_asst, so the font is
        # applied via setFont() rather than a CSS font-family that Qt's
        # stylesheet engine can't resolve.
        self.font = self.get_font('sans', 10)
        self.fontsize = 10.0
        self.cell_pad_px = 0
        # separate vertical (row) / horizontal (column) cell padding
        self.row_pad_px = 0
        self.col_pad_px = 0
        self.editable = False

        tv = QtGui.QTreeWidget()
        self.widget = tv
        self.__apply_font()
        tv.setSelectionBehavior(QtGui.QAbstractItemView.SelectRows)
        if selection == 'multiple':
            tv.setSelectionMode(QtGui.QAbstractItemView.ExtendedSelection)
        tv.setAlternatingRowColors(use_alt_row_color)
        tv.itemDoubleClicked.connect(self._cb_redirect)
        tv.itemSelectionChanged.connect(self._selection_cb)
        tv.itemExpanded.connect(self._item_expanded_cb)
        tv.itemCollapsed.connect(self._item_collapsed_cb)
        tv.itemChanged.connect(self._item_changed_cb)
        # Fires when the user clicks a header section.  Qt's own
        # click-to-sort is off (setSortingEnabled stays False) so that a
        # column can opt out of sorting, which QHeaderView has no way to
        # express: its clickability is a property of the whole header.
        # TreeViewItem.__lt__ still does the type-aware comparison; what
        # changes is only who decides to sort.
        tv.header().sectionClicked.connect(self._header_section_clicked)
        if self.dragable:
            tv.setDragEnabled(True)
            tv.startDrag = self._start_drag

        for cbname in ('selected', 'activated', 'drag-start', 'expanded',
                       'collapsed', 'sorted', 'cell_edited',
                       'cell_action'):
            self.enable_callback(cbname)

    def setup_table(self, columns, levels, leaf_key):
        self.clear()

        self.columns = columns
        self.levels = levels
        self.leaf_key = leaf_key
        treeview = self.widget
        treeview.setColumnCount(len(columns))
        # Never Qt's own sorting; see _header_section_clicked.  The
        # header still looks and toggles the same, because clickable
        # sections and the indicator are what setSortingEnabled would
        # have turned on.
        treeview.setSortingEnabled(False)
        header = treeview.header()
        header.setSectionsClickable(self.sortable)
        header.setSortIndicatorShown(self.sortable)
        self._sort_col = None
        self._sort_ascending = True

        # speeds things up a bit
        treeview.setUniformRowHeights(True)

        # create the column headers
        specs = [_normalize_column(col, i) for i, col in enumerate(columns)]
        self.col_specs = specs
        headers = [spec['label'] for spec in specs]
        datakeys = [spec['key'] for spec in specs]
        datatypes = [spec['type'] for spec in specs]

        # Per-column editability and widget cells, as the pg backend
        # takes them.  Tuple/str descriptors set neither, so a caller
        # that passes those behaves exactly as before.
        self._col_editable = set(i for i, spec in enumerate(specs)
                                 if spec.get('editable'))
        self._col_widgets = {i: spec for i, spec in enumerate(specs)
                             if spec.get('widget') in _CELL_WIDGETS}
        # A widget column is interactive by nature -- the pg backend
        # renders a real control there without needing `editable` -- so
        # don't make callers say it twice.
        self._col_editable |= set(self._col_widgets)
        if self._col_editable or self._col_widgets:
            self._install_edit_delegate()

        self.datakeys = datakeys
        self.datatypes = datatypes
        # Mirror datatypes onto the QTreeWidget itself so the
        # TreeWidgetItem.__lt__ comparator can see them without
        # needing a back-reference to the Ginga wrapper.
        treeview._datatypes = datatypes
        self.leaf_idx = datakeys.index(self.leaf_key)

        if self.sortable and treehelper.column_is_sortable(
                specs[self.leaf_idx], True):
            # Sort increasing by default
            self._sort_col = self.leaf_idx
            self._sort_ascending = True
            self._apply_sort()

        treeview.setHeaderLabels(headers)

    def set_tree(self, tree_dict):
        self.clear()
        self.add_tree(tree_dict)

    def add_tree(self, tree_dict, expand_new=False):
        """Add a tree to the TreeView"""
        self._add_subtree(1, self.shadow, self.widget, tree_dict,
                          expand_new=expand_new)

        # new items land at the end; put them in sort order
        self._apply_sort()

        # newly created rows have no styling yet
        self._restyle_all()

        # User wants auto expand?
        if self.auto_expand:
            self.widget.expandAll()

    def update_tree(self, tree_dict, expand_new=False):
        """Update the TreeView according to the changes in `tree_dict`"""
        # NOTE: this can deselect items, which isn't the user's doing
        blocked = self.widget.blockSignals(True)
        try:
            self._del_subtree(1, self.shadow, self.widget, tree_dict)
            self._add_subtree(1, self.shadow, self.widget, tree_dict,
                              expand_new=expand_new)
        finally:
            self.widget.blockSignals(blocked)

        # new items land at the end; put them in sort order
        self._apply_sort()

        # newly created rows have no styling yet
        self._restyle_all()

        # User wants auto expand?
        if self.auto_expand:
            self.widget.expandAll()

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
        before = [tuple(p) for p in self.get_selected_paths()]
        tv = self.widget
        tv.blockSignals(True)
        tv.setUpdatesEnabled(False)
        try:
            self._delete_subtree(1, self.shadow, tv, tree_dict, prune_empty)
            survivors = [p for p in before if self._path_in_shadow(p)]
            # restore selection on the surviving previously-selected items
            for p in survivors:
                self._path_to_item(list(p)).setSelected(True)
        finally:
            tv.setUpdatesEnabled(True)
            tv.blockSignals(False)

    def _delete_subtree(self, level, shadow, parent_item, spec, prune_empty):
        """Remove the nodes named by `spec`; return the number removed."""
        count = 0
        for key, sub in spec.items():
            bnch = shadow.get(key)
            if bnch is None:
                continue                      # not loaded; nothing to delete
            if not sub or bnch.terminal:
                # remove node (+ its whole subtree, in one widget op)
                self._remove_tree_item(level, parent_item, bnch.item)
                del shadow[key]
                count += 1
            else:
                count += self._delete_subtree(level + 1, bnch.node,
                                              bnch.item, sub, prune_empty)
                if prune_empty and len(bnch.node) == 0:
                    self._remove_tree_item(level, parent_item, bnch.item)
                    del shadow[key]
                    count += 1
        return count

    def _remove_tree_item(self, level, parent_item, item):
        if level == 1:
            parent_item.takeTopLevelItem(parent_item.indexOfTopLevelItem(item))
        else:
            parent_item.removeChild(item)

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

    def _del_subtree(self, level, shadow, parent_item, tree):
        """Prune elements from widget that are not in the new tree"""

        for key in list(shadow.keys()):
            bnch = shadow[key]
            if key not in tree:
                item = bnch.item
                del shadow[key]
                if level == 1:
                    parent_item.takeTopLevelItem(parent_item.indexOfTopLevelItem(item))
                else:
                    parent_item.removeChild(item)
            else:
                if level < self.levels:
                    # only the children count here; an interior's own
                    # column values are not rows
                    _, children = treehelper.split_node(tree[key])
                    self._del_subtree(level + 1, bnch.node, bnch.item,
                                      children)

    def _add_subtree(self, level, shadow, parent_item, tree, expand_new=False):
        """add/update elements from widget that are in the new tree"""

        for key in tree:
            node = tree[key]
            if level >= self.levels:
                # leaf node
                try:
                    bnch = shadow[key]
                    item = bnch.item
                    bnch.node.update(node)

                except KeyError:
                    # new item
                    item = TreeWidgetItem(parent_item)
                    if level == 1:
                        parent_item.addTopLevelItem(item)
                    else:
                        parent_item.addChild(item)

                    bnch = Bunch.Bunch(node=node, item=item, terminal=True)
                    shadow[key] = bnch

                # update leaf item.  Columns the node omits render
                # blank rather than raising, matching interior rows.
                shown = treehelper.row_values(node, self.datakeys)
                self._mark_supplied(item,
                                    treehelper.supplied_keys(node,
                                                             self.datakeys))
                for i, _key in enumerate(self.datakeys):
                    datatype = self.datatypes[i]
                    value = shown[_key]
                    if datatype == 'icon':
                        # the blank fallback isn't an icon, so only
                        # when the node actually supplied one
                        if _key in node:
                            item.setIcon(i, value)
                    elif datatype == 'check':
                        self._set_check_state(item, i, value)
                    elif datatype == 'widget':
                        if _key in node:
                            self.widget.setItemWidget(item, i,
                                                      value.get_widget())
                    else:
                        item.setText(i, str(value))

                # the widget-wide editable flag predates per-column
                # editability; honour it as "every column"
                if self.editable:
                    item.setFlags(item.flags() | QtCore.Qt.ItemIsEditable)

                if self._col_widgets:
                    self._install_widget_cells(item, node)

            else:
                try:
                    # shadow node already exists
                    bnch = shadow[key]
                    item = bnch.item
                    d = bnch.node

                except KeyError:
                    # new node
                    item = TreeWidgetItem(parent_item, [str(key)])
                    item.setData(0, _TREE_KEY_ROLE, str(key))
                    if level == 1:
                        parent_item.addTopLevelItem(item)
                    else:
                        parent_item.addChild(item)
                    d = {}
                    shadow[key] = Bunch.Bunch(node=d, item=item, terminal=False)

                    if expand_new:
                        self.widget.expandItem(item)

                # ensure that items that were collapsed stay collapsed
                expanded = item.isExpanded()
                if not expanded:
                    self.widget.collapseItem(item)

                # An interior node may carry column values of its own,
                # so a parent row can show data and not just its key.
                # Columns it says nothing about stay blank, and the
                # first one falls back to the key -- which is what
                # these rows have always shown.
                values, children = treehelper.split_node(node)
                self._set_interior_values(item, values, key)

                # recurse for non-leaf interior node
                self._add_subtree(level + 1, d, item, children)

    def _install_edit_delegate(self):
        """Route editing through our delegate, which is what makes
        editability per column rather than per row."""
        if self._delegate is None:
            self._delegate = _TreeItemDelegate(self, self.widget)
            self.widget.setItemDelegate(self._delegate)
        # Items must carry ItemIsEditable for Qt to consult the
        # delegate at all; the delegate then refuses the columns and
        # cells that aren't editable.
        if self._col_editable:
            # Otherwise a double-click on a parent row toggles it open
            # instead of starting an edit.
            self.widget.setExpandsOnDoubleClick(False)

    def _install_widget_cells(self, item, values):
        """Put a real control in a ``widget`` column's cells.

        The pg backend renders these as live controls the user clicks
        straight away, and the qt TableView does the same, so a tree
        shouldn't need a double-click to reveal one.  A cell gets its
        control when the row supplied that column and, if the column
        names a ``visible_key``, when that field of the row is truthy --
        which is how a control is confined to (say) parent rows only.
        """
        for col, spec in self._col_widgets.items():
            col_key = self.datakeys[col]
            wanted = col_key in values
            vis_key = spec.get('visible_key')
            if wanted and vis_key is not None:
                wanted = bool(values.get(vis_key))

            widget = self.widget.itemWidget(item, col)
            if not wanted:
                if widget is not None:
                    self.widget.removeItemWidget(item, col)
                    self._cell_widgets.pop((id(item), col_key), None)
                continue

            value = values.get(col_key)
            if widget is None:
                widget = _build_cell_widget(
                    spec, value,
                    on_changed=(lambda item=item, col=col:
                                self._cell_widget_changed(item, col)),
                    on_action=(lambda item=item, col=col:
                               self._cell_widget_clicked(item, col)))
                self._cell_widgets[(id(item), col_key)] = widget
                self.widget.setItemWidget(item, col, widget)
                item.setText(col, '' if value is None else str(value))
                # keep the typed value too, so cell_edited reports an
                # old_value of the same type as the new one
                item.setData(col, QtCore.Qt.UserRole, value)
            else:
                self._refresh_cell_widget(item, col, spec, widget, value)

            enabled_key = spec.get('enabled_key')
            if enabled_key is not None:
                widget.setEnabled(bool(values.get(enabled_key, True)))

    def _refresh_cell_widget(self, item, col, spec, widget, value):
        """Push a new value into an existing control without letting it
        look like the user changed it."""
        current = _read_cell_widget(spec, widget)
        if value is None or current == value:
            return
        widget.blockSignals(True)
        try:
            wtype = spec['widget']
            if wtype == 'checkbox':
                widget.setChecked(bool(value))
            elif wtype == 'combobox':
                pos = widget.findText(str(value))
                widget.setCurrentIndex(max(pos, 0))
            elif wtype == 'progress':
                try:
                    widget.setValue(int(value))
                except (TypeError, ValueError):
                    pass
            elif wtype == 'button':
                widget.setText(str(value))
        finally:
            widget.blockSignals(False)
        item.setText(col, '' if value is None else str(value))
        item.setData(col, QtCore.Qt.UserRole, value)

    def _cell_widget_changed(self, item, col):
        """A value-bearing control was altered by the user."""
        col_key = self.datakeys[col]
        widget = self._cell_widgets.get((id(item), col_key))
        if widget is None:
            return
        new_value = _read_cell_widget(self._col_widgets[col], widget)
        old_value = item.data(col, QtCore.Qt.UserRole)
        if old_value is None:
            old_value = item.text(col)
        if new_value == old_value:
            return
        item.setText(col, '' if new_value is None else str(new_value))
        item.setData(col, QtCore.Qt.UserRole, new_value)
        self._fire_cell_edited(item, col, old_value, new_value)

    def _cell_widget_clicked(self, item, col):
        """A button cell was clicked."""
        path = self._get_path(item)
        self.make_callback('cell_action', path, self.datakeys[col])

    def _mark_supplied(self, item, supplied):
        """Record which columns this row actually provided, so blank
        filler cells on an interior row can be refused for editing."""
        item.setData(0, _TREE_SUPPLIED_ROLE, sorted(supplied))
        if self._col_editable:
            item.setFlags(item.flags() | QtCore.Qt.ItemIsEditable)

    def _cell_is_supplied(self, item, col):
        supplied = item.data(0, _TREE_SUPPLIED_ROLE)
        if supplied is None:
            return True         # rows from before this was tracked
        if not (0 <= col < len(self.datakeys)):
            return False
        return self.datakeys[col] in supplied

    def _fire_cell_edited(self, item, col, old_value, new_value):
        path = self._get_path(item)
        col_key = self.datakeys[col]
        self.make_callback('cell_edited', path, col_key, old_value,
                           new_value)

    def set_column_editable(self, col, tf):
        """Mark a column editable.  `col` may be an index or a key."""
        idx = col if isinstance(col, int) else self.datakeys.index(col)
        if tf:
            self._col_editable.add(idx)
        else:
            self._col_editable.discard(idx)
        self._install_edit_delegate()

    def set_editable(self, tf):
        """Mark every text column editable (or none)."""
        if tf:
            self._col_editable = set(
                i for i, dtype in enumerate(self.datatypes)
                if dtype not in ('icon', 'check', 'widget'))
        else:
            self._col_editable = set()
        self._install_edit_delegate()

    def _set_interior_values(self, item, values, key):
        """Show an interior node's own column values on its row."""
        shown = treehelper.row_values(values, self.datakeys, key=key)
        self._mark_supplied(item, set(values.keys()))
        if self._col_widgets:
            self._install_widget_cells(item, values)
        for i, datakey in enumerate(self.datakeys):
            value = shown[datakey]
            datatype = self.datatypes[i]
            if datatype == 'icon':
                # only when the node actually supplied one; the blank
                # fallback isn't a pixmap
                if datakey in values:
                    item.setIcon(i, value)
            elif datatype == 'check':
                if datakey in values:
                    self._set_check_state(item, i, value)
            elif datatype == 'widget':
                if datakey in values:
                    self.widget.setItemWidget(item, i, value.get_widget())
            else:
                item.setText(i, str(value))

    def _selection_cb(self):
        res_dict = self.get_selected()
        self.make_callback('selected', res_dict)

    def _apply_sort(self):
        """Put the rows back in sort order.

        Qt's own sorting is off, so a sort is a one-shot on the model
        and does not survive an insertion -- unlike
        ``setSortingEnabled(True)``, which kept newly added items in
        place.  Call this after adding or replacing rows.
        """
        if self._sort_col is None:
            return
        order = (QtCore.Qt.AscendingOrder if self._sort_ascending
                 else QtCore.Qt.DescendingOrder)
        # with sorting disabled this sorts the model once, and sets the
        # indicator while it is at it
        self.widget.sortByColumn(self._sort_col, order)

    def _show_sort_indicator(self):
        """Point the indicator at the active sort (or nowhere)."""
        header = self.widget.header()
        if self._sort_col is None:
            header.setSortIndicator(-1, QtCore.Qt.AscendingOrder)
        else:
            header.setSortIndicator(
                self._sort_col,
                QtCore.Qt.AscendingOrder if self._sort_ascending
                else QtCore.Qt.DescendingOrder)

    def _header_section_clicked(self, col):
        """The user clicked a header section.

        Qt's click-to-sort is off, so this is where sorting happens --
        and where a column that opted out with ``sortable: False`` is
        turned away.  QHeaderView has already flipped the sort
        indicator by the time this runs, with the toggle semantics we
        want (same column reverses, a new one starts ascending), so
        read the answer off it rather than recomputing it; on a
        refusal, put it back where it was.

        The 'sorted' callback carries the column *key* (a stable
        string), not the column index -- matching the gtk and pgw
        signature so one handler works under any widget set.
        """
        spec = (self.col_specs[col] if 0 <= col < len(self.col_specs)
                else {})
        if not treehelper.column_is_sortable(spec, self.sortable):
            self._show_sort_indicator()
            return

        header = self.widget.header()
        self._sort_col = col
        self._sort_ascending = (header.sortIndicatorOrder() ==
                                QtCore.Qt.AscendingOrder)
        self._apply_sort()

        col_key = (self.datakeys[col]
                   if 0 <= col < len(self.datakeys) else None)
        self.make_callback('sorted', col_key, self._sort_ascending)

    def _item_expanded_cb(self, item):
        path = self._get_path(item)
        self.make_callback('expanded', path)

    def _item_collapsed_cb(self, item):
        path = self._get_path(item)
        self.make_callback('collapsed', path)

    def _item_changed_cb(self, item, col):
        """Report a check box that the user toggled.

        Qt makes this signal for any change to an item, so compare with
        the state that we know of.  (Edited text and the widgets in cells
        are reported by _TreeItemDelegate and _cell_widget_changed.)
        """
        if not (0 <= col < len(self.datatypes) and
                self.datatypes[col] == 'check'):
            return
        old_value = item.data(col, _TREE_CHECK_ROLE)
        new_value = (item.checkState(col) == QtCore.Qt.Checked)
        if old_value is None or new_value == old_value:
            return
        self._set_check_state(item, col, new_value)
        self._fire_cell_edited(item, col, old_value, new_value)

    def _set_check_state(self, item, col, value):
        """Set a check box, and remember its state, without a callback."""
        value = bool(value)
        blocked = self.widget.blockSignals(True)
        try:
            item.setData(col, _TREE_CHECK_ROLE, value)
            item.setCheckState(col, QtCore.Qt.Checked if value
                               else QtCore.Qt.Unchecked)
        finally:
            self.widget.blockSignals(blocked)

    def _cb_redirect(self, item):
        res_dict = {}
        self._get_item(res_dict, item)
        self.make_callback('activated', res_dict)

    def _get_path(self, item):
        if item is None:
            return []

        if item.childCount() == 0:
            path_rest = self._get_path(item.parent())
            myname = item.text(self.leaf_idx)
            path_rest.append(myname)
            return path_rest

        # An interior's first column may show its own value, so take
        # the key stashed on the item; fall back to the text for items
        # created before it was set.
        myname = item.data(0, _TREE_KEY_ROLE)
        if myname is None:
            myname = item.text(0)
        path_rest = self._get_path(item.parent())
        path_rest.append(myname)
        return path_rest

    def _get_item(self, res_dict, item):
        # from the QTreeViewItem `item`, return the item via a path
        # in the dictionary `res_dict`
        path = self._get_path(item)
        d, s = res_dict, self.shadow
        for name in path[:-1]:
            d = d.setdefault(name, {})
            s = s[name].node

        dst_key = path[-1]
        try:
            d[dst_key] = s[dst_key].node
        except KeyError:
            d[dst_key] = None

    def get_selected(self):
        """Get a dict of selected items."""
        items = list(self.widget.selectedItems())
        res_dict = {}
        for item in items:
            if item.childCount() > 0:
                # only leaf nodes can be reported with this method
                continue
            else:
                self._get_item(res_dict, item)
        return res_dict

    def get_selected_paths(self):
        """Get a list of selected paths.
        NOTE: this returns both leaves and branches (leaf paths are
        longer)
        """
        items = list(self.widget.selectedItems())
        return [self._get_path(item) for item in items]

    def _get_children(self, item_list, parent_item, status='all'):
        # helper function for get_children()
        for row in range(parent_item.childCount()):
            item = parent_item.child(row)
            if item.childCount() > 0:
                if (status == 'all' or
                    (status == 'expanded' and item.isExpanded()) or
                    (status == 'collapsed' and not item.isExpanded())):
                    self._get_children(item_list, item, status=status)
            else:
                item_list.append(item)
        return item_list

    def get_children(self, status='all'):
        item_list = []
        for key, bnch in self.shadow.items():
            item = bnch.item
            if (status == 'all' or
                (status == 'expanded' and item.isExpanded()) or
                (status == 'collapsed' and not item.isExpanded())):
                self._get_children(item_list, item, status=status)

        res_dict = {}
        for item in item_list:
            self._get_item(res_dict, item)
        return res_dict

    def get_expanded(self):
        """Returns a list of paths of all the expanded nodes."""
        res_list = []
        iterator = QtGui.QTreeWidgetItemIterator(self.widget,
                                                 QtGui.QTreeWidgetItemIterator.HasChildren)
        while iterator.value():
            item = iterator.value()
            if item.isExpanded():
                res_list.append(self._get_path(item))
            iterator += 1

        return res_list

    def get_collapsed(self):
        """Returns a list of paths of all the collapsed nodes."""
        res_list = []
        iterator = QtGui.QTreeWidgetItemIterator(self.widget,
                                                 QtGui.QTreeWidgetItemIterator.HasChildren)
        while iterator.value():
            item = iterator.value()
            if not item.isExpanded():
                res_list.append(self._get_path(item))
            iterator += 1

        return res_list

    def expand_all(self, tf):
        self.widget.blockSignals(True)
        try:
            if tf:
                self.widget.expandAll()
            else:
                self.widget.collapseAll()
        finally:
            self.widget.blockSignals(False)

    def clear(self):
        blocked = self.widget.blockSignals(True)
        try:
            self.widget.clear()
        finally:
            self.widget.blockSignals(blocked)
        self.shadow = {}
        # the rows those overrides referred to are gone; the column and
        # table layers aren't row-specific, so they survive (matching
        # the pg backend)
        self._cell_styles = {}
        self._row_styles = {}

    def clear_selection(self):
        self.widget.blockSignals(True)
        try:
            self.widget.clearSelection()
        finally:
            self.widget.blockSignals(False)

    def _path_to_item(self, path):
        s = self.shadow
        for name in path[:-1]:
            s = s[name].node
        item = s[path[-1]].item
        return item

    def select_path(self, path, state=True):
        item = self._path_to_item(path)
        self.widget.blockSignals(True)
        try:
            item.setSelected(state)
        finally:
            self.widget.blockSignals(False)

    def select_paths(self, paths, state=True):
        self.widget.blockSignals(True)
        try:
            for path in paths:
                item = self._path_to_item(path)
                item.setSelected(state)
        finally:
            self.widget.blockSignals(False)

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
    # QTreeWidget, which selects rows.  The methods are declared so a
    # caller that reaches for them is told what is going on rather than
    # meeting an AttributeError.

    _NO_CELL_MODE = ("qt's TreeView selects rows, not cells; "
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

    def select_all(self, state=True):
        self.widget.blockSignals(True)
        try:
            iterator = QtGui.QTreeWidgetItemIterator(self.widget)
            while iterator.value():
                item = iterator.value()
                item.setSelected(state)
                iterator += 1
        finally:
            self.widget.blockSignals(False)

    def highlight_path(self, path, onoff, font_color='green'):
        item = self._path_to_item(path)

        # A little painfully inefficient, can we do better than this?
        font = QtHelp.QFont()
        if not onoff:
            color = QtHelp.QColor('black')
        else:
            font.setBold(True)
            color = QtHelp.get_color(font_color, 1.0)
        brush = QtHelp.QBrush(color)

        for i in range(item.columnCount()):
            item.setForeground(i, brush)
            item.setFont(i, font)

    # ----- per-cell / row / column / table colour overrides ---------
    #
    # Same API as the pg backend (and the qtw TableView), so portable
    # code can colour a tree on any backend.  Resolution cascades per
    # channel: cell > row > column > table.

    @staticmethod
    def _style_path(path):
        """Hashable form of a path, for use as a style-map key."""
        return tuple(path) if isinstance(path, (list, tuple)) else (path,)

    def _resolve_style(self, path_key, col_key):
        """Merge the four layers for one cell, most specific first."""
        fg = bg = bold = None
        for layer in (self._cell_styles.get((path_key, col_key)),
                      self._row_styles.get(path_key),
                      self._column_styles.get(col_key),
                      self._table_style):
            if layer is None:
                continue
            if fg is None:
                fg = layer.get('fg')
            if bg is None:
                bg = layer.get('bg')
            if bold is None:
                bold = layer.get('bold')
        return fg, bg, bold

    def _apply_item_style(self, path_key, item):
        """Paint one row's cells from the resolved overrides."""
        for i, col_key in enumerate(self.datakeys):
            fg, bg, bold = self._resolve_style(path_key, col_key)

            if fg is None:
                item.setData(i, QtCore.Qt.ForegroundRole, None)
            else:
                item.setForeground(i, QtHelp.QBrush(
                    QtHelp.get_color(fg, 1.0)))

            if bg is None:
                item.setData(i, QtCore.Qt.BackgroundRole, None)
            else:
                item.setBackground(i, QtHelp.QBrush(
                    QtHelp.get_color(bg, 1.0)))

            if bold is None:
                item.setData(i, QtCore.Qt.FontRole, None)
            else:
                font = QtHelp.QFont(self.font)
                font.setBold(bool(bold))
                item.setFont(i, font)

    def _walk_items(self, shadow=None, prefix=()):
        """Yield (path_key, item) for every row currently in the tree."""
        if shadow is None:
            shadow = self.shadow
        for key, bnch in shadow.items():
            path_key = prefix + (key,)
            item = getattr(bnch, 'item', None)
            if item is not None:
                yield path_key, item
            node = getattr(bnch, 'node', None)
            if isinstance(node, dict):
                yield from self._walk_items(node, path_key)

    def _restyle_all(self):
        """Re-apply every override.  Called after the tree changes, so
        rows added since the colours were set get them too."""
        if not (self._cell_styles or self._row_styles or
                self._column_styles or self._table_style):
            return
        for path_key, item in self._walk_items():
            self._apply_item_style(path_key, item)

    def _restyle_path(self, path):
        path_key = self._style_path(path)
        try:
            item = self._path_to_item(path)
        except (KeyError, IndexError, TypeError):
            return          # not present (yet); _restyle_all will catch it
        self._apply_item_style(path_key, item)

    @staticmethod
    def _style_or_none(fg, bg, bold):
        if fg is None and bg is None and bold is None:
            return None
        return dict(fg=fg, bg=bg, bold=bold)

    def set_cell_color(self, path, col_key, fg=None, bg=None, bold=None):
        """Set the colour of a single cell.  Passing all of fg/bg/bold
        as None clears the cell-level override."""
        key = (self._style_path(path), col_key)
        style = self._style_or_none(fg, bg, bold)
        if style is None:
            self._cell_styles.pop(key, None)
        else:
            self._cell_styles[key] = style
        self._restyle_path(path)

    def set_row_color(self, path, fg=None, bg=None, bold=None):
        """Set the colour of a whole row."""
        key = self._style_path(path)
        style = self._style_or_none(fg, bg, bold)
        if style is None:
            self._row_styles.pop(key, None)
        else:
            self._row_styles[key] = style
        self._restyle_path(path)

    def set_column_color(self, col_key, fg=None, bg=None, bold=None):
        """Set the colour of a whole column."""
        style = self._style_or_none(fg, bg, bold)
        if style is None:
            self._column_styles.pop(col_key, None)
        else:
            self._column_styles[col_key] = style
        self._restyle_all()

    def set_table_color(self, fg=None, bg=None, bold=None):
        """Set the colour of the whole tree (lowest-precedence layer)."""
        self._table_style = self._style_or_none(fg, bg, bold)
        self._restyle_all()

    def clear_cell_color(self, path, col_key):
        self._cell_styles.pop((self._style_path(path), col_key), None)
        self._restyle_path(path)

    def clear_row_color(self, path):
        self._row_styles.pop(self._style_path(path), None)
        self._restyle_path(path)

    def clear_column_color(self, col_key):
        self._column_styles.pop(col_key, None)
        self._restyle_all()

    def clear_all_colors(self):
        had_any = bool(self._cell_styles or self._row_styles or
                       self._column_styles or self._table_style)
        self._cell_styles = {}
        self._row_styles = {}
        self._column_styles = {}
        self._table_style = None
        if had_any:
            for path_key, item in self._walk_items():
                self._apply_item_style(path_key, item)

    def set_colors(self, spec):
        """Apply many overrides at once.

        Matches the pg backend's batch call, so the same code works
        either way.  ``spec`` is a dict with any of ``cells``, ``rows``,
        ``columns`` (lists of entry dicts), ``table`` (one entry dict),
        and ``clear`` (drop existing overrides first).
        """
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
        # one pass over the rows, however many entries came in
        for path_key, item in self._walk_items():
            self._apply_item_style(path_key, item)

    def set_path_background(self, path, bgcolor, alpha=1.0):
        item = self._path_to_item(path)
        hex_clr = colors.resolve_color(bgcolor, format='hex')
        qclr = QtHelp.get_color(bgcolor, alpha)
        brush = QtHelp.QBrush(qclr)
        for i in range(item.columnCount()):
            item.setBackground(i, brush)

    def scroll_to_path(self, path):
        item = self._path_to_item(path)
        midx = self.widget.indexFromItem(item, 0)
        self.widget.scrollTo(midx, QtGui.QAbstractItemView.PositionAtCenter)

    def scroll_to_end(self):
        model = self.widget.model()
        midx = model.index(model.rowCount() - 1, 0)
        self.widget.scrollTo(midx, QtGui.QAbstractItemView.PositionAtBottom)

    def sort_on_column(self, i):
        """Sort on column `i`, ascending.

        Stays permissive: a column can be out of the header's reach and
        still be sorted on from the application.  'sorted' is only made
        for the user's sorts.
        """
        self._sort_col = i
        self._sort_ascending = True
        self._apply_sort()

    def set_column_width(self, i, width):
        self.widget.setColumnWidth(i, width)

    def set_column_widths(self, lwidths):
        for i, width in enumerate(lwidths):
            if width is not None:
                self.set_column_width(i, width)

    def set_optimal_column_widths(self):
        for i in range(len(self.columns)):
            self.widget.resizeColumnToContents(i)

    def get_column_widths(self):
        return [self.widget.columnWidth(i) for i in range(len(self.columns))]

    def set_font(self, font, size=10):
        # Apply a real backend font, resolved through QtHelp/font_asst so
        # that aliases like "fixed" map to a loadable shipped font.  Qt's
        # stylesheet engine can't resolve such a font from a CSS
        # font-family, so we set the font via setFont() (as Label does)
        # and reserve CSS for cell padding only.
        if not isinstance(font, QFont):
            font = self.get_font(font, size)
        self.font = font
        self.fontsize = size
        self.__apply_font()

    def __apply_font(self):
        self.widget.setFont(self.font)

    def set_header_font(self, font, size=10):
        """Set the column-header font.  Headers use the widget's default
        (non-bold) font unless set here; pass a bold font to embolden."""
        if not isinstance(font, QFont):
            font = self.get_font(font, size)
        self.widget.header().setFont(font)
        # render the header in the same typeface/size, but bold
        hdr_font = QFont(self.font)
        hdr_font.setBold(True)
        self.widget.header().setFont(hdr_font)

    def set_cell_padding(self, px):
        self.cell_pad_px = int(px)
        self.row_pad_px = self.col_pad_px = int(px)
        self.__set_style()

    def set_row_spacing(self, px):
        # vertical padding inside each cell (controls row height)
        self.row_pad_px = int(px)
        self.__set_style()

    def set_column_spacing(self, px):
        # horizontal padding inside each cell
        self.col_pad_px = int(px)
        self.__set_style()

    def __set_style(self):
        # font is applied via setFont() (see set_font); CSS handles only
        # the per-cell padding.
        style = f"""
        QTreeWidget::item {{
            padding: {self.row_pad_px}px {self.col_pad_px}px;
        }}
        """
        self.widget.setStyleSheet(style)

    def _start_drag(self, event):
        res_dict = self.get_selected()
        drag_pkg = DragPackage(self.widget)
        self.make_callback('drag-start', drag_pkg, res_dict)
        drag_pkg.start_drag()


# Synthetic key used for the row-number column when show_row_numbers
# is enabled.  Underscore-prefixed so it can't collide with a real
# user column key.
_ROW_NUM_KEY = '_row_num_'

# Recognised values for the ``widget`` field of a column descriptor.
# A column without ``widget`` set renders as plain text (the long-
# standing behaviour); a column with ``widget`` set hosts a real
# Qt widget per cell.  Keep this in sync with the same constant in
# the pgw / gtk3w / gtk4w wrappers.
_CELL_WIDGETS = ('checkbox', 'combobox', 'progress', 'button')


class _CellWrapper(QtGui.QWidget):
    """Container for widget-typed TableView cells.

    Paints its own background in ``paintEvent`` (fillRect with the
    current cell colour).  Qt's ``setItemWidget`` covers the cell
    rect with this widget — the QTreeWidgetItem's background brush
    is not composited under it, and stylesheet / palette tweaks
    don't reliably re-render after the initial paint.  Painting
    directly in paintEvent is the only technique that works
    consistently across platform styles.

    The colour is stored on the instance; ``set_cell_color`` is
    called from ``_paint_widget_cell`` and from the install path."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._bg_color = None
        self._fg_color = None

    def set_cell_color(self, fg, bg):
        self._bg_color = bg
        self._fg_color = fg
        if fg is not None:
            qfg = QtHelp.QColor(fg)
            pal = self.palette()
            pal.setColor(QtHelp.QPalette.WindowText, qfg)
            pal.setColor(QtHelp.QPalette.ButtonText, qfg)
            self.setPalette(pal)
            layout = self.layout()
            if layout is not None:
                for i in range(layout.count()):
                    child = layout.itemAt(i).widget()
                    if child is not None:
                        child.setPalette(pal)
        self.update()

    def paintEvent(self, event):
        if self._bg_color is not None:
            p = QtHelp.QPainter(self)
            p.fillRect(self.rect(), QtHelp.QColor(self._bg_color))
            p.end()
        super().paintEvent(event)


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
        layout = self.widget.layout()
        if layout is not None:
            layout.removeWidget(childw)

        childw.setParent(None)
        if delete:
            childw.deleteLater()

    def remove(self, child, delete=False):
        if child not in self.children:
            raise ValueError("Widget is not a child of this container")
        self.children.remove(child)

        self._remove(child.get_widget(), delete=delete)
        self.make_callback('widget-removed', child)

    def remove_all(self, delete=False):
        for w in list(self.children):
            self.remove(w, delete=delete)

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
        try:
            return l.index(nchild)
        except (IndexError, ValueError):
            return -1

    def _native_to_child(self, nchild):
        idx = self._get_native_index(nchild)
        if idx < 0:
            return None
        return self.children[idx]

    def set_tab_title(self, child, title):
        """Set the title of `child` (e.g. on its tab).  Containers that
        show titles (tabs, MDI windows) show the new one."""
        child.extdata.tab_title = title

    def set_border_width(self, pix):
        layout = self.widget.layout()
        if layout is None:
            return
        layout.setContentsMargins(pix, pix, pix, pix)

    def set_border_color(self, color):
        pass


class Box(ContainerBase):
    def __init__(self, orientation='horizontal'):
        super(Box, self).__init__()

        self.widget = QtGui.QWidget()
        self.orientation = orientation
        if orientation == 'horizontal':
            self.layout = QtGui.QHBoxLayout()
        else:
            self.layout = QtGui.QVBoxLayout()

        # because of ridiculous defaults
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.widget.setLayout(self.layout)

    def insert_widget(self, idx, child, stretch=0):
        # NOTE: a negative index means at the end
        if idx < 0 or idx > len(self.children):
            idx = len(self.children)
        self.children.insert(idx, child)
        child_w = child.get_widget()
        self.layout.insertWidget(idx, child_w, stretch=stretch)
        self.make_callback('widget-added', child)

    def add_widget(self, child, stretch=0):
        self.add_ref(child)
        child_w = child.get_widget()
        self.layout.addWidget(child_w, stretch=stretch)
        self.make_callback('widget-added', child)

    def set_spacing(self, val):
        self.layout.setSpacing(val)

    def set_align(self, align):
        """Cross-axis alignment for the children laid out in this
        Box.  Accepted values depend on the Box's ``orientation``:

        * horizontal box → ``'top'`` / ``'center'`` / ``'bottom'``
        * vertical box   → ``'left'`` / ``'center'`` / ``'right'``

        Only visible when the Box's parent gives it more cross-axis
        space than the children need."""
        flag = self._resolve_align(align)
        self.layout.setAlignment(flag)

    def _resolve_align(self, align):
        align = align.lower()
        if self.orientation == 'horizontal':
            mapping = {'top': QtCore.Qt.AlignTop,
                       'center': QtCore.Qt.AlignVCenter,
                       'bottom': QtCore.Qt.AlignBottom}
            expected = "'top' | 'center' | 'bottom'"
        else:
            mapping = {'left': QtCore.Qt.AlignLeft,
                       'center': QtCore.Qt.AlignHCenter,
                       'right': QtCore.Qt.AlignRight}
            expected = "'left' | 'center' | 'right'"
        if align not in mapping:
            raise ValueError(
                f"{self.orientation} Box.set_align expects {expected}, "
                f"got {align!r}")
        return mapping[align]


class HBox(Box):
    def __init__(self):
        super(HBox, self).__init__(orientation='horizontal')


class VBox(Box):
    def __init__(self):
        super(VBox, self).__init__(orientation='vertical')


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
        super().__init__()

        self.buttons = []
        self.min_button_width = min_button_width
        self._halign = halign
        self.set_border_width(4)

    def add_widget(self, child):
        self.buttons.append(child)
        # fixed width so the buttons stay at the equalized width instead of
        # stretching to fill the box
        child.cfg_expand(horizontal='fixed')
        super().add_widget(child, stretch=0)

        # re-equalize every time a button is added, since the widest one
        # may change
        self._equalize_widths()
        self._apply_align()

    def set_halign(self, halign):
        """Align the button group: 'left', 'center', or 'right'."""
        self._halign = halign
        self._apply_align()

    def _equalize_widths(self):
        """Size all buttons to the widest button's natural width (or the
        configured minimum, whichever is larger)."""
        max_wd = self.min_button_width or 0
        for btn in self.buttons:
            max_wd = max(max_wd, btn.get_widget().sizeHint().width())
        for btn in self.buttons:
            btn.set_min_size(max_wd, None)

    def _apply_align(self):
        """Position the button group with stretch spacers per self._halign."""
        layout = self.widget.layout()
        # drop any stretch spacers we added previously
        for i in reversed(range(layout.count())):
            if layout.itemAt(i).spacerItem() is not None:
                layout.takeAt(i)
        if self._halign in ('right', 'center'):
            layout.insertStretch(0, 1)
        if self._halign in ('left', 'center'):
            layout.addStretch(1)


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

        self.widget = QtHelp.Frame()
        vbox = QtGui.QVBoxLayout()
        self.layout = vbox
        # because of ridiculous defaults
        vbox.setContentsMargins(2, 2, 2, 2)
        self.widget.setLayout(vbox)
        self.label = self.widget.label
        self.set_title_pos(title_pos)
        self.set_text(title)

    def set_widget(self, child, stretch=1):
        self.remove_all()
        self.add_ref(child)
        self.widget.layout().addWidget(child.get_widget(), stretch=stretch)
        self.make_callback('widget-added', child)

    def set_text(self, text):
        """Set the title; `None` removes it."""
        self.widget.set_title(text)

    def set_title_pos(self, pos):
        """Set where the title is, from 0.0 (at the left) to 1.0 (at the
        right)."""
        self.widget.set_title_pos(check_title_pos(pos))

    def set_font(self, font, size=10):
        """Set the font of the title."""
        if not isinstance(font, QFont):
            font = self.get_font(font, size)
        self.label.setFont(font)
        self.widget.update_title()


# Qt custom expander widget
# See http://stackoverflow.com/questions/10364589/equivalent-of-gtks-expander-in-pyqt4  # noqa
#
class Expander(ContainerBase):
    r_arrow = None
    d_arrow = None

    # 'text-align: left;' pushes the arrow icon + title flush left, to
    # match the pg (and gtk4) Expander styling
    widget_style = """
    QPushButton { margin: 1px,1px,1px,1px; padding: 0px;
                  border-width: 0px; border-style: solid;
                  text-align: left; }
    """

    def __init__(self, title='', notoggle=False):
        super(Expander, self).__init__()

        # Qt doesn't seem to like it (segfault) if we actually construct
        # these icons in the class variable declarations
        if Expander.r_arrow is None:
            Expander.r_arrow = QtHelp.get_icon(
                os.path.join(icondir, 'triangle-right.svg'), size=(12, 12))
        if Expander.d_arrow is None:
            Expander.d_arrow = QtHelp.get_icon(
                os.path.join(icondir, 'triangle-down.svg'), size=(12, 12))

        self.widget = QtGui.QWidget()
        vbox = QtGui.QVBoxLayout()
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)
        self.layout = vbox

        self._expanded = False
        self.toggle = None
        if not notoggle:
            toggle = ToggleButton(title)
            self.toggle = toggle
            toggle_w = toggle.get_widget()
            toggle_w.setIcon(Expander.r_arrow)
            toggle_w.setStyleSheet(Expander.widget_style)
            toggle.add_callback('activated', self._toggle_widget)
            vbox.addWidget(toggle.get_widget(), stretch=0)

        self.widget.setLayout(vbox)

        for name in ('opened', 'closed'):
            self.enable_callback(name)

    def set_widget(self, child, stretch=1):
        self.remove_all()
        self.add_ref(child)
        child_w = child.get_widget()
        self.widget.layout().addWidget(child_w, stretch=stretch)
        # stay open, if we are
        child_w.setVisible(self._expanded)
        self.make_callback('widget-added', child)

    def expand(self, tf):
        """Show (or hide) the contents, which can also be set later."""
        tf = bool(tf)
        if tf == self._expanded:
            return
        self._expanded = tf
        if self.toggle is not None:
            # NOTE: or else the user would have to click twice
            self.toggle.set_state(tf)
            self.toggle.get_widget().setIcon(Expander.d_arrow if tf
                                             else Expander.r_arrow)
        for child in self.get_children():
            child.get_widget().setVisible(tf)
        self.make_callback('opened' if tf else 'closed')

    def _toggle_widget(self, w, tf):
        self.expand(tf)

    def set_font(self, font, size=10):
        # set the font of the expander's toggle (title) button, if any
        if self.toggle is not None:
            if not isinstance(font, QFont):
                font = self.get_font(font, size)
            self.toggle.get_widget().setFont(font)


class FixedLayout(ContainerBase):
    """A container widget in which children can be placed at fixed
    positions.
    """
    def __init__(self):
        super().__init__()

        self.widget = QtGui.QWidget()

    def add_widget(self, child, x_px, y_px):
        child_w = child.get_widget()
        child_w.setParent(self.widget)

        child_w.move(x_px, y_px)
        self.add_ref(child)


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
    handled.
    """

    def __init__(self, tabpos='top', reorderable=False, movable=False,
                 detachable=False, group=0, closable=False):
        super(TabWidget, self).__init__()

        w = QtHelp.TabWidget()
        w.currentChanged.connect(self._cb_redirect)
        w.tabCloseRequested.connect(self._tab_close)
        w.setUsesScrollButtons(True)
        w.setTabsClosable(closable)
        if reorderable:
            w.setMovable(True)
        self.widget = w

        self.enable_callback('page-switch')
        self.enable_callback('page-close')
        self._init_tab_dnd(tabpos=tabpos, reorderable=reorderable,
                           movable=movable, detachable=detachable,
                           group=group)
        # result of a drop, recorded by the drop target while our
        # drag is in progress
        self._drop_result = None
        if movable or detachable:
            w.tabBar().drag_cb = self._start_tab_drag
        if movable:
            w.setAcceptDrops(True)
            w.dnd_handler = self
        self.set_tab_position(tabpos)

    # --- drag and drop of tabs ---

    def _start_tab_drag(self, idx):
        child = self.index_to_widget(idx)
        if child is None:
            return
        tabbar = self.widget.tabBar()
        drag = QtHelp.QDrag(tabbar)
        data = QtCore.QMimeData()
        data.setData(tab_dnd.MIME_TYPE, self.make_payload(child))
        drag.setMimeData(data)
        rect = tabbar.tabRect(idx)
        drag.setPixmap(tabbar.grab(rect))
        drag.setHotSpot(QtCore.QPoint(rect.width() // 2,
                                      rect.height() // 2))

        self._drop_result = None
        # NOTE: drag.target() can't tell us whether the drop was outside
        # of the application: it is None also for a drop inside it that
        # nobody accepted, so watch the drag events our windows get.
        # Under Wayland the watcher must also catch drags nobody accepts
        # (see QtHelp.DragWatcher)
        qapp = QtGui.QApplication.instance()
        catch = None
        if qapp.platformName().startswith('wayland'):
            catch = tab_dnd.MIME_TYPE
        watcher = QtHelp.DragWatcher(catch_mime_type=catch)
        qapp.installEventFilter(watcher)
        try:
            action = drag.exec(QtCore.Qt.DropAction.MoveAction)
        finally:
            qapp.removeEventFilter(watcher)

        result, self._drop_result = self._drop_result, None
        if result is not None and action == QtCore.Qt.DropAction.MoveAction:
            # dropped on a compatible tab widget
            dst, index = result
            dst.move_tab_from(self, child, index=index)

        elif self.detachable and not watcher.in_app:
            # dropped outside of any of our windows
            x = y = None
            if QtGui.QApplication.platformName() != 'wayland':
                pos = QCursor.pos()
                x, y = pos.x(), pos.y()
            self.detach_tab(child, x=x, y=y)

    def _get_drop_payload(self, event):
        mimedata = event.mimeData()
        if not mimedata.hasFormat(tab_dnd.MIME_TYPE):
            return None
        return tab_dnd.decode_payload(mimedata.data(tab_dnd.MIME_TYPE).data())

    def _drop_index(self, event):
        """Index at which a drop at the event position would insert a tab.
        """
        w = self.widget
        tabbar = w.tabBar()
        pos = tabbar.mapFrom(w, QtHelp._event_pos(event))
        idx = tabbar.tabAt(pos)
        if idx < 0:
            return w.count()
        # insert after the tab if past its midpoint
        rect = tabbar.tabRect(idx)
        if tabbar.shape() in (QtGui.QTabBar.Shape.RoundedWest,
                              QtGui.QTabBar.Shape.RoundedEast,
                              QtGui.QTabBar.Shape.TriangularWest,
                              QtGui.QTabBar.Shape.TriangularEast):
            past = pos.y() > rect.center().y()
        else:
            past = pos.x() > rect.center().x()
        return idx + 1 if past else idx

    def drag_enter(self, event):
        payload = self._get_drop_payload(event)
        if self.accepts_payload(payload):
            event.setDropAction(QtCore.Qt.DropAction.MoveAction)
            event.accept()
        else:
            event.ignore()

    drag_move = drag_enter

    def drop(self, event):
        payload = self._get_drop_payload(event)
        if not self.accepts_payload(payload):
            event.ignore()
            return
        src = tab_dnd.lookup_tabwidget(payload)
        # the source completes the move once its drag has finished
        src._drop_result = (self, self._drop_index(event))
        event.setDropAction(QtCore.Qt.DropAction.MoveAction)
        event.accept()

    def _make_toplevel(self, title):
        return TopLevel(title=title)

    def is_inside(self, widget):
        widget_w = widget.get_widget()
        return widget_w is not None and widget_w.isAncestorOf(self.widget)

    def insert_widget(self, idx, child, title=''):
        self.add_ref(child)
        child_w = child.get_widget()
        self.widget.insertTab(idx, child_w, title)
        # attach title to child
        child.extdata.tab_title = title
        self.make_callback('widget-added', child)

    def set_tab_position(self, tabpos):
        w = self.widget
        if tabpos == 'top':
            w.setTabPosition(QtGui.QTabWidget.North)
        elif tabpos == 'bottom':
            w.setTabPosition(QtGui.QTabWidget.South)
        elif tabpos == 'left':
            w.setTabPosition(QtGui.QTabWidget.West)
        elif tabpos == 'right':
            w.setTabPosition(QtGui.QTabWidget.East)

    def _cb_redirect(self, index):
        # get new index, because passed index can be out of date
        index = self.get_index()
        child = self.index_to_widget(index)
        if child is not None:
            self.make_callback('page-switch', child)

    def _tab_close(self, index):
        child = self.index_to_widget(index)
        self.make_callback('page-close', child)

    def add_widget(self, child, title=''):
        self.add_ref(child)
        child_w = child.get_widget()
        self.widget.addTab(child_w, title)
        # attach title to child
        child.extdata.tab_title = title
        self.make_callback('widget-added', child)

    def _remove(self, nchild, delete=False):
        idx = self.widget.indexOf(nchild)
        self.widget.removeTab(idx)

        nchild.setParent(None)
        if delete:
            nchild.deleteLater()

    def get_index(self):
        return self.widget.currentIndex()

    def set_index(self, idx):
        self.widget.setCurrentIndex(idx)
        # child = self.index_to_widget(idx)
        # child.focus()

    def index_of(self, child):
        return self.widget.indexOf(child.get_widget())

    def index_to_widget(self, idx):
        """Returns child corresponding to `idx`"""
        nchild = self.widget.widget(idx)
        if nchild is None:
            return nchild
        return self._native_to_child(nchild)

    def set_tab_title(self, child, title):
        idx = self.index_of(child)
        if idx >= 0:
            self.widget.setTabText(idx, title)
        child.extdata.tab_title = title

    def highlight_tab(self, idx, tf):
        tabbar = self.widget.tabBar()
        if not tf:
            color = QtHelp.QColor('black')
        else:
            color = QtHelp.QColor('green')
        tabbar.setTabTextColor(idx, color)


class StackWidget(ContainerBase):
    def __init__(self):
        super(StackWidget, self).__init__()

        self.widget = QtGui.QStackedWidget()

        for name in ['page-switch']:
            self.enable_callback(name)

    def add_widget(self, child, title=''):
        self.add_ref(child)
        child_w = child.get_widget()
        self.widget.addWidget(child_w)
        # attach title to child
        child.extdata.tab_title = title
        self.make_callback('widget-added', child)

    def get_index(self):
        return self.widget.currentIndex()

    def set_index(self, idx):
        _idx = self.widget.currentIndex()
        self.widget.setCurrentIndex(idx)

        child = self.index_to_widget(idx)
        if _idx != idx:
            self.make_callback('page-switch', child)
        # child.focus()

    def index_of(self, child):
        return self.widget.indexOf(child.get_widget())

    def index_to_widget(self, idx):
        nchild = self.widget.widget(idx)
        return self._native_to_child(nchild)


class MDIWidget(ContainerBase):
    """Multiple document interface container.

    Parameters
    ----------
    tabpos : str
        Position of the tabs in 'tabs' mode: 'top', 'bottom', 'left' or
        'right'
    mode : str
        'mdi' (subwindows) or 'tabs'
    closable : bool
        Subwindows (and tabs) have a close button, which makes the
        'page-close' callback (the application decides whether to remove
        the page)
    """

    def __init__(self, tabpos='top', mode='mdi', closable=True):
        super(MDIWidget, self).__init__()

        w = QtGui.QMdiArea()
        w.setBackground(QtHelp.QBrush(QtHelp.QColor(MDI_BACKGROUND)))
        w.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOn)
        w.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOn)
        # See note below in add_widget()
        #w.subWindowActivated.connect(self._cb_redirect)
        # disable wheel event scrolling the space
        w.wheelEvent = self.wheelEvent

        # w.setSizePolicy(QtGui.QSizePolicy(QtGui.QSizePolicy.Expanding,
        #                                   QtGui.QSizePolicy.Expanding))
        w.setTabsClosable(closable)
        w.setTabsMovable(False)
        self.widget = w
        self.true_mdi = True
        self.closable = closable
        self.cur_index = -1

        for name in ('page-switch', 'page-close'):
            self.enable_callback(name)

        self.set_tab_position(tabpos)
        self.set_mode(mode)

    def set_tab_position(self, tabpos):
        w = self.widget
        if tabpos == 'top':
            w.setTabPosition(QtGui.QTabWidget.North)
        elif tabpos == 'bottom':
            w.setTabPosition(QtGui.QTabWidget.South)
        elif tabpos == 'left':
            w.setTabPosition(QtGui.QTabWidget.West)
        elif tabpos == 'right':
            w.setTabPosition(QtGui.QTabWidget.East)

    def get_mode(self):
        if self.widget.viewMode() == QtGui.QMdiArea.TabbedView:
            return 'tabs'
        return 'mdi'

    def set_mode(self, mode):
        mode = mode.lower()
        if mode == 'tabs':
            self.widget.setViewMode(QtGui.QMdiArea.TabbedView)
        elif mode == 'mdi':
            self.widget.setViewMode(QtGui.QMdiArea.SubWindowView)
        else:
            raise ValueError("Don't understand mode='%s'" % (mode))

    def _cb_redirect(self, subwin):
        if subwin is not None:
            nchild = subwin.widget()
            child = self._native_to_child(nchild)
            try:
                self.cur_index = self.children.index(child)
            except Exception:
                self.cur_index = -1
            self.make_callback('page-switch', child)

    def _child_close(self, subwin, child):
        self.make_callback('page-close', child)

    def add_widget(self, child, title=''):
        self.add_ref(child)
        subwin = MDIWindow(self, child, title=title)
        subwin.add_callback('close', self._child_close, child)

        self.make_callback('widget-added', child)
        return subwin

    def _remove(self, nchild, delete=False):
        subwins = list(self.widget.subWindowList())
        l = [sw.widget() for sw in subwins]
        try:
            idx = l.index(nchild)
            subwin = subwins[idx]
        except (IndexError, ValueError):
            subwin = None

        if subwin is not None:
            self.widget.removeSubWindow(subwin)
            subwin.deleteLater()

        nchild.setParent(None)
        if delete:
            nchild.deleteLater()

    def get_index(self):
        subwin = self.widget.activeSubWindow()
        if subwin is not None:
            return self._get_native_index(subwin.widget())
        return self.cur_index

    def _get_subwin(self, widget):
        for subwin in list(self.widget.subWindowList()):
            if subwin.widget() == widget:
                return subwin
        return None

    def set_index(self, idx):
        if 0 <= idx < len(self.children):
            child = self.children[idx]
            subwin = self._get_subwin(child.widget)
            if subwin is not None:
                self.widget.setActiveSubWindow(subwin)

    def index_of(self, child):
        nchild = child.get_widget()
        return self._get_native_index(nchild)

    def index_to_widget(self, idx):
        if 0 <= idx < len(self.children):
            return self.children[idx]
        return None

    def get_child_size(self, child):
        subwin = self._get_subwin(child.get_widget())
        return subwin.width(), subwin.height()

    def get_child_position(self, child):
        subwin = self._get_subwin(child.get_widget())
        return subwin.x(), subwin.y()

    def set_tab_title(self, child, title):
        subwin = self._get_subwin(child.get_widget())
        if subwin is not None:
            subwin.setWindowTitle(title)
        child.extdata.tab_title = title

    def tile_panes(self):
        self.widget.tileSubWindows()

    def cascade_panes(self):
        self.widget.cascadeSubWindows()

    def use_tabs(self, tf):
        if tf:
            self.widget.setViewMode(QtGui.QMdiArea.TabbedView)
        else:
            self.widget.setViewMode(QtGui.QMdiArea.SubWindowView)

    def wheelEvent(self, event):
        event.accept()


class ScrollArea(ContainerBase):
    def __init__(self):
        super(ScrollArea, self).__init__()

        self.widget = QtGui.QScrollArea()
        self.widget.setWidgetResizable(True)
        self.widget._resizeEvent = self.widget.resizeEvent
        self.widget.resizeEvent = self._resize_cb

        self.enable_callback('configure')

    def _resize_cb(self, event):
        self.widget._resizeEvent(event)

        rect = self.widget.geometry()
        x1, y1, x2, y2 = rect.getCoords()
        width = x2 - x1
        height = y2 - y1
        self.make_callback('configure', width, height)

    def set_widget(self, child):
        self.remove_all()
        self.add_ref(child)
        self.widget.setWidget(child.get_widget())
        self.make_callback('widget-added', child)

    def _remove(self, childw, delete=False):
        # NOTE: otherwise, the scroll area deletes it
        self.widget.takeWidget()
        super()._remove(childw, delete=delete)

    def scroll_to_end(self, vertical=True, horizontal=False):
        area = self.widget
        if vertical:
            area.verticalScrollBar().setValue(
                area.verticalScrollBar().maximum())
        if horizontal:
            area.horizontalScrollBar().setValue(
                area.horizontalScrollBar().maximum())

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
        area = self.widget
        if vertical:
            bar = area.verticalScrollBar()
            bar.setValue(int(round(pct * bar.maximum())))
        if horizontal:
            bar = area.horizontalScrollBar()
            bar.setValue(int(round(pct * bar.maximum())))


class Splitter(ContainerBase):
    def __init__(self, orientation='horizontal', thumb_px=8):
        super(Splitter, self).__init__()

        self.thumb_px = thumb_px

        w = QtGui.QSplitter()
        self.widget = w
        self._set_name(self.widget)
        self.orientation = orientation
        # NOTE: need to style splitter due to lack of any visual
        # indicator on Linux and Windows
        if self.orientation == 'horizontal':
            w.setOrientation(QtCore.Qt.Horizontal)
            if thumb_px is not None:
                iconfile = pathlib.Path(icondir) / 'vdots.png'
                w.setStyleSheet(
                    """
                    #%s::handle { width: %spx; height: %spx;
                                  image: url(%s); }
                    """ % (self._get_name(), self.thumb_px, self.thumb_px,
                           iconfile))
        else:
            w.setOrientation(QtCore.Qt.Vertical)
            if thumb_px is not None:
                iconfile = pathlib.Path(icondir) / 'hdots.png'
                w.setStyleSheet(
                    """
                    #%s::handle { height: %spx; image: url(%s); }
                    """ % (self._get_name(), self.thumb_px, iconfile))
        w.setChildrenCollapsible(True)

    def add_widget(self, child):
        self.add_ref(child)
        child_w = child.get_widget()
        self.widget.addWidget(child_w)
        self.make_callback('widget-added', child)

    def get_sizes(self):
        return list(self.widget.sizes())

    def set_sizes(self, sizes):
        return self.widget.setSizes(sizes)

    def set_minimum_size(self, child, min_px):
        """Set the minimum size, in pixels, of the pane holding `child`
        along the splitter's orientation.  0 lets the pane be dragged
        closed, whatever size its contents ask for.
        """
        idx = self.widget.indexOf(child.get_widget())
        if idx < 0:
            raise KeyError("Widget is not a child of this splitter")
        child_w = child.get_widget()
        # NOTE: Qt reads a minimum of 0 as "use the contents' minimum",
        # so the smallest explicit minimum is 1 px
        min_px = max(1, int(min_px))
        if self.orientation == 'horizontal':
            child_w.setMinimumWidth(min_px)
        else:
            child_w.setMinimumHeight(min_px)
        # a collapsible pane can be dragged below its minimum, to 0
        self.widget.setCollapsible(idx, min_px <= 1)


class GridBox(GridStretchMixin, ContainerBase):
    def __init__(self, rows=1, columns=1):
        super(GridBox, self).__init__()

        w = QtGui.QWidget()
        layout = QtGui.QGridLayout()
        w.setLayout(layout)
        self.widget = w
        self.tbl = {}
        # NOTE: the layout can't be asked, because it never shrinks
        self.num_rows = rows
        self.num_cols = columns

    def resize_grid(self, rows, columns):
        self.num_rows = rows
        self.num_cols = columns
        self._apply_stretch()

    def set_row_spacing(self, val):
        self.widget.layout().setVerticalSpacing(val)

    def set_column_spacing(self, val):
        self.widget.layout().setHorizontalSpacing(val)

    def set_spacing(self, val):
        self.set_row_spacing(val)
        self.set_column_spacing(val)

    def get_row_column_count(self):
        return self.num_rows, self.num_cols

    def _apply_stretch(self):
        layout = self.widget.layout()
        # NOTE: the layout never shrinks, and an empty row or column
        # also takes space if it has a stretch
        for i in range(max(self.num_rows, layout.rowCount())):
            layout.setRowStretch(i, self._stretch[0].get(i, 0)
                                 if i < self.num_rows else 0)
        for i in range(max(self.num_cols, layout.columnCount())):
            layout.setColumnStretch(i, self._stretch[1].get(i, 0)
                                    if i < self.num_cols else 0)
        # A row can't get higher than its widgets, if none of them can (e.g.
        # buttons), unless they have an alignment.  They stay in the center,
        # as without it.
        fixed = (QtGui.QSizePolicy.Fixed, QtGui.QSizePolicy.Maximum)
        for (row, col), child in self.tbl.items():
            w = child.get_widget()
            policy = w.sizePolicy()
            align = QtCore.Qt.AlignmentFlag(0)
            if row in self._stretch[0] and policy.verticalPolicy() in fixed:
                align |= QtCore.Qt.AlignVCenter
            if col in self._stretch[1] and policy.horizontalPolicy() in fixed:
                align |= QtCore.Qt.AlignHCenter
            item = layout.itemAt(layout.indexOf(w))
            if item is not None and item.alignment() != align:
                item.setAlignment(align)
                # NOTE: the item has cached the maximum size
                w.updateGeometry()

    def add_widget(self, child, row, col):
        # NOTE: rows and columns are counted from 0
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
        self.widget.layout().addWidget(w, row, col)
        self._apply_stretch()
        self.make_callback('widget-added', child)

    def remove(self, child, delete=False):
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
        num_rows, num_cols = self.get_row_column_count()

        if widgets is not None:
            if len(widgets) != num_cols:
                raise ValueError("Number of widgets ({}) != number of columns ({})".format(len(widgets), num_cols))

        index = min(index, num_rows)
        if index < num_rows:
            self._row_inserted(index)
        self.resize_grid(num_rows + 1, num_cols)

        # handle case where user inserts row before the end of the gridbox
        if index < num_rows:
            # shift key/value pairs down to make the row empty at index
            for i in range(num_rows - 1, index - 1, -1):
                for j in range(num_cols):
                    key = (i, j)
                    if key in self.tbl:
                        child = self.tbl.pop(key)
                        self.tbl[(i + 1, j)] = child
                        # move actual widget down in QGridLayout
                        w = child.get_widget()
                        self._remove(w)
                        self.widget.layout().addWidget(w, i + 1, j)
            self._apply_stretch()

        if widgets is not None:
            for j in range(num_cols):
                child = widgets[j]
                self.add_widget(child, index, j)

    def append_row(self, widgets):
        num_rows, num_cols = self.get_row_column_count()
        return self.insert_row(num_rows, widgets)

    def delete_row(self, index):
        num_rows, num_cols = self.get_row_column_count()
        if index < 0 or index >= num_rows:
            raise ValueError("Index ({}) out of bounds ({})".format(index, num_rows))

        # remove widgets in row to be deleted from table
        for j in range(num_cols):
            key = (index, j)
            if key in self.tbl:
                child = self.tbl.pop(key)
                child.hide()
                self.remove(child)

        self._row_deleted(index)
        self.resize_grid(num_rows - 1, num_cols)

        if index < num_rows - 1:
            # if not removing very last row, shift key/value pairs up
            for i in range(index + 1, num_rows):
                for j in range(num_cols):
                    key = (i, j)
                    if key in self.tbl:
                        child = self.tbl.pop(key)
                        self.tbl[(i - 1, j)] = child
                        # move actual widget up in QGridLayout
                        w = child.get_widget()
                        self._remove(w)
                        self.widget.layout().addWidget(w, i - 1, j)
            self._apply_stretch()


class ToolbarAction(WidgetBase):
    def __init__(self):
        super(ToolbarAction, self).__init__()

        self.widget = None
        self.enable_callback('activated')

    def _cb_redirect(self, *args):
        if self.widget.isCheckable():
            tf = self.widget.isChecked()
            self.make_callback('activated', tf)
        else:
            self.make_callback('activated')

    def set_state(self, tf):
        self.widget.setChecked(tf)

    def get_state(self):
        return self.widget.isChecked()


class _MenuDrag(QtCore.QObject):
    """Closes a menu, that was opened by pressing the mouse button on a
    label, if the button is released off the menu and the label.

    (Qt chooses the item if it is released on one, but doesn't always
    close the menu otherwise.)  Install this as an event filter of the
    application while the menu is open.

    Parameters
    ----------
    menu_w : `QMenu`
        The menu

    label_w : `QWidget`
        The widget that was pressed
    """
    def __init__(self, menu_w, label_w):
        super().__init__()

        self.menu_w = menu_w
        self.label_w = label_w
        self.pressed = True

    def eventFilter(self, obj, event):
        if (self.pressed and isinstance(obj, QtGui.QWidget) and
                event.type() == QtCore.QEvent.MouseButtonRelease):
            # only the first release ends the drag
            self.pressed = False
            if hasattr(event, 'globalPosition'):
                pos = event.globalPosition().toPoint()
            else:
                pos = event.globalPos()
            widgets = [self.label_w, self.menu_w]
            widgets.extend(self.menu_w.findChildren(QtGui.QMenu))
            if not any(w.isVisible() and
                       w.rect().contains(w.mapFromGlobal(pos))
                       for w in widgets):
                self.menu_w.close()
        return False


class Toolbar(ContainerBase):
    def __init__(self, orientation='horizontal'):
        super(Toolbar, self).__init__()

        w = QtGui.QToolBar()
        if orientation == 'horizontal':
            w.setOrientation(QtCore.Qt.Horizontal)
        else:
            w.setOrientation(QtCore.Qt.Vertical)
        self.widget = w
        self._set_name(self.widget)
        self._menu = None
        myname = self._get_name()
        self.widget.setStyleSheet(
            """
            #%s { padding: 0; spacing: 1; }\n
            #%s QToolButton { padding: 2; margin: 0; }\n
            """ % (myname, myname))

    def add_action(self, text, toggle=False, iconpath=None, iconsize=None):
        child = ToolbarAction()
        if iconpath is not None:
            wd, ht = 24, 24
            if iconsize is not None:
                wd, ht = iconsize
            iconw = QtHelp.get_icon(iconpath, size=(wd, ht))
            action = self.widget.addAction(iconw, text,
                                           child._cb_redirect)
            if text is not None and len(text) > 0:
                self.widget.setToolButtonStyle(QtCore.Qt.ToolButtonTextUnderIcon)
        else:
            action = self.widget.addAction(text, child._cb_redirect)
        action.setCheckable(toggle)
        child.widget = action
        self.add_ref(child)
        return child

    def add_widget(self, child):
        self.add_ref(child)
        w = child.get_widget()
        # in toolbars, generally don't want widgets to take up any more
        # space than necessary
        w.setSizePolicy(QtGui.QSizePolicy.Fixed,
                        QtGui.QSizePolicy.Fixed)
        self.widget.addWidget(w)
        self.make_callback('widget-added', child)

    def add_menu(self, text, menu=None, mtype='tool'):
        if menu is None:
            menu = Menu()
        if mtype == 'tool':
            child = self.add_action(text)
        else:
            child = Label(text, style='clickable', menu=menu)
            self.add_widget(child)
            child.add_callback('activated', self._popup_menu_cb, menu)
            return menu

        child.add_callback('activated', lambda w: menu.popup())
        return menu

    def _popup_menu_cb(self, child, menu):
        # NOTE: popup() returns when the menu is closed
        drag = _MenuDrag(menu.get_widget(), child.get_widget())
        app = QtGui.QApplication.instance()
        app.installEventFilter(drag)
        try:
            menu.popup()
        finally:
            app.removeEventFilter(drag)

    def add_separator(self):
        self.widget.addSeparator()

    def add_spacer(self):
        spacer = QtGui.QWidget()
        spacer.setSizePolicy(QtGui.QSizePolicy.Expanding,
                             QtGui.QSizePolicy.Expanding)
        self.widget.addWidget(spacer)


# default pixel size for icons in menus/menubars
_menu_icon_size = (16, 16)


def _get_menu_icon(iconpath, iconsize=None):
    wd, ht = iconsize if iconsize is not None else _menu_icon_size
    return QtHelp.get_icon(iconpath, size=(wd, ht))


class MenuAction(WidgetBase):
    def __init__(self, text=None, checkable=False, iconpath=None,
                 iconsize=None, icon_only=False):
        super(MenuAction, self).__init__()

        self.widget = None
        self.text = text
        self.checkable = checkable
        self.iconpath = iconpath
        self.iconsize = iconsize
        # if True, show only the icon where the backend can render it,
        # falling back to the text otherwise
        self.icon_only = icon_only
        self.enable_callback('activated')

    def set_icon(self, iconpath, iconsize=None):
        self.iconpath = iconpath
        if iconsize is not None:
            self.iconsize = iconsize
        if self.widget is not None:
            self.widget.setIcon(_get_menu_icon(iconpath, self.iconsize))

    def set_state(self, tf):
        if not self.checkable:
            raise ValueError("Not a checkable menu item")
        self.widget.setChecked(tf)

    def get_state(self):
        return self.widget.isChecked()

    def _cb_redirect(self, *args):
        if self.widget.isCheckable():
            tf = self.widget.isChecked()
            self.make_callback('activated', tf)
        else:
            self.make_callback('activated')


class Menu(ContainerBase):
    def __init__(self):
        super(Menu, self).__init__()

        # NOTE: this get's overwritten if created from Menubar
        self.widget = QtGui.QMenu()
        if hasattr(self.widget, 'setToolTipsVisible'):
            # only for QT >= 5.1
            self.widget.setToolTipsVisible(True)
        self.menus = Bunch.Bunch(caseless=True)

    def add_widget(self, child):
        if child.iconpath is not None:
            icon = _get_menu_icon(child.iconpath, child.iconsize)
            disp = '' if child.icon_only else (child.text or '')
            w = self.widget.addAction(icon, disp,
                                      lambda: child._cb_redirect())
            if child.icon_only and child.text:
                # keep the label accessible (hover) even when only the icon
                # shows; do NOT use setIconText -- an empty text() falls back
                # to iconText, which would make the menu draw the label again
                w.setToolTip(child.text)
        else:
            w = self.widget.addAction(child.text, lambda: child._cb_redirect())
        if child.checkable:
            w.setCheckable(True)
        child.widget = w
        self.add_ref(child)
        self.make_callback('widget-added', child)

    def add_name(self, name, checkable=False, iconpath=None, iconsize=None,
                 icon_only=False):
        child = MenuAction(text=name, checkable=checkable, iconpath=iconpath,
                           iconsize=iconsize, icon_only=icon_only)
        self.add_widget(child)
        return child

    def add_menu(self, name, iconpath=None, iconsize=None, icon_only=False):
        if iconpath is not None:
            icon = _get_menu_icon(iconpath, iconsize)
            menu_w = self.widget.addMenu(icon, '' if icon_only else name)
            if icon_only:
                menu_w.menuAction().setToolTip(name)
        else:
            menu_w = self.widget.addMenu(name)
        child = Menu()
        child.widget = menu_w
        self.add_ref(child)
        self.menus[name] = child
        return child

    def add_separator(self):
        self.widget.addSeparator()

    def popup(self, widget=None):
        if widget is not None:
            w = widget.get_widget()
            if w.isEnabled():
                if hasattr(self.widget, 'exec_'):
                    # PySide2
                    self.widget.exec_(w.mapToGlobal(QtCore.QPoint(0, 0)))
                else:
                    self.widget.exec(w.mapToGlobal(QtCore.QPoint(0, 0)))
        else:
            if self.widget.isEnabled():
                if hasattr(self.widget, 'exec_'):
                    # PySide2
                    self.widget.exec_(QCursor.pos())
                else:
                    self.widget.exec(QCursor.pos())

    def get_menu(self, name):
        return self.menus[name]


class Menubar(ContainerBase):
    def __init__(self):
        super(Menubar, self).__init__()

        self.widget = QtGui.QMenuBar()
        if hasattr(self.widget, 'setNativeMenuBar'):
            self.widget.setNativeMenuBar(True)
        self.menus = Bunch.Bunch(caseless=True)

    def add_widget(self, child, name, iconpath=None, iconsize=None,
                   icon_only=False):
        if not isinstance(child, Menu):
            raise ValueError("child widget needs to be a Menu object")
        # NOTE: Qt's menubar style always renders a top-level entry as
        # icon-only when an icon is present, so icon_only has no additional
        # effect here; the name is retained as the accessible/fallback label.
        if iconpath is not None:
            menu_w = self.widget.addMenu(_get_menu_icon(iconpath, iconsize),
                                         name)
        else:
            menu_w = self.widget.addMenu(name)
        child.widget = menu_w
        self.add_ref(child)
        self.menus[name] = child
        self.make_callback('widget-added', child)
        return child

    def add_name(self, name, iconpath=None, iconsize=None, icon_only=False):
        # NOTE: see add_widget -- Qt renders top-level menubar entries as
        # icon-only when an icon is present
        if iconpath is not None:
            menu_w = self.widget.addMenu(_get_menu_icon(iconpath, iconsize),
                                         name)
        else:
            menu_w = self.widget.addMenu(name)
        child = Menu()
        child.widget = menu_w
        self.add_ref(child)
        self.menus[name] = child
        return child

    def get_menu(self, name):
        return self.menus[name]


class TopLevelMixin:

    def __init__(self, title=None):

        self.widget.closeEvent = lambda event: self._quit(event)
        self.widget.destroyed = self._destroyed_cb

        if title is not None:
            self.widget.setWindowTitle(title)

        self.enable_callback('close')

    def _quit(self, event):
        # event.accept()
        # let application decide how to handle this
        event.ignore()
        self.close()

    def _closeEvent(self, *args):
        self.close()

    def close(self):
        # self.widget.deleteLater()
        # self.widget = None
        self.make_callback('close')

    def _destroyed_cb(self, event, *args):
        event.accept()

    def raise_(self):
        self.widget.raise_()
        self.widget.activateWindow()

    def lower(self):
        self.widget.lower()

    def focus(self):
        self.widget.raise_()
        self.widget.activateWindow()

    def move(self, x, y):
        self.widget.move(x, y)

    def maximize(self):
        self.widget.showMaximized()

    def unmaximize(self):
        self.widget.showNormal()

    def is_maximized(self):
        return self.widget.isMaximized()

    def fullscreen(self):
        self.widget.showFullScreen()

    def unfullscreen(self):
        self.widget.showNormal()

    def is_fullscreen(self):
        return self.widget.isFullScreen()

    def iconify(self):
        self.hide()

    def uniconify(self):
        self.widget.showNormal()

    def set_title(self, title):
        self.widget.setWindowTitle(title)


class MDIWindow(TopLevelMixin, WidgetBase):
    def __init__(self, parent, child, title='', iconpath=None):
        """NOTE: this widget is not meant to be instantiated except *inside*
        of MDIWidget implementation.
        """
        WidgetBase.__init__(self)
        self.parent = parent
        w = QtGui.QMdiSubWindow(parent.get_widget())
        if not parent.closable:
            # no close button, and no Close in the system menu
            flags = (QtCore.Qt.WindowType.CustomizeWindowHint |
                     QtCore.Qt.WindowType.WindowTitleHint |
                     QtCore.Qt.WindowType.WindowSystemMenuHint |
                     QtCore.Qt.WindowType.WindowMinMaxButtonsHint)
            w.setWindowFlags(flags)
            menu = w.systemMenu()
            close_keys = QtHelp.QKeySequence.keyBindings(
                QtHelp.QKeySequence.StandardKey.Close)
            if menu is not None and len(close_keys) > 0:
                for action in menu.actions():
                    if action.shortcuts() == close_keys:
                        menu.removeAction(action)
                # (and the separator that was above it)
                actions = menu.actions()
                if len(actions) > 0 and actions[-1].isSeparator():
                    menu.removeAction(actions[-1])
        # replace Qt logo from subwindow
        if iconpath is None:
            iconpath = app_icon_path
        w.setWindowIcon(QIcon(iconpath))
        #w.setFocusPolicy(QtCore.Qt.StrongFocus)
        self.widget = w

        child_w = child.get_widget()
        # what size does the widget want to be?
        wd, ht = child_w.width(), child_w.height()
        w.setWidget(child_w)
        w.resize(wd, ht)

        # NOTE: we fire the page-switch callback by intercepting the
        # focus event on the subwindow, rather than off of the
        # subWindowActivated signal because the latter fires if
        # the widget accepts focus when the mouse enters the window,
        # whereas this approach one actually has to click in the window
        # or title bar.

        def _focus_cb(event):
            if event.gotFocus():
                self.parent._cb_redirect(self.widget)

        parent_w = parent.get_widget()
        parent_w.addSubWindow(w)

        w.focusInEvent = _focus_cb
        # Monkey-patching the widget to take control of resize and move
        # events
        w._resizeEvent = w.resizeEvent
        w.resizeEvent = lambda event: self._window_resized(event, w, child)
        w._moveEvent = w.moveEvent
        w.moveEvent = lambda event: self._window_moved(event, w, child)
        # (TopLevelMixin handles the close event: see _quit())
        # attach title to child
        child.extdata.tab_title = title

        TopLevelMixin.__init__(self, title=title)

        # does child have a previously saved size
        size = child.extdata.get('mdi_size', None)
        if size is not None:
            wd, ht = size
            w.resize(wd, ht)

        # does child have a previously saved position
        pos = child.extdata.get('mdi_pos', None)
        if pos is not None:
            x, y = pos
            w.move(x, y)

        child.show()
        w.show()

    def _restore(self):
        if self.widget.isMaximized() or self.widget.isMinimized():
            self.widget.showNormal()

    def resize(self, wd, ht):
        # NOTE: otherwise it would still count as minimized or maximized
        self._restore()
        self.widget.resize(wd, ht)

    def move(self, x, y):
        if self.widget.isMaximized():
            self._restore()
        self.widget.move(x, y)

    def iconify(self):
        self.widget.showMinimized()

    def set_icon(self, iconpath):
        self.widget.setWindowIcon(QIcon(iconpath))

    def _window_resized(self, event, subwin, child):
        qsize = event.size()
        wd, ht = qsize.width(), qsize.height()
        # save size into child widget metadata
        child.extdata.mdi_size = (wd, ht)
        subwin._resizeEvent(event)

    def _window_moved(self, event, subwin, child):
        qpos = event.pos()
        x, y = qpos.x(), qpos.y()
        # save position into child widget metadata
        child.extdata.mdi_pos = (x, y)
        subwin._moveEvent(event)

    def _quit(self, event):
        # let the application deal with this if desired in the
        # page-close callback of the MDIWidget (made from our 'close')
        event.ignore()
        if self.parent.closable:
            self.close()


class TopLevel(TopLevelMixin, ContainerBase):

    def __init__(self, title=None, iconpath=None, closeable=True):
        ContainerBase.__init__(self)

        widget = QtHelp.TopLevel()
        if not closeable:
            # drop the title bar's close button.  Whether it is honoured
            # is up to the window manager -- the 'close' callback should
            # still do something sane where it isn't.
            widget.setWindowFlags(widget.windowFlags() &
                                  ~QtCore.Qt.WindowType.WindowCloseButtonHint)

        if iconpath is None:
            iconpath = app_icon_path
        widget.setWindowIcon(QIcon(iconpath))
        self.widget = widget
        box = QtGui.QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        widget.setLayout(box)

        TopLevelMixin.__init__(self, title=title)

    def set_widget(self, child):
        self.remove_all()
        self.add_ref(child)
        child_w = child.get_widget()
        self.widget.layout().addWidget(child_w)
        self.make_callback('widget-added', child)

    def set_icon(self, iconpath):
        # NOTE: not guaranteed to work after the window is created because
        # this can be rendered by the window manager. Better to use the
        # constructor 'iconpath' parameter
        self.widget.setWindowIcon(QIcon(iconpath))


def _drain_socket(sock):
    """Read whatever the signal wakeup fd wrote, so it doesn't pile up."""
    try:
        sock.recv(4096)
    except (BlockingIOError, InterruptedError, OSError):
        pass


class Application(Callback.Callbacks):

    def __init__(self, logger=None, settings=None, ws_sock=None):
        global _app
        super(Application, self).__init__()

        self.logger = logger
        if settings is None:
            settings = Settings.SettingGroup(logger=self.logger)
        self.settings = settings
        self.settings.add_defaults(use_opengl=False)

        self.window_list = []
        self.window_dict = {}
        self.wincnt = 0
        if self.settings.get('use_opengl', False):
            # ensure we are using correct version of opengl
            # NOTE: On MacOSX w/Qt it is necessary to set the default OpenGL
            # profile BEFORE creating the QApplication object, because it
            # shares the OpenGL context
            QtHelp.set_default_opengl_context()

        # NOTE: the default value of "PassThrough" allows odd scaling
        # factors that can make text and icon rendering look terrible
        # on some platforms
        if QtHelp.have_pyqt6 or QtHelp.have_pyside6:
            QtGui.QApplication.setHighDpiScaleFactorRoundingPolicy(
                QtCore.Qt.HighDpiScaleFactorRoundingPolicy.Floor)
        #QtGui.QApplication.setAttribute(QtCore.Qt.AA_DisableHighDpiScaling, True)

        # NOTE: under Wayland, Qt warns harmlessly (a Qt bug) about its
        # text input focus ("QWaylandTextInputv3::disableSurface ... Trying
        # to disable ... but 0x0 is focused"), e.g. when the viewer takes
        # the focus from an entry as the pointer enters it.  Rules in the
        # QT_LOGGING_RULES environment variable take precedence over these,
        # so the messages can be turned back on.
        QtCore.QLoggingCategory.setFilterRules(
            "qt.qpa.wayland.textinput=false")

        app = QtGui.QApplication([])
        # app.lastWindowClosed.connect(lambda *args: self._quit())
        self._qtapp = app
        _app = self

        # Get screen size
        screen = app.primaryScreen()
        rect = screen.availableGeometry()
        size = rect.size()
        self.screen_wd = size.width()
        self.screen_ht = size.height()

        # Get screen resolution
        xdpi = screen.physicalDotsPerInchX()
        ydpi = screen.physicalDotsPerInchY()
        self.screen_res = max(xdpi, ydpi)

        for name in ('close', 'shutdown'):
            self.enable_callback(name)

    def get_screen_size(self):
        return (self.screen_wd, self.screen_ht)

    def process_events(self):
        self._qtapp.processEvents()

    def process_end(self):
        # exit() rather than quit(): see note in quit() -- on Qt6 quit() is
        # cancelled by windows that ignore their close event
        self._qtapp.exit(0)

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
        return QtHelp.Timer()

    def get_url(self):
        return None

    def is_web_backend(self):
        return False

    def open_url(self, url):
        """Open *url* in the user's web browser (desktop backend)."""
        import webbrowser
        webbrowser.open(url, new=2)

    def register_font(self, family, path, weight='normal', style='normal'):
        f_key = font_asst.add_loadable_font(path, family, style=style,
                                            weight=weight)
        QtHelp.load_font(f_key)

    def set_default_font(self, family, size=None, weight=None, style=None):
        font_asst.add_alias('sans', family.lower())

    def mainloop(self):
        import signal

        with self._interruptible() as state:
            self._qtapp.exec()

        # Re-raise so ``try: app.mainloop() except KeyboardInterrupt:``
        # works the way it would for any other Python program.  Only for
        # SIGINT, and only when the handler that ran was ours -- if the
        # application installed its own, it has already decided what an
        # interrupt means.  SIGTERM asks for a clean exit, not an
        # exception, so it just returns.
        if state.get('signum') == signal.SIGINT:
            raise KeyboardInterrupt()

    @contextlib.contextmanager
    def _interruptible(self):
        """Make the event loop respond to SIGINT (^C) and SIGTERM.

        Qt blocks inside ``QApplication.exec()``, which is C code: the OS
        delivers the signal and Python records it, but the interpreter
        never regains control to run the handler, so ^C appears to do
        nothing.  ``signal.set_wakeup_fd`` fixes that without polling --
        the C-level handler writes a byte to a socket, which wakes the
        Qt loop through a ``QSocketNotifier``; servicing that (Python)
        callback lets the pending handler run, and it stops the loop.

        Everything is restored on the way out, and an existing handler
        is left alone -- an embedding application that installed its own
        SIGINT handling keeps it.
        """
        import signal
        import socket

        if threading.current_thread() is not threading.main_thread():
            # signal handling is only available on the main thread
            yield {}
            return

        # records which signal stopped the loop, so mainloop() can
        # re-raise KeyboardInterrupt for the caller
        state = {}

        def _stop(signum, frame):
            state['signum'] = signum
            self.quit()

        installed = []
        for signum in (signal.SIGINT, signal.SIGTERM):
            try:
                current = signal.getsignal(signum)
            except (ValueError, OSError):
                continue
            # don't stomp on a handler somebody else installed
            if current not in (signal.default_int_handler, signal.SIG_DFL):
                continue
            try:
                signal.signal(signum, _stop)
            except (ValueError, OSError):
                continue
            installed.append((signum, current))

        # The wakeup socket is set up whether or not we installed a
        # handler of our own: it is what makes *any* Python signal
        # handler able to run while the loop is blocked, including one
        # an embedding application installed itself.
        rsock = wsock = None
        notifier = None
        old_fd = -1
        try:
            rsock, wsock = socket.socketpair()
            for sock in (rsock, wsock):
                sock.setblocking(False)
            old_fd = signal.set_wakeup_fd(wsock.fileno())
            if old_fd != -1:
                # somebody else (asyncio, say) owns the wakeup fd --
                # give it straight back rather than fight over it
                signal.set_wakeup_fd(old_fd)
                old_fd = -1
            else:
                notifier = QtCore.QSocketNotifier(
                    rsock.fileno(), QtCore.QSocketNotifier.Type.Read)
                # draining is enough: returning to Python is what lets
                # the pending signal handler run
                notifier.activated.connect(
                    lambda *args: _drain_socket(rsock))
        except (ValueError, OSError):
            pass

        try:
            yield state
        finally:
            if notifier is not None:
                notifier.setEnabled(False)
                try:
                    signal.set_wakeup_fd(-1)
                except (ValueError, OSError):
                    pass
            for signum, handler in installed:
                try:
                    signal.signal(signum, handler)
                except (ValueError, OSError):
                    pass
            for sock in (rsock, wsock):
                if sock is not None:
                    sock.close()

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

        # NOTE: use exit() rather than quit().  On Qt6, QApplication.quit()
        # sends a close event to every top-level window and cancels the quit
        # if any window ignores it -- and our TopLevel windows ignore close
        # events by default (see TopLevelMixin._quit), so quit() would never
        # terminate the event loop.  exit() unconditionally leaves exec().
        self._qtapp.exit(0)


class Dialog(TopLevelMixin, WidgetBase):

    def __init__(self, title='', flags=DIALOG_FLAGS_ONTOP,
                 buttons=[], parent=None, modal=False, autoclose=False):
        WidgetBase.__init__(self)

        if parent is not None:
            parent = parent.get_widget()
        dialog = QtGui.QDialog(parent)
        if flags is not None and flags & DIALOG_FLAGS_ONTOP:
            # a Tool window floats above its parent (like gtk's transient-for)
            dialog.setWindowFlags(QtCore.Qt.WindowType.Tool)
        dialog.setModal(modal)
        self.widget = dialog
        self.buttons = []

        vbox = QtGui.QVBoxLayout()
        vbox.setContentsMargins(0, 0, 0, 0)
        self.widget.setLayout(vbox)

        TopLevelMixin.__init__(self, title=title)

        self.content = VBox()
        vbox.addWidget(self.content.get_widget(), stretch=1)

        # buttons (a ButtonBox gives a tidy, uniform-width button row)
        hbox = ButtonBox()
        hbox.set_padding(5)
        hbox.set_spacing(4)
        self.buttonbox = hbox
        vbox.addWidget(hbox.get_widget(), stretch=0)

        if len(buttons) > 0:
            for name, val in buttons:
                btn = Button(name)
                self.add_button(btn, val)

            # self.widget.closeEvent = lambda event: self.delete()

        self.enable_callback('activated')

        if autoclose:
            self.add_callback('close', lambda w: w.hide())

    def _cb_redirect(self, w, val):
        self.make_callback('activated', val)

    def get_content_area(self):
        return self.content

    def add_button(self, btn, val):
        self.buttons.append(btn)

        btn.add_callback('activated', self._cb_redirect, val)
        self.buttonbox.add_widget(btn)

    def popup(self, parent=None):
        if parent is not None:
            self.widget.setParent(parent.get_widget())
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
            self.set_title(title)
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
        vbox.add_widget(tw, stretch=1)
        vbox.add_widget(tw)


class ColorDialog(TopLevelMixin, WidgetBase):
    """A color selection dialog."""
    def __init__(self, title='', initial_color='blue',
                 parent=None, modal=False):
        WidgetBase.__init__(self)

        if parent is not None:
            parent = parent.get_widget()
        self.widget = QtGui.QColorDialog(parent)
        self.widget.setModal(modal)
        self.set_color(initial_color)
        self.widget.colorSelected.connect(self._cb_redirect)
        self.widget.currentColorChanged.connect(self._cb_changed)
        self._chosen_color = self.get_color(format='tuple')

        TopLevelMixin.__init__(self, title=title)

        for name in ['activated', 'pick']:
            self.enable_callback(name)

    def _cb_redirect(self, q_color):
        r, g, b, a = q_color.getRgbF()
        self._chosen_color = (r, g, b, a)
        self.make_callback('activated', self._chosen_color)

    def _cb_changed(self, q_color):
        r, g, b, a = q_color.getRgbF()
        self.make_callback('pick', (r, g, b, a))

    def get_color(self, format='tuple'):
        if format == 'tuple':
            return self._chosen_color
        if format == 'hex':
            return colors.get_hex(self._chosen_color[:3])
        raise ValueError(f"bad format type: '{format}'; should be 'tuple' or 'hex'")

    def set_color(self, color):
        (r, g, b) = colors.resolve_color(color)
        self._chosen_color = (r, g, b)
        q_color = QtHelp.get_color((r, g, b), 1.0)
        self.widget.setCurrentColor(q_color)

    def popup(self, parent=None):
        if parent is not None:
            self.widget.setParent(parent.get_widget())
        self.widget.open()


class FileDialog(TopLevelMixin, WidgetBase):
    """A file/directory selection dialog."""
    def __init__(self, title='', parent=None, modal=False):
        WidgetBase.__init__(self)

        if parent is not None:
            parent = parent.get_widget()
        self.widget = QtGui.QFileDialog(parent)
        self.widget.setFileMode(QtGui.QFileDialog.AnyFile)  # default, unless changed
        self.widget.setModal(modal)
        self.widget.filesSelected.connect(self._cb_redirect)
        self.filter_dict = dict()

        TopLevelMixin.__init__(self, title=title)

        for name in ['activated']:
            self.enable_callback(name)

    def set_mode(self, mode):
        self.widget.setOption(QtGui.QFileDialog.ShowDirsOnly, False)
        if mode == 'save':
            self.widget.setFileMode(QtGui.QFileDialog.AnyFile)
            self.widget.setAcceptMode(QtGui.QFileDialog.AcceptSave)
        elif mode == 'file':
            self.widget.setFileMode(QtGui.QFileDialog.ExistingFile)
        elif mode == 'files':
            self.widget.setFileMode(QtGui.QFileDialog.ExistingFiles)
        elif mode == 'directory':
            self.widget.setFileMode(QtGui.QFileDialog.Directory)
            self.widget.setOption(QtGui.QFileDialog.ShowDirsOnly, True)

    def set_directory(self, path):
        if not os.path.isdir(path):
            raise ValueError(f"{path} does not seem to be an existing directory")
        self.widget.setDirectory(path)

    def set_filename(self, path):
        if os.path.isdir(path):
            return self.set_directory(path)

        _dir, filename = os.path.split(path)
        if len(_dir) > 0:
            if not os.path.isdir(_dir):
                raise ValueError(f"{_dir} does not seem to be an existing directory")
            self.widget.setDirectory(_dir)
        self.widget.selectFile(filename)

    def clear_filters(self):
        self.filter_dict = dict()
        self.widget.setNameFilter("")

    def add_ext_filter(self, category, file_ext):
        exts = self.filter_dict.setdefault(category, [])
        if not file_ext.startswith('.'):
            file_ext = '.' + file_ext
        exts.append(f"*{file_ext}")

        # if several categories, one filter for all of them (the one shown
        # at first), then one for each, then one for all files
        filters = ["{} ({})".format(category, ' '.join(exts))
                   for category, exts in self.filter_dict.items()]
        if len(filters) > 1:
            all_exts = [ext for exts in self.filter_dict.values()
                        for ext in exts]
            filters.insert(0, "{} ({})".format(', '.join(self.filter_dict),
                                               ' '.join(all_exts)))
        filters.append("All files (*)")
        self.widget.setNameFilters(filters)

    def _cb_redirect(self, paths):
        if len(paths) > 0:
            self.make_callback('activated', paths)

    def popup(self, parent=None):
        if parent is not None:
            self.widget.setParent(parent.get_widget())
        self.widget.open()


class DragPackage:
    def __init__(self, src_widget):
        self.src_widget = src_widget
        self._drag = QtHelp.QDrag(self.src_widget)
        self._data = QtCore.QMimeData()
        self._drag.setMimeData(self._data)

    def set_uris(self, urls):
        _urls = [QtCore.QUrl(url) for url in urls]
        self._data.setUrls(_urls)

    def set_text(self, text):
        self._data.setText(text)

    def start_drag(self):
        self._drag.exec(QtCore.Qt.MoveAction)


# MODULE FUNCTIONS

def name_mangle(name, pfx=''):
    newname = []
    for c in name.lower():
        if not (c.isalpha() or c.isdigit() or (c == '_')):
            newname.append('_')
        else:
            newname.append(c)
    return pfx + ''.join(newname)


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


def make_widget(title, wtype):
    if wtype == 'label':
        w = Label(title)
        w.widget.setAlignment(QtCore.Qt.AlignRight)
    elif wtype == 'llabel':
        w = Label(title)
        w.widget.setAlignment(QtCore.Qt.AlignLeft)
    elif wtype in ('textentry', 'entry'):
        w = TextEntry()
        # w.widget.setMaxLength(12)
    elif wtype in ('textentryset', 'entryset'):
        w = TextEntrySet()
        # w.widget.setMaxLength(12)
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


def build_info(captions, orientation='vertical'):
    # numrows = len(captions)
    numcols = reduce(lambda acc, tup: max(acc, len(tup)), captions, 0)
    if (numcols % 2) != 0:
        raise ValueError("Column spec is not an even number")
    numcols = int(numcols // 2)

    widget = QtGui.QWidget()
    table = QtGui.QGridLayout()
    widget.setLayout(table)
    table.setVerticalSpacing(2)
    table.setHorizontalSpacing(4)
    table.setContentsMargins(2, 2, 2, 2)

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
                table.addWidget(w.widget, row, col)
                wb[name] = w
            col += 1
        row += 1

    w = wrap(widget)
    w = hadjust(w, orientation=orientation)

    return w, wb


def wrap(native_widget):
    wrapper = WidgetBase()
    wrapper.widget = native_widget
    return wrapper


# The public TableView is the QTableWidget-based implementation.  It lives in
# its own module and imports the shared symbols above (WidgetBase,
# _CellWrapper, _CELL_WIDGETS); importing it here -- after those are defined
# -- both exposes ``Widgets.TableView`` and avoids an import cycle.
from ginga.qtw._tableview import TableView  # noqa: E402,F401

# END
