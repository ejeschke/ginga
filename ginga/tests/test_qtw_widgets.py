"""Tests for various widgets of the qt backend."""

import math
import os

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

try:
    import qtpy                              # noqa: F401
except Exception:                            # pragma: no cover
    # qtpy can be installed without a usable binding, which raises
    # ImportError rather than ModuleNotFoundError
    pytest.skip("no usable qt binding", allow_module_level=True)

from ginga.qtw import Widgets  # noqa: E402
from ginga.qtw.QtHelp import QMouseEvent, QtCore, QtGui  # noqa: E402
from qtpy.QtTest import QTest  # noqa: E402

COLUMNS = [("Name", 'name'), ("Num", 'num', 'int'), ("Mag", 'mag', 'float'),
           ("Ok", 'ok', 'bool')]
ROWS = [dict(name='a', num=10, mag=1.5, ok=True),
        dict(name='b', num=9, mag=None, ok=False)]


@pytest.fixture(scope='module')
def app():
    # NOTE: reuse the QApplication if another test module made one
    if QtGui.QApplication.instance() is None:
        Widgets.Application()
    return QtGui.QApplication.instance()


@pytest.fixture
def table(app):
    w = Widgets.TableView(columns=COLUMNS, selection_mode='multiple')
    w.set_data(ROWS)
    return w


def test_textsource_find(app):
    w = Widgets.TextSource()
    w.set_text("one two One")
    start, end = w.find("two")
    assert (start.get_offset(), end.get_offset()) == (4, 7)
    assert w.find("three") is None
    start, _ = w.find("one", start=end, case_insensitive=True)
    assert start.get_offset() == 8


def test_fixedlayout_remove(app):
    w = Widgets.FixedLayout()
    child = Widgets.Label("x")
    removed = []
    w.add_callback('widget-removed', lambda w, child: removed.append(child))
    w.add_widget(child, 10, 20)
    w.remove(child)
    assert w.num_children() == 0
    assert child.get_widget().parent() is None
    assert removed == [child]
    with pytest.raises(ValueError):
        w.remove(child)


def test_table_keeps_types(table):
    assert table.get_rows() == ROWS
    assert table.get_row(0) == ROWS[0]
    table.select_path([1])
    assert table.get_selected() == [ROWS[1]]
    table.set_cell(1, 2, 2.25)
    assert table.get_row(1)['mag'] == 2.25


def test_table_types_survive_changes(table):
    table.sort_by_column(1)
    assert [row['num'] for row in table.get_rows()] == [9, 10]
    table.append_column(("New", 'new'))
    assert table.get_row(1) == dict(ROWS[0], new='')
    table.delete_row(0)
    assert table.get_rows() == [dict(ROWS[0], new='')]


def test_table_edit(table):
    # what the user types is a string, whatever the type of the column
    edits = []
    table.add_callback('cell_edited', lambda w, *args: edits.append(args))
    table.set_editable(True)
    assert edits == []
    assert table.get_rows() == ROWS
    table.widget.item(0, 1).setText('11')
    assert edits == [([0], 'num', 10, '11')]
    assert table.get_row(0)['num'] == '11'


def test_table_selected_cells(app):
    w = Widgets.TableView(columns=COLUMNS, selection_mode='single-cell')
    w.set_data(ROWS)
    w.select_cell([0], 'mag')
    assert w.get_selected_cells() == [dict(path=[0], col_key='mag',
                                           value=1.5)]
    w.copy_selection()
    assert QtGui.QApplication.clipboard().text() == '1.5'


@pytest.mark.parametrize('name', ['Frame', 'ScrollArea', 'Expander',
                                  'TopLevel'])
def test_single_child_containers(app, name):
    w = getattr(Widgets, name)()
    one, two = Widgets.Label("one"), Widgets.Label("two")
    for i in range(2):
        for child, other in ((one, two), (two, one)):
            w.set_widget(child)
            assert w.get_children() == [child]
            assert w.get_widget().isAncestorOf(child.get_widget())
            # taken out, but not deleted
            assert other.get_widget().parent() is None
    w.remove(two)
    assert w.num_children() == 0
    assert two.get_widget().parent() is None


def test_expander_stays_open(app):
    w = Widgets.Expander("title")
    w.set_widget(Widgets.Label("one"))
    w.get_widget().show()
    child = Widgets.Label("two")
    w.set_widget(child)
    assert not child.is_visible()
    w.expand(True)
    child = Widgets.Label("three")
    w.set_widget(child)
    assert child.is_visible()


def _check_grid(w, expected):
    """Check that a grid has labels with the texts in `expected`, a list of
    rows with `None` for an empty cell."""
    assert w.get_row_column_count() == (len(expected), len(expected[0]))
    layout = w.get_widget().layout()
    for i, row in enumerate(expected):
        for j, text in enumerate(row):
            item = layout.itemAtPosition(i, j)
            if text is None:
                assert item is None
                assert (i, j) not in w.tbl
                continue
            child = w.get_widget_at_cell(i, j)
            assert child.get_text() == text
            assert item.widget() is child.get_widget()


def test_gridbox_rows(app):
    def labels(text):
        return [Widgets.Label(c) for c in text]

    w = Widgets.GridBox(rows=1, columns=2)
    for i, text in enumerate(("ab", "cd")):
        for j, child in enumerate(labels(text)):
            w.add_widget(child, i, j)
    _check_grid(w, ["ab", "cd"])
    w.insert_row(1, labels("ef"))
    w.insert_row(0)
    _check_grid(w, [[None, None], "ab", "ef", "cd"])
    # the number of rows gets smaller
    w.delete_row(0)
    w.delete_row(2)
    _check_grid(w, ["ab", "ef"])
    w.append_row(labels("gh"))
    w.insert_row(100, labels("ij"))
    _check_grid(w, ["ab", "ef", "gh", "ij"])
    with pytest.raises(ValueError):
        w.delete_row(4)


def test_gridbox_stretch(app):
    w = Widgets.GridBox(rows=2, columns=3)
    w.set_spacing(0)
    for i in range(2):
        for j in range(3):
            w.add_widget(Widgets.Button("x"), i, j)
    grid = w.get_widget()
    grid.layout().setContentsMargins(0, 0, 0, 0)
    grid.resize(600, 200)
    grid.show()

    def get_size(row, col):
        # (widgets that were moved are shown again)
        app.processEvents()
        layout = grid.layout()
        layout.activate()
        rect = layout.cellRect(row, col)
        return rect.width(), rect.height()

    try:
        width = get_size(0, 0)[0]
        assert abs(width - 200) < 3
        w.set_column_stretch(1, 1)
        w.set_row_stretch(0, 1)
        narrow, low = get_size(1, 0)
        assert get_size(0, 1)[0] > 600 - 2 * narrow - 3
        assert get_size(0, 1)[1] > 200 - low - 3
        w.set_column_stretch(2, 2)
        assert get_size(0, 2)[0] > 1.8 * get_size(0, 1)[0]
        # it goes where the row goes
        w.insert_row(0)
        assert get_size(0, 0)[1] < low < get_size(1, 0)[1]
        for col in (1, 2):
            w.set_column_stretch(col, 0)
        assert abs(get_size(1, 0)[0] - 200) < 3
    finally:
        grid.close()


def _gridbox_labels():
    return [Widgets.Label(c) for c in "abc"]


def test_gridbox_stretch_follows_rows(app):
    w = Widgets.GridBox(rows=2, columns=3)
    w.set_row_stretch(1, 1)
    # a row that doesn't exist yet
    w.set_row_stretch(2, 2)
    w.append_row(_gridbox_labels())
    assert w._stretch[0] == {1: 1, 2: 2}
    w.insert_row(1, _gridbox_labels())
    assert w._stretch[0] == {2: 1, 3: 2}
    w.delete_row(2)
    assert w._stretch[0] == {2: 2}
    w.set_row_stretch(2, 0)
    assert w._stretch[0] == {}
    for method in (w.set_row_stretch, w.set_column_stretch):
        for args in ((-1, 1), (0, -1)):
            with pytest.raises(ValueError):
                method(*args)
    with pytest.raises(TypeError):
        w.add_widget(Widgets.Label("x"), 0, 0, stretch=1)


def test_box_insert_widget(app):
    w = Widgets.HBox()
    for text in "ab":
        w.add_widget(Widgets.Label(text))
    for idx, text, expected in [(1, "c", "acb"), (0, "d", "dacb"),
                                (-1, "e", "dacbe"), (100, "f", "dacbef")]:
        w.insert_widget(idx, Widgets.Label(text), stretch=1)
        assert ''.join(c.get_text() for c in w.get_children()) == expected
        layout = w.get_widget().layout()
        assert ([layout.itemAt(i).widget() for i in range(layout.count())] ==
                [c.get_widget() for c in w.get_children()])


def test_mdi_background(app):
    from ginga.gw.mdi import MDI_BACKGROUND
    w = Widgets.MDIWidget()
    assert w.get_widget().background().color().name() == MDI_BACKGROUND


def test_mdi_window_states(app):
    top = Widgets.TopLevel(title="test")
    mdi = Widgets.MDIWidget()
    top.set_widget(mdi)
    top.resize(700, 600)
    child = Widgets.Label("a")
    subwin = mdi.add_widget(child, title="a")
    top.show()
    try:
        subwin.resize(300, 250)
        subwin.move(50, 60)
        w = subwin.get_widget()

        def geometry():
            app.processEvents()
            return w.geometry().getRect()

        # goes back to the last geometry
        subwin.maximize()
        assert w.isMaximized() and geometry() != (50, 60, 300, 250)
        subwin.unmaximize()
        assert geometry() == (50, 60, 300, 250)
        subwin.iconify()
        assert w.isMinimized() and w.isVisible()
        assert geometry() != (50, 60, 300, 250)
        subwin.uniconify()
        assert geometry() == (50, 60, 300, 250)

        # resizing makes it a normal window
        subwin.maximize()
        subwin.resize(280, 270)
        assert not subwin.is_maximized()
        assert geometry() == (50, 60, 280, 270)
        subwin.iconify()
        subwin.resize(290, 260)
        assert not w.isMinimized()
        assert geometry() == (50, 60, 290, 260)
        # ... and so does moving a maximized one
        subwin.maximize()
        subwin.move(10, 20)
        assert not subwin.is_maximized()
        assert geometry() == (10, 20, 290, 260)
    finally:
        top.widget.deleteLater()


def test_scrollarea_scroll_to_pct(app):
    w = Widgets.ScrollArea()
    child = Widgets.Label("x")
    child.get_widget().setMinimumSize(900, 800)
    w.set_widget(child)
    w.resize(300, 200)
    w.show()
    app.processEvents()
    vbar = w.get_widget().verticalScrollBar()
    hbar = w.get_widget().horizontalScrollBar()
    assert vbar.maximum() > 500 and hbar.maximum() > 500

    # a fraction, in either direction and within limits
    for pct, expected in [(0.5, 0.5), (0.0, 0.0), (3, 1.0), (-1, 0.0)]:
        w.scroll_to_pct(pct)
        assert abs(vbar.value() - expected * vbar.maximum()) <= 1
        assert hbar.value() == 0
    w.scroll_to_pct(0.25, vertical=False, horizontal=True)
    assert vbar.value() == 0
    assert abs(hbar.value() - 0.25 * hbar.maximum()) <= 1
    w.hide()


@pytest.mark.parametrize('orientation', ['horizontal', 'vertical'])
def test_scrollbar_range(app, orientation):
    calls = []
    w = Widgets.ScrollBar(orientation=orientation)
    w.add_callback('activated', lambda w, val: calls.append(val))
    for value in (0.0, 0.4, 1.0):
        w.set_value(value)
        assert w.get_value() == value
    assert calls == []          # only the user makes the callback
    w.get_widget().triggerAction(QtGui.QScrollBar.SliderToMinimum)
    assert calls == [0.0]


@pytest.mark.parametrize('style', ['normal', 'clickable'])
def test_label_callbacks(app, style):
    calls = []
    w = Widgets.Label("x", style=style)
    for name in ('activated', 'released'):
        w.add_callback(name, lambda w, name=name: calls.append(name))
    lbl = w.get_widget()
    QTest.mousePress(lbl, QtCore.Qt.LeftButton)
    assert calls == ['activated']
    QTest.mouseRelease(lbl, QtCore.Qt.LeftButton)
    assert calls == ['activated', 'released']
    QTest.mouseClick(lbl, QtCore.Qt.RightButton)
    assert calls == ['activated', 'released']


def test_toolbar_menu_release(app):
    w = Widgets.Toolbar()
    menu = w.add_menu("Edit", mtype='menu')
    sub = menu.add_menu("More")
    for m in (menu, sub):
        m.add_name("One")
    label = [c for c in w.get_children()
             if isinstance(c, Widgets.Label)][0]
    lbl, menu_w, sub_w = [c.get_widget() for c in (label, menu, sub)]
    w.get_widget().show()

    def release_at(point):
        """Open the menu, release the button and see if it stays open."""
        res = []

        def release():
            # (the menu gets all of the events while it is open)
            sub_w.popup(menu_w.geometry().topRight())
            QTest.mouseRelease(menu_w, QtCore.Qt.LeftButton,
                               pos=menu_w.mapFromGlobal(point()))
            res.append(menu_w.isVisible())
            sub_w.close()
            menu_w.close()

        QtCore.QTimer.singleShot(0, release)
        label.make_callback('activated')
        return res

    def center(widget):
        return lambda: widget.mapToGlobal(widget.rect().center())

    try:
        assert release_at(center(lbl)) == [True]    # a click
        assert release_at(center(sub_w)) == [True]
        assert release_at(lambda: QtCore.QPoint(700, 500)) == [False]
    finally:
        w.get_widget().close()


@pytest.mark.parametrize('cls', ['SpinBox', 'Slider', 'Dial'])
def test_set_limits_keeps_value(app, cls):
    calls = []
    w = getattr(Widgets, cls)(dtype=int)
    w.add_callback('value-changed', lambda w, val: calls.append(val))
    w.set_limits(-10, 10, 1)
    assert w.get_value() == 0
    w.set_value(7)
    w.set_limits(0, 100, 1)
    assert w.get_value() == 7
    w.set_limits(0, 5, 1)
    assert w.get_value() == 5
    assert calls == []


def test_dial_step(app):
    w = Widgets.Dial(dtype=float)
    w.set_limits(-20, 20, 0.5)
    w.get_widget().triggerAction(QtGui.QDial.SliderSingleStepAdd)
    assert w.get_value() == pytest.approx(0.5)


@pytest.mark.parametrize('dtype, limits', [
    (int, (0, 100, 1)), (int, (0, 360, 1)), (int, (5, 100000, 7)),
    (float, (-180.0, 180.0, 0.1)), (float, (0.0, 1000.0, 0.01))])
def test_dial_values_are_exact(app, dtype, limits):
    w = Widgets.Dial(dtype=dtype)
    w.set_limits(*limits)
    dial = w.get_widget()
    lo, hi, step = limits
    for i in range(0, 300, 7):
        val = dtype(round(lo + i * step, 6))
        if val > hi:
            break
        w.set_value(val)
        assert w.get_value() == val
        dial.triggerAction(QtGui.QDial.SliderSingleStepAdd)
        assert w.get_value() == pytest.approx(min(val + step, hi), abs=1e-9)
    # also between two steps
    w.set_value(dtype(lo + step * 1.5))
    assert w.get_value() == dtype(lo + step * 1.5)
    w.set_value(hi)
    assert w.get_value() == hi


@pytest.mark.parametrize('wrap', [False, True])
@pytest.mark.parametrize('pos', ['knob', 'top', 'bottom'])
def test_dial_mouse(app, pos, wrap):
    calls = []
    w = Widgets.Dial(dtype=int, dial_value_pos=pos, wrap=wrap)
    w.set_limits(0, 100, 5)
    w.add_callback('value-changed', lambda w, val: calls.append(val))
    dial = w.get_widget()
    dial.resize(120, 150)
    cx, cy, radius = dial._get_layout()

    def send(kind, frac, buttons=QtCore.Qt.LeftButton):
        angle = dial._get_angle(frac)
        pt = QtCore.QPointF(cx + radius * math.cos(angle) / 2,
                            cy - radius * math.sin(angle) / 2)
        button = (QtCore.Qt.NoButton if kind == QtCore.QEvent.MouseMove
                  else QtCore.Qt.LeftButton)
        QtGui.QApplication.sendEvent(dial, QMouseEvent(
            kind, pt, pt, button, buttons, QtCore.Qt.NoModifier))

    for tracking in (False, True):
        w.set_value(0)
        calls.clear()
        w.set_tracking(tracking)
        send(QtCore.QEvent.MouseButtonPress, 0.21)
        send(QtCore.QEvent.MouseMove, 0.52)
        assert calls == ([20, 50] if tracking else [])
        assert dial.format_value() == '50'
        send(QtCore.QEvent.MouseButtonRelease, 0.52, QtCore.Qt.NoButton)
        assert calls == ([20, 50] if tracking else [50])
        assert w.get_value() == 50


def test_dial_marks_only(app):
    marks = [(0, 'U'), (1, 'B'), (5, 'I')]
    calls = []
    w = Widgets.Dial(dtype=int, marks=marks, marks_only=True)
    w.add_callback('value-changed', lambda w, val: calls.append(val))
    assert w.get_value() == 0
    w.set_value(1)
    with pytest.raises(ValueError):
        w.set_value(2)
    for up in (True, True, False):
        w.get_widget().triggerAction(
            QtGui.QDial.SliderSingleStepAdd if up else
            QtGui.QDial.SliderSingleStepSub)
    assert calls == [5, 1]
    assert w.get_widget().format_value() == 'B'
    # to the closest one
    w.set_marks([(0, 'U'), (3, 'V')])
    assert w.get_value() == 0
    w.set_limits(2, 10, 1)
    assert w.get_value() == 3
    assert calls == [5, 1]

    calls.clear()
    w = Widgets.Dial(dtype=int, marks=marks[:2] + [(2, 'V')], wrap=True,
                     marks_only=True)
    w.add_callback('value-changed', lambda w, val: calls.append(val))
    for up in (True, True, True, True, False, False):
        w.get_widget().triggerAction(
            QtGui.QDial.SliderSingleStepAdd if up else
            QtGui.QDial.SliderSingleStepSub)
    assert calls == [1, 2, 0, 1, 0, 2]


def test_frame_title(app):
    w = Widgets.Frame()
    child = Widgets.Label("contents")
    w.set_widget(child)
    frame, label = w.get_widget(), w.get_widget().label
    frame.resize(400, 100)

    def draw():
        """Returns where the top line is drawn."""
        frame.layout().activate()
        img = frame.grab().toImage()
        y = label.geometry().center().y() if label.text() else 0
        return [img.pixel(x, y) != img.pixel(2, img.height() - 3)
                for x in range(img.width())]

    assert all(draw())
    top = child.get_widget().y()
    w.set_text("Title")
    lefts = []
    for pos in (0.0, 0.1, 0.5, 1.0):
        w.set_title_pos(pos)
        lefts.append(label.x())
        line = draw()
        assert line[0] and line[-1] and not line[label.x() - 2]
    assert lefts == sorted(set(lefts))
    assert label.geometry().right() < frame.width()
    assert child.get_widget().y() > top
    with pytest.raises(ValueError):
        w.set_title_pos(-0.1)

    # there is room for a larger title
    height, width = label.height(), frame.minimumSizeHint().width()
    w.set_font('sans', 30)
    assert label.height() > height
    assert frame.minimumSizeHint().width() > width
    w.set_text(None)
    assert all(draw())
    assert child.get_widget().y() == top


def test_dial_font(app):
    w = Widgets.Dial(marks=[0, 50, 100])
    dial = w.get_widget()
    dial.resize(100, 100)
    radii = []
    for size in (8, 14):
        w.set_font(w.get_font('sans', size))
        assert dial._get_font(1.0).pointSizeF() == size
        radii.append(dial._get_layout()[-1])
    # there is room for the labels
    assert radii[1] < radii[0]


def test_dial_is_drawn(app):
    w = Widgets.Dial(marks=[0, (50, 'half'), 200])
    dial = w.get_widget()
    assert [label for _, label in dial._marks] == ['0', 'half']
    w.set_limits(0, 200, 1)
    assert [frac for frac, _ in dial._marks] == [0.0, 0.25, 1.0]
    dial.resize(120, 120)
    images = [dial.grab().toImage()]
    for pos in ('none', 'top', 'bottom'):
        w.set_dial_value_pos(pos)
        images.append(dial.grab().toImage())
    w.set_marks(None)
    images.append(dial.grab().toImage())
    assert all(a != b for i, a in enumerate(images) for b in images[:i])
    with pytest.raises(ValueError):
        w.set_dial_value_pos('left')


def test_radiobutton_group(app):
    calls = []
    first = Widgets.RadioButton("0")
    buttons = [first] + [Widgets.RadioButton(str(i), group=first)
                         for i in (1, 2)]
    for i, w in enumerate(buttons):
        w.add_callback('activated', lambda w, tf, i: calls.append((i, tf)), i)
    for i in (0, 2, 1):
        buttons[i].set_state(True)
        assert [w.get_state() for w in buttons] == [j == i for j in range(3)]
    assert calls == []
    buttons[2].get_widget().click()
    assert sorted(calls) == [(1, False), (2, True)]


def test_viewer_scene_render_type_deprecated(app, caplog):
    """The 'scene' render type gives a 'widget' type viewer, and says so."""
    import logging
    from ginga.qtw.ImageViewQt import CanvasView
    logger = logging.getLogger('test_scene')
    viewer = CanvasView(logger=logger, render='scene')
    assert viewer.wtype == 'widget'
    assert [r.levelno for r in caplog.records
            if 'deprecated' in r.getMessage()] == [logging.WARNING]
    caplog.clear()
    viewer2 = CanvasView(logger=logger, render='widget')
    assert type(viewer.get_widget()) is type(viewer2.get_widget())
    assert not caplog.records


def test_textarea_append_text(app):
    w = Widgets.TextArea()
    # exactly the text: no lines are started or left out
    for text in ('a', 'b\n', 'c\n', '\n', 'd'):
        w.append_text(text)
    assert w.get_text() == 'ab\nc\n\nd'
    w.set_text('one\n')
    assert w.get_text() == 'one\n'


def test_textarea_append_text_autoscroll(app):
    w = Widgets.TextArea()
    w.resize(200, 100)
    w.show()
    w.set_text('line\n' * 100)
    QtGui.QApplication.processEvents()
    vsb = w.get_widget().verticalScrollBar()
    # (the margin of the document may be left)
    assert vsb.value() >= vsb.maximum() - 5 > 100
    w.set_scroll_pos(0.5)
    pos = vsb.value()
    assert pos == pytest.approx(vsb.maximum() / 2, abs=1)
    w.append_text('more\n', autoscroll=False)
    QtGui.QApplication.processEvents()
    assert vsb.value() == pos
    w.append_text('more\n')
    QtGui.QApplication.processEvents()
    assert vsb.value() >= vsb.maximum() - 5


def test_textarea_limit(app):
    w = Widgets.TextArea()
    w.set_text('\n'.join('abcde'))
    w.set_limit(3)
    assert w.get_text() == 'c\nd\ne'
    w.append_text('\nf')
    assert w.get_text() == 'd\ne\nf'
    w.set_limit(0)          # no limit
    w.append_text('\ng\nh')
    assert w.get_text() == 'd\ne\nf\ng\nh'


def test_textarea_keeps_font(app):
    w = Widgets.TextArea()

    def heights():
        doc = w.get_widget().document()
        return {round(doc.documentLayout().blockBoundingRect(
            doc.findBlockByNumber(i)).height())
            for i in range(doc.blockCount())}

    w.append_text('one\n')
    w.append_text('two\n')
    w.set_font('monospace', 10)
    small = heights()
    w.set_font('monospace', 23)     # also for the text that is there
    big = heights()
    assert len(small) == len(big) == 1 and min(big) > 1.5 * max(small)
    w.clear()
    w.append_text('three\nfour')
    assert heights() == big
    w.set_text('five')
    assert heights() == big


@pytest.mark.parametrize('cls', ['TextEntry', 'TextEntrySet'])
def test_entry_length(app, cls):
    w = getattr(Widgets, cls)()
    entry = w.get_widget() if cls == 'TextEntry' else w.entry
    widths = []
    for num in (5, 20, 60):
        w.set_length(num)
        widths.append(entry.sizeHint().width())
        # there is room for them
        entry.resize(entry.sizeHint())
        option = QtGui.QStyleOptionFrame()
        entry.initStyleOption(option)
        rect = entry.style().subElementRect(
            QtGui.QStyle.SubElement.SE_LineEditContents, option, entry)
        need = entry.fontMetrics().horizontalAdvance('0' * num)
        assert need <= rect.width() <= need + 40
    assert widths == sorted(set(widths))
    # it doesn't limit the text
    w.set_length(5)
    w.set_text('0123456789')
    assert w.get_text() == '0123456789'


def test_slider_float(app):
    calls = []
    w = Widgets.Slider(dtype=float)
    w.add_callback('value-changed', lambda w, val: calls.append(val))
    w.set_limits(-1.0, 1.0, 0.1)
    w.set_value(0.25)
    assert w.get_value() == 0.25
    assert calls == []              # only the user makes the callback
    qw = w.get_widget()
    w.set_value(0.2)
    qw.triggerAction(QtGui.QSlider.SliderSingleStepAdd)
    assert calls == [0.3] and w.get_value() == 0.3
    qw.triggerAction(QtGui.QSlider.SliderToMaximum)
    assert w.get_value() == 1.0
    qw.triggerAction(QtGui.QSlider.SliderToMinimum)
    assert w.get_value() == -1.0
    calls.clear()

    # keeps the value, if it is within the limits
    w.set_value(0.5)
    w.set_limits(0.0, 2.0, 0.01)
    assert w.get_value() == 0.5
    w.set_limits(0.0, 0.25, 0.1)
    assert w.get_value() == 0.25
    assert calls == []
    # the last step is a shorter one
    qw.triggerAction(QtGui.QSlider.SliderToMinimum)
    for i in range(5):
        qw.triggerAction(QtGui.QSlider.SliderSingleStepAdd)
    assert calls == [0.0, 0.1, 0.2, 0.25]

    # no change for int
    w = Widgets.Slider()
    w.set_limits(0, 10, 1)
    w.set_value(3)
    assert w.get_value() == 3 and type(w.get_value()) is int


@pytest.mark.parametrize('notoggle', [False, True])
def test_expander_program_opens(app, notoggle):
    calls = []
    w = Widgets.Expander("title", notoggle=notoggle)
    for name in ('opened', 'closed'):
        w.add_callback(name, lambda w, name=name: calls.append(name))
    # also before it has contents, or is shown
    for tf in (False, True, True, False, True):
        w.expand(tf)
    assert calls == ['opened', 'closed', 'opened']
    child = Widgets.Label("one")
    w.set_widget(child)
    w.get_widget().show()
    assert child.get_widget().isVisible()
    calls.clear()
    if notoggle:
        w.expand(False)
    else:
        w.toggle.get_widget().click()       # once is enough
    assert calls == ['closed']
    assert not child.get_widget().isVisible()


@pytest.mark.parametrize('name', ['HBox', 'VBox', 'GridBox', 'Splitter',
                                  'TabWidget', 'StackWidget', 'MDIWidget',
                                  'Toolbar', 'Frame', 'Expander',
                                  'ScrollArea', 'TopLevel'])
def test_container_callbacks(app, name):
    """The same test is used with every toolkit."""
    w = getattr(Widgets, name)()
    one, two = Widgets.Label("one"), Widgets.Label("two")
    calls = []
    for cb_name in ('widget-added', 'widget-removed'):
        w.add_callback(cb_name, lambda w, child, cb_name=cb_name:
                       calls.append((cb_name, child)))

    def check(*expected):
        assert calls == [('widget-' + what, child)
                         for what, child in expected]
        calls.clear()

    if hasattr(w, 'set_widget'):
        w.set_widget(one)
        check(('added', one))
        w.set_widget(two)
        check(('removed', one), ('added', two))
        assert w.get_children() == [two]
        w.remove(two)
        check(('removed', two))
        w.set_widget(one)
        check(('added', one))
        w.remove_all()
        check(('removed', one))
    else:
        for col, child in enumerate((one, two)):
            w.add_widget(child, *((0, col) if name == 'GridBox' else ()))
            check(('added', child))
        w.remove(one)
        check(('removed', one))
        if hasattr(w, 'insert_widget'):
            w.insert_widget(0, one)
        else:
            w.add_widget(one, *((0, 0) if name == 'GridBox' else ()))
        check(('added', one))
        children = list(w.get_children())
        assert len(children) == 2
        w.remove_all()
        check(*[('removed', child) for child in children])
    assert w.num_children() == 0


@pytest.mark.parametrize('klass', [Widgets.TextArea, Widgets.TextSource])
def test_set_scroll_pos(app, klass):
    w = klass()
    w.resize(200, 100)
    w.get_widget().show()
    w.set_text('line\n' * 100)
    QtGui.QApplication.processEvents()
    vsb = w.tw.verticalScrollBar()
    assert vsb.maximum() > 50
    for pos in (0.5, 1, 0, 1.0, 0.0):
        w.set_scroll_pos(pos)
        assert vsb.value() == pytest.approx(pos * vsb.maximum(), abs=1)
    for pos in (-1, 1.01, 5, float('nan')):
        with pytest.raises(ValueError):
            w.set_scroll_pos(pos)
    assert vsb.value() == 0
