"""Tests for the Desktop's handling of tabs moved or detached between its
workspaces (qt backend).
"""

import os
import sys

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

try:
    import qtpy                              # noqa: F401
except Exception:                            # pragma: no cover
    pytest.skip("no usable qt binding", allow_module_level=True)

# ginga.gw.Widgets binds to a toolkit when first imported, and stays bound:
# if another test module in this process got there first, these tests
# can't run here (run this file on its own)
_gw = sys.modules.get('ginga.gw.Widgets')
if _gw is not None and getattr(_gw, 'tkname', None) != 'qt':
    pytest.skip("ginga.gw.Widgets is already bound to another toolkit "
                "in this process", allow_module_level=True)

import ginga.toolkit  # noqa: E402
ginga.toolkit.use('qt')

from ginga.misc import log  # noqa: E402
from ginga.qtw import Widgets  # noqa: E402
from ginga.qtw.QtHelp import QtGui  # noqa: E402
from ginga.gw import Desktop  # noqa: E402


@pytest.fixture(scope='module')
def app():
    if QtGui.QApplication.instance() is None:
        Widgets.Application(logger=log.get_logger('test', null=True))
    return QtGui.QApplication.instance()


class _App:
    """The bits of a ginga Application that Desktop uses."""

    def __init__(self):
        self.logger = log.get_logger('test', null=True)

    def make_window(self, title=None):
        return Widgets.TopLevel(title=title)


def _desktop(app, group=2, movable=True, detachable=True):
    ds = Desktop.Desktop(_App())
    wss = []
    for wsname, tabs in (('left', ['A', 'B']), ('right', ['C'])):
        ws = ds.make_ws(wsname, group=group, movable=movable,
                        detachable=detachable)
        for tabname in tabs:
            ds.add_tab(wsname, Widgets.Label(tabname), group, tabname,
                       data=f"data-{tabname}")
        wss.append(ws)
    return ds, wss[0], wss[1]


def _titles(ws):
    nb = ws.nb.get_widget()
    return [nb.tabText(i) for i in range(nb.count())]


class TestDesktopMove:

    def test_workspace_tabs_are_movable(self, app):
        ds, left, right = _desktop(app, group=5)
        assert left.nb.movable and left.nb.detachable
        assert left.nb.group == 5

    def test_move_updates_records(self, app):
        ds, left, right = _desktop(app)
        moved = []
        ds.add_callback('page-move',
                        lambda ds, *args: moved.append(args))
        child = ds.tab['A'].widget

        right.nb.move_tab_from(left.nb, child, index=0)

        assert _titles(left) == ['B']
        assert _titles(right) == ['A', 'C']
        bnch = ds.tab['A']
        assert bnch.workspace is right
        assert bnch.wsname == 'right'
        assert moved == [('A', 'data-A', 'left', 'right')]

        # tab operations by name find the tab in its new workspace
        nb, idx = ds._find_nb('A')
        assert nb is right.nb and idx == 0
        ds.raise_tab('A')
        ds.remove_tab('A')
        assert _titles(right) == ['C']


class TestDesktopDetach:

    def _detach(self, ds, ws, tabname):
        child = ds.tab[tabname].widget
        assert ws.nb.detach_tab(child)
        new_ws = ds.tab[tabname].workspace
        assert new_ws is not ws
        return child, new_ws

    def test_detach_makes_workspace(self, app):
        ds, left, right = _desktop(app, group=4)
        moved = []
        ds.add_callback('page-move', lambda ds, *args: moved.append(args))

        child, new_ws = self._detach(ds, left, 'B')

        assert _titles(left) == ['A']
        assert _titles(new_ws) == ['B']
        assert new_ws.extdata.detached
        assert ds.has_ws(new_ws.name)
        # the new workspace can trade tabs with the rest of its group
        assert (new_ws.group, new_ws.nb.group) == (4, 4)
        assert new_ws.nb.movable and new_ws.nb.detachable
        assert new_ws.extdata.top_w.get_widget().isVisible()
        assert moved == [('B', 'data-B', 'left', new_ws.name)]

    def test_emptied_detached_workspace_goes_away(self, app):
        ds, left, right = _desktop(app)
        child, new_ws = self._detach(ds, left, 'B')

        right.nb.move_tab_from(new_ws.nb, child)

        assert _titles(right) == ['C', 'B']
        assert ds.tab['B'].workspace is right
        assert not ds.has_ws(new_ws.name)
        assert not new_ws.extdata.detached

    def test_closing_detached_window_returns_tabs(self, app):
        ds, left, right = _desktop(app)
        child, new_ws = self._detach(ds, left, 'B')
        # bring another tab into the detached window
        new_ws.nb.move_tab_from(right.nb, ds.tab['C'].widget)
        assert _titles(new_ws) == ['B', 'C']

        new_ws.extdata.top_w.close()

        # 'B' goes back where it was detached from; 'C' was never
        # detached, so it goes to a workspace of the same group
        assert ds.tab['B'].workspace is left
        assert 'B' in _titles(left)
        assert ds.tab['C'].workspace in (left, right)
        assert not ds.has_ws(new_ws.name)

    def test_detach_names_are_unique(self, app):
        ds, left, right = _desktop(app)
        _, ws1 = self._detach(ds, left, 'A')
        _, ws2 = self._detach(ds, left, 'B')
        assert ws1.name != ws2.name


class TestNotMovable:

    def test_default_not_movable(self, app):
        ds = Desktop.Desktop(_App())
        ws = ds.make_ws('ws', group=1)
        assert not ws.nb.movable and not ws.nb.detachable


class TestSavedLayout:

    def test_flags_come_from_app_layout(self, app):
        import json
        import tempfile
        app_layout = ['vbox', dict(name='top'),
                      dict(row=['ws', dict(name='w1', group=2,
                                           movable=True, detachable=True)]),
                      dict(row=['ws', dict(name='w2', group=2)])]
        # a layout saved before the flags existed, or with them off;
        # NOTE: parameters in a saved layout are read back as Bunches
        saved = ['vbox', dict(name='top'),
                 dict(row=['ws', dict(name='w1', group=2, __bunch__=True,
                                      detachable=False, width=123)]),
                 dict(row=['ws', dict(name='w2', group=2, __bunch__=True,
                                      movable=True)])]
        with tempfile.TemporaryDirectory() as tmpdir:
            lo_file = os.path.join(tmpdir, 'layout.json')
            with open(lo_file, 'w') as out_f:
                json.dump(saved, out_f)
            ds = Desktop.Desktop(_App())
            ds.build_desktop(app_layout, lo_file=lo_file)
        w1, w2 = ds.get_ws('w1'), ds.get_ws('w2')
        assert w1.nb.movable and w1.nb.detachable
        assert not w2.nb.movable and not w2.nb.detachable
