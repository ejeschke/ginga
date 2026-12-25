"""Tests for changing the title of a tab (``set_tab_title()`` of the qt
containers) and renaming a tab of the Desktop (``Desktop.rename_tab()``),
as when a channel is renamed.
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


def _titles(nb):
    w = nb.get_widget()
    return [w.tabText(i) for i in range(w.count())]


def test_tabwidget(app):
    nb = Widgets.TabWidget()
    a, b = Widgets.Label('a'), Widgets.Label('b')
    nb.add_widget(a, title='Image')
    nb.add_widget(b, title='Other')
    nb.set_tab_title(a, 'Science')
    assert _titles(nb) == ['Science', 'Other'], \
        "the tab shows the new title: %s" % (_titles(nb),)
    assert a.extdata.tab_title == 'Science', \
        "and the child records it: %s" % (a.extdata.tab_title,)


def test_mdiwidget(app):
    mdi = Widgets.MDIWidget()
    a = Widgets.Label('a')
    subwin = mdi.add_widget(a, title='Image')
    mdi.set_tab_title(a, 'Science')
    title = subwin.get_widget().windowTitle()
    assert title == 'Science' and a.extdata.tab_title == 'Science', \
        "the MDI window shows the new title: %r" % (title,)


def test_stackwidget(app):
    # (a stack shows no titles, but records them)
    stack = Widgets.StackWidget()
    a = Widgets.Label('a')
    stack.add_widget(a, title='Image')
    stack.set_tab_title(a, 'Science')
    assert a.extdata.tab_title == 'Science', \
        "the child records the new title: %s" % (a.extdata.tab_title,)


def _desktop(wstype='tabs'):
    ds = Desktop.Desktop(_App())
    ws = ds.make_ws('left', group=2, movable=True, detachable=True,
                    wstype=wstype)
    for tabname in ('Image', 'Other'):
        ds.add_tab('left', Widgets.Label(tabname), 2, tabname)
    return ds, ws


@pytest.mark.parametrize('wstype', ['tabs', 'mdi'])
def test_desktop_rename_tab(app, wstype):
    ds, ws = _desktop(wstype)
    child = ds.tab['Image'].widget
    ds.rename_tab('Image', 'Science')
    names = sorted(ds.get_tabnames(None))
    assert names == ['Other', 'Science'], \
        "the tab is known by its new name: %s" % (names,)
    assert ds.tab['Science'].widget is child, \
        "the new name finds the same tab"
    assert child.extdata.tab_title == 'Science', \
        "the tab has the new title: %s" % (child.extdata.tab_title,)
    if wstype == 'tabs':
        assert _titles(ws.nb) == ['Science', 'Other'], \
            "and shows it: %s" % (_titles(ws.nb),)
    config = ws.get_configuration()
    assert 'Science' in config['tabs'] and 'Image' not in config['tabs'], \
        "the layout of the workspace has the new title: %s" % (
            list(config['tabs']),)


def test_desktop_rename_tab_case_and_in_use(app):
    ds, ws = _desktop()
    ds.rename_tab('Image', 'IMAGE')
    assert _titles(ws.nb) == ['IMAGE', 'Other'], \
        "a tab can be renamed with a change only in case: %s" % (
            _titles(ws.nb),)
    with pytest.raises(ValueError):
        ds.rename_tab('IMAGE', 'other')


def test_desktop_rename_detached_tab(app):
    ds, ws = _desktop()
    child = ds.tab['Image'].widget
    assert ws.nb.detach_tab(child)
    new_ws = ds.tab['Image'].workspace
    ds.rename_tab('Image', 'Science')
    assert _titles(new_ws.nb) == ['Science'], \
        "a detached tab shows its new title: %s" % (_titles(new_ws.nb),)
