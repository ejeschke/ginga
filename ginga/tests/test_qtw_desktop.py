"""Tests for the Desktop's records of tabs, windows and dialogs, its layout
entry types and its 'all-closed' callback (qt backend).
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

from ginga.misc import log, Bunch  # noqa: E402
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
        self.w = Bunch.Bunch(root=None)

    def make_window(self, title=None):
        return Widgets.TopLevel(title=title)


def _desktop():
    ds = Desktop.Desktop(_App())
    ds.make_ws('left', group=2)
    ds.add_tab('left', Widgets.Label('A'), 2, 'A')
    return ds


def test_remove_tab_closes_a_window(app):
    ds = _desktop()
    widget = Widgets.Label('W')
    bnch = ds.add_widget_as_toplevel('Win', widget)
    topw = bnch.parent
    assert topw.get_widget().isVisible(), "the window is shown"
    # (these looked for the workspace of the window's record)
    ds.highlight_tab('Win', True)
    ds.raise_tab('Win')
    ds.remove_tab('Win')
    assert 'Win' not in ds.tab and bnch.uniqname not in ds.tab, \
        "remove_tab() forgets the window's records"
    assert ds._find_tab(widget) is None, "and the widget"
    assert 'A' in ds.tab, "and leaves the other tabs alone"
    assert 'Win' in ds.node, "the window's size and position are remembered"


def test_remove_tab_closes_a_dialog(app):
    ds = _desktop()
    widget = Widgets.Label('D')
    bnch = ds.add_widget_as_dialog('Dlg', widget)
    ds.highlight_tab('Dlg', True)
    ds.remove_tab('Dlg')
    assert 'Dlg' not in ds.tab and ds._find_tab(widget) is None, \
        "remove_tab() forgets the dialog's records"
    assert bnch.parent not in ds._cur_dialogs, "and closes the dialog"


def test_remove_tab_in_a_workspace(app):
    ds = _desktop()
    ds.remove_tab('A')
    assert 'A' not in ds.tab, "remove_tab() forgets the tab"
    assert ds.get_ws('left').num_pages() == 0, \
        "and removes it from its workspace"


@pytest.mark.parametrize('wstype', ['tabs', 'mdi', 'stack', 'grid'])
def test_layout_workspace_types(app, wstype):
    ds = Desktop.Desktop(_App())
    ds.make_desktop(['ws', dict(name='main', wstype=wstype),
                     [('A', ['ws', dict(name='inner', wstype='tabs')])]])
    assert ds.get_ws('main').wstype == wstype, \
        "a 'ws' entry makes a workspace of its wstype"
    assert ds.has_ws('inner') and 'a' in ds.tab, \
        "with the sub-layout of its tabs"


@pytest.mark.parametrize('kind', ['tabs', 'mdi', 'stack', 'grid'])
def test_layout_rejects_workspace_types_as_kinds(app, kind):
    ds = Desktop.Desktop(_App())
    with pytest.raises(ValueError, match="use \\['ws'"):
        ds.make_desktop([kind, dict(name='main')])


def test_all_closed_after_the_last_window(app):
    ds = _desktop()
    calls = []
    ds.add_callback('all-closed', lambda ds: calls.append(len(ds.toplevels)))
    ws1 = ds.create_toplevel_ws('one', 200, 200)
    ws2 = ds.create_toplevel_ws('two', 200, 200)
    top1, top2 = ws1.extdata.top_w, ws2.extdata.top_w
    # a plugin's window is not one of the desktop's windows
    ds.remove_tab(ds.add_widget_as_toplevel('Win', Widgets.Label('W')).name)
    ds.remove_toplevel(top1)
    assert calls == [], "no 'all-closed' while a window is left"
    ds.remove_toplevel(top2)
    assert calls == [0], "'all-closed' once the last window is closed"
    ds.remove_tab(ds.add_widget_as_toplevel('Win2', Widgets.Label('W')).name)
    assert calls == [0], "and only once"
