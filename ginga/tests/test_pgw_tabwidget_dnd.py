"""Tests for moving and detaching tabs between pg TabWidgets.

The dragging is done in the browser; these tests deliver the callbacks
the browser sends when a drag ends (as the session would receive them)
and check that the widgets' records, and a Desktop's, follow.  No browser
is needed: the session simply has no connection attached.
"""

import logging

import sys

import pytest

try:
    import pgwidgets                         # noqa: F401
    from pgwidgets.tab_model import TAB_MOVE_CALLBACKS  # noqa: F401
except Exception:                            # pragma: no cover
    pytest.skip("pgwidgets with tab moves not available",
                allow_module_level=True)

# ginga.gw.Widgets binds to a toolkit when first imported, and stays bound:
# if another test module in this process got there first, these tests
# can't run here (run this file on its own)
_gw = sys.modules.get('ginga.gw.Widgets')
if _gw is not None and getattr(_gw, 'tkname', None) != 'pg':
    pytest.skip("ginga.gw.Widgets is already bound to another toolkit "
                "in this process", allow_module_level=True)

import ginga.toolkit  # noqa: E402
try:
    ginga.toolkit.use('pg')
except Exception:                            # pragma: no cover
    pytest.skip("another toolkit is already in use",
                allow_module_level=True)

from ginga.web.pgw import Widgets  # noqa: E402
from ginga.gw import Desktop  # noqa: E402


@pytest.fixture(scope='module')
def app():
    # no servers are started (that happens in start()/mainloop()), so
    # the port is never bound
    return Widgets.Application(logger=logging.getLogger('test_pgw_dnd'),
                               port=25192)


def _browser(app, widget, action, *args):
    """Deliver a callback from the browser, and run the handlers it
    queues, as the main loop would."""
    session = app.default_session
    wire = [{'__wid__': a.wid} if hasattr(a, 'wid') else a for a in args]
    session._dispatch_callback(widget.wid, action, *wire)
    q = app._cb_queue
    while not q.empty():
        handler, cb_args, kwargs, _slot = q.get_nowait()
        handler(*cb_args, **kwargs)


def _tabs(prefix='p', n=3, **kwargs):
    kwargs.setdefault('movable', True)
    tw = Widgets.TabWidget(**kwargs)
    for i in range(n):
        tw.add_widget(Widgets.Label(f"{prefix}{i}"), title=f"{prefix}{i}")
    return tw


def _titles(tw):
    return [child.extdata.tab_title for child in tw.get_children()]


def _model_titles(tw):
    # the order the session replays the tabs in on reconstruction
    return [entry[1][0]['title'] for entry in tw._children]


class TestMove:

    def test_options_passed_on(self, app):
        tw = _tabs(group=4, reorderable=True, detachable=True)
        opts = tw._constructor_options
        assert (opts['movable'], opts['detachable'], opts['group'],
                opts['reorderable']) == (True, True, 4, True)

    def test_insert_widget(self, app):
        tw = _tabs('a')
        tw.insert_widget(1, Widgets.Label('x'), title='x')
        assert _titles(tw) == ['a0', 'x', 'a1', 'a2']
        assert _model_titles(tw) == ['a0', 'x', 'a1', 'a2']

    def test_browser_move_is_adopted(self, app):
        a, b = _tabs('a', group=1), _tabs('b', group=1)
        events = []
        b.add_callback('page-move',
                       lambda w, src, child: events.append((src, child)))
        child = a.index_to_widget(1)

        _browser(app, b, 'page-move', a, child, 0)

        assert _titles(a) == ['a0', 'a2']
        assert _titles(b) == ['a1', 'b0', 'b1', 'b2']
        assert _model_titles(b) == ['a1', 'b0', 'b1', 'b2']
        assert events == [(a, child)]

    def test_browser_reorder(self, app):
        tw = _tabs('a', reorderable=True)
        _browser(app, tw, 'page-reorder', tw.index_to_widget(0), 2)
        assert _titles(tw) == ['a1', 'a2', 'a0']
        assert _model_titles(tw) == ['a1', 'a2', 'a0']

    def test_move_tab_from(self, app):
        a, b = _tabs('a', group=1), _tabs('b', group=1)
        child = a.index_to_widget(2)
        b.move_tab_from(a, child, index=1)
        assert _titles(a) == ['a0', 'a1']
        assert _titles(b) == ['b0', 'a2', 'b1', 'b2']
        assert _model_titles(b) == ['b0', 'a2', 'b1', 'b2']
        assert b.get_index() == 1

    def test_not_into_itself(self, app):
        outer, inner = _tabs('o', group=1), _tabs('i', group=1)
        outer.add_widget(inner, title='inner')
        assert inner.is_inside(inner)
        assert inner.is_inside(outer)
        assert not inner.is_inside(outer.index_to_widget(0))


class TestDetach:

    def test_listens_only_when_handled(self, app):
        tw = _tabs('a', detachable=True)
        assert 'page-detach' not in tw._registered_callbacks
        tw.add_callback('page-detach', lambda w, child: None)
        assert 'page-detach' in tw._registered_callbacks

    def test_with_listener(self, app):
        a = _tabs('a', group=1, detachable=True)
        got = []
        a.add_callback('page-detach', lambda w, child: got.append(child))
        child = a.index_to_widget(1)
        _browser(app, a, 'page-detach', child, 300, 200)
        assert got == [child]
        assert _titles(a) == ['a0', 'a2']
        assert _model_titles(a) == ['a0', 'a2']
        assert child.extdata.detach_pos == (300, 200)

    def test_not_detachable(self, app):
        a = _tabs('a', group=1, detachable=False)
        got = []
        a.add_callback('page-detach', lambda w, child: got.append(child))
        _browser(app, a, 'page-detach', a.index_to_widget(0), 300, 200)
        assert got == []
        assert _titles(a) == ['a0', 'a1', 'a2']

    def test_make_detached_window(self, app):
        a = _tabs('a', group=3, detachable=True, reorderable=True)
        made = []
        a.add_callback('page-detach',
                       lambda w, c: made.append(w.make_detached_window(c)))
        child = a.index_to_widget(0)
        _browser(app, a, 'page-detach', child, 10, 20)
        tw = made[0]
        assert tw.get_children() == [child]
        assert (tw.group, tw.movable, tw.detachable, tw.reorderable) == \
            (3, True, True, True)
        # moving its last tab out closes the window
        a.move_tab_from(tw, child)
        assert tw._auto_toplevel is None


class _App:
    def __init__(self, app):
        self.logger = logging.getLogger('test_pgw_dnd')
        self._app = app

    def make_window(self, title=None):
        return self._app.make_window(title=title)


class TestDesktop:

    def test_detach_and_return(self, app):
        ds = Desktop.Desktop(_App(app))
        left = ds.make_ws('left', group=2, movable=True, detachable=True)
        for name in ('A', 'B'):
            ds.add_tab('left', Widgets.Label(name), 2, name)
        child = ds.tab['B'].widget

        _browser(app, left.nb, 'page-detach', child, 50, 60)

        new_ws = ds.tab['B'].workspace
        assert new_ws is not left and new_ws.extdata.detached
        assert new_ws.nb.get_children() == [child]
        assert new_ws.nb.group == left.nb.group

        # a move back in the browser empties, and so removes, the new
        # workspace
        _browser(app, left.nb, 'page-move', new_ws.nb, child, 0)
        assert ds.tab['B'].workspace is left
        assert not ds.has_ws(new_ws.name)
