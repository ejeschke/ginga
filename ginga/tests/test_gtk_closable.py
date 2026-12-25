"""Tests for the closable option of TabWidget and MDIWidget (gtk backends).

Only one GTK major version can be loaded into a process, so this module
uses whichever of gtk3/gtk4 is importable -- run it in each environment
to cover both.  Everything is skipped when gi or a display is missing.

A close button only asks to close the page (the 'page-close' callback):
the application decides whether to remove it.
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

from gi.repository import Gtk, GLib  # noqa: E402

from ginga.misc import log  # noqa: E402
from ginga.gw import Widgets  # noqa: E402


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


# NOTE: keep the widgets made by the tests alive (see
# test_gtk_tabwidget_dnd.py)
_keep = []


def _descendants(widget):
    if toolkit == 'gtk3':
        if isinstance(widget, Gtk.Container):
            for w in widget.get_children():
                yield w
                yield from _descendants(w)
    else:
        w = widget.get_first_child()
        while w is not None:
            yield w
            yield from _descendants(w)
            w = w.get_next_sibling()


def _buttons(widget):
    return [w for w in _descendants(widget) if isinstance(w, Gtk.Button)]


def _tab_button(tw, child):
    tab_w = tw.widget.get_tab_label(child.get_widget())
    buttons = _buttons(tab_w)
    return buttons[0] if len(buttons) > 0 else None


def _tabs(n=2, **kwargs):
    tw = Widgets.TabWidget(**kwargs)
    _keep.append(tw)
    children = [Widgets.Label(f"p{i}") for i in range(n)]
    for i, child in enumerate(children):
        tw.add_widget(child, title=f"p{i}")
    return tw, children


def _closes(widget):
    closed = []
    widget.add_callback('page-close', lambda w, child: closed.append(child))
    return closed


class TestTabWidget:

    def test_not_closable_by_default(self, app):
        tw, children = _tabs()
        assert _tab_button(tw, children[0]) is None, \
            "tabs should have no close button by default"

    def test_close_button_asks_to_close(self, app):
        tw, children = _tabs(closable=True)
        closed = _closes(tw)
        button = _tab_button(tw, children[1])
        assert button is not None, \
            "closable=True should give the tabs close buttons"

        button.emit('clicked')
        assert closed == [children[1]], \
            "the close button should make page-close for its page"
        assert tw.index_of(children[1]) == 1, \
            "the page should stay until the application removes it"

    def test_set_tab_title_keeps_close_button(self, app):
        tw, children = _tabs(closable=True)
        tw.set_tab_title(children[0], 'renamed')
        tab_w = tw.widget.get_tab_label(children[0].get_widget())
        labels = [w for w in _descendants(tab_w) if isinstance(w, Gtk.Label)]
        if isinstance(tab_w, Gtk.Label):
            labels.insert(0, tab_w)
        assert [w.get_text() for w in labels] == ['renamed'], \
            "set_tab_title() should change the title on the tab"
        assert _tab_button(tw, children[0]) is not None, \
            "set_tab_title() should keep the close button"

    def test_moved_tab_closes_in_its_new_widget(self, app):
        src, children = _tabs(closable=True, movable=True, group=5)
        dst, _ = _tabs(n=1, closable=True, movable=True, group=5)
        src_closed, dst_closed = _closes(src), _closes(dst)
        child = children[0]

        # what Gtk.Notebook does when a tab is dropped on another notebook
        child_w = child.get_widget()
        label = src.widget.get_tab_label(child_w)
        src.widget.detach_tab(child_w)
        dst.widget.insert_page(child_w, label, 0)
        _flush()
        assert child in dst.get_children(), "the tab should have moved"

        _tab_button(dst, child).emit('clicked')
        assert (src_closed, dst_closed) == ([], [child]), \
            "the close button of a moved tab should make page-close " \
            "in the widget it is in now"

    def test_moved_tab_follows_new_widget_closable(self, app):
        src, children = _tabs(closable=True, movable=True, group=6)
        dst, _ = _tabs(n=1, closable=False, movable=True, group=6)
        child = children[0]
        child_w = child.get_widget()
        label = src.widget.get_tab_label(child_w)
        src.widget.detach_tab(child_w)
        dst.widget.insert_page(child_w, label, 0)
        _flush()
        assert _tab_button(dst, child) is None, \
            "a tab moved to a widget that isn't closable should lose its " \
            "close button"


class TestMDIWidget:

    def test_close_button(self, app):
        for closable in (True, False):
            mdi = Widgets.MDIWidget(closable=closable)
            child = Widgets.Label('x')
            subwin = mdi.add_widget(child, title='X')
            closed = _closes(mdi)
            # minimize, maximize and (if closable) close
            buttons = _buttons(subwin.get_widget().frame)
            assert len(buttons) == (3 if closable else 2), \
                f"closable={closable}: the subwindow should " \
                f"{'' if closable else 'not '}have a close button"
            if closable:
                buttons[-1].emit('clicked')
                assert closed == [child], \
                    "the close button should make page-close"
                assert child in mdi.get_children(), \
                    "the subwindow should stay until the application " \
                    "removes it"

    def test_closable_by_default(self, app):
        assert Widgets.MDIWidget().closable, \
            "MDI subwindows should be closable by default"
