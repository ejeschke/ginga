"""Tests for the toolkit-neutral part of the gtk dials."""

import pytest

from ginga.gw.dial import (DialMixin, IndexDialMixin, ValueDialMixin,
                           step_between)


class FakeWidget:
    def __init__(self):
        self.emitted = []
        self.num_draws = 0
        self.init_dial()

    def queue_draw(self):
        self.num_draws += 1

    def emit(self, name, value):
        assert name == 'value-changed'
        self.emitted.append(value)


class Dial(DialMixin, FakeWidget):
    pass


class ValueDial(ValueDialMixin, FakeWidget):
    pass


class IndexDial(IndexDialMixin, FakeWidget):
    pass


@pytest.fixture
def dial():
    w = ValueDial()
    w.set_limits(0, 100, 5)
    return w


@pytest.mark.parametrize('value, delta, wrap, result', [
    (50, 5, False, 55), (50, -5, False, 45),
    (98, 5, False, 100), (100, 5, False, 100), (0, -5, False, 0),
    # stops at the limit, before going to the other one
    (98, 5, True, 100), (100, 5, True, 0), (0, -5, True, 100),
    (100, -5, True, 95), (0, 5, True, 5)])
def test_step_between(value, delta, wrap, result):
    assert step_between(value, delta, 0, 100, wrap=wrap) == result


def test_steps_are_exact(dial):
    # not subject to rounding, from conversion to an angle and back
    dial.set_value(30)
    for i in range(3):
        dial.scroll(True)
    assert dial.get_value() == 45
    dial.scroll(False)
    assert dial.get_value() == 40


def test_keys(dial):
    dial.set_value(50)
    for key, value in [('Up', 55), ('Right', 60), ('Down', 55), ('Left', 50),
                       ('KP_Up', 55), ('Page_Up', 100), ('Page_Down', 50),
                       ('End', 100), ('Home', 0)]:
        assert dial.key_press(key)
        assert dial.get_value() == value
        assert dial.emitted[-1] == value
    for key in ('a', 'Tab', 'Return', None):
        assert not dial.key_press(key)
    assert dial.get_value() == 0


def test_limits_without_wrap(dial):
    dial.set_value(100)
    dial.emitted.clear()
    dial.key_press('Up')
    assert dial.get_value() == 100
    # nothing changed
    assert dial.emitted == []


def test_wrap(dial):
    dial.wrap = True
    dial.set_value(100)
    dial.key_press('Up')
    assert dial.get_value() == 0
    dial.key_press('Down')
    assert dial.get_value() == 100


def test_set_limits(dial):
    dial.set_value(50)
    dial.emitted.clear()
    dial.set_limits(-50, 50, 1)
    assert dial.get_angle() == dial.max_ang_deg
    dial.set_limits(0, 20, 1)
    assert dial.get_value() == 20
    assert dial.emitted == []
    with pytest.raises(ValueError):
        dial.set_value(21)


def test_pointer_between_the_ends(dial):
    # where there are no values, the closer end is chosen
    dial.angle_action(0, 0, 300.0)
    assert dial.get_value() == 100
    dial.angle_action(0, 0, 320.0)
    assert dial.get_value() == 0


@pytest.mark.parametrize('tracking', [False, True])
def test_drag(dial, tracking):
    dial.center = (50, 50)
    dial.set_tracking(tracking)
    assert not dial.drag(50, 10)
    dial.press(10, 50)
    assert dial.drag(50, 10)
    assert len(dial.emitted) == (2 if tracking else 0)
    dial.release(50, 10)
    assert dial.emitted[-1] == dial.get_value()
    # the pointer at the top is the middle of the range
    assert dial.get_value() == pytest.approx(50)
    assert not dial.drag(10, 50)


def test_angle_dial():
    w = Dial()
    w.set_value(3.0)
    w.scroll(False)
    assert w.get_value() == pytest.approx(357.0)
    w.scroll(True)
    assert w.get_value() == pytest.approx(3.0)


def test_index_dial():
    w = IndexDial()
    w.set_labels([('a', 0.0), ('b', 90.0), ('c', 180.0)])
    w.scroll(False)
    assert (w.get_index(), w.get_value()) == (1, 'b')
    w.key_press('End')
    w.key_press('Up')
    assert w.get_value() == 'c'
    w.wrap = True
    w.key_press('Up')
    assert w.get_value() == 'a'
    w.angle_action(0, 0, 100.0)
    assert w.get_value() == 'b'
    with pytest.raises(ValueError):
        w.set_index(3)


@pytest.mark.parametrize('cls', [Dial, ValueDial, IndexDial])
def test_draw(cls):
    cairo = pytest.importorskip('cairo')
    w = cls()
    w.set_labels([('a', 0.0), ('b', 1, 90.0)])
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 100, 80)
    for tf in (False, True):
        w.set_focused(tf)
        w.draw_dial(cairo.Context(surface), 100, 80)
    assert tuple(w.center) == (50, 40)
    assert len(set(bytes(surface.get_data()))) > 5
