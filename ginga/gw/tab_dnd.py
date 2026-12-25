#
# tab_dnd.py -- toolkit-independent support for dragging tabs between
#               TabWidgets and detaching them into new windows
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
"""
Shared logic for moving and detaching tabs in the ``TabWidget`` of the
various widget backends.

A backend ``TabWidget`` mixes in :class:`TabDnDMixin` and is responsible
only for the toolkit-specific drag and drop: starting a drag from its tab
bar, deciding where a drop landed, and inserting/removing native pages.
The bookkeeping, the group rules and the callbacks live here, so they
behave the same in every backend.

Three independent flags control what a user can do with a tab:

``reorderable``
    the tab can be dragged to another position within the same widget
``movable``
    the tab can be dragged to another ``TabWidget`` having the same
    ``group``
``detachable``
    the tab can be dropped on the "desktop" (outside of the application's
    windows), which creates a new top-level window for it

Callbacks (all fired after the change has been made):

``page-move`` (on the destination): ``(dst_tabwidget, src_tabwidget, child)``
``page-detach`` (on the source): ``(src_tabwidget, child)``

plus the usual ``widget-removed``/``widget-added`` container callbacks on
the source and destination, respectively.

Tab widgets used outside of a Ginga ``Desktop``
-----------------------------------------------
A move between two tab widgets is completed entirely by the widgets
themselves; listeners to ``page-move`` are informed, but need not act.

A detached tab has to be given a new home, and that is up to the
application: a tab is detached only if someone has registered for
``page-detach`` (as the Ginga ``Desktop`` does).  If nobody has, a drop
outside of the application is cancelled and the tab stays where it was.
A handler should give the tab a new home of its own (a new window or
workspace), not move it into some existing tab widget: the user dropped
the tab outside of the application, not on that widget.

Not every toolkit can tell that a tab was dropped outside of the
application.  GTK under Wayland reports it as a cancelled drag, so with
the gtk3 and gtk4 backends tabs can't be detached under Wayland (they can
under X11); the drag is just cancelled.

A ``page-detach`` handler that just wants the tab in a window of its own
can call :meth:`TabDnDMixin.make_detached_window`, which creates a new
top-level window holding a new tab widget configured like the source one.
That window closes itself once its last tab has been moved out of it.

Drag payload
------------
The payload of a drag is a small JSON document carried under
:data:`MIME_TYPE`.  It names the process (:data:`APP_ID`) and the source
tab widget, so that a drop target in the same process can find the source
in a registry.  A payload from another process is currently ignored; it
leaves room for supporting drags between applications in the future.
"""
import json
import itertools
import os
import sys
import uuid
import weakref

__all__ = ['MIME_TYPE', 'APP_ID', 'TabDnDMixin', 'decode_payload',
           'lookup_tabwidget', 'debug']

MIME_TYPE = 'application/x-ginga-tab'

# identifies this process in a drag payload
APP_ID = uuid.uuid4().hex

# tab widgets in this process that take part in tab drag and drop
_registry = weakref.WeakValueDictionary()
_id_counter = itertools.count(1)

# set GINGA_TABDND_DEBUG in the environment to trace tab drags; this
# helps when working out what a toolkit does during a drag
_debug = bool(os.environ.get('GINGA_TABDND_DEBUG', ''))


def debug(msg):
    """Print a tab drag trace message, if tracing is enabled."""
    if _debug:
        print(f"tab_dnd: {msg}", file=sys.stderr, flush=True)


def decode_payload(data):
    """Decode a drag payload (bytes or str) into a dict.

    Returns None if the data cannot be decoded.
    """
    try:
        if isinstance(data, (bytes, bytearray)):
            data = bytes(data).decode('utf-8')
        payload = json.loads(data)
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    return payload


def lookup_tabwidget(payload):
    """Return the source tab widget named in a payload, or None if it
    is not in this process (or no longer exists).
    """
    if payload is None or payload.get('app_id') != APP_ID:
        return None
    return _registry.get(payload.get('src_id'), None)


def find_tabwidget(child):
    """Return the tab widget that holds `child` (e.g. after its tab was
    moved to another workspace or detached into a window of its own), or
    None if no tab widget holds it.
    """
    for tw in list(_registry.values()):
        try:
            if tw.index_of(child) >= 0:
                return tw
        except Exception:
            continue
    return None


class TabDnDMixin:
    """Mixin for a backend ``TabWidget`` adding tab move and detach.

    The backend must provide:

    - the container API: ``children``, ``remove(child)``, ``index_of()``,
      ``set_index()``, ``num_children()``, ``get_size()``
    - ``insert_widget(idx, child, title='')`` to insert a page at a
      position
    - ``_make_toplevel(title)`` returning a backend ``TopLevel``

    and calls :meth:`_init_tab_dnd` from its constructor.
    """

    def _init_tab_dnd(self, tabpos='top', reorderable=False, movable=False,
                      detachable=False, group=0):
        self.tabpos = tabpos
        self.reorderable = reorderable
        self.movable = movable
        self.detachable = detachable
        self.group = group

        # set when this widget lives in a window created by
        # make_detached_window(); that window is closed when it is emptied
        self._auto_toplevel = None

        self._dnd_id = str(next(_id_counter))
        _registry[self._dnd_id] = self

        for name in ('page-move', 'page-detach'):
            self.enable_callback(name)

    # --- drag source side ---

    def can_start_drag(self):
        """True if dragging a tab out of this widget can do anything."""
        return self.movable or self.detachable

    def make_payload(self, child):
        """Make the drag payload (bytes) for dragging `child`."""
        payload = dict(app_id=APP_ID, src_id=self._dnd_id,
                       group=self.group, index=self.index_of(child),
                       title=self.get_tab_title(child))
        return json.dumps(payload).encode('utf-8')

    def get_tab_title(self, child):
        return child.extdata.get('tab_title', '')

    # --- drop target side ---

    def accepts_payload(self, payload):
        """True if a drop of the tab described by `payload` on this
        widget would move the tab here.
        """
        if not self.movable:
            return False
        src = lookup_tabwidget(payload)
        if src is None or src is self:
            return False
        if not (src.movable and src.group == self.group):
            return False
        child = src.index_to_widget(payload.get('index', -1))
        if child is None:
            return False
        # a tab can't be dropped into a widget inside of itself
        return not self.is_inside(child)

    def is_inside(self, widget):
        """True if this tab widget is contained in `widget`.
        The backend should override this.
        """
        return False

    def group_name(self):
        """Name for the toolkit's own notion of a tab group, for toolkits
        that move tabs natively (GTK): tab widgets with the same name
        accept each other's tabs.
        """
        if self.movable:
            return f"ginga-tabs-{self.group}"
        # can't move, but a group name is needed to detach a tab: make
        # it one that no other tab widget has
        return f"ginga-tabs-solo-{self._dnd_id}"

    # --- completing a drag ---

    def move_tab_from(self, src, child, index=None):
        """Move `child` from tab widget `src` to this one, inserting it
        at `index` (append if None), and make it the current tab.
        """
        title = src.get_tab_title(child)
        src.remove(child)
        if index is None or index < 0 or index > self.num_children():
            index = self.num_children()
        self.insert_widget(index, child, title=title)
        self.set_index(self.index_of(child))
        self.make_callback('page-move', src, child)
        src._check_auto_close()

    def adopt_tab(self, src, child, index=None):
        """Record that `child` was moved here from tab widget `src` by
        the toolkit itself (its native page has already moved), to
        position `index` (if known).
        """
        debug(f"adopt {child} from {src._dnd_id} into {self._dnd_id}")
        src.children.remove(child)
        src.make_callback('widget-removed', child)
        if index is None or index < 0 or index > len(self.children):
            self.add_ref(child)
        else:
            self.children.insert(index, child)
        self.make_callback('widget-added', child)
        self.make_callback('page-move', src, child)
        src._check_auto_close()

    def detach_tab(self, child, x=None, y=None):
        """Remove `child` from this widget and hand it to whoever handles
        ``page-detach``.  If nobody does, nothing is done.

        `x`, `y` are the screen position of the drop, if known; they are
        kept in ``child.extdata.detach_pos`` (None if unknown) for the
        handler.  Returns True if the tab was detached.
        """
        if not self.will_callback('page-detach'):
            debug("detach: nobody handles page-detach, cancelled")
            return False
        debug(f"detach {child} from {self._dnd_id} at {x}, {y}")
        child.extdata.detach_size = child.get_size()
        child.extdata.detach_pos = (None if x is None or y is None
                                    else (x, y))
        self.remove(child)
        self.make_callback('page-detach', child)
        self._check_auto_close()
        return True

    # --- a home for detached tabs, for applications without a Desktop ---

    def make_empty_clone(self):
        """Make a new, empty tab widget configured like this one.
        Override if a subclass takes different constructor arguments.
        """
        return self.__class__(tabpos=self.tabpos,
                              reorderable=self.reorderable,
                              movable=self.movable,
                              detachable=self.detachable,
                              group=self.group)

    def make_detached_window(self, child, title=None):
        """Put `child`, a tab detached from this widget, in a new top-level
        window holding a new tab widget configured like this one.

        Meant to be called from a ``page-detach`` handler.  The window
        closes itself when its last tab is moved out of it; if the user
        closes it, ``page-close`` is fired for each of its pages first.
        Returns the new tab widget.
        """
        if title is None:
            title = self.get_tab_title(child)
        tw = self.make_empty_clone()
        top = self._make_toplevel(title)
        top.set_widget(tw)
        tw.add_widget(child, title=title)
        tw._auto_toplevel = top
        top.add_callback('close', tw._auto_toplevel_close_cb)
        size = child.extdata.get('detach_size', None)
        if size is not None:
            wd, ht = size
            if wd > 0 and ht > 0:
                # allow some room for the tab bar
                top.resize(wd, ht + 40)
        pos = child.extdata.get('detach_pos', None)
        if pos is not None:
            top.move(*pos)
        top.show()
        return tw

    def _check_auto_close(self):
        top = self._auto_toplevel
        if top is not None and self.num_children() == 0:
            self._auto_toplevel = None
            top.hide()
            top.delete()

    def _auto_toplevel_close_cb(self, top):
        # the user closed a window made by make_detached_window(): give the
        # application a chance to react to each page going away, then
        # get rid of the window and its contents
        for child in list(self.children):
            self.make_callback('page-close', child)
        self._auto_toplevel = None
        top.hide()
        top.delete()
