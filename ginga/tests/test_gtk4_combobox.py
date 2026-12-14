"""Tests for the gtk4 ComboBox, which is built on ``Gtk.DropDown`` and
``Gtk.StringList`` (``Gtk.ComboBox`` is deprecated in GTK 4.10).

Everything is skipped unless GTK 4 and a display are available, which is
not the case in the plain test environment: run it in a gtk4 one.
"""

import os
import time

import pytest

pytest.importorskip('gi')

if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
    pytest.skip("gtk needs a display", allow_module_level=True)

try:
    from ginga.gtk4w import Widgets
    from gi.repository import Gtk, GLib
except Exception:                                      # pragma: no cover
    pytest.skip("gtk4 backend not importable", allow_module_level=True)


def _spin(secs=0.2):
    ctx = GLib.MainContext.default()
    end = time.time() + secs
    while time.time() < end:
        ctx.iteration(False)


@pytest.fixture(scope='module')
def app():
    return Widgets.Application()


def _combo(editable, items=('alpha', 'beta', 'gamma')):
    cb = Widgets.ComboBox(editable=editable)
    for text in items:
        cb.append_text(text)
    got = []
    cb.add_callback('activated', lambda w, idx: got.append(idx))
    return cb, got


@pytest.mark.parametrize('editable', [False, True])
def test_no_deprecated_widgets(app, editable):
    cb, _ = _combo(editable)
    w = cb.get_widget()
    assert not isinstance(w, Gtk.ComboBox)
    assert isinstance(cb.model, Gtk.StringList)


@pytest.mark.parametrize('editable', [False, True])
def test_set_and_get(app, editable):
    cb, got = _combo(editable)
    cb.set_index(1)
    assert cb.get_index() == 1
    assert cb.get_text() == 'beta'
    cb.set_text('gamma')
    assert cb.get_index() == 2
    assert cb.get_alpha(0) == 'alpha'
    # changes of ours call no callbacks
    cb.insert_text(0, 'first')
    cb.insert_alpha('delta')
    cb.delete_alpha('alpha')
    assert cb._strings() == ['delta', 'first', 'beta', 'gamma']
    assert cb.get_text() == 'gamma'
    assert got == []


def test_dropdown_user_choice(app):
    cb, got = _combo(False)
    # as when the user picks an item from the list
    cb.get_widget().set_selected(2)
    assert got == [2]
    assert cb.get_text() == 'gamma'


def test_dropdown_clear(app):
    cb, got = _combo(False)
    cb.clear()
    assert cb.get_index() == -1
    assert cb.get_text() == ''
    assert got == []


def test_editable_typed_value(app):
    cb, got = _combo(True)
    cb.set_text('typed')
    # not one of the items until committed with ENTER
    assert cb.get_index() == -1
    assert cb.get_text() == 'typed'
    cb.entry.emit('activate')
    assert got == [3]
    assert cb.get_alpha(3) == 'typed'
    # ENTER on one of the items gives its index
    cb.set_text('beta')
    cb.entry.emit('activate')
    assert got == [3, 1]


def test_editable_pick_from_list(app):
    cb, got = _combo(True)
    top = Widgets.TopLevel()
    top.set_widget(cb)
    top.show()
    _spin()
    cb._popover.popup()
    _spin()
    listbox = cb._popover.get_child().get_child()
    if isinstance(listbox, Gtk.Viewport):
        listbox = listbox.get_child()
    listbox.get_row_at_index(2).activate()
    _spin()
    assert got == [2]
    assert cb.get_text() == 'gamma'
    assert not cb._popover.get_visible()
    top.delete()


@pytest.mark.parametrize('editable', [False, True])
def test_dropdown_limit(app, editable):
    cb, _ = _combo(editable, items=[f'item {i}' for i in range(40)])
    cb.set_dropdown_limit(5)
    top = Widgets.TopLevel()
    top.set_widget(cb)
    top.show()
    _spin()
    cb._popover.popup()
    _spin(0.4)
    sw = Widgets._find_child(cb._popover, Gtk.ScrolledWindow)
    height = sw.get_max_content_height()
    assert height > 0
    # about five rows
    lst = sw.get_child()
    if isinstance(lst, Gtk.Viewport):
        lst = lst.get_child()
    row_h = lst.get_first_child().measure(Gtk.Orientation.VERTICAL, -1)[1]
    assert height == 5 * row_h
    assert sw.get_height() <= height + 1
    cb._popover.popdown()
    top.delete()
