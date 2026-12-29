"""Tests for moving and detaching tabs between qt TabWidgets.

The drag itself (QDrag.exec) is modal and needs a real pointer, so these
tests drive the steps around it: what a drop target accepts, what it
records on a drop, and how the move or detach is completed.
"""

import json
import os

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

try:
    import qtpy                              # noqa: F401
except Exception:                            # pragma: no cover
    pytest.skip("no usable qt binding", allow_module_level=True)

from ginga.qtw import Widgets  # noqa: E402
from ginga.qtw.QtHelp import QtGui, QtCore  # noqa: E402
from ginga.gw import tab_dnd  # noqa: E402


@pytest.fixture(scope='module')
def app():
    if QtGui.QApplication.instance() is None:
        Widgets.Application()
    return QtGui.QApplication.instance()


def _tabs(app, n=3, prefix='p', **kwargs):
    kwargs.setdefault('movable', True)
    tw = Widgets.TabWidget(**kwargs)
    pages = []
    for i in range(n):
        page = Widgets.Label(f"{prefix}{i}")
        tw.add_widget(page, title=f"{prefix}{i}")
        pages.append(page)
    return tw, pages


def _titles(tw):
    return [tw.widget.tabText(i) for i in range(tw.widget.count())]


def _payload(tw, child):
    return json.loads(tw.make_payload(child).decode('utf-8'))


class TestAccepts:

    def test_same_group(self, app):
        a, pages = _tabs(app, group=1)
        b, _ = _tabs(app, group=1)
        assert b.accepts_payload(_payload(a, pages[0]))

    def test_different_group(self, app):
        a, pages = _tabs(app, group=1)
        b, _ = _tabs(app, group=2)
        assert not b.accepts_payload(_payload(a, pages[0]))

    def test_not_onto_self(self, app):
        a, pages = _tabs(app, group=1)
        assert not a.accepts_payload(_payload(a, pages[0]))

    def test_destination_not_movable(self, app):
        a, pages = _tabs(app, group=1)
        b, _ = _tabs(app, group=1, movable=False)
        assert not b.accepts_payload(_payload(a, pages[0]))

    def test_source_not_movable(self, app):
        a, pages = _tabs(app, group=1, movable=False, detachable=True)
        b, _ = _tabs(app, group=1)
        assert not b.accepts_payload(_payload(a, pages[0]))

    def test_other_process(self, app):
        a, pages = _tabs(app, group=1)
        b, _ = _tabs(app, group=1)
        payload = _payload(a, pages[0])
        payload['app_id'] = 'someone-else'
        assert not b.accepts_payload(payload)

    def test_garbage(self, app):
        b, _ = _tabs(app, group=1)
        assert not b.accepts_payload(tab_dnd.decode_payload(b'not json'))


class TestMove:

    def test_move_inserts_and_fires(self, app):
        a, apages = _tabs(app, prefix='a', group=1)
        b, bpages = _tabs(app, prefix='b', group=1)
        events = []
        b.add_callback('page-move',
                       lambda w, src, child: events.append(('move', w, src,
                                                            child)))
        a.add_callback('widget-removed',
                       lambda w, child: events.append(('removed', child)))
        b.add_callback('widget-added',
                       lambda w, child: events.append(('added', child)))

        child = apages[1]
        b.move_tab_from(a, child, index=1)

        assert _titles(a) == ['a0', 'a2']
        assert _titles(b) == ['b0', 'a1', 'b1', 'b2']
        assert child not in a.get_children()
        assert child in b.get_children()
        assert b.get_index() == 1
        assert b.index_to_widget(1) is child
        assert events == [('removed', child), ('added', child),
                          ('move', b, a, child)]

    def test_move_appends_by_default(self, app):
        a, apages = _tabs(app, prefix='a', group=1)
        b, _ = _tabs(app, prefix='b', group=1)
        b.move_tab_from(a, apages[0])
        assert _titles(b) == ['b0', 'b1', 'b2', 'a0']


class TestDrop:

    def test_drop_records_result_on_source(self, app):
        from qtpy.QtGui import QDropEvent
        a, apages = _tabs(app, prefix='a', group=1)
        b, _ = _tabs(app, prefix='b', group=1)
        b.widget.resize(400, 300)
        b.widget.show()
        data = QtCore.QMimeData()
        data.setData(tab_dnd.MIME_TYPE, a.make_payload(apages[0]))
        # drop in the page area, below the tab bar: append
        ev = QDropEvent(QtCore.QPointF(200, 200),
                        QtCore.Qt.DropAction.MoveAction, data,
                        QtCore.Qt.MouseButton.LeftButton,
                        QtCore.Qt.KeyboardModifier.NoModifier)
        b.drop(ev)
        assert ev.isAccepted()
        assert a._drop_result == (b, 3)
        b.widget.hide()

    def test_drop_ignored_for_other_group(self, app):
        from qtpy.QtGui import QDropEvent
        a, apages = _tabs(app, prefix='a', group=1)
        b, _ = _tabs(app, prefix='b', group=2)
        data = QtCore.QMimeData()
        data.setData(tab_dnd.MIME_TYPE, a.make_payload(apages[0]))
        ev = QDropEvent(QtCore.QPointF(5, 5),
                        QtCore.Qt.DropAction.MoveAction, data,
                        QtCore.Qt.MouseButton.LeftButton,
                        QtCore.Qt.KeyboardModifier.NoModifier)
        b.drop(ev)
        assert not ev.isAccepted()
        assert a._drop_result is None


class TestDetach:

    def test_detach_with_listener(self, app):
        a, apages = _tabs(app, prefix='a', group=1, detachable=True)
        got = []
        a.add_callback('page-detach', lambda w, child: got.append(child))
        assert a.detach_tab(apages[0], x=10, y=20)
        assert got == [apages[0]]
        assert _titles(a) == ['a1', 'a2']
        assert apages[0] not in a.get_children()
        assert apages[0].extdata.detach_pos == (10, 20)

    def test_detach_without_listener_cancels(self, app):
        a, apages = _tabs(app, prefix='a', group=1, detachable=True)
        assert not a.detach_tab(apages[0])
        assert _titles(a) == ['a0', 'a1', 'a2']
        assert apages[0] in a.get_children()

    def _detach_to_window(self, a, child):
        made = []
        a.add_callback('page-detach',
                       lambda w, c: made.append(w.make_detached_window(c)))
        a.detach_tab(child, x=10, y=20)
        assert len(made) == 1
        return made[0]

    def test_make_detached_window(self, app):
        a, apages = _tabs(app, prefix='a', group=7, detachable=True,
                          reorderable=True)
        child = apages[1]
        tw = self._detach_to_window(a, child)
        assert isinstance(tw, Widgets.TabWidget)
        assert (tw.group, tw.movable, tw.detachable, tw.reorderable) == \
            (7, True, True, True)
        assert tw.get_children() == [child]
        assert _titles(tw) == ['a1']
        top = tw._auto_toplevel
        assert isinstance(top, Widgets.TopLevel)
        assert top.get_widget().isVisible()

        # moving its last tab back out closes the window
        a.move_tab_from(tw, child, index=0)
        assert tw._auto_toplevel is None
        assert _titles(a) == ['a1', 'a0', 'a2']

    def test_closing_detached_window(self, app):
        a, apages = _tabs(app, prefix='a', group=1, detachable=True)
        tw = self._detach_to_window(a, apages[0])
        closed = []
        tw.add_callback('page-close', lambda w, child: closed.append(child))
        top = tw._auto_toplevel
        top.close()
        assert closed == [apages[0]]
        assert tw._auto_toplevel is None


def _make_drag_move_event(data):
    """Make a drag move event at (1, 1), carrying the mime data `data`."""
    from qtpy.QtGui import QDragMoveEvent
    args = (QtCore.Qt.DropAction.MoveAction, data,
            QtCore.Qt.MouseButton.LeftButton,
            QtCore.Qt.KeyboardModifier.NoModifier)
    try:
        return QDragMoveEvent(QtCore.QPointF(1, 1), *args)
    except TypeError:
        # <-- older versions of Qt only take whole pixels
        return QDragMoveEvent(QtCore.QPoint(1, 1), *args)


class TestDragWatcher:
    """The drag watcher decides whether a drop that nobody accepted was
    outside of the application (detach) or inside it (cancel).
    """

    def _send(self, obj, event):
        QtGui.QApplication.instance().sendEvent(obj, event)

    def test_tracks_our_windows(self, app):
        from qtpy.QtGui import QWindow
        from ginga.qtw import QtHelp
        qapp = QtGui.QApplication.instance()
        win = QWindow()
        watcher = QtHelp.DragWatcher()
        qapp.installEventFilter(watcher)
        try:
            assert watcher.in_app
            self._send(win, QtCore.QEvent(QtCore.QEvent.Type.DragLeave))
            assert not watcher.in_app
            data = QtCore.QMimeData()
            ev = _make_drag_move_event(data)
            self._send(win, ev)
            assert watcher.in_app
        finally:
            qapp.removeEventFilter(watcher)

    def test_leave_after_drop_ignored(self, app):
        # under Wayland, a drop on our window is followed by a drag
        # leave to it; the drop was still inside the application
        from qtpy.QtGui import QWindow, QDropEvent
        from ginga.qtw import QtHelp
        qapp = QtGui.QApplication.instance()
        win = QWindow()
        watcher = QtHelp.DragWatcher()
        qapp.installEventFilter(watcher)
        try:
            data = QtCore.QMimeData()
            ev = QDropEvent(QtCore.QPointF(1, 1),
                            QtCore.Qt.DropAction.MoveAction, data,
                            QtCore.Qt.MouseButton.LeftButton,
                            QtCore.Qt.KeyboardModifier.NoModifier)
            self._send(win, ev)
            self._send(win, QtCore.QEvent(QtCore.QEvent.Type.DragLeave))
            assert watcher.in_app
        finally:
            qapp.removeEventFilter(watcher)

    def test_ignores_widget_level_leave(self, app):
        # moving between widgets inside a window sends DragLeave to
        # the widget left; that is not leaving the application
        from ginga.qtw import QtHelp
        qapp = QtGui.QApplication.instance()
        w = QtGui.QWidget()
        watcher = QtHelp.DragWatcher()
        qapp.installEventFilter(watcher)
        try:
            self._send(w, QtCore.QEvent(QtCore.QEvent.Type.DragLeave))
            assert watcher.in_app
        finally:
            qapp.removeEventFilter(watcher)

    def _move_event(self, mime_type):
        data = QtCore.QMimeData()
        data.setData(mime_type, b'{}')
        ev = _make_drag_move_event(data)
        ev.ignore()
        # NOTE: the event does not own its mime data, so keep it alive
        ev._mime_data = data
        return ev

    def test_catch_accepts_unaccepted_tab_drag(self, app):
        # under Wayland, a tab drag nobody accepts must still be accepted
        # at the window, so that a release there arrives as a drop
        from qtpy.QtGui import QWindow
        from ginga.qtw import QtHelp
        qapp = QtGui.QApplication.instance()
        win = QWindow()
        watcher = QtHelp.DragWatcher(catch_mime_type=tab_dnd.MIME_TYPE)
        qapp.installEventFilter(watcher)
        try:
            ev = self._move_event(tab_dnd.MIME_TYPE)
            self._send(win, ev)
            assert ev.isAccepted()
            assert ev.dropAction() == QtCore.Qt.DropAction.MoveAction

            # other drags are left alone
            ev = self._move_event('text/plain')
            self._send(win, ev)
            assert not ev.isAccepted()
        finally:
            qapp.removeEventFilter(watcher)

    def test_no_catch_by_default(self, app):
        from qtpy.QtGui import QWindow
        from ginga.qtw import QtHelp
        qapp = QtGui.QApplication.instance()
        win = QWindow()
        watcher = QtHelp.DragWatcher()
        qapp.installEventFilter(watcher)
        try:
            ev = self._move_event(tab_dnd.MIME_TYPE)
            self._send(win, ev)
            assert not ev.isAccepted()
        finally:
            qapp.removeEventFilter(watcher)


class TestNesting:

    def test_not_into_itself(self, app):
        # a tab holding a tab widget can't be dropped into that widget
        outer, _ = _tabs(app, prefix='o', group=1)
        inner, _ = _tabs(app, prefix='i', group=1)
        outer.add_widget(inner, title='inner')
        assert not inner.accepts_payload(_payload(outer, inner))

    def test_not_into_a_descendant(self, app):
        outer, _ = _tabs(app, prefix='o', group=1)
        inner, _ = _tabs(app, prefix='i', group=1)
        box = Widgets.VBox()
        box.add_widget(inner)
        outer.add_widget(box, title='box')
        assert not inner.accepts_payload(_payload(outer, box))
        # other tabs of the outer widget can still go there
        assert inner.accepts_payload(_payload(outer,
                                              outer.index_to_widget(0)))
