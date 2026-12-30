"""Tests for the toolkit-neutral part of the gtk dials."""

import math

import pytest

from ginga.gw.dial import (DialMixin, IndexDialMixin, ValueDialMixin,
                           fit_knob_text, format_by_step, get_font_scales,
                           get_ticks, limits_for_marks, nearest_mark,
                           parse_marks, step_between)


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
    dial.angle_action(0, 0, 320.0)
    assert dial.get_value() == 100
    dial.angle_action(0, 0, 340.0)
    assert dial.get_value() == 0


@pytest.mark.parametrize('tracking', [False, True])
def test_drag(dial, tracking):
    dial.center = (50, 50)
    dial.set_tracking(tracking)
    assert not dial.drag(50, 10)
    dial.press(10, 50)
    assert dial.drag(50, 10)
    assert len(dial.emitted) == (2 if tracking else 0)
    # nothing more to tell when it is let go, if tracking has done so
    dial.release(50, 10)
    assert dial.emitted == ([20, 50] if tracking else [50])
    # the pointer at the top is the middle of the range
    assert dial.get_value() == 50
    assert not dial.drag(10, 50)
    # a click that doesn't change the value
    dial.press(50, 10)
    dial.release(50, 10)
    assert dial.emitted[-2:] == ([20, 50] if tracking else [50])


@pytest.mark.parametrize('limits, angle, value, text', [
    ((0, 100, 5), 100.0, 35, '35'), ((-20, 20, 0.5), 151.0, 0.0, '0.0'),
    ((0.0, 1.0, 0.1), 91.0, 0.3, '0.3'), ((5, 25, 10), 140.0, 15, '15'),
    # the largest value doesn't have to be a number of steps away
    ((0, 10, 4), 299.0, 10, '10'), ((0, 10, 4), 250.0, 8, '8')])
def test_drag_goes_by_steps(dial, limits, angle, value, text):
    dial.set_limits(*limits)
    dial.angle_action(0, 0, angle)
    assert dial.get_value() == value
    assert dial.value_text == text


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
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 100, 80)
    for labels in ([], [('a', 0.0), ('b', 1, 90.0)]):
        w.set_labels(labels)
        for style, pos in ((0, 'none'), (1, 'knob'), (2, 'top'),
                           (1, 'bottom')):
            w.label_style = style
            w.set_value_pos(pos)
            w.set_focused(pos == 'knob')
            w.draw_dial(cairo.Context(surface), 100, 80)
            assert w.center[0] == 50
            # there is room for the value
            if pos == 'top':
                assert w.center[1] > 40
            elif pos == 'bottom':
                assert w.center[1] <= 40
            else:
                assert w.center[1] == 40
    with pytest.raises(ValueError):
        w.set_value_pos('left')
    assert len(set(bytes(surface.get_data()))) > 5


@pytest.mark.parametrize('angle', [0.0, 45.0, 290.0])
@pytest.mark.parametrize('cls', [Dial, ValueDial])
def test_pointer_is_drawn_where_the_mouse_is(cls, angle):
    w = cls()
    w.center = (0, 0)
    w.finalize_angle(angle)
    phi = w._get_screen_angle(angle)
    angles = []
    w.angle_action = lambda x, y, ang_deg: angles.append(ang_deg)
    w._calc_action(30 * math.cos(phi), 30 * math.sin(phi))
    assert math.cos(math.radians(angles[0] - angle)) == pytest.approx(1.0)


def test_parse_marks():
    assert parse_marks(None) == []
    assert parse_marks([0, 0.5, (90, 'E')]) == [(0, '0'), (0.5, '0.5'),
                                                (90, 'E')]


def test_format_by_step():
    assert format_by_step(3, 0, 1) == '3'
    assert format_by_step(3.0, 0, 0.25) == '3.00'
    assert format_by_step(1.5, 0.5, 1) == '1.5'


@pytest.mark.parametrize('limits, num, second', [
    ((0, 10, 1), 11, 0.1), ((0, 100, 1), 51, 0.02), ((-20, 20, 0.5), 41, 0.025),
    ((0, 360, 1), 37, 1 / 36), ((0, 1000, 0.01), 51, 0.02),
    ((0, 10, 4), 3, 0.4)])
def test_ticks(limits, num, second):
    ticks = get_ticks(*limits)
    assert len(ticks) == num
    assert ticks[0] == (0.0, True)
    assert ticks[1] == (pytest.approx(second), False)
    assert ticks[-1][0] <= 1.0 + 1e-9
    assert get_ticks(5, 5, 1) == []


def test_marks_only_helpers():
    assert nearest_mark([0, 90, 270], 350) == 2
    assert nearest_mark([0, 90, 270], 350, span=360) == 0
    marks = parse_marks([0, 90, 180, 270])
    assert limits_for_marks(marks, False) == (0, 270)
    assert limits_for_marks(marks, True) == (0, 360)
    assert limits_for_marks(marks[1:2], True) == (90, 91)


def test_drag_around(dial):
    """With wrap, the dial has no gap."""
    dial.set_limits(0, 360, 1)
    dial.set_wrap(True)
    dial.center = (0, 0)
    for x, y, value in ((-10, 0, 90), (0, -10, 180), (10, 0, 270)):
        dial.press(x, y)
        dial.release(x, y)
        assert dial.get_value() == value
    dial.set_marks([0, 90, 180, 270])
    dial.set_marks_only(True)
    # closest to the first mark, on both sides
    for x in (2, -2):
        dial.set_value(180)
        dial.press(x, 10)
        dial.release(x, 10)
        assert dial.get_value() == 0


def test_font_sizes():
    assert get_font_scales(50) == get_font_scales(120) == (1.0, 1.0)
    assert get_font_scales(240) == (2.0, pytest.approx(1.6))
    assert get_font_scales(2000) == (2.5, 2.0)
    assert fit_knob_text(100, 20) == 1.0
    assert fit_knob_text(100, 60) == pytest.approx(0.7)
    assert fit_knob_text(100, 500) == 0.55
