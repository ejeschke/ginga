"""Tests for various widgets of the gtk backends.

Only one GTK major version can be loaded into a process, so this module
uses whichever of gtk3/gtk4 is importable.  Set the environment variable
``GINGA_TEST_GTK`` to 'gtk3' or 'gtk4' to choose one.  Everything is
skipped when gi or a display is missing.
"""

import importlib
import itertools
import os
import time

import pytest

pytest.importorskip('gi')

if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
    pytest.skip("gtk needs a display", allow_module_level=True)

Widgets = None
_choice = os.environ.get('GINGA_TEST_GTK')
for _name in ([_choice] if _choice else ['gtk3', 'gtk4']):
    try:
        Widgets = importlib.import_module(f'ginga.{_name}w.Widgets')
        break
    except Exception:                                  # pragma: no cover
        continue
if Widgets is None:                                    # pragma: no cover
    pytest.skip("no gtk backend importable", allow_module_level=True)

from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from ginga.util.paths import icondir  # noqa: E402

is_gtk4 = 'gtk4' in Widgets.__name__
needs_gtk4 = pytest.mark.skipif(not is_gtk4, reason="gtk4 only")


# PyGObject uses something that is deprecated in Python 3.15, and files
# that were opened to load icons may be closed late
pytestmark = [
    pytest.mark.filterwarnings("ignore:.*asyncio:DeprecationWarning"),
    pytest.mark.filterwarnings("ignore::ResourceWarning"),
    pytest.mark.filterwarnings(
        "ignore::pytest.PytestUnraisableExceptionWarning")]


@pytest.fixture(scope='module')
def app():
    return Widgets.Application()


@pytest.fixture
def calls():
    return []


def _settle(secs=0.3):
    ctx = GLib.MainContext.default()
    end = time.time() + secs
    while time.time() < end:
        ctx.iteration(False)


def _show(app, w):
    top = app.make_window("test")
    top.set_widget(w)
    top.resize(200, 200)
    top.show()
    _settle()
    return top


def test_names_exported():
    ns = {}
    exec(f"from {Widgets.__name__} import *", ns)
    assert ns['ButtonBox'] is Widgets.ButtonBox


def test_label_set_color_order(app, monkeypatch):
    # the order is that of the other backends
    got = {}
    monkeypatch.setattr(Widgets.GtkHelp, 'modify_bg',
                        lambda w, color: got.update(bg=color))
    monkeypatch.setattr(Widgets.GtkHelp, 'modify_fg',
                        lambda w, color: got.update(fg=color))
    Widgets.Label("x").set_color('white', 'blue')
    assert got == dict(bg='white', fg='blue')


def test_separators(app):
    h, v = Widgets.HSeparator(), Widgets.VSeparator()
    assert isinstance(h.get_widget(), Gtk.Separator)
    assert h.get_widget().get_orientation() == Gtk.Orientation.HORIZONTAL
    assert v.get_widget().get_orientation() == Gtk.Orientation.VERTICAL


@pytest.mark.parametrize('orientation', ['horizontal', 'vertical'])
def test_scrollbar(app, calls, orientation):
    w = Widgets.ScrollBar(orientation=orientation)
    w.add_callback('activated', lambda w, val: calls.append(val))
    w.set_value(0.4)
    assert w.get_value() == pytest.approx(0.4)
    assert calls == [pytest.approx(0.4)]
    w.set_value(1.0)
    assert w.get_value() == pytest.approx(1.0)


def test_dial(app, calls):
    w = Widgets.Dial(dtype=int)
    w.set_limits(0, 100, 5)
    w.set_value(30)
    top = _show(app, w)
    w.add_callback('value-changed', lambda w, val: calls.append(val))
    try:
        assert w.get_value() == 30
        w.set_value(35)
        w.set_value(30)
        assert calls == []          # only the user makes the callback
        dial = w.get_widget()
        dial.turn_ccw()
        assert w.get_value() == 35
        assert calls[-1] == w.get_value()
        with pytest.raises(ValueError):
            w.set_value(101)
    finally:
        top.delete()


def test_dial_is_drawn(app):
    w = Widgets.Dial()
    w.set_limits(0.0, 10.0, 0.5)
    w.set_value(3.0)
    top = _show(app, w)
    try:
        # as many colors as in the background, knob, pointer and so on
        assert len({tuple(px) for row in w.get_rgb_array()[::4, ::4]
                    for px in row}) > 3
    finally:
        top.delete()


@pytest.mark.parametrize('wrap', [False, True])
def test_dial_keys(app, calls, wrap):
    w = Widgets.Dial(dtype=int, wrap=wrap)
    w.set_limits(0, 100, 5)
    w.set_value(95)
    w.add_callback('value-changed', lambda w, val: calls.append(val))
    dial = w.get_widget()

    def press(key, state=0):
        state = Gdk.ModifierType(state)
        if is_gtk4:
            return dial.key_press_event(None, key, 0, state)
        event = Gdk.EventKey()
        event.keyval, event.state = key, state
        return dial.key_press_event(dial, event)

    assert press(Gdk.KEY_Up)
    assert press(Gdk.KEY_Up)
    assert calls == ([100, 0] if wrap else [100])
    assert not press(Gdk.KEY_Up, Gdk.ModifierType.CONTROL_MASK)
    assert not press(Gdk.KEY_a)


@needs_gtk4
def test_dial_mouse(app, calls):
    w = Widgets.Dial(track=False)
    w.set_limits(0.0, 10.0, 0.5)
    w.set_value(5.0)
    top = _show(app, w)
    w.add_callback('value-changed', lambda w, val: calls.append(val))

    class Gesture:
        def get_start_point(self):
            return True, 10.0, 100.0

    try:
        dial, gesture = w.get_widget(), Gesture()
        dial.drag_begin_event(gesture, 10.0, 100.0)
        dial.drag_update_event(gesture, 80.0, -90.0)
        # only when the knob is let go, unless tracking
        assert calls == []
        value = w.get_value()
        dial.drag_end_event(gesture, 80.0, -90.0)
        assert calls == [pytest.approx(value)]

        dial.scroll_event(None, 0.0, -1.0)
        assert w.get_value() == pytest.approx(value + 0.5)
        dial.scroll_event(None, 0.0, 1.0)
        assert w.get_value() == pytest.approx(value)
    finally:
        top.delete()


def _press(btn):
    if is_gtk4:
        btn.get_widget().emit('clicked')
    else:
        btn.get_widget().clicked()


def test_dialog_added_buttons(app, calls):
    dialog = Widgets.Dialog(title="test")
    for name, val in (("No", 0), ("Yes", 1)):
        dialog.add_button(Widgets.Button(name), val)
    dialog.add_callback('activated', lambda w, val: calls.append(val))
    for btn in dialog.buttons:
        _press(btn)
    assert calls == [0, 1]


@needs_gtk4
def test_dialog_constructor_buttons(app, calls):
    # the value, not the text, is what the callback gets
    dialog = Widgets.Dialog(title="test", buttons=[("No", 0), ("Yes", 1)])
    dialog.add_callback('activated', lambda w, val: calls.append(val))
    for btn in dialog.buttons:
        _press(btn)
    assert calls == [0, 1]


@pytest.fixture
def top(app):
    top = _show(app, Widgets.Label("parent"))
    yield top
    top.delete()


@pytest.mark.parametrize('with_parent', [False, True])
@pytest.mark.parametrize('modal', [False, True])
def test_dialog_is_a_window(top, modal, with_parent):
    dialog = Widgets.Dialog(title="test", modal=modal,
                            parent=top if with_parent else None)
    top.add_dialog(dialog)
    dialog.show()
    _settle()
    window = dialog.get_widget()
    assert isinstance(window, Gtk.Window)
    assert window.get_title() == "test"
    assert window.get_modal() == modal
    assert (window.get_transient_for() is top.get_widget()) == with_parent
    top.remove_dialog(dialog)
    dialog.delete()


def test_dialog_not_on_top(top):
    dialog = Widgets.Dialog(title="test", flags=0, parent=top)
    dialog.show()
    assert dialog.get_widget().get_transient_for() is None
    dialog.delete()


@pytest.mark.parametrize('autoclose', [False, True])
def test_dialog_close(top, calls, autoclose):
    dialog = Widgets.Dialog(title="test", parent=top, autoclose=autoclose)
    dialog.add_callback('close', lambda w: calls.append(w))
    dialog.show()
    _settle()
    # as with the close button in the title bar
    dialog.get_widget().close()
    _settle()
    assert calls == [dialog]
    assert dialog.is_visible() == (not autoclose)
    dialog.show()
    assert dialog.is_visible()
    dialog.delete()
    assert calls == [dialog]


def test_dialog_deleted_by_close(top, calls):
    dialog = Widgets.Dialog(title="test", parent=top)

    def closed(w):
        calls.append(w)
        w.delete()

    dialog.add_callback('close', closed)
    dialog.show()
    _settle()
    dialog.get_widget().close()
    _settle()
    assert calls == [dialog]
    assert dialog.get_widget() is None


def test_messagedialog_set_message(top):
    dialog = Widgets.MessageDialog(title="test", parent=top)
    for text in ("one", "two"):
        dialog.set_message('info', text, title=text)
        assert dialog.get_widget().get_title() == text
        # the icon and the text
        assert dialog.get_content_area().num_children() == 2
    dialog.delete()


def test_radiobutton_set_state(app, calls):
    w1 = Widgets.RadioButton("a")
    w2 = Widgets.RadioButton("b", group=w1)
    w2.add_callback('activated', lambda w, tf: calls.append(tf))
    w2.set_state(True)
    assert w2.get_state() and not w1.get_state()
    assert calls == []
    w2.get_widget().emit('toggled')
    assert calls == [True]


@needs_gtk4
def test_menu_add_widget(app):
    menu = Widgets.Menu()
    item = Widgets.MenuAction(text="Item")
    menu.add_widget(item)
    assert menu.section.get_n_items() == 1
    assert menu.get_menu("Item") is item
    with pytest.raises(ValueError):
        menu.add_widget(Widgets.Label("x"))


def test_tree_expanded(app):
    w = Widgets.TreeView()
    w.setup_table([("Name", 'name')], 3, 'name')
    assert w.get_expanded() == w.get_collapsed() == []
    w.set_tree({'a': {'b': {'c': dict(name='c')}},
                'd': {'e': {'f': dict(name='f')}}})
    top = _show(app, w)
    try:
        nodes = [['a'], ['a', 'b'], ['d'], ['d', 'e']]
        assert w.get_collapsed() == nodes
        assert w.get_children(status='expanded') == {}
        w.expand_all(True)
        assert w.get_expanded() == nodes
        assert w.get_collapsed() == []
        assert w.get_children(status='expanded') == w.get_children()
        assert w.get_children(status='collapsed') == {}
        w.expand_all(False)
        assert w.get_expanded() == []
    finally:
        top.delete()


def _is_inside(child, container):
    return child.get_widget().is_ancestor(container.get_widget())


@pytest.mark.parametrize('name', ['Frame', 'ScrollArea', 'Expander',
                                  'TopLevel'])
def test_single_child_containers(app, name):
    if name == 'TopLevel':
        w = app.make_window("test")
    else:
        w = getattr(Widgets, name)()
    if name == 'Expander':
        w.expand(True)
    one, two = Widgets.Label("one"), Widgets.Label("two")
    for i in range(2):
        for child, other in ((one, two), (two, one)):
            w.set_widget(child)
            assert w.get_children() == [child]
            assert _is_inside(child, w)
            assert not _is_inside(other, w)
    w.remove(two)
    assert w.num_children() == 0
    assert not _is_inside(two, w)
    w.set_widget(one)
    w.remove_all()
    assert w.num_children() == 0
    assert not _is_inside(one, w)
    with pytest.raises(KeyError):
        w.remove(one)


def test_expander_callbacks(top, calls):
    w = Widgets.Expander("title")
    for name in ('opened', 'closed'):
        w.add_callback(name, lambda w, name=name: calls.append(name))
    child = Widgets.Label("one")
    w.set_widget(child)
    top.set_widget(w)
    _settle()
    assert not _is_inside(child, w)
    # as the user does it
    toggle = w.get_widget() if is_gtk4 else w.toggle.get_widget()
    for expected in ('opened', 'closed'):
        toggle.activate()
        _settle(0.5)
        assert calls.pop() == expected
        assert calls == []
    # the contents may be replaced while collapsed or expanded
    child = Widgets.Label("two")
    w.set_widget(child)
    w.expand(True)
    assert calls == ['opened']
    assert _is_inside(child, w)
    child = Widgets.Label("three")
    w.set_widget(child)
    assert calls == ['opened']
    assert _is_inside(child, w)
    w.expand(False)
    assert calls == ['opened', 'closed']


def _pane_contents(splitter):
    """Get the native widgets in the panes, from first to last."""
    res = []
    pane = splitter.get_widget()
    while pane is not None:
        if is_gtk4:
            frame, pane = pane.get_start_child(), pane.get_end_child()
        else:
            frame, pane = pane.get_child1(), pane.get_child2()
        if frame is not None:
            w = frame.get_child()
            while isinstance(w, (Gtk.ScrolledWindow, Gtk.Viewport)):
                w = w.get_child()
            res.append(w)
    return res


@pytest.mark.parametrize('order', list(itertools.permutations(range(3))))
@pytest.mark.parametrize('min_size', [None, 30])
def test_splitter_remove(app, order, min_size):
    w = Widgets.Splitter()
    children = [Widgets.Label(str(i)) for i in range(3)]
    for child in children:
        w.add_widget(child)
        if min_size is not None:
            w.set_minimum_size(child, min_size)

    def check(expected):
        assert w.get_children() == expected
        assert _pane_contents(w) == [c.get_widget() for c in expected]
        assert len(w.get_sizes()) == max(1, len(expected))

    left = list(children)
    check(left)
    for i in order:
        w.remove(children[i])
        left.remove(children[i])
        check(left)
        # children that moved to another pane are still tracked
        for child in left:
            w.set_minimum_size(child, 20)
    for child in reversed(children):
        w.add_widget(child)
    check(children[::-1])


def test_toolbar_remove(app, calls):
    w = Widgets.Toolbar()
    w.add_callback('widget-removed', lambda w, child: calls.append(child))
    one = w.add_action("one")
    w.add_separator()
    two = Widgets.Label("two")
    w.add_widget(two)
    assert w.num_children() == 3
    w.remove(two)
    w.remove(one)
    assert calls == [two, one]
    assert w.num_children() == 1
    assert not _is_inside(one, w)
    with pytest.raises(KeyError):
        w.remove(one)
    w.remove_all()
    assert w.num_children() == 0
    w.add_widget(two)
    assert _is_inside(two, w)


@pytest.mark.parametrize('align', ['left', 'center', 'right'])
def test_label_halign(top, align):

    def text_pos(w):
        """Where the text is: 0 for the left, to 1 for the right."""
        label = w.label
        wd = (label.get_width() if is_gtk4 else label.get_allocated_width())
        x, _ = label.get_layout_offsets()
        if not is_gtk4:
            x -= label.get_allocation().x
        return x / (wd - label.get_layout().get_pixel_size()[0])

    expected = dict(left=0.0, center=0.5, right=1.0)[align]
    vbox = Widgets.VBox()
    w1, w2 = Widgets.Label("Hello", halign=align), Widgets.Label("Hello")
    w2.set_halign(align.capitalize())
    for w in (w1, w2):
        vbox.add_widget(w, stretch=1)
    top.set_widget(vbox)
    _settle()
    for w in (w1, w2):
        assert text_pos(w) == pytest.approx(expected, abs=0.05)
    with pytest.raises(ValueError):
        w1.set_halign('middle')


def _check_grid(w, expected):
    """Check that a grid has labels with the texts in `expected`, a list of
    rows with `None` for an empty cell."""
    assert w.get_row_column_count() == (len(expected), len(expected[0]))
    num = 0
    for i, row in enumerate(expected):
        for j, text in enumerate(row):
            native = w.get_widget().get_child_at(j, i)
            if text is None:
                assert native is None
                assert (i, j) not in w.tbl
                continue
            num += 1
            child = w.get_widget_at_cell(i, j)
            assert child.get_text() == text
            assert child.get_widget() is native
    assert w.num_children() == num


def test_gridbox_rows(app):
    def labels(text):
        return [Widgets.Label(c) for c in text]

    w = Widgets.GridBox(rows=2, columns=2)
    for i, text in enumerate(("ab", "cd")):
        for j, child in enumerate(labels(text)):
            w.add_widget(child, i, j)
    _check_grid(w, ["ab", "cd"])
    w.insert_row(1, labels("ef"))
    _check_grid(w, ["ab", "ef", "cd"])
    w.insert_row(0)
    _check_grid(w, [[None, None], "ab", "ef", "cd"])
    # filling the new row leaves the others alone
    w.add_widget(Widgets.Label("g"), 0, 1)
    _check_grid(w, [[None, "g"], "ab", "ef", "cd"])
    w.delete_row(1)
    _check_grid(w, [[None, "g"], "ef", "cd"])
    w.append_row(labels("hi"))
    w.insert_row(100, labels("jk"))
    _check_grid(w, [[None, "g"], "ef", "cd", "hi", "jk"])
    w.delete_row(4)
    w.delete_row(0)
    _check_grid(w, ["ef", "cd", "hi"])
    # replaces what is there
    w.add_widget(Widgets.Label("x"), 1, 1)
    _check_grid(w, ["ef", "cx", "hi"])
    with pytest.raises(ValueError):
        w.insert_row(0, labels("x"))
    with pytest.raises(ValueError):
        w.delete_row(3)


def test_gridbox_grows(app):
    w = Widgets.GridBox()
    w.add_widget(Widgets.Label("a"), 0, 0)
    w.add_widget(Widgets.Label("b"), 1, 1)
    _check_grid(w, [["a", None], [None, "b"]])
    w.append_row([Widgets.Label("c"), Widgets.Label("d")])
    _check_grid(w, [["a", None], [None, "b"], "cd"])


@pytest.mark.parametrize('name', ['HBox', 'VBox'])
def test_box_insert_widget(app, name):
    w = getattr(Widgets, name)()
    for text in "ab":
        w.add_widget(Widgets.Label(text))
    for idx, text, expected in [(1, "c", "acb"), (0, "d", "dacb"),
                                (4, "e", "dacbe"), (-1, "f", "dacbef"),
                                (100, "g", "dacbefg")]:
        child = Widgets.Label(text)
        w.insert_widget(idx, child, stretch=1)
        assert ''.join(c.get_text() for c in w.get_children()) == expected
        native = w.get_widget()
        native = list(native) if is_gtk4 else native.get_children()
        assert native == [c.get_widget() for c in w.get_children()]


def test_button_icon(app, calls):
    iconpath = os.path.join(icondir, 'pan.svg')
    w = Widgets.Button("text", iconpath=iconpath, iconsize=(20, 20))
    w.add_callback('activated', lambda w: calls.append(w))
    assert w.get_text() == "text"
    w.set_text("other")
    w.set_icon(iconpath)
    assert w.get_text() == "other"
    _press(w)
    assert calls == [w]
    # one or the other
    w = Widgets.Button(iconpath=iconpath)
    w.set_text("text")
    assert w.get_text() == "text"
    w = Widgets.Button("text")
    w.set_icon(iconpath)
    assert w.get_text() == "text"


def test_is_maximized(top):
    assert top.is_maximized() is False
    top.maximize()
    _settle(1.0)
    assert top.is_maximized() is True
    top.unmaximize()
    _settle(1.0)
    assert top.is_maximized() is False


def test_screen_size(app):
    monitor = Gdk.Display.get_default()
    monitor = (monitor.get_monitors().get_item(0) if is_gtk4
               else monitor.get_primary_monitor() or monitor.get_monitor(0))
    g = monitor.get_geometry()
    assert tuple(app.get_screen_size()) == (g.width, g.height)


@pytest.mark.parametrize('editable', [False, True])
def test_combobox_clear(app, editable):
    w = Widgets.ComboBox(editable=editable)
    w.append_text("one")
    w.set_index(0)
    w.clear()
    if editable:
        assert w.get_text() == ''


def test_border_width(app):
    # any widget has it
    for w in (Widgets.TextEntry(), Widgets.Label("x"), Widgets.HBox()):
        w.set_border_width(4)
