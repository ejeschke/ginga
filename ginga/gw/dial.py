# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
"""
The parts of a dial widget that don't depend on the toolkit.

GTK has no dial widget, so the gtk3 and gtk4 backends draw their own.  The
classes here keep the value, do the calculations and draw the dial on a
Cairo context.  A backend mixes them into a widget of the toolkit, which
needs to provide:

* ``queue_draw()``, to arrange for `DialMixin.draw_dial` to be called,
* ``emit(signal_name, value)``, for the signal "value-changed", and

passes on the events of the pointer and keyboard (see `DialMixin.press`,
`DialMixin.drag`, `DialMixin.release`, `DialMixin.scroll`,
`DialMixin.key_press` and `DialMixin.set_focused`).
"""
import numpy as np

__all__ = ['DialMixin', 'ValueDialMixin', 'IndexDialMixin']

# for a dial with a size of 100
KNOB_RADIUS = 39

# up to this size, in pixels, the text has its normal size
NORMAL_SIZE = 120

# most spaces between the ticks
MAX_TICKS = 50

# where the value can be drawn
VALUE_POSITIONS = ('none', 'top', 'knob', 'bottom')

# number of steps taken by the page up and page down keys
PAGE_STEPS = 10

# X names of the keys that turn the dial, and the number of steps
_step_keys = {'Up': 1, 'Right': 1, 'Down': -1, 'Left': -1,
              'Page_Up': PAGE_STEPS, 'Page_Down': -PAGE_STEPS}


def parse_marks(marks):
    """Check the marks for a dial, and give all of them a label.

    Parameters
    ----------
    marks : list or None
        Values, or (value, label) tuples

    Returns
    -------
    marks : list of tuple
        (value, label) tuples; empty if `marks` is `None`
    """
    res = []
    for mark in (marks if marks is not None else []):
        if isinstance(mark, (tuple, list)):
            value, label = mark
        else:
            value, label = mark, "%.10g" % mark
        res.append((value, str(label)))
    return res


def nearest_mark(values, value, span=None):
    """Find the mark that is closest to a value.

    Parameters
    ----------
    values : list
        The values of the marks

    value : int or float
        The value

    span : int or float (optional, defaults to `None`)
        The size of the range, if its ends are the same place on the dial

    Returns
    -------
    idx : int
        The index of the mark in `values`
    """
    def distance(idx):
        dist = abs(values[idx] - value)
        return dist if span is None else min(dist, abs(span - dist))
    return min(range(len(values)), key=distance)


def limits_for_marks(marks, wrap):
    """Get the limits for a dial that only goes to its marks.

    Parameters
    ----------
    marks : list of tuple
        The result of `parse_marks()`, not empty

    wrap : bool
        `True` if the dial goes all the way around: then there is a space
        between the last mark and the first one

    Returns
    -------
    limits : tuple
        The smallest and largest value
    """
    values = [value for value, _ in marks]
    lo, hi = min(values), max(values)
    if hi == lo:
        return lo, lo + 1
    if wrap:
        space = (hi - lo) / (len(values) - 1)
        hi += int(space) if space == int(space) else space
    return lo, hi


def get_ticks(min_val, max_val, step):
    """Choose the ticks for a dial without marks.

    Parameters
    ----------
    min_val, max_val : int or float
        The limits

    step : int or float
        The size of a step

    Returns
    -------
    ticks : list of tuple
        (part of the range, whether it is a longer tick) tuples
    """
    rng = max_val - min_val
    if rng <= 0:
        return []
    num = rng / step if step > 0 else 100
    # a tick for every 1, 2, 5, 10, 20... steps
    scale = 1
    while num / scale > MAX_TICKS:
        scale *= 2.5 if str(scale).startswith('2') else 2
        scale = int(scale)
    return [(i * scale / num, i % 5 == 0)
            for i in range(int(num / scale + 1e-6) + 1)]


def get_font_scales(size):
    """Get how much larger than normal the text of a dial is.

    Parameters
    ----------
    size : int or float
        The smaller of the width and height of the widget, in pixels

    Returns
    -------
    value_scale : float
        For the value on the knob (see also `fit_knob_text()`)

    label_scale : float
        For the text around the dial, which takes room from the knob
    """
    ratio = max(size / NORMAL_SIZE, 1.0)
    return min(ratio, 2.5), min(1.0 + 0.6 * (ratio - 1.0), 2.0)


def fit_knob_text(size, width):
    """Get by how much to scale the text on the knob, so that the pointer
    doesn't touch it.

    Parameters
    ----------
    size : int or float
        The diameter of the dial, with the ticks

    width : int or float
        The width of the text

    Returns
    -------
    scale : float
        At most 1.0.  The text doesn't get smaller than about half.
    """
    return min(max(0.42 * size / max(width, 1), 0.55), 1.0)


def format_by_step(value, min_val, step):
    """Get the text for a value, with as many decimals as the steps from the
    smallest value have.

    Parameters
    ----------
    value : int or float
        The value

    min_val : int or float
        The smallest value

    step : int or float
        The size of a step

    Returns
    -------
    text : str
        The text
    """
    num = max(len(("%.6f" % val).rstrip("0").partition(".")[2])
              for val in (min_val, step))
    return "%.*f" % (num, value)


def step_between(value, delta, min_val, max_val, wrap=False):
    """Change a value by a step, within limits.

    A step that would pass a limit stops there.  From a limit, a further
    step in the same direction goes to the opposite one, if `wrap` is
    `True`.

    Parameters
    ----------
    value : int or float
        The current value

    delta : int or float
        The size of the step, negative to decrease the value

    min_val, max_val : int or float
        The limits

    wrap : bool (optional, defaults to `False`)
        Whether to go from one limit to the other

    Returns
    -------
    value : int or float
        The new value
    """
    first, last = (min_val, max_val) if delta >= 0 else (max_val, min_val)
    if wrap and np.isclose(value, last, rtol=0.0, atol=abs(delta) * 1e-6):
        return first
    return min(max(value + delta, min_val), max_val)


class DialMixin:
    """A dial whose value is the angle of its pointer, in degrees."""

    def init_dial(self):
        """Set up the attributes; to be called by the constructor of the
        widget, after that of the toolkit's class."""
        self.dims = np.array((0, 0))
        self.center = np.array((0.0, 0.0))
        # background; None to leave that of the container
        self.bg = None
        # text
        self.fg = (0.2, 0.2, 0.2)
        # outline of the knob with the focus
        self.focus_fg = (0.29, 0.565, 0.85)
        # value on the knob
        self.knob_text_fg = (0.2, 0.2, 0.2)
        self.fontname = 'Sans Serif'
        self.fontsize = 10.0
        self.font_italic = False
        self.font_bold = False
        self._has_focus = False

        # draw labels
        self.draw_scale = True
        # how to rotate the labels
        self.label_style = 1
        self.values = []
        # where to draw the value (see set_value_pos())
        self.value_pos = 'none'
        # part of the size below the knob that the ring leaves free
        self.ring_gap = 0.0

        self.value = 0.0
        self.value_text = str(self.value)

        # internal state
        self._dragging = False
        # the value that a drag was last known to have
        self._drag_value = None
        self.tracking = False
        self.wrap = False
        self.angle = 0.0
        self.ang_offset = 0.0
        self.ang_invert = False
        self.turn_delta = 6.0
        self.min_ang_deg = 0.0
        self.max_ang_deg = 360.0

    # -- events --

    def press(self, x, y):
        """The main button of the pointer was pressed at (x, y)."""
        self._dragging = True
        self._drag_value = self._get_signal_value()
        self._calc_action(x, y)

    def drag(self, x, y):
        """The pointer moved to (x, y).

        Returns
        -------
        handled : bool
            `True` if the dial is being turned
        """
        if not self._dragging:
            return False
        self._calc_action(x, y)
        return True

    def release(self, x, y):
        """The main button of the pointer was released at (x, y)."""
        if self._dragging:
            self._calc_action(x, y)
            self.end_drag()

    def end_drag(self):
        """The dial is no longer being turned with the pointer.  This emits
        "value-changed", unless tracking has done so for the value."""
        if self._dragging:
            self._dragging = False
            value = self._get_signal_value()
            if value != self._drag_value:
                self._emit_changed(value)

    def scroll(self, up):
        """The dial was scrolled, up if `up` is `True`, or else down."""
        if up:
            self.turn_ccw()
        else:
            self.turn_cw()

    def key_press(self, keyname):
        """A key was pressed.

        Parameters
        ----------
        keyname : str
            The X name of the key (e.g. 'Page_Up')

        Returns
        -------
        handled : bool
            `True` if it is a key that turns the dial
        """
        keyname = (keyname or '').removeprefix('KP_')
        if keyname in _step_keys:
            self.step(_step_keys[keyname])
        elif keyname in ('Home', 'End'):
            self.go_to_limit(keyname == 'End')
        else:
            return False
        return True

    def set_focused(self, tf):
        """Set whether the dial is drawn as having the keyboard focus."""
        self._has_focus = tf
        self.queue_draw()

    def _calc_action(self, x, y):
        ang_deg = np.degrees(np.arctan2(x - self.center[0],
                                        y - self.center[1]) + np.pi * 1.5)
        ang_deg = self.normalize_angle(ang_deg + self.ang_offset)
        if self.ang_invert:
            ang_deg = 360.0 - ang_deg

        self.angle_action(x, y, ang_deg)

    # -- drawing --

    def draw_dial(self, cr, width, height):
        """Draw the dial.

        Parameters
        ----------
        cr : Cairo context
            What to draw on

        width, height : int
            The size of the widget
        """
        self.dims = np.array((width, height))

        cr.select_font_face(self.fontname, int(self.font_italic),
                            int(self.font_bold))
        value_scale, label_scale = get_font_scales(min(width, height))
        cr.set_font_size(self.fontsize * label_scale)

        if self.bg is not None:
            cr.set_source_rgb(*self.bg)
            cr.rectangle(0, 0, width, height)
            cr.fill()

        # leave room for the value, and the labels around the dial
        ascent, descent = cr.font_extents()[:2]
        text_ht = ascent + descent
        margin = margin_x = 0.0
        if self.draw_scale and len(self.values) > 0:
            margin = margin_x = text_ht
            if self.label_style != 1:
                margin_x = max(cr.text_extents(tup[0] if len(tup) == 3
                                               else str(tup[0]))[2]
                               for tup in self.values) + 4
                if self.label_style == 2:
                    margin = margin_x
        top = bottom = 0.0
        if self.value_pos == 'top':
            top = text_ht
        elif self.value_pos == 'bottom':
            # (it may fit where the ring is open)
            size = min(width - 2 * margin_x, height - 2 * margin)
            bottom = max(text_ht - self.ring_gap * size - margin, 0.0)
            if self.ring_gap <= 0:
                bottom = text_ht
        size = max(min(width - 2 * margin_x,
                       height - top - bottom - 2 * margin), 10.0)
        self.center = np.array((width / 2, top + (height - top - bottom) / 2))

        # NOTE: the numbers used in drawing these are for a dial with a size
        # of 100
        cr.save()
        cr.translate(*self.center)
        cr.scale(size / 100.0, size / 100.0)
        self._draw_ticks(cr)
        self._draw_knob(cr)
        cr.restore()

        if margin > 0:
            self._draw_labels(cr, size / 2 + 2)

        if self.value_pos != 'none':
            # (the knob doesn't have a color of the theme)
            cr.set_source_rgb(*(self.knob_text_fg if self.value_pos == 'knob'
                                else self.fg))
            if self.value_pos == 'knob':
                fontsize = self.fontsize * value_scale
                cr.set_font_size(fontsize)
                wd = cr.text_extents(self.value_text)[2]
                cr.set_font_size(fontsize * fit_knob_text(size, wd))
            xb, yb, wd, ht = cr.text_extents(self.value_text)[:4]
            x, y = self.center
            if self.value_pos == 'knob':
                y += - yb - ht / 2
            elif self.value_pos == 'top':
                y += - size / 2 - margin - descent
            elif self.ring_gap > 0:
                y += size * (0.5 - self.ring_gap) + ascent
            else:
                y += size / 2 + margin + ascent
            cr.move_to(x - xb - wd / 2, y)
            cr.show_text(self.value_text)

    def _get_screen_angle(self, theta):
        """Get the angle at which to draw something, as Cairo measures it.

        Parameters
        ----------
        theta : float
            An angle of the pointer, in degrees

        Returns
        -------
        phi : float
            The angle in radians, clockwise from the right
        """
        # NOTE: the opposite of _calc_action()
        if self.ang_invert:
            theta = 360.0 - theta
        return np.radians(self.ang_offset - theta)

    def _get_ticks(self):
        """Get the ticks: a list of (angle, whether it is a longer one)
        tuples.

        Subclass overrides to provide custom behavior"""
        return [(tup[-1], True) for tup in self.values]

    def _draw_ticks(self, cr):
        cr.set_source_rgba(*self.fg, 0.55)
        cr.set_line_width(0.8)
        for theta, is_long in self._get_ticks():
            phi = self._get_screen_angle(theta)
            c, s = np.cos(phi), np.sin(phi)
            end = 49.5 if is_long else 46.0
            cr.move_to(42.5 * c, 42.5 * s)
            cr.line_to(end * c, end * s)
            cr.stroke()

    def _draw_knob(self, cr):
        # NOTE: comes with GTK's bindings
        import cairo

        def shade(y1, y2, *stops):
            # from top to bottom
            gradient = cairo.LinearGradient(0, y1, 0, y2)
            for offset, gray, alpha in stops:
                gradient.add_color_stop_rgba(offset, gray, gray, gray, alpha)
            cr.set_source(gradient)

        # shadow
        gradient = cairo.RadialGradient(0, 1.5, 36, 0, 1.5, 42)
        gradient.add_color_stop_rgba(0.0, 0, 0, 0, 0.35)
        gradient.add_color_stop_rgba(1.0, 0, 0, 0, 0.0)
        cr.set_source(gradient)
        cr.arc(0, 1.5, 42, 0, 2 * np.pi)
        cr.fill()

        # knob, with a lighter edge at the top
        cr.arc(0, 0, KNOB_RADIUS, 0, 2 * np.pi)
        shade(-KNOB_RADIUS, KNOB_RADIUS, (0.0, 0.99, 1.0), (1.0, 0.83, 1.0))
        cr.fill_preserve()
        if self._has_focus:
            cr.set_source_rgb(*self.focus_fg)
            cr.set_line_width(1.8)
        else:
            cr.set_source_rgb(0.42, 0.42, 0.42)
            cr.set_line_width(0.8)
        cr.stroke()
        cr.arc(0, 0, KNOB_RADIUS - 1.4, 0, 2 * np.pi)
        shade(-KNOB_RADIUS, KNOB_RADIUS, (0.0, 1.0, 1.0), (1.0, 1.0, 0.25))
        cr.set_line_width(1.2)
        cr.stroke()

        # pointer: a dent in the knob, with a notch from there to the edge
        phi = self._get_screen_angle(self.angle)
        c, s = np.cos(phi), np.sin(phi)
        cr.set_source_rgb(0.3, 0.3, 0.3)
        cr.set_line_width(1.6)
        cr.move_to(33 * c, 33 * s)
        cr.line_to(KNOB_RADIUS * c, KNOB_RADIUS * s)
        cr.stroke()
        cr.save()
        cr.translate(28 * c, 28 * s)
        cr.arc(0, 0, 6, 0, 2 * np.pi)
        shade(-6, 6, (0.0, 0.68, 1.0), (1.0, 0.92, 1.0))
        cr.fill_preserve()
        cr.set_source_rgb(0.5, 0.5, 0.5)
        cr.set_line_width(0.8)
        cr.stroke()
        cr.restore()

    def _draw_labels(self, cr, radius):
        """Draw the labels, `radius` pixels away from the center."""
        cr.set_source_rgb(*self.fg)
        for tup in self.values:
            label = tup[0] if len(tup) == 3 else str(tup[0])
            phi = self._get_screen_angle(tup[-1])
            yb, wd, ht = cr.text_extents(label)[1:4]
            cr.save()
            cr.translate(self.center[0] + radius * np.cos(phi),
                         self.center[1] + radius * np.sin(phi))
            if self.label_style == 1:
                # along the ring
                cr.rotate(phi + np.pi / 2)
                cr.move_to(-wd / 2, 0)
            elif self.label_style == 2:
                # away from the ring
                cr.rotate(phi)
                cr.move_to(0, 0)
            else:
                # horizontal
                cr.move_to(wd * (np.cos(phi) - 1) / 2,
                           ht * (np.sin(phi) - 1) / 2 - yb)
            cr.show_text(label)
            cr.restore()

    # -- angles and values --

    def normalize_angle(self, ang_deg):
        """Get the angle between 0 and 360 that is equal to `ang_deg`."""
        ang_deg = np.fmod(ang_deg + 360.0, 360.0)
        return ang_deg

    def finalize_angle(self, ang_deg):
        """Set the angle of the pointer, and draw it."""
        self.angle = ang_deg
        self.queue_draw()

    def get_angle(self):
        """Get the angle of the pointer."""
        return self.angle

    def set_labels(self, val_ang_pairs):
        """Set the labels: a list of (value, angle) or (label, value, angle)
        tuples."""
        self.values = val_ang_pairs
        self.queue_draw()

    def set_font(self, family, size, italic=False, bold=False):
        """Set the font of the value and the labels.

        Parameters
        ----------
        family : str
            The family of the font

        size : int or float
            The size in pixels.  The text gets larger in a large dial.

        italic, bold : bool
            The style
        """
        self.fontname = family
        self.fontsize = size
        self.font_italic = italic
        self.font_bold = bold
        self.queue_draw()

    def set_value_pos(self, pos):
        """Set where the value is drawn.

        Parameters
        ----------
        pos : str
            'none' to not draw it, 'top' for above the dial, 'knob' for in
            the middle of the knob, or 'bottom' for below the knob
        """
        if pos not in VALUE_POSITIONS:
            raise ValueError("position '{}' should be one of {}".format(
                pos, VALUE_POSITIONS))
        self.value_pos = pos
        self.queue_draw()

    def set_tracking(self, tf):
        """Set whether "value-changed" is emitted while the dial is dragged,
        and not only at the end."""
        self.tracking = tf

    def _get_signal_value(self):
        """Get what is emitted with "value-changed"."""
        return self.value

    def _emit_changed(self, value):
        if self._dragging:
            if not self.tracking or value == self._drag_value:
                return
            self._drag_value = value
        self.emit("value-changed", value)

    def angle_action(self, x, y, ang_deg):
        """The user pointed to an angle.

        Subclass overrides to provide custom behavior"""
        self._set_value(ang_deg)

    def step(self, num):
        """Turn the dial by a number of steps, which is negative to decrease
        the value.

        Subclass overrides to provide custom behavior"""
        self._set_value(self.angle + num * self.turn_delta)

    def go_to_limit(self, last):
        """Go to the largest value if `last` is `True`, or else to the
        smallest one.

        Subclass overrides to provide custom behavior"""
        self._set_value(self.max_ang_deg - self.turn_delta if last
                        else self.min_ang_deg)

    def turn_ccw(self):
        """Turn the dial by a step, as for scrolling up."""
        self.step(1)

    def turn_cw(self):
        """Turn the dial by a step, as for scrolling down."""
        self.step(-1)

    def _set_value(self, ang_deg):
        """Subclass overrides to provide custom behavior"""
        ang_deg = self.normalize_angle(ang_deg)
        ang_deg = np.clip(ang_deg, self.min_ang_deg, self.max_ang_deg)
        self.value = ang_deg
        self.finalize_angle(ang_deg)
        self._emit_changed(self.value)

    def set_value(self, value):
        """Set the value."""
        self._set_value(value)

    def get_value(self):
        """Get the value."""
        return self.value


class ValueDialMixin(DialMixin):
    """A dial for a value between two limits."""

    def init_dial(self):
        super().init_dial()

        self.label_style = 0
        self.marks = []
        # only go to the marks
        self.marks_only = False

        self.ang_invert = True
        self.min_ang_deg = 0.0
        self.min_val, self.max_val, self.inc_val = 0.0, 100.0, 1.0
        self.set_wrap(False)

    def set_wrap(self, tf):
        """Set whether a step from one limit goes to the other one.  The dial
        then goes all the way around, with the limits at the bottom."""
        self.wrap = tf
        self.ang_offset = 90.0 if tf else 120.0
        self.max_ang_deg = 360.0 if tf else 300.0
        self.ring_gap = 0.0 if tf else 0.085
        self._update()

    def set_marks_only(self, tf):
        """Set whether the dial only goes to the marks (see `set_marks()`)."""
        self.marks_only = tf
        self._update()

    def angle_action(self, x, y, ang_deg):
        if ang_deg > (self.max_ang_deg + 360.0) / 2:
            # in the part without values, but closer to the smallest one
            ang_deg = 0.0
        value = self._angle_to_value(ang_deg)
        stops = self._get_stops()
        if len(stops) > 0:
            span = (self.max_val - self.min_val) if self.wrap else None
            value = stops[nearest_mark(stops, value, span=span)]
        else:
            value = self._round_to_step(value)
        self._set_value(value)

    def _get_stops(self):
        """Get the only values that the dial goes to; empty for all steps."""
        if not self.marks_only:
            return []
        return sorted(tup[1] for tup in self.values)

    def step(self, num):
        stops = self._get_stops()
        if len(stops) > 0:
            idx = nearest_mark(stops, self.value)
            new_idx = step_between(idx, num, 0, len(stops) - 1,
                                   wrap=self.wrap)
            if new_idx != idx:
                self._set_value(stops[new_idx])
            return
        value = step_between(self.value, num * self.inc_val,
                             self.min_val, self.max_val, wrap=self.wrap)
        if value != self.value:
            self._set_value(value)

    def go_to_limit(self, last):
        stops = self._get_stops() or [self.min_val, self.max_val]
        value = stops[-1 if last else 0]
        if value != self.value:
            self._set_value(value)

    def set_marks(self, marks):
        """Set the values that are marked on the ring.

        Parameters
        ----------
        marks : list or None
            Values, or (value, label) tuples; `None` for plain ticks.  Those
            outside of the limits are not shown.
        """
        self.marks = parse_marks(marks)
        self._update()

    def _update(self):
        # adapt to the limits and marks, without emitting "value-changed"
        self.set_labels([(label, value, self._value_to_angle(value))
                         for value, label in self.marks
                         if self.min_val <= value <= self.max_val])
        value = min(max(self.value, self.min_val), self.max_val)
        stops = self._get_stops()
        if len(stops) > 0:
            value = stops[nearest_mark(stops, value)]
        self._show_value(value)

    def _round_to_step(self, value):
        """Get the closest value that is a number of steps from the smallest
        one, or is the largest one."""
        if self.inc_val <= 0:
            return value
        # (without the error of calculating with e.g. 0.1)
        num = round((value - self.min_val) / self.inc_val)
        step = float("%.15g" % (self.min_val + num * self.inc_val))
        if step > self.max_val or self.max_val - value < abs(step - value):
            return self.max_val
        return step

    def _format_value(self, value):
        if self.marks_only:
            for label, mark, _ in self.values:
                if mark == value:
                    return label
        return format_by_step(value, self.min_val, self.inc_val)

    def _get_ticks(self):
        if len(self.values) > 0:
            return super()._get_ticks()
        return [(frac * self.max_ang_deg, is_long) for frac, is_long in
                get_ticks(self.min_val, self.max_val, self.inc_val)]

    def _show_value(self, value):
        self.value = value
        self.value_text = self._format_value(value)
        self.finalize_angle(self._value_to_angle(value))

    def _set_value(self, value):
        if value < self.min_val or value > self.max_val:
            raise ValueError("value '{}' is out of range".format(value))
        stops = self._get_stops()
        if len(stops) > 0 and value not in stops:
            raise ValueError("value '{}' is not one of the marks".format(value))

        self._show_value(value)
        self._emit_changed(self.value)

    def _value_to_angle(self, value):
        # make angle match value
        rng = self.max_val - self.min_val
        pct = (value - self.min_val) / rng
        ang_deg = pct * self.max_ang_deg
        ang_deg = np.clip(ang_deg, 0.0, self.max_ang_deg)
        return ang_deg

    def _angle_to_value(self, ang_deg):
        # make value match angle
        pct = ang_deg / self.max_ang_deg
        rng = self.max_val - self.min_val
        value = self.min_val + pct * rng
        return min(max(value, self.min_val), self.max_val)

    def set_limits(self, min_val, max_val, inc_val):
        """Set the limits.  The value is changed if it is outside of them,
        without emitting "value-changed".

        Parameters
        ----------
        min_val, max_val : int or float
            The smallest and largest value

        inc_val : int or float
            The size of a step
        """
        self.min_val = min_val
        self.max_val = max_val
        self.inc_val = inc_val

        self._update()


class IndexDialMixin(DialMixin):
    """A dial for choosing one of the values given to `set_labels`."""

    def init_dial(self):
        super().init_dial()

        self.idx = 0
        self.label_style = 1

    def _get_signal_value(self):
        return self.idx

    def angle_action(self, x, y, ang_deg):
        idx = self.best_index(ang_deg)
        self.set_index(idx)

    def step(self, num):
        idx = step_between(self.idx, num, 0, len(self.values) - 1,
                           wrap=self.wrap)
        if idx != self.idx:
            self.set_index(idx)

    def go_to_limit(self, last):
        self.set_index(len(self.values) - 1 if last else 0)

    def turn_ccw(self):
        self.step(-1)

    def turn_cw(self):
        self.step(1)

    def set_index(self, idx):
        """Choose a value by its index in the list of labels."""
        idx = int(idx)
        if idx < 0 or idx >= len(self.values):
            raise ValueError("index '{}' is outside range 0-{}".format(idx,
                                                                       len(self.values)))
        self.idx = idx
        tup = self.values[idx]
        self.value = tup[0] if len(tup) == 2 else tup[1]
        self.value_text = str(self.value)

        self.finalize_angle(tup[-1])
        self._emit_changed(idx)

    def get_index(self):
        """Get the index of the chosen value."""
        return self.idx

    def best_index(self, ang_deg):
        """Find the index of the value closest to the angle `ang_deg`."""
        angles = np.array([tup[-1] for tup in self.values])
        ang_deg = self.normalize_angle(ang_deg)
        angles = np.abs(angles - ang_deg)
        idx = np.argmin(angles)
        return idx
