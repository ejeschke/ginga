"""Tests for the closable option of TabWidget and MDIWidget (qt backend).

A close button only asks to close the page (the 'page-close' callback):
the application decides whether to remove it.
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
from ginga.qtw.QtHelp import QtGui, QtCore  # noqa: E402


@pytest.fixture(scope='module')
def app():
    if QtGui.QApplication.instance() is None:
        Widgets.Application(logger=log.get_logger('test', null=True))
    return QtGui.QApplication.instance()


def _closes(widget):
    closed = []
    widget.add_callback('page-close', lambda w, child: closed.append(child))
    return closed


class TestTabWidget:

    def test_not_closable_by_default(self, app):
        tw = Widgets.TabWidget()
        assert not tw.get_widget().tabsClosable(), \
            "tabs should have no close button by default"

    def test_close_button_asks_to_close(self, app):
        tw = Widgets.TabWidget(closable=True)
        child = Widgets.Label('a')
        tw.add_widget(child, title='A')
        closed = _closes(tw)
        assert tw.get_widget().tabsClosable(), \
            "closable=True should give the tabs close buttons"

        # what the tab bar does when its close button is clicked
        tw.get_widget().tabCloseRequested.emit(0)
        assert closed == [child], "the close button should make page-close"
        assert tw.index_of(child) == 0, \
            "the page should stay until the application removes it"


class TestMDIWidget:

    def _subwin(self, closable):
        mdi = Widgets.MDIWidget(closable=closable)
        child = Widgets.Label('x')
        subwin = mdi.add_widget(child, title='X')
        return mdi, child, subwin.get_widget()

    def test_closable_by_default(self, app):
        mdi, child, sw = self._subwin(True)
        closed = _closes(mdi)
        assert Widgets.MDIWidget().closable, \
            "MDI subwindows should be closable by default"
        assert sw.windowFlags() & QtCore.Qt.WindowType.WindowCloseButtonHint, \
            "the subwindow should have a close button"
        assert '&Close' in [a.text() for a in sw.systemMenu().actions()], \
            "the subwindow menu should have Close"

        sw.close()
        assert closed == [child], "closing the subwindow should make page-close"
        assert child in mdi.get_children(), \
            "the subwindow should stay until the application removes it"

    def test_not_closable(self, app):
        mdi, child, sw = self._subwin(False)
        closed = _closes(mdi)
        assert not (sw.windowFlags() &
                    QtCore.Qt.WindowType.WindowCloseButtonHint), \
            "closable=False should leave out the close button"
        texts = [a.text() for a in sw.systemMenu().actions()]
        assert '&Close' not in texts, \
            "closable=False should leave Close out of the subwindow menu"
        assert not sw.systemMenu().actions()[-1].isSeparator(), \
            "no separator should be left at the end of the menu"

        # e.g. Ctrl+F4
        sw.close()
        assert closed == [], "a subwindow that can't be closed should not " \
            "make page-close"
        assert child in mdi.get_children(), "the subwindow should stay"

    def test_tabs_mode(self, app):
        for closable in (True, False):
            mdi = Widgets.MDIWidget(mode='tabs', closable=closable)
            assert mdi.get_widget().tabsClosable() == closable, \
                "in tabs mode, the tabs should follow closable"
