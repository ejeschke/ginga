#
# GtkHelp.py -- customized Gtk3 widgets
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import contextlib
import warnings
import sys
import os.path
import math
import random
import time

import numpy as np

from ginga.misc import Bunch, Callback
from ginga.fonts import font_asst
from ginga.gw.dial import DialMixin, IndexDialMixin, ValueDialMixin
from ginga.gw.mdi import MDI_BACKGROUND, MDIStateMixin
from ginga.gw.toolbar import ToolbarScrollerMixin
from ginga.util.paths import icondir, app_icon_path
import ginga.toolkit
from ginga.util import icon_helper

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk  # noqa
from gi.repository import Gdk  # noqa
from gi.repository import GLib  # noqa
from gi.repository import Gio  # noqa
from gi.repository import GdkPixbuf  # noqa
from gi.repository import GObject  # noqa
from gi.repository import Pango  # noqa

ginga.toolkit.use('gtk3')

DND_TARGET_TYPE_TEXT = 0
DND_TARGET_TYPE_URIS = 1


class WidgetMask:
    def __init__(self, *args):
        self.cb_fn = None
        self.cb_args = []
        self.cb_kwdargs = {}

        # >0 while we make changes ourselves
        self._masked = 0

    def sconnect(self, signal, cb_fn, *args, **kwdargs):
        self.cb_fn = cb_fn
        self.cb_args = args
        self.cb_kwdargs = kwdargs

        self.connect(signal, self.cb)

    @contextlib.contextmanager
    def masked(self):
        """While in this context, the signal doesn't call our callback.

        This is for changes made by the program: only the user's call it.
        """
        self._masked += 1
        try:
            yield
        finally:
            self._masked -= 1

    def cb(self, *args):
        if self._masked > 0:
            return

        newargs = list(args)
        newargs.extend(self.cb_args)
        kwdargs = self.cb_kwdargs.copy()
        return self.cb_fn(*newargs, **kwdargs)


def is_wayland():
    """True if we are running on a Wayland display."""
    display = Gdk.Display.get_default()
    return display is not None and 'wayland' in type(display).__name__.lower()


# drag target of a Gtk.Notebook tab
NOTEBOOK_TAB_TARGET = 'GTK_NOTEBOOK_TAB'


def _tab_catch_motion(widget, context, x, y, time):
    Gdk.drag_status(context, Gdk.DragAction.MOVE, time)
    return True


def _tab_catch_drop(widget, context, x, y, time):
    # NOTE: report success, so that the notebook the tab came from
    # just puts it back
    if _tab_dnd_debug():
        print("tab_dnd: tab dropped on a window, not taken: cancelled",
              file=sys.stderr, flush=True)
    Gtk.drag_finish(context, True, False, time)
    return True


def _tab_dnd_debug():
    return bool(os.environ.get('GINGA_TABDND_DEBUG', ''))


def install_tab_drop_catcher(window):
    """Make `window` take a notebook tab dropped anywhere in it that
    nothing else took, which cancels the drag.

    Without this, Gtk treats a tab dropped in our own window on a place
    that doesn't take it as dropped outside of the application, and
    asks for a new window for it ("create-window").
    """
    targets = [Gtk.TargetEntry.new(NOTEBOOK_TAB_TARGET,
                                   Gtk.TargetFlags.SAME_APP, 0)]
    window.drag_dest_set(0, targets, Gdk.DragAction.MOVE)
    window.connect('drag-motion', _tab_catch_motion)
    window.connect('drag-drop', _tab_catch_drop)


class TopLevel(Gtk.Window):
    def __init__(self):
        Gtk.Window.__init__(self)
        install_tab_drop_catcher(self)


class CheckButton(WidgetMask, Gtk.CheckButton):
    def __init__(self, label=None, **kwdargs):
        WidgetMask.__init__(self)
        # NOTE: PyGObject deprecates a positional label
        if label is not None:
            kwdargs['label'] = label
        Gtk.CheckButton.__init__(self, **kwdargs)

    def set_active(self, newval):
        with self.masked():
            super(CheckButton, self).set_active(newval)


class ToggleButton(WidgetMask, Gtk.ToggleButton):
    def __init__(self, label=None, **kwdargs):
        WidgetMask.__init__(self)
        # NOTE: PyGObject deprecates a positional label
        if label is not None:
            kwdargs['label'] = label
        Gtk.ToggleButton.__init__(self, **kwdargs)

    def set_active(self, newval):
        with self.masked():
            super(ToggleButton, self).set_active(newval)

    def toggle(self):
        oldval = self.get_active()
        newval = not oldval
        super(ToggleButton, self).set_active(newval)


class RadioButton(WidgetMask, Gtk.RadioButton):
    def __init__(self, *args, **kwdargs):
        WidgetMask.__init__(self)
        Gtk.RadioButton.__init__(self, *args, **kwdargs)

    def set_active(self, newval):
        with self.masked():
            super(RadioButton, self).set_active(newval)

    def toggle(self):
        oldval = self.get_active()
        newval = not oldval
        super(RadioButton, self).set_active(newval)


class CheckMenuItem(WidgetMask, Gtk.CheckMenuItem):
    def __init__(self, *args, **kwdargs):
        WidgetMask.__init__(self)
        Gtk.CheckMenuItem.__init__(self, *args, **kwdargs)

    def set_active(self, newval):
        with self.masked():
            super(CheckMenuItem, self).set_active(newval)


class SpinButton(WidgetMask, Gtk.SpinButton):
    def __init__(self, *args, **kwdargs):
        WidgetMask.__init__(self)
        Gtk.SpinButton.__init__(self, *args, **kwdargs)

    def set_value(self, newval):
        with self.masked():
            super(SpinButton, self).set_value(newval)


class HScale(WidgetMask, Gtk.HScale):
    def __init__(self, *args, **kwdargs):
        WidgetMask.__init__(self)
        Gtk.HScale.__init__(self, *args, **kwdargs)

    def set_value(self, newval):
        with self.masked():
            super(HScale, self).set_value(newval)


class VScale(WidgetMask, Gtk.VScale):
    def __init__(self, *args, **kwdargs):
        WidgetMask.__init__(self)
        Gtk.VScale.__init__(self, *args, **kwdargs)

    def set_value(self, newval):
        with self.masked():
            super(VScale, self).set_value(newval)


class ComboBox(WidgetMask, Gtk.ComboBox):
    def __init__(self, *args, **kwdargs):
        WidgetMask.__init__(self)
        Gtk.ComboBox.__init__(self, *args, **kwdargs)

    def set_active(self, newval):
        with self.masked():
            super(ComboBox, self).set_active(newval)

    def insert_alpha(self, text):
        model = self.get_model()
        tup = (text, )
        j = 0
        for i in range(len(model)):
            j = i
            if model[i][0] > text:
                model.insert(j, tup)
                return
        model.insert(j + 1, tup)

    def insert_text(self, idx, text):
        model = self.get_model()
        tup = (text, )
        model.insert(idx, tup)

    def delete_alpha(self, text):
        model = self.get_model()
        for i in range(len(model)):
            if model[i][0] == text:
                del model[i]
                return

    def clear(self):
        model = self.get_model()
        model.clear()

    def show_text(self, text):
        model = self.get_model()
        for i in range(len(model)):
            if model[i][0] == text:
                self.set_active(i)
                return


class Notebook(WidgetMask, Gtk.Notebook):
    def __init__(self, *args, **kwdargs):
        WidgetMask.__init__(self)
        Gtk.Notebook.__init__(self, *args, **kwdargs)

    def set_group_id(self, id):
        super(Notebook, self).set_group_name(str(id))

    def set_current_page(self, new_idx):
        with self.masked():
            super(Notebook, self).set_current_page(new_idx)


class TreeView(Gtk.TreeView):
    """A `Gtk.TreeView` that doesn't select the first row just because it
    gets the focus (e.g. when its window opens)."""

    @contextlib.contextmanager
    def _keep_selection(self):
        path, _ = self.get_cursor()
        selection = self.get_selection()
        if path is not None or selection.count_selected_rows() > 0:
            yield
            return
        # NOTE: the first row gets the cursor, which selects it
        selection.set_select_function(lambda *args: False)
        try:
            yield
        finally:
            selection.set_select_function(lambda *args: True)

    def do_grab_focus(self):
        with self._keep_selection():
            Gtk.TreeView.do_grab_focus(self)

    def do_focus(self, direction):
        with self._keep_selection():
            return Gtk.TreeView.do_focus(self, direction)


class MultiDragDropTreeView(TreeView):
    '''TreeView that captures mouse events to make drag and drop work
    properly
    See: https://gist.github.com/kevinmehall/278480#file-multiple-selection-dnd-class-py
    '''

    def __init__(self):
        super(MultiDragDropTreeView, self).__init__()

        self.connect('button_press_event', self.on_button_press)
        self.connect('button_release_event', self.on_button_release)
        self.defer_select = False

    def on_button_press(self, widget, event):
        # Here we intercept mouse clicks on selected items so that we can
        # drag multiple items without the click selecting only one
        target = self.get_path_at_pos(int(event.x), int(event.y))
        if (target and
                event.type == Gdk.EventType.BUTTON_PRESS and
                not (event.state &
                     (Gdk.ModifierType.CONTROL_MASK |
                      Gdk.ModifierType.SHIFT_MASK)) and
                self.get_selection().path_is_selected(target[0])):
            # disable selection
            self.get_selection().set_select_function(lambda *ignore: False)
            self.defer_select = target[0]

    def on_button_release(self, widget, event):
        # re-enable selection
        self.get_selection().set_select_function(lambda *ignore: True)

        target = self.get_path_at_pos(int(event.x), int(event.y))
        if (self.defer_select and target and
                self.defer_select == target[0] and
                not (event.x == 0 and event.y == 0)):  # certain drag and drop
            self.set_cursor(target[0], target[1], False)

        self.defer_select = False


def release_size_request(widget, frames=3):
    """Remove the size request of a widget, after its window was laid out.

    This doesn't wait until the widget itself is visible: it may be on a
    page of a notebook that isn't shown, and would keep the window from
    getting smaller.

    Parameters
    ----------
    widget : `Gtk.Widget`
        The widget, which may not be in a window yet

    frames : int (optional, defaults to 3)
        How many updates of the screen to wait.  They are only counted
        while the widget is part of a window that is shown.
    """
    size = tuple(widget.get_size_request())
    handler_id = None
    # (for drop_start_size())
    widget._start_size = size

    def finish():
        nonlocal handler_id
        if handler_id is not None:
            widget.disconnect(handler_id)
            handler_id = None

    def watch(*args):
        window = widget.get_toplevel()
        if not window.is_toplevel():
            # <-- we are called again when it is put into a window
            return
        count = 0

        def tick(window, frame_clock):
            nonlocal count
            if handler_id is None or widget.get_toplevel() is not window:
                return GLib.SOURCE_REMOVE
            if tuple(widget.get_size_request()) != size:
                # <-- changed meanwhile
                finish()
                return GLib.SOURCE_REMOVE
            if window.get_mapped():
                count += 1
            if count < frames:
                return GLib.SOURCE_CONTINUE
            finish()
            widget._start_size = None
            widget.set_size_request(-1, -1)
            return GLib.SOURCE_REMOVE

        window.add_tick_callback(tick)

    handler_id = widget.connect('hierarchy-changed', watch)
    watch()


def drop_start_size(widget, width=True, height=True):
    """Remove the size request of a widget now, if it is one that
    `release_size_request` would remove later.

    Parameters
    ----------
    widget : `Gtk.Widget`
        The widget

    width, height : bool (optional, default to True)
        Which dimensions to remove; the other one is still removed later
    """
    size = tuple(widget.get_size_request())
    if getattr(widget, '_start_size', None) != size:
        # <-- there is none, or it is a lasting limit set by the program
        return
    widget._start_size = None
    size = (-1 if width else size[0], -1 if height else size[1])
    widget.set_size_request(*size)
    if size != (-1, -1):
        release_size_request(widget)


class MDISubWindow(Callback.Callbacks):

    def __init__(self, widget, label, iconpath=None, closable=True):
        super(MDISubWindow, self).__init__()

        self.widget = widget
        # 'normal', 'minimized' or 'maximized'
        self.state = 'normal'
        # geometry to go back to
        self.normal_geometry = None
        # was it moved since it was minimized?
        self.moved_minimized = False
        self._contents_hidden = False

        vbox = Gtk.VBox()
        self.border_wd = 6
        vbox.set_border_width(self.border_wd)

        hbox = Gtk.HBox()

        # set window icon
        if iconpath is None:
            iconpath = app_icon_path
        pixbuf = pixbuf_new_from_file_at_size(iconpath, 32, 32)
        self.image = Gtk.Image.new_from_pixbuf(pixbuf)
        hbox.pack_start(self.image, False, False, 2)

        # titlebar label
        evbox = Gtk.EventBox()
        evbox.add(label)
        modify_bg(evbox, "gray90")
        self.label = label
        self.evbox = evbox
        hbox.pack_start(evbox, True, True, 2)

        # titlebar buttons
        self._icons = {name: pixbuf_new_from_file_at_size(
            os.path.join(icondir, name + ".svg"), 24, 24)
            for name in ('maximize', 'minimize', 'restore')}
        iconfile = os.path.join(icondir, "close.svg")
        pixbuf = pixbuf_new_from_file_at_size(iconfile, 24, 24)
        image = Gtk.Image.new_from_pixbuf(pixbuf)
        close = Gtk.Button()
        close.set_image(image)
        self.image_max = Gtk.Image.new_from_pixbuf(self._icons['maximize'])
        maxim = Gtk.Button()
        maxim.set_image(self.image_max)
        self.image_min = Gtk.Image.new_from_pixbuf(self._icons['minimize'])
        minim = Gtk.Button()
        minim.set_image(self.image_min)
        hbox.pack_start(minim, False, False, 0)
        hbox.pack_start(maxim, False, False, 0)
        if closable:
            hbox.pack_start(close, False, False, 0)

        vbox.pack_start(hbox, False, False, 0)
        vbox.pack_start(widget, True, True, 4)

        # what size does the widget want to be?
        rect = widget.get_allocation()
        self.x, self.y, wd, ht = rect.x, rect.y, rect.width, rect.height
        ## wd = widget.get_preferred_width()
        ## ht = widget.get_preferred_height()
        ## wd, ht = widget.get_size_request()
        self.width, self.height = max(wd, 300), max(ht, 300)

        frame = Gtk.EventBox()
        frame.set_size_request(self.width, self.height)
        frame.props.visible_window = True

        # set a nice border around the subwindow
        context = frame.get_style_context()
        context.add_class("custom_bg")
        css_data = "*.custom_bg { background-image: none; background-color: gray85; border-color: black; border-style: solid; border-width: 1px; }"
        css_provider = Gtk.CssProvider()
        css_provider.load_from_data(css_data.encode())
        context.add_provider(css_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        self.frame = frame

        frame.add(vbox)
        frame.show_all()

        for name in ('close', 'maximize', 'minimize'):
            self.enable_callback(name)

        maxim.connect('clicked', lambda *args: self.make_callback('maximize'))
        minim.connect('clicked', lambda *args: self.make_callback('minimize'))
        close.connect('clicked', lambda *args: self.make_callback('close'))

    def set_icon(self, iconpath):
        pixbuf = pixbuf_new_from_file_at_size(iconpath, 32, 32)
        self.image.set_from_pixbuf(pixbuf)

    def show_state(self):
        """Show the contents, unless minimized, and the icons of the buttons
        that go with the state."""
        self.show_contents(self.state != 'minimized')
        self.image_max.set_from_pixbuf(self._icons[
            'restore' if self.state == 'maximized' else 'maximize'])
        self.image_min.set_from_pixbuf(self._icons[
            'restore' if self.state == 'minimized' else 'minimize'])

    def show_contents(self, tf):
        """Show or hide the contents."""
        if not tf and not self._contents_hidden:
            self._contents_hidden = True
            self._was_visible = self.widget.get_visible()
            self._no_show_all = self.widget.get_no_show_all()
            # (so that show_all() doesn't show it either)
            self.widget.set_no_show_all(True)
            self.widget.set_visible(False)
        elif tf and self._contents_hidden:
            self._contents_hidden = False
            self.widget.set_no_show_all(self._no_show_all)
            self.widget.set_visible(self._was_visible)

    def raise_(self):
        window = self.frame.get_window()
        if window is not None:
            window.raise_()

    def lower(self):
        window = self.frame.get_window()
        if window is not None:
            window.lower()

    def focus(self):
        self.frame.grab_focus()


class MDIWidget(MDIStateMixin, Gtk.Layout):
    """
    Multiple Document Interface type widget for Gtk.
    """
    def __init__(self):
        Gtk.Layout.__init__(self)

        self.children = []
        self.cur_index = -1
        self.cascade_offset = 50
        self._view_size = None

        self.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK |
                        Gdk.EventMask.LEAVE_NOTIFY_MASK |
                        Gdk.EventMask.BUTTON_PRESS_MASK |
                        Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.POINTER_MOTION_MASK |
                        Gdk.EventMask.SCROLL_MASK)
        self.connect("scroll_event", self.scroll_event)

        # NOTE: we need to keep references to these
        self._drag_gesture = Gtk.GestureDrag.new(self)
        self._motion_controller = Gtk.EventControllerMotion.new(self)
        self._motion_controller.connect("enter", self._motion_cb)
        self._motion_controller.connect("motion", self._motion_cb)
        self._motion_controller.set_propagation_phase(
            Gtk.PropagationPhase.CAPTURE)
        self._drag_gesture.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        self._drag_gesture.connect("drag-begin", self._drag_begin_cb)
        self._drag_gesture.connect("drag-update", self._drag_update_cb)
        self._drag_gesture.connect("drag-end", self._drag_end_cb)

        modify_bg(self, MDI_BACKGROUND)

    def do_draw(self, cr):
        # NOTE: a Gtk.Layout doesn't draw the background of its style
        Gtk.render_background(self.get_style_context(), cr, 0, 0,
                              self.get_allocated_width(),
                              self.get_allocated_height())
        return Gtk.Layout.do_draw(self, cr)

    def add_subwin(self, subwin):

        self.children.append(subwin)

        subwin.frame.add_events(Gdk.EventMask.LEAVE_NOTIFY_MASK)
        # (also called if the pointer enters contents with their own window)
        subwin.frame.connect("leave_notify_event",
                             lambda *args: self.pointer_left())
        subwin.add_callback('maximize', lambda *args: self.toggle_maximize_page(subwin))
        subwin.add_callback('minimize', lambda *args: self.toggle_minimize_page(subwin))

        self.put(subwin.frame, subwin.x, subwin.y)

        # note: seem to need a slight delay to let the widget be mapped
        # in order to accurately determine its position and size
        #self.update_subwin_position(subwin)
        #self.update_subwin_size(subwin)
        GLib.timeout_add(1000, self.update_subwin_position, subwin)
        GLib.timeout_add(1500, self.update_subwin_size, subwin)

        self._update_area_size()

    def get_view_size(self):
        """Get the size of the visible area."""
        wd = int(self.get_hadjustment().get_page_size())
        ht = int(self.get_vadjustment().get_page_size())
        if wd <= 1 or ht <= 1:
            # <-- not laid out yet
            rect = self.get_allocation()
            wd, ht = rect.width, rect.height
        return wd, ht

    def get_minimum_size(self, subwin):
        """Get the smallest size that a subwindow can have."""
        subwin.frame.set_size_request(-1, -1)
        req, _ = subwin.frame.get_preferred_size()
        return req.width, req.height

    def place_frame(self, subwin, x, y):
        """Move a subwindow on the screen."""
        if subwin.frame.get_parent() is self:
            # (or else the widget was destroyed)
            self.move(subwin.frame, x, y)

    def size_frame(self, subwin, wd, ht):
        """Resize a subwindow on the screen."""
        subwin.frame.set_size_request(wd, ht)

    def _view_resized_cb(self, adj, pspec):
        size = self.get_view_size()
        if size != self._view_size:
            # <-- GTK 3 also calls this if nothing has changed
            self._view_size = size
            # NOTE: this is called while sizes are being decided
            GLib.idle_add(self.view_resized)

    def append_page(self, widget, label):

        subwin = MDISubWindow(widget, label)

        # pick a random spot to place the window initially
        rect = self.get_allocation()
        wd, ht = rect.width, rect.height
        x = random.randint(self.cascade_offset,  # nosec
                           max(self.cascade_offset + 10, wd // 2))
        y = random.randint(self.cascade_offset,  # nosec
                           max(self.cascade_offset + 10, ht // 2))
        subwin.x, subwin.y = x, y

        self.add_subwin(subwin)
        return subwin

    def set_tab_reorderable(self, w, tf):
        pass

    def set_tab_detachable(self, w, tf):
        pass

    def get_tab_label(self, w):
        return None

    def page_num(self, widget):
        index, subwin = self._widget_to_index(widget)
        return index

    def get_nth_page(self, idx):
        if 0 <= idx < len(self.children):
            subwin = self.children[idx]
            return subwin.widget
        return None

    def set_current_page(self, idx):
        subwin = self.children[idx]
        subwin.raise_()
        self.cur_index = idx

    def get_current_page(self):
        return self.cur_index

    def _widget_to_index(self, widget):
        index = 0
        for subwin in self.children:
            if subwin.widget == widget:
                return index, subwin
            index += 1
        return -1, None

    def remove_page(self, idx):
        subwin = self.children[idx]
        self.remove(subwin.widget)

    def remove(self, widget):
        idx, subwin = self._widget_to_index(widget)
        if subwin is not None:
            self.children.remove(subwin)
            self.cur_index = -1
            # (they may be used somewhere else)
            subwin.show_contents(True)
            frame = subwin.frame
            super(MDIWidget, self).remove(frame)
            widget.unparent()
            self.arrange_minimized()
        self._update_area_size()

    def get_widget_position(self, widget):
        # NOTE: the allocation is not valid until the widget is laid out
        return (self.child_get_property(widget, 'x'),
                self.child_get_property(widget, 'y'))

    def get_widget_size(self, widget):
        rect = widget.get_allocation()
        width, height = rect.width, rect.height
        return width, height

    def update_subwin_position(self, subwin):
        if subwin.frame.get_parent() is not self:
            # <-- called from a timer, and the window is gone
            return
        x, y = self.get_widget_position(subwin.frame)
        subwin.x, subwin.y = x, y

    def update_subwin_size(self, subwin):
        if subwin.frame.get_parent() is not self:
            # <-- called from a timer, and the window is gone
            return
        rect = subwin.frame.get_allocation()
        wd, ht = rect.width, rect.height
        subwin.width, subwin.height = wd, ht

    def raise_widget(self, subwin):
        subwin.raise_()

    def _drag_begin_cb(self, gesture, x, y):
        # NOTE: this is called before the contents get the event
        claimed = self.drag_begin(x, y)
        gesture.set_state(Gtk.EventSequenceState.CLAIMED if claimed else
                          Gtk.EventSequenceState.DENIED)

    def _drag_update_cb(self, gesture, dx, dy):
        self.drag_update(dx, dy)

    def _drag_end_cb(self, gesture, dx, dy):
        self.drag_end(dx, dy)

    def _motion_cb(self, controller, x, y):
        self.pointer_moved(x, y)

    def get_stacking_order(self):
        """Get the subwindows from the bottom to the top."""
        bin_win = self.get_bin_window()
        if bin_win is None:
            return list(self.children)
        # NOTE: this is from the top to the bottom
        windows = list(bin_win.get_children())
        shown = [subwin for subwin in self.children
                 if subwin.frame.get_window() in windows]
        return sorted(shown, reverse=True, key=lambda subwin:
                      windows.index(subwin.frame.get_window()))

    def is_on_title(self, subwin, x, y):
        """Whether a point is on the title or the icon of a subwindow."""
        for widget in (subwin.evbox, subwin.image):
            pt = self.translate_coordinates(widget, int(x), int(y))
            wd, ht = self.get_widget_size(widget)
            if pt is not None and 0 <= pt[0] < wd and 0 <= pt[1] < ht:
                return True
        return False

    def show_cursor(self, subwin, name):
        """Use a cursor on a subwindow, or the normal one for `None`."""
        window = subwin.frame.get_window()
        if window is not None:
            cursor = (None if name is None else
                      Gdk.Cursor.new_from_name(window.get_display(), name))
            window.set_cursor(cursor)

    def _update_area_size(self):
        mx_wd, mx_ht = self.get_view_size()

        for subwin in self.children:
            if subwin.frame.get_parent() is not self:
                # <-- called later, and the widget was destroyed
                continue
            x, y = self.get_widget_position(subwin.frame)
            # NOTE: the current size may be about to change
            req, _ = subwin.frame.get_preferred_size()
            wd, ht = req.width, req.height

            mx_wd, mx_ht = max(mx_wd, x + wd), max(mx_ht, y + ht)

        self.set_size(mx_wd, mx_ht)

    def scroll_event(self, widget, event):
        return True

    def tile_pages(self):
        # calculate number of rows and cols, try to maintain a square
        # TODO: take into account the window geometry
        num_widgets = len(self.children)
        rows = int(round(math.sqrt(num_widgets)))
        cols = rows
        if rows**2 < num_widgets:
            cols += 1

        # find out how big each window should be
        parent = self.get_parent()
        rect = parent.get_allocation()
        width, height = rect.width, rect.height
        wd, ht = width // cols, height // rows

        # and move and resize them into place
        for i in range(0, rows):
            for j in range(0, cols):
                index = i * cols + j
                if index < num_widgets:
                    subwin = self.children[index]

                    self.resize_page(subwin, wd, ht)

                    x, y = j * wd, i * ht
                    self.move_page(subwin, x, y)

                    subwin.raise_()

        self._update_area_size()

    def cascade_pages(self):
        x, y = 0, 0
        for subwin in self.children:
            self.restore_page(subwin)
            self.move_page(subwin, x, y)
            subwin.raise_()
            x += self.cascade_offset
            y += self.cascade_offset

        self._update_area_size()

    def use_tabs(self, tf):
        pass

    def close_page(self, subwin):
        self._update_area_size()


class ToolbarScroller(ToolbarScrollerMixin, Gtk.Box):
    """A holder for a toolbar, that lets it be smaller than its contents.

    Parameters
    ----------
    contents : `Gtk.Widget`
        The toolbar; anything that has an orientation
    """
    def __init__(self, contents):
        orientation = contents.get_orientation()
        super().__init__(orientation=orientation)
        self._horizontal = (orientation == Gtk.Orientation.HORIZONTAL)

        sw = Gtk.ScrolledWindow()
        # NOTE: "external" means without a scrollbar
        ext, never = Gtk.PolicyType.EXTERNAL, Gtk.PolicyType.NEVER
        if self._horizontal:
            sw.set_policy(ext, never)
            adjustment = sw.get_hadjustment()
            names = ['pan-start-symbolic', 'pan-end-symbolic']
        else:
            sw.set_policy(never, ext)
            adjustment = sw.get_vadjustment()
            names = ['pan-up-symbolic', 'pan-down-symbolic']
        sw.set_propagate_natural_width(True)
        sw.set_propagate_natural_height(True)
        sw.set_shadow_type(Gtk.ShadowType.NONE)
        sw.add(contents)
        sw.get_child().set_shadow_type(Gtk.ShadowType.NONE)

        first, last = [self._make_button(name) for name in names]
        self.pack_start(first, False, False, 0)
        self.pack_start(sw, True, True, 0)
        self.pack_start(last, False, False, 0)
        self.setup_scrolling(adjustment, first, last)

        # before the contents, or the native scrolling, get it
        self.add_events(Gdk.EventMask.SCROLL_MASK |
                        Gdk.EventMask.SMOOTH_SCROLL_MASK)
        scroll = Gtk.EventControllerScroll.new(
            self, Gtk.EventControllerScrollFlags.BOTH_AXES)
        scroll.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        scroll.connect('scroll', self._scroll_cb)
        # NOTE: GTK 3 doesn't keep a reference to it
        self._scroll_controller = scroll

    def _make_button(self, icon_name):
        """Make a button to scroll, which isn't visible yet."""
        button = Gtk.Button.new_from_icon_name(icon_name, Gtk.IconSize.BUTTON)
        button.set_relief(Gtk.ReliefStyle.NONE)
        button.set_can_focus(False)
        button.get_child().show()
        # don't let show_all() of a parent show it
        button.set_no_show_all(True)
        provider = Gtk.CssProvider()
        provider.load_from_data(b"button { padding: 0px; min-width: 16px; "
                                b"min-height: 16px; } "
                                # (not all themes make this clear)
                                b"button:disabled { opacity: 0.35; }")
        button.get_style_context().add_provider(
            provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        return button

    def get_length(self):
        rect = self.get_allocation()
        return rect.width if self._horizontal else rect.height

    def call_later(self, func):
        GLib.idle_add(func)

    def _scroll_cb(self, controller, dx, dy):
        """Called when the user scrolls, in either direction."""
        delta = dx if abs(dx) > abs(dy) else dy
        return self.scroll_by(delta * self.STEP_PX)


class SplitterPane(Gtk.Paned):
    """A pane of a `Splitter`.

    GTK divides the space according to the minimum sizes of the two sides,
    unless a position is set.  This one divides it in proportion to the
    sizes given with `set_proportions` (or else the natural sizes), and
    keeps the proportions until the handle is moved.
    """
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # sizes of the two sides, of which only the proportion matters
        self._proportions = None
        # the size that was last divided, in pixels
        self._cur_size = 0
        self._is_ours = False
        self.connect('notify::position', self._position_cb)

    def set_proportions(self, size1, size2):
        """Divide the space in proportion to the given sizes.

        Parameters
        ----------
        size1, size2 : int
            The sizes of the two sides (without the handles that are in the
            second one)
        """
        if size1 + size2 <= 0:
            return
        self._proportions = (size1, size2)
        if self._cur_size > 1:
            size1 = self._get_wanted_position(self._cur_size)
        self._move_handle(size1)

    def _get_sides(self):
        """Return the contents of the two sides, if both can be seen."""
        sides = [self.get_child1(), self.get_child2()]
        if any(side is None or not side.get_visible() for side in sides):
            return None
        return sides

    def _get_available_size(self, size):
        """Return what is left of `size` without the handles, including
        those in the second side."""
        pane, count = self, 0
        while isinstance(pane, SplitterPane):
            sides = pane._get_sides()
            if sides is None:
                break
            count += 1
            pane = sides[1]
        if count == 0:
            return size
        sides = self._get_sides()
        handle_size = (self._get_natural_size(self) -
                       sum(self._get_natural_size(side) for side in sides))
        return max(0, size - count * max(0, handle_size))

    def _get_wanted_position(self, size):
        size1, size2 = self._proportions
        return int(round(self._get_available_size(size) * size1 /
                         (size1 + size2)))

    def _move_handle(self, pos):
        self._is_ours = True
        try:
            self.set_position(int(pos))
        finally:
            self._is_ours = False

    def _position_cb(self, pane, pspec):
        # the user moved the handle, or the application did
        if not self._is_ours and self._cur_size > 1:
            self._keep_position()

    def _keep_position(self):
        pos = self.get_position()
        size = self._get_available_size(self._cur_size)
        if size > 0:
            self._proportions = (pos, max(0, size - pos))

    def _allocate(self, size, allocate):
        """Divide the space.

        Parameters
        ----------
        size : int
            The size to divide, in pixels, along the orientation

        allocate : callable
            Allocates the space
        """
        sides = self._get_sides()
        old_size, self._cur_size = self._cur_size, size
        if sides is None or size <= 1:
            self._is_ours = True
            try:
                allocate()
            finally:
                self._is_ours = False
            return

        if (self._proportions is None and
                not self.get_property('position-set')):
            sizes = [self._get_natural_size(side) for side in sides]
            if sum(sizes) > 0:
                self._proportions = tuple(sizes)

        wanted = None
        if self._proportions is not None and size != old_size:
            wanted = self._get_wanted_position(size)
            # NOTE: GTK is going to scale the position with the size
            scale = old_size / size if old_size > 1 else 1
            self._move_handle(round(wanted * scale))

        self._is_ours = True
        try:
            allocate()
        finally:
            self._is_ours = False

        if self._proportions is None:
            self._keep_position()
        elif wanted is not None and abs(self.get_position() - wanted) > 1:
            # not exact because of the rounding, or not possible
            GLib.idle_add(self._adjust_position)

    def _adjust_position(self):
        if self._proportions is not None and self._cur_size > 1:
            self._move_handle(self._get_wanted_position(self._cur_size))
        return False

    def _get_natural_size(self, child):
        _, natural = child.get_preferred_size()
        if self.get_orientation() == Gtk.Orientation.HORIZONTAL:
            return natural.width
        return natural.height

    def do_size_allocate(self, rect):
        horizontal = (self.get_orientation() == Gtk.Orientation.HORIZONTAL)
        self._allocate(rect.width if horizontal else rect.height,
                       lambda: Gtk.Paned.do_size_allocate(self, rect))


class Splitter(Gtk.Layout):
    """
    Splitter type widget for Gtk.
    """
    def __init__(self, orientation='horizontal', thumb_px=8):
        Gtk.Layout.__init__(self)

        self.orientation = orientation
        self._sizes = []
        self._dims = (0, 0)
        self.children = []
        self.thumbs = []
        self.thumb_px = thumb_px
        self.thumb_aspect = 3.25
        self.kbdmouse_mask = 0

        mask = self.get_events()
        self.set_events(mask |
                        Gdk.EventMask.ENTER_NOTIFY_MASK |
                        Gdk.EventMask.LEAVE_NOTIFY_MASK
                        )

        self.connect("size-allocate", self._size_allocate_cb)
        modify_bg(self, "gray50")

    def add_widget(self, widget):
        rect = self.get_allocation()
        wd, ht = rect.width, rect.height

        self.children.append(widget)

        if len(self.children) == 1:
            widget.set_size_request(wd, ht)
            self.put(widget, 0, 0)
            sizes = self._sizes
            if len(sizes) == 0:
                pos = wd if self.orientation == 'horizontal' else ht
                sizes = [pos]
            self.set_sizes(sizes)

        else:
            if self.orientation == 'horizontal':
                thumbfile, _w, _h = ('vdots.svg', self.thumb_px,
                                     int(self.thumb_px * self.thumb_aspect))
            else:
                thumbfile, _w, _h = ('hdots.svg',
                                     int(self.thumb_px * self.thumb_aspect),
                                     self.thumb_px)
            iconfile = os.path.join(icondir, thumbfile)
            pixbuf = pixbuf_new_from_file_at_size(iconfile, _w, _h)
            image = Gtk.Image.new_from_pixbuf(pixbuf)
            thumb = Gtk.EventBox()
            thumb.set_visible_window(True)
            thumb.add(image)
            modify_bg(thumb, "gray90")

            i = len(self.thumbs)
            self.thumbs.append(thumb)
            thumb.connect("button_press_event", self._start_resize_cb, i)
            thumb.connect("button_release_event", self._stop_resize_cb, i)
            thumb.connect("motion_notify_event", self._do_resize_cb, i)
            thumb.connect("enter_notify_event", self._thumb_enter_cb)
            thumb.connect("leave_notify_event", self._thumb_leave_cb)

            self.put(thumb, 0, 0)
            self.put(widget, 0, 0)

            sizes = self._sizes
            if len(sizes) < len(self.children):
                pos = wd if self.orientation == 'horizontal' else ht
                sizes.append(pos)
            self.set_sizes(sizes)

        self.show_all()

    def _thumb_enter_cb(self, widget, event):
        # change the cursor to a resize one when we enter the thumb area
        display = self.get_display()
        cur_name = ('ew-resize' if self.orientation == 'horizontal'
                    else 'ns-resize')
        cursor = Gdk.Cursor.new_from_name(display, cur_name)
        win = self.get_window()
        if win is not None:
            win.set_cursor(cursor)

    def _thumb_leave_cb(self, widget, event):
        # change the cursor to the normal one when we leave the thumb area
        display = self.get_display()
        cursor = Gdk.Cursor.new_from_name(display, 'default')
        win = self.get_window()
        if win is not None:
            win.set_cursor(cursor)

    def get_sizes(self):
        return list(self._sizes)

    def set_sizes(self, sizes):
        sizes = list(sizes)
        ## if sizes == self._sizes:
        ##     return
        if self.get_realized():
            rect = self.get_allocation()
            wd, ht = rect.width, rect.height
        else:
            min_req, nat_req = self.get_preferred_size()
            wd, ht = nat_req.width, nat_req.height

        x, y = 0, 0
        # calc space needed by all necessary thumbs
        remaining_thumb_space = max(0, len(self.children) - 1) * self.thumb_px
        new_sizes = []
        thumbs, widgets = [], []
        for num, child in enumerate(self.children):
            off = sizes[num]

            if self.orientation == 'horizontal':
                if num == 0:
                    widgets.append((child, 0, 0, off, ht))
                    new_sizes.append(off)
                    x += off

                else:
                    thumb = self.thumbs[num - 1]
                    thumbs.append((thumb, x, y, self.thumb_px, ht))
                    x += self.thumb_px
                    remaining_thumb_space -= self.thumb_px

                    rest = max(0, wd - (x + remaining_thumb_space))
                    if num < len(self.children) - 1:
                        rest = min(off, rest)
                    widgets.append((child, x, y, rest, ht))
                    new_sizes.append(rest)
                    x += rest

            else:
                if num == 0:
                    widgets.append((child, 0, 0, wd, off))
                    new_sizes.append(off)
                    y += off

                else:
                    thumb = self.thumbs[num - 1]
                    thumbs.append((thumb, x, y, wd, self.thumb_px))
                    y += self.thumb_px
                    remaining_thumb_space -= self.thumb_px

                    rest = max(0, ht - (y + remaining_thumb_space))
                    if num < len(self.children) - 1:
                        rest = min(off, rest)
                    widgets.append((child, x, y, wd, rest))
                    new_sizes.append(rest)
                    y += rest

        self._sizes = new_sizes
        assert len(self._sizes) == len(self.children)

        for child, x, y, wd, ht in widgets:
            self._move_resize_child(child, x, y, wd, ht)
        for thumb, x, y, wd, ht in thumbs:
            self._move_resize_child(thumb, x, y, wd, ht)

    def remove(self, child):
        if child not in self.children:
            raise ValueError("widget is not one of our children")
        idx = self.children.index(child)
        if len(self.children) > 1:
            if idx > 0:
                # not first child
                thumb = self.thumbs.pop(idx - 1)
            else:
                thumb = self.thumbs.pop(0)

            super(Splitter, self).remove(thumb)

        self._sizes.pop(idx)
        self.children.remove(child)
        super(Splitter, self).remove(child)

        self.set_sizes(self._sizes)

    def _move_resize_child(self, child, x, y, wd, ht):
        rect = child.get_allocation()
        modified = False

        if (rect.x, rect.y) != (x, y):
            modified = True
            self.move(child, x, y)

        if (rect.width, rect.height) != (wd, ht):
            modified = True
            child.set_size_request(wd, ht)

            alloc = Gdk.Rectangle()
            alloc.x, alloc.y, alloc.width, alloc.height = x, y, wd, ht
            child.size_allocate(alloc)

            #child.set_clip(alloc)

            win = child.get_window()
            if win is not None:
                win.invalidate_rect(None, True)
                win.resize(wd, ht)

        if modified:
            # don't think this should be necessary, but just in case
            child.queue_draw()
            #child.queue_resize()
            child.queue_allocate()

    def _calc_size(self, i, pos):
        sizes = list(self._sizes)
        n = sum([sizes[j] for j in range(0, i)])
        n += max(0, i - 1) * self.thumb_px
        return max(0, pos - n)

    def _start_resize_cb(self, widget, event, i):
        x_root, y_root = event.x_root, event.y_root
        x, y = widget.translate_coordinates(self, event.x, event.y)

        pos = x if self.orientation == 'horizontal' else y
        sizes = list(self._sizes)
        sizes[i] = self._calc_size(i, pos)
        self.set_sizes(sizes)
        return True

    def _stop_resize_cb(self, widget, event, i):
        x_root, y_root = event.x_root, event.y_root
        x, y = widget.translate_coordinates(self, event.x, event.y)

        pos = x if self.orientation == 'horizontal' else y
        sizes = list(self._sizes)
        sizes[i] = self._calc_size(i, pos)
        self.set_sizes(sizes)
        return True

    def _do_resize_cb(self, widget, event, i):
        button = self.kbdmouse_mask
        x_root, y_root, state = event.x_root, event.y_root, event.state
        x, y = widget.translate_coordinates(self, event.x, event.y)

        if state & Gdk.ModifierType.BUTTON1_MASK:
            button |= 0x1
        elif state & Gdk.ModifierType.BUTTON2_MASK:
            button |= 0x2
        elif state & Gdk.ModifierType.BUTTON3_MASK:
            button |= 0x4

        if button == 0x1:
            pos = x if self.orientation == 'horizontal' else y
            sizes = list(self._sizes)
            old_size = sizes[i]
            new_size = self._calc_size(i, pos)
            sizes[i] = new_size
            if i < len(sizes) - 1:
                # adjust space in next pane over to account for size adjustment
                # in this pane
                diff = new_size - old_size
                neighbor_size = sizes[i + 1]
                neighbor_size = max(self.thumb_px, neighbor_size - diff)
                sizes[i + 1] = neighbor_size
            self.set_sizes(sizes)
        return True

    def _size_allocate_cb(self, widget, rect):
        x, y, wd, ht = rect.x, rect.y, rect.width, rect.height

        dims = (wd, ht)
        if dims == self._dims:
            return
        super(Splitter, self).set_size(wd, ht)

        self._dims = dims

        self.set_sizes(self._sizes)
        return True


class Dial(DialMixin, Gtk.DrawingArea):
    """A dial; see `ginga.gw.dial` for what isn't specific to GTK."""

    __gtype_name__ = "Dial"

    __gsignals__ = {
        "value-changed": (GObject.SignalFlags.RUN_FIRST, GObject.TYPE_NONE,
                          (GObject.TYPE_DOUBLE,)),
    }

    def __init__(self):
        Gtk.DrawingArea.__init__(self)
        self.init_dial()

        self.set_can_focus(True)
        # a drawing area has no size of its own
        self.set_size_request(100, 100)

        self.connect("draw", self.draw_event)
        self.connect('button-press-event', self.button_press_event)
        self.connect('button-release-event', self.button_release_event)
        self.connect('motion-notify-event', self.motion_notify_event)
        self.connect('scroll-event', self.scroll_event)
        self.connect('key-press-event', self.key_press_event)
        self.connect('focus_in_event', self.focus_event, True)
        self.connect('focus_out_event', self.focus_event, False)
        mask = self.get_events()
        self.set_events(mask |
                        Gdk.EventMask.BUTTON_PRESS_MASK |
                        Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.POINTER_MOTION_MASK |
                        Gdk.EventMask.SCROLL_MASK |
                        Gdk.EventMask.KEY_PRESS_MASK |
                        Gdk.EventMask.FOCUS_CHANGE_MASK)

    def set_font_desc(self, font_desc):
        """Set the font of the text, from a `Pango.FontDescription`."""
        size = font_desc.get_size() / Pango.SCALE
        if not font_desc.get_size_is_absolute():
            # points to pixels
            size *= 96 / 72
        self.set_font((font_desc.get_family() or '').strip('"\''),
                      size if size > 0 else self.fontsize,
                      italic=(font_desc.get_style() != Pango.Style.NORMAL),
                      bold=(font_desc.get_weight() >= Pango.Weight.SEMIBOLD))

    def draw_event(self, widget, cr):
        # the text has the color of the theme
        color = self.get_style_context().get_color(self.get_state_flags())
        self.fg = (color.red, color.green, color.blue)
        self.draw_dial(cr, self.get_allocated_width(),
                       self.get_allocated_height())
        return False

    def button_press_event(self, widget, event):
        if event.button != 1:
            return False
        self.grab_focus()
        self.press(event.x, event.y)
        return True

    def button_release_event(self, widget, event):
        if event.button != 1:
            return False
        self.release(event.x, event.y)
        return True

    def motion_notify_event(self, widget, event):
        return self.drag(event.x, event.y)

    def scroll_event(self, widget, event):
        degrees, direction = get_scroll_info(event)
        self.scroll(direction < 180.0)
        return True

    def key_press_event(self, widget, event):
        if event.state & (Gdk.ModifierType.CONTROL_MASK |
                          Gdk.ModifierType.MOD1_MASK):
            return False
        return self.key_press(Gdk.keyval_name(event.keyval))

    def focus_event(self, widget, event, tf):
        self.set_focused(tf)
        return False


class ValueDial(ValueDialMixin, Dial):
    """A dial for a value between two limits."""

    __gtype_name__ = "ValueDial"


class IndexDial(IndexDialMixin, Dial):
    """A dial for choosing one of several values."""

    __gtype_name__ = "IndexDial"


class FileSelection:
    """A file selection dialog.

    .. deprecated:: 7.9
       Use `ginga.gw.Widgets.FileDialog` instead.
    """

    def __init__(self, parent_w, action=Gtk.FileChooserAction.OPEN,
                 title="Select a file", all_at_once=False):
        if not isinstance(self, DirectorySelection):
            warnings.warn("FileSelection is deprecated and will be removed in a "
                          "future version: use ginga.gw.Widgets.FileDialog "
                          "(with set_mode('file' or 'files')) instead",
                          DeprecationWarning, stacklevel=2)
        # TODO: deprecate the functionality when all_at_once == False
        # and make the default to be True
        self.parent = parent_w
        self.all_at_once = all_at_once
        # Create a new file selection widget
        self.filew = Gtk.FileChooserDialog(title=title, action=action)
        self.filew.connect("destroy", self.close)
        if action == Gtk.FileChooserAction.SAVE:
            self.filew.add_buttons(Gtk.STOCK_SAVE, 1, Gtk.STOCK_CANCEL, 0)
        else:
            self.filew.add_buttons(Gtk.STOCK_OPEN, 1, Gtk.STOCK_CANCEL, 0)
        self.filew.set_default_response(1)
        self.filew.set_select_multiple(True)
        self.filew.connect("response", self.file_ok_sel)

        # Connect the cancel_button to destroy the widget
        #self.filew.cancel_button.connect("clicked", self.close)

    def popup(self, title, callfn, initialdir=None, filename=None):
        """Let user select and load file."""
        self.cb = callfn
        self.filew.set_title(title)
        if initialdir:
            self.filew.set_current_folder(initialdir)

        if filename:
            #self.filew.set_filename(filename)
            self.filew.set_current_name(filename)

        self.filew.show()
        # default size can be enormous
        self.filew.resize(800, 600)

    # Get the selected filename
    def file_ok_sel(self, w, rsp):
        self.close(w)
        if rsp == 0:
            return

        paths = self.filew.get_filenames()
        if self.all_at_once:
            self.cb(paths)
        else:
            for path in paths:
                self.cb(path)

    def close(self, widget):
        self.filew.hide()


class DirectorySelection(FileSelection):
    """Handle directory selection dialog.

    .. deprecated:: 7.9
       Use `ginga.gw.Widgets.FileDialog` instead.
    """
    def __init__(self, parent_w):
        warnings.warn("DirectorySelection is deprecated and will be removed in a "
                      "future version: use ginga.gw.Widgets.FileDialog "
                      "(with set_mode('directory')) instead",
                      DeprecationWarning, stacklevel=2)
        super(DirectorySelection, self).__init__(
            parent_w, action=Gtk.FileChooserAction.SELECT_FOLDER,
            title="Select a directory")

    def popup(self, title, callfn, initialdir=None):
        """Let user select a directory."""
        super(DirectorySelection, self).popup(title, callfn, initialdir)


class Timer(Callback.Callbacks):
    """Abstraction of a GUI-toolkit implemented timer."""

    def __init__(self, duration=0.0):
        """Create a timer set to expire after `duration` sec.
        """
        super(Timer, self).__init__()

        self.duration = duration
        # For storing aritrary data with timers
        self.data = Bunch.Bunch()

        self._timer = None
        self.start_time = 0.0
        self.deadline = 0.0

        for name in ('expired', 'canceled'):
            self.enable_callback(name)

    def start(self, duration=None):
        """Start the timer.  If `duration` is not None, it should
        specify the time to expiration in seconds.
        """
        if duration is None:
            duration = self.duration

        self.set(duration)

    def set(self, duration):

        self.stop()

        self.start_time = time.time()
        self.deadline = self.start_time + duration
        # Gtk timer set in milliseconds
        time_ms = int(duration * 1000.0)
        self._timer = GLib.timeout_add(time_ms, self._redirect_cb)

    def _redirect_cb(self):
        self._timer = None
        self.make_callback('expired')

    def is_set(self):
        return self._timer is not None

    def cond_set(self, time_sec):
        if not self.is_set():
            # TODO: probably a race condition here
            self.set(time_sec)

    def elapsed_time(self):
        return time.time() - self.start_time

    def time_left(self):
        return max(0.0, self.deadline - time.time())

    def get_deadline(self):
        return self.deadline

    def stop(self):
        try:
            if self._timer is not None:
                GLib.source_remove(self._timer)
        except Exception:
            pass
        self._timer = None

    def cancel(self):
        """Cancel this timer.  If the timer is not running, there
        is no error.
        """
        self.stop()
        self.make_callback('canceled')

    clear = cancel


def combo_box_new_text():
    liststore = Gtk.ListStore(GObject.TYPE_STRING)
    combobox = ComboBox()
    combobox.set_model(liststore)
    cell = Gtk.CellRendererText()
    combobox.pack_start(cell, True)
    combobox.add_attribute(cell, 'text', 0)
    return combobox


def get_scroll_info(event):
    """
    Returns the (degrees, direction) of a scroll motion Gtk event.
    """
    valid, dx, dy = event.get_scroll_deltas()
    if valid:
        # we have a trackpad or some device that reports pixel deltas
        delta = math.sqrt(dx ** 2 + dy ** 2)
        if dy < 0:
            delta = -delta

        ang_rad = math.atan2(dy, dx)
        direction = math.degrees(ang_rad) - 90.0
        direction = math.fmod(direction + 360.0, 360.0)

        # TODO: is this accurate?--NOT TESTED
        num_degrees = delta / 8.0

    else:
        valid, direction = event.get_scroll_direction()
        if valid:
            if event.direction == Gdk.ScrollDirection.UP:
                direction = 0.0
            elif event.direction == Gdk.ScrollDirection.DOWN:
                direction = 180.0
            elif event.direction == Gdk.ScrollDirection.LEFT:
                direction = 270.0
            elif event.direction == Gdk.ScrollDirection.RIGHT:
                direction = 90.0

        else:
            direction = None

        # TODO: does Gtk encode the amount of scroll?
        # 15 deg is standard 1-click turn for a wheel mouse
        num_degrees = 15.0

    return (num_degrees, direction)


def get_image(iconpath, size=None, adjust_width=True):
    """Get a GdkPixbuf that can be used in a button or label.

    Parameters
    ----------
    iconpath : str
        The path to the file containing the image of the icon

    size : tuple of int (width, height) or None, (defaults to (24, 24))
        The size of the icon to be returned in pixels

    adjust_width : bool, (optional, defaults to True)
        If True, adjust width to account for the aspect ratio of the image
    """
    if size is not None:
        wd, ht = size
    else:
        wd, ht = 24, 24

    if adjust_width:
        pixbuf = pixbuf_new_from_file(iconpath)
        # get "natural" dimensions
        _w, _h = pixbuf.get_width(), pixbuf.get_height()
        aspect = _w / _h
        wd = int(wd * aspect)

    pixbuf = pixbuf_new_from_file_at_size(iconpath, wd, ht)
    return pixbuf


get_icon = get_image


_bundled_fonts_registered = False


def register_bundled_fonts():
    """Register Ginga's shipped TrueType fonts with fontconfig so Pango can
    use them even when they are not installed system-wide.

    GTK/Pango resolve fonts by family name through fontconfig and have no
    application-font API of their own (the qt backend, by contrast, loads the
    same shipped files via ``QFontDatabase.addApplicationFont``).  We call
    fontconfig's ``FcConfigAppFontAddFile`` -- from the already-present
    ``libfontconfig``, via stdlib ``ctypes``, so no new dependency -- for each
    bundled face.  This must run *before* Pango builds its default fontmap
    (hence the call at import time); additions made afterward are not seen.

    A safe no-op when fontconfig can't be located (e.g. a platform where GTK
    doesn't use it): ``get_font`` then simply falls back to the generic
    aliases (monospace/sans/...), which fontconfig resolves to real faces.
    """
    global _bundled_fonts_registered
    if _bundled_fonts_registered:
        return
    _bundled_fonts_registered = True
    try:
        import ctypes
        import ctypes.util

        libname = ctypes.util.find_library('fontconfig')
        if libname is None:
            return
        fc = ctypes.CDLL(libname)
        fc.FcConfigGetCurrent.restype = ctypes.c_void_p
        fc.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        fc.FcConfigAppFontAddFile.restype = ctypes.c_int
        cfg = fc.FcConfigGetCurrent()
        seen = set()
        for font_tup in font_asst.get_loadable_fonts():
            try:
                path = font_asst.get_font_info(font_tup).font_path
            except Exception:
                continue
            if path in seen or not os.path.exists(path):
                continue
            seen.add(path)
            fc.FcConfigAppFontAddFile(cfg, path.encode('utf-8'))
    except Exception:
        # font registration must never break backend startup
        pass


register_bundled_fonts()


def _gtk_has_family(family):
    """Return True if Pango has the named font family available.

    Pango (like Qt) silently substitutes a fallback for an unknown family,
    so we ask the font map explicitly whether the family exists.
    """
    try:
        from gi.repository import PangoCairo
        fontmap = PangoCairo.FontMap.get_default()
        names = set(fam.get_name().lower() for fam in fontmap.list_families())
        return family.lower() in names
    except Exception:
        return False


def _make_font_desc(family, font_tup, font_size):
    """Return a `Pango.FontDescription` of a family with the style and weight
    of `font_tup` (a `font_asst.Font`)."""
    font_desc = Pango.FontDescription(
        f'{font_tup.style} {font_tup.weight} {font_size}')
    # NOTE: not in the string, where Pango takes quotes as a part of the
    # name, and e.g. "condensed" as an attribute
    font_desc.set_family(family)
    return font_desc


def _get_actual_family(family):
    """Return the family that Pango uses for `family`, or None if it doesn't
    know anything like it.

    Some families aren't in the list of fonts, but have an equivalent, e.g.
    "Courier New" for "Courier".
    """
    try:
        from gi.repository import PangoCairo
        fontmap = PangoCairo.FontMap.get_default()
        context = fontmap.create_context()
        actual, default = [
            fontmap.load_font(context, Pango.FontDescription(name + ', 12'))
            .describe().get_family()
            for name in (family, 'no such font family')]
        return None if actual == default else actual
    except Exception:
        return None


def font_css_declarations(font_desc):
    """Return CSS declarations (a str) for the font of a
    `Pango.FontDescription` (e.g. from `get_font`)."""
    decls = []
    family = (font_desc.get_family() or '').strip().strip('"\'')
    if family:
        decls.append(f"font-family: {font_asst.get_css_family_list(family)};")
    size = font_desc.get_size()
    if size > 0:
        if font_desc.get_size_is_absolute():
            decls.append(f"font-size: {size / Pango.SCALE:g}px;")
        else:
            decls.append(f"font-size: {size / Pango.SCALE:g}pt;")
    style = {Pango.Style.ITALIC: 'italic',
             Pango.Style.OBLIQUE: 'oblique'}.get(font_desc.get_style(),
                                                 'normal')
    decls.append(f"font-style: {style};")
    decls.append(f"font-weight: {int(font_desc.get_weight())};")
    return ' '.join(decls)


def set_widget_font(widget, font_desc):
    """Set the font of `widget` (and of the children that inherit it, e.g.
    the label of a button) to a `Pango.FontDescription`, or back to the
    theme's if it is None.

    This replaces the deprecated ``Gtk.Widget.modify_font()``: a CSS
    provider on the widget's own style context.
    """
    ctx = widget.get_style_context()
    old = getattr(widget, '_ginga_font_provider', None)
    if old is not None:
        ctx.remove_provider(old)
        widget._ginga_font_provider = None
    if font_desc is None:
        return
    provider = Gtk.CssProvider()
    css = '* { %s }' % font_css_declarations(font_desc)
    provider.load_from_data(css.encode('utf-8'))
    ctx.add_provider(provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    widget._ginga_font_provider = provider


def get_font(font_spec, font_size):
    """Function to obtain a font for the Pg backend.

    Parameters
    ----------
    font_spec : str or `~ginga.fonts.font_asst.Font`
        The desired font

    font_size : int
        The point size requested for the given font

    Returns
    -------
    font : dict
        The desired font information in native backend form
    """
    key = ('gtk', font_spec, font_size)
    try:
        return font_asst.get_cache(key)

    except KeyError:
        pass

    if isinstance(font_spec, str):
        font_tup = font_asst.parse_font(font_spec)
    elif isinstance(font_spec, font_asst.Font):
        font_tup = font_spec
    else:
        raise ValueError("not a valid font spec: {}".format(str(font_spec)))

    # Honor the requested family if Pango has it and it isn't one of our
    # registered generic aliases (monospace/sans/...).  Aliases always route
    # through our substitutes so they resolve consistently (as on Qt);
    # fontconfig otherwise exposes those generics as real families and would
    # bypass the substitutes.
    if (font_tup.family.lower() not in font_asst.aliases and
            _gtk_has_family(font_tup.family)):
        families = [font_tup.family]
    else:
        families = (font_asst.get_substitutes(font_tup.family) +
                    [font_tup.family])
        if font_tup.family.lower() not in font_asst.aliases:
            actual_family = _get_actual_family(font_tup.family)
            if actual_family is not None:
                families.insert(0, actual_family)
    for family in families:
        # Pango silently substitutes a fallback for an unknown family, so
        # accept a candidate only if Pango actually has it.  Otherwise an
        # unavailable substitute (e.g. our bundled 'ubuntu mono' on a host
        # without a system copy -- gtk registers shipped fonts with font_asst
        # but not with fontconfig) would render as the default sans instead of
        # falling through to the 'monospace' generic that fontconfig resolves
        # to a real fixed-pitch face.
        if not _gtk_has_family(family):
            continue
        try:
            font_desc = _make_font_desc(family, font_tup, font_size)
            # cache this dict for faster lookups hence
            font_asst.add_cache(key, font_desc)
            if isinstance(font_spec, str):
                # also store the font under a secondary key
                key2 = ('gtk', font_tup, font_size)
                font_asst.add_cache(key2, font_desc)
            return font_desc

        except Exception:
            continue

    # None of our substitutes is a concrete Pango family; hand the original
    # request to Pango so a registered generic alias (monospace/sans/...) is
    # resolved by fontconfig to a real face.
    return _make_font_desc(font_tup.family, font_tup, font_size)


def pixbuf_new_from_xpm_data(xpm_data):
    xpm_data = bytes('\n'.join(xpm_data))
    return GdkPixbuf.Pixbuf.new_from_xpm_data(xpm_data)


def pixbuf_new_from_array(data, rgbtype, bpp):
    # NOTE: there is a bug in gtk3 with pixbuf_new_from_array()
    # See: http://stackoverflow.com/questions/24062779/how-to-correctly-covert-3d-array-into-continguous-rgb-bytes/24070152#24070152
    #return GdkPixbuf.Pixbuf.new_from_array(data, rgbtype, bpp)

    height, width, depth = data.shape
    pixl = GdkPixbuf.PixbufLoader.new_with_type('pnm')
    # P6 is the magic number of PNM format,
    # and 255 is the max color allowed
    pixl.write((b"P6 %d %d 255 " % (width, height)) + data.tobytes(order='C'))
    pix = pixl.get_pixbuf()
    pixl.close()
    return pix


def pixbuf_new_from_data(rgb_buf, rgbtype, hasAlpha, bpp, dawd, daht, stride):
    return GdkPixbuf.Pixbuf.new_from_data(rgb_buf, rgbtype, hasAlpha, bpp,
                                          dawd, daht, stride, None, None)


def pixbuf_new_from_file_at_size(file_path, width, height):
    _, ext = os.path.splitext(file_path)
    if ext.lower() == '.svg' and icon_helper.have_cairosvg:
        try:
            b_io = icon_helper.load_svg_to_pngbuf(file_path, wd_px=width,
                                                  ht_px=height)
            gbytes = GLib.Bytes.new(b_io.getvalue())
            pixbuf = GdkPixbuf.Pixbuf.new_from_stream_at_scale(
                stream=Gio.MemoryInputStream.new_from_bytes(gbytes),
                width=-1,  # to keep original width
                height=-1,  # to keep original height
                preserve_aspect_ratio=True,
                cancellable=None)
            return pixbuf

        except Exception:
            pass

    return GdkPixbuf.Pixbuf.new_from_file_at_size(file_path, width, height)


def pixbuf_new_from_file(file_path):
    _, ext = os.path.splitext(file_path)
    if ext.lower() == '.svg' and icon_helper.have_cairosvg:
        try:
            b_io = icon_helper.load_svg_to_pngbuf(file_path)
            gbytes = GLib.Bytes.new(b_io.getvalue())
            pixbuf = GdkPixbuf.Pixbuf.new_from_stream(
                stream=Gio.MemoryInputStream.new_from_bytes(gbytes),
                cancellable=None)
            return pixbuf

        except Exception:
            pass

    return GdkPixbuf.Pixbuf.new_from_file(file_path)


def get_rgb_array(widget):
    """Get a numpy RGB array corresponding to a widget."""

    # Ensure widget is realized and drawn
    widget.realize()
    window = widget.get_window()
    if window is None:
        raise RuntimeError("Widget has no GdkWindow (not realized?)")

    # Get widget allocation (dimensions)
    alloc = widget.get_allocation()
    width, height = alloc.width, alloc.height

    # Create a pixbuf from the window contents
    pb = Gdk.pixbuf_get_from_window(window, 0, 0, width, height)
    if pb is None:
        raise RuntimeError("Failed to capture widget. Possibly not yet visible?")

    pixels = pb.get_pixels()              # bytes-like
    rowstride = pb.get_rowstride()        # bytes per row (includes padding)
    n_channels = pb.get_n_channels()      # 3 or 4 commonly

    raw = np.frombuffer(pixels, dtype=np.uint8)
    raw_len = raw.size

    # Compute how many *actual rows* exist in the raw buffer
    actual_rows = raw_len // rowstride

    if actual_rows < height:
        height = actual_rows

    # Reshape exactly by the actual existing rows
    arr = raw[: actual_rows * rowstride].reshape((actual_rows, rowstride))

    # Crop to the requested height and width
    arr = arr[:height, : width * n_channels]
    arr = arr.reshape((height, width, n_channels))

    # Convert RGBA to RGB if needed
    if n_channels == 4:
        arr = arr[:, :, :3]

    return arr.copy()


def make_cursor(widget, iconpath, x, y, size=None):
    if size is None:
        size = (16, 16)
    pixbuf = get_icon(iconpath, size=size, adjust_width=False)
    screen = widget.get_screen()
    display = screen.get_display()
    return Gdk.Cursor.new_from_pixbuf(display, pixbuf, x, y)


def modify_bg(widget, color):
    context = widget.get_style_context()
    if color is not None:
        context.add_class("custom_bg")
        css_color = _coerce_css_color(color)
        css_data = ("*.custom_bg { background-image: none; "
                    "background-color: %s; }" % (css_color,))
        css_provider = Gtk.CssProvider()
        css_provider.load_from_data(css_data.encode())
        context.add_provider(css_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    else:
        context.remove_class("custom_bg")


def modify_fg(widget, color):
    context = widget.get_style_context()
    if color is not None:
        context.add_class("custom_fg")
        css_color = _coerce_css_color(color)
        css_data = ("*.custom_fg { color: %s; }" % (css_color,))
        css_provider = Gtk.CssProvider()
        css_provider.load_from_data(css_data.encode())
        context.add_provider(css_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    else:
        context.remove_class("custom_fg")


def _coerce_css_color(color):
    """GTK 3's CSS parser only accepts ``#rrggbb`` hex, named
    colours, or ``rgb()``/``rgba()`` functional forms — it
    rejects the 8-char ``#rrggbbaa`` hex that
    ``ginga.colors.get_hex(alpha=...)`` produces.  Coerce that
    form into an ``rgba(r, g, b, a)`` string; pass everything
    else through unchanged."""
    if (isinstance(color, str) and len(color) == 9 and
        color.startswith('#')):
        try:
            r = int(color[1:3], 16)
            g = int(color[3:5], 16)
            b = int(color[5:7], 16)
            a = int(color[7:9], 16) / 255.0
        except ValueError:
            return color
        return f'rgba({r}, {g}, {b}, {a:.3f})'
    return color


def set_default_style():
    style_provider = Gtk.CssProvider()

    module_home = os.path.split(sys.modules[__name__].__file__)[0]
    gtk_css = os.path.join(module_home, 'gtk_css')
    with open(gtk_css, 'rb') as css_f:
        css_data = css_f.read()

    try:
        style_provider.load_from_data(css_data)

        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), style_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    except Exception:
        pass
