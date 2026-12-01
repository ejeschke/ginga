"""Tests for moving and detaching tabs between gtk TabWidgets.

Only one GTK major version can be loaded into a process, so this module
uses whichever of gtk3/gtk4 is importable -- run it in each environment
to cover both.  Everything is skipped when gi or a display is missing.

Gtk.Notebook does the dragging itself, so these tests do what it does
when a drag ends -- move a page between notebooks, or ask for a window
for it ("create-window") -- and check that our records follow.
"""

import importlib
import os
import sys

import pytest

pytest.importorskip('gi')

if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
    pytest.skip("gtk needs a display", allow_module_level=True)

toolkit = None
for _name in ('gtk3', 'gtk4'):
    try:
        importlib.import_module(f'ginga.{_name}w.Widgets')
        toolkit = _name
        break
    except Exception:                                  # pragma: no cover
        continue
if toolkit is None:                                    # pragma: no cover
    pytest.skip("no gtk backend importable", allow_module_level=True)

# ginga.gw.Widgets binds to a toolkit when first imported, and stays bound:
# if another test module in this process got there first, these tests
# can't run here (run this file on its own)
_gw = sys.modules.get('ginga.gw.Widgets')
if _gw is not None and getattr(_gw, 'tkname', None) != toolkit:
    pytest.skip("ginga.gw.Widgets is already bound to another toolkit "
                "in this process", allow_module_level=True)

import ginga.toolkit  # noqa: E402
ginga.toolkit.use(toolkit)

from gi.repository import GLib  # noqa: E402

from ginga.misc import log  # noqa: E402
from ginga.gw import Widgets, Desktop  # noqa: E402


@pytest.fixture(scope='module')
def app():
    app = Widgets.Application(logger=log.get_logger('test', null=True))
    yield app
    # empty the notebooks while everything is still alive: under gtk4, one
    # torn down at interpreter exit emits signals for its pages into
    # half-finalized wrappers, and crashes
    for tw in _keep:
        for child in list(tw.get_children()):
            tw.remove(child)
    _flush()


def _flush():
    ctx = GLib.MainContext.default()
    while ctx.pending():
        ctx.iteration(False)


# NOTE: keep the widgets made by the tests alive: under gtk4, a notebook
# torn down by the garbage collector emits signals as its pages go away,
# with the wrappers of those pages half gone
_keep = []


def _tabs(prefix='p', n=3, **kwargs):
    kwargs.setdefault('movable', True)
    tw = Widgets.TabWidget(**kwargs)
    _keep.append(tw)
    for i in range(n):
        tw.add_widget(Widgets.Label(f"{prefix}{i}"), title=f"{prefix}{i}")
    return tw


def _titles(tw):
    return [child.extdata.tab_title for child in
            (tw.index_to_widget(i) for i in range(tw.widget.get_n_pages()))]


def _native_move(src, dst, child, index=0):
    # what Gtk.Notebook does when a tab is dropped on another notebook
    child_w = child.get_widget()
    label = src.widget.get_tab_label(child_w)
    src.widget.detach_tab(child_w)
    dst.widget.insert_page(child_w, label, index)


def _ask_window(tw, child):
    # what Gtk.Notebook does when a tab is dropped where nothing took it
    if toolkit == 'gtk3':
        res = tw._tab_detach_cb(tw.widget, child.get_widget(), 10, 20)
    else:
        res = tw._tab_detach_cb(tw.widget, child.get_widget())
    # we never hand Gtk a notebook; we detach the tab ourselves later
    assert res is None
    _flush()


class TestGroups:

    def test_same_group_name(self, app):
        a, b = _tabs(group=1), _tabs(group=1)
        assert a.widget.get_group_name() == b.widget.get_group_name()

    def test_different_group_name(self, app):
        a, b = _tabs(group=1), _tabs(group=2)
        assert a.widget.get_group_name() != b.widget.get_group_name()

    def test_not_movable_has_its_own_group(self, app):
        a = _tabs(group=1, movable=False, detachable=True)
        b = _tabs(group=1, movable=False, detachable=True)
        c = _tabs(group=1)
        names = {a.widget.get_group_name(), b.widget.get_group_name(),
                 c.widget.get_group_name()}
        assert len(names) == 3

    def test_tab_drag_flags(self, app):
        a = _tabs(group=1, reorderable=True, movable=False)
        child_w = a.index_to_widget(0).get_widget()
        assert a.widget.get_tab_reorderable(child_w)
        assert not a.widget.get_tab_detachable(child_w)
        b = _tabs(group=1, detachable=True, movable=False)
        child_w = b.index_to_widget(0).get_widget()
        assert not b.widget.get_tab_reorderable(child_w)
        assert b.widget.get_tab_detachable(child_w)


class TestMove:

    def test_native_move_is_adopted(self, app):
        a, b = _tabs('a', group=1), _tabs('b', group=1, reorderable=True)
        events = []
        b.add_callback('page-move',
                       lambda w, src, child: events.append((src, child)))
        child = a.index_to_widget(1)

        _native_move(a, b, child, index=0)

        assert child not in a.get_children()
        assert child in b.get_children()
        assert _titles(a) == ['a0', 'a2']
        assert _titles(b) == ['a1', 'b0', 'b1', 'b2']
        assert events == [(a, child)]
        # the moved tab takes on the drag settings of its new notebook
        assert b.widget.get_tab_reorderable(child.get_widget())

    def test_move_tab_from(self, app):
        a, b = _tabs('a', group=1), _tabs('b', group=1)
        child = a.index_to_widget(2)
        b.move_tab_from(a, child, index=1)
        assert _titles(a) == ['a0', 'a1']
        assert _titles(b) == ['b0', 'a2', 'b1', 'b2']
        assert b.get_index() == 1

    def test_programmatic_remove_is_not_a_move(self, app):
        a, b = _tabs('a', group=1), _tabs('b', group=1)
        child = a.index_to_widget(0)
        a.remove(child)
        b.add_widget(child, title='a0')
        assert child in b.get_children()
        assert _titles(b) == ['b0', 'b1', 'b2', 'a0']

    def test_not_into_itself(self, app):
        outer, inner = _tabs('o', group=1), _tabs('i', group=1)
        outer.add_widget(inner, title='inner')
        assert inner.is_inside(inner)
        box = Widgets.VBox()
        inner2 = _tabs('j', group=1)
        box.add_widget(inner2)
        assert inner2.is_inside(box)
        assert not inner2.is_inside(outer.index_to_widget(0))


class TestDetach:

    def test_without_listener_cancels(self, app):
        a = _tabs('a', group=1, detachable=True)
        _ask_window(a, a.index_to_widget(0))
        assert _titles(a) == ['a0', 'a1', 'a2']

    def test_not_detachable(self, app):
        a = _tabs('a', group=1, detachable=False)
        got = []
        a.add_callback('page-detach', lambda w, child: got.append(child))
        _ask_window(a, a.index_to_widget(0))
        assert got == []
        assert _titles(a) == ['a0', 'a1', 'a2']

    def test_with_listener(self, app):
        a = _tabs('a', group=1, detachable=True)
        got = []
        a.add_callback('page-detach', lambda w, child: got.append(child))
        child = a.index_to_widget(1)
        _ask_window(a, child)
        assert got == [child]
        assert _titles(a) == ['a0', 'a2']
        GtkHelp = importlib.import_module(f'ginga.{toolkit}w.GtkHelp')
        if toolkit == 'gtk3' and not GtkHelp.is_wayland():
            assert child.extdata.detach_pos == (10, 20)

    def test_make_detached_window(self, app):
        a = _tabs('a', group=3, detachable=True, reorderable=True)
        made = []
        a.add_callback('page-detach',
                       lambda w, c: made.append(w.make_detached_window(c)))
        child = a.index_to_widget(0)
        _ask_window(a, child)
        tw = made[0]
        assert tw.get_children() == [child]
        assert (tw.group, tw.movable, tw.detachable, tw.reorderable) == \
            (3, True, True, True)
        # moving its last tab out closes the window
        a.move_tab_from(tw, child)
        assert tw._auto_toplevel is None


class _App:
    def __init__(self):
        self.logger = log.get_logger('test', null=True)

    def make_window(self, title=None):
        return Widgets.TopLevel(title=title)


class TestDesktop:

    def test_detach_and_return(self, app):
        ds = Desktop.Desktop(_App())
        left = ds.make_ws('left', group=2, movable=True, detachable=True)
        for name in ('A', 'B'):
            ds.add_tab('left', Widgets.Label(name), 2, name)
        child = ds.tab['B'].widget

        _ask_window(left.nb, child)

        new_ws = ds.tab['B'].workspace
        assert new_ws is not left and new_ws.extdata.detached
        assert new_ws.nb.get_children() == [child]
        assert new_ws.nb.widget.get_group_name() == \
            left.nb.widget.get_group_name()

        # a native move back empties, and so removes, the new workspace
        _native_move(new_ws.nb, left.nb, child)
        assert ds.tab['B'].workspace is left
        assert not ds.has_ws(new_ws.name)
