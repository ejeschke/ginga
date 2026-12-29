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

# number of steps taken by the page up and page down keys
PAGE_STEPS = 10

# X names of the keys that turn the dial, and the number of steps
_step_keys = {'Up': 1, 'Right': 1, 'Down': -1, 'Left': -1,
              'Page_Up': PAGE_STEPS, 'Page_Down': -PAGE_STEPS}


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
        self.bg = (0.94, 0.94, 0.94)
        self.fg = (0.4, 0.4, 0.4)
        self.knob_fg = (1.0, 1.0, 1.0)
        self.knob_fill = (0.2, 0.2, 0.2)
        self.focus_fg = (0.2, 0.6, 0.9)
        self.fontname = 'Sans Serif'
        self.fontsize = 10.0
        self._has_focus = False

        # draw labels
        self.draw_scale = True
        # how to rotate the labels
        self.label_style = 1
        self.values = []
        self.draw_value_pos = 0

        self.value = 0.0
        self.value_text = str(self.value)

        # internal state
        self._dragging = False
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
        self._dragging = False
        self._calc_action(x, y)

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
        self.center = np.array((width / 2, height / 2))

        cr.select_font_face(self.fontname)
        cr.set_font_size(self.fontsize)

        # fill background
        wd, ht = self.dims
        cr.rectangle(0, 0, wd, ht)
        r, g, b = self.bg
        cr.set_source_rgba(r, g, b)
        cr.fill()

        r, g, b = self.fg
        cr.set_source_rgba(r, g, b)
        cr.set_line_width(2.0)

        cr.save()
        cx, cy = self.center
        cr.translate(cx, cy)
        cr.move_to(0, 0)

        # draw circle
        cradius = min(cx, cy)
        cradius *= 0.66
        cr.arc(0, 0, cradius, 0, 2 * np.pi)
        cr.fill()

        if self._has_focus:
            r, g, b = self.focus_fg
        else:
            r, g, b = (0.0, 0.0, 0.0)
        cr.set_source_rgba(r, g, b)
        cr.new_path()
        cr.set_line_width(2)
        cr.arc(0, 0, cradius, 0, 2 * np.pi)
        cr.stroke()
        cr.new_path()
        cr.set_line_width(1)

        if self.draw_scale:
            cr.new_path()
            cr.set_source_rgba(0.0, 0.0, 0.0)
            for tup in self.values:
                if len(tup) == 3:
                    label, value, theta = tup
                else:
                    value, theta = tup
                    label = str(value)
                if self.ang_invert:
                    theta = 360.0 - theta
                theta_pos = self.normalize_angle(theta + 90.0 - self.ang_offset)
                theta_rad = np.radians(theta_pos)
                a, b, wd, ht, i, j = cr.text_extents(label)
                crad2 = cradius + ht / 2.0
                if self.label_style == 0:
                    crad2 += wd

                # draw small filled dot as position marker
                cx, cy = (np.sin(theta_rad) * cradius,
                          np.cos(theta_rad) * cradius)
                cr.move_to(cx, cy)
                r, g, b = self.knob_fill
                cr.set_source_rgba(r, g, b)
                cr.arc(cx, cy, 2, 0, 2 * np.pi)
                cr.stroke_preserve()
                cr.fill()

                # draw label
                cx, cy = np.sin(theta_rad) * crad2, np.cos(theta_rad) * crad2
                cr.move_to(cx, cy)

                text_rad = np.arctan2(cx, cy)
                if self.label_style == 0:
                    text_rad = 0.0
                elif self.label_style == 1:
                    text_rad += np.pi
                elif self.label_style == 2:
                    text_rad += - np.pi / 2
                cr.save()
                cr.translate(cx, cy)
                cr.rotate(-text_rad)
                if self.label_style == 1:
                    cr.move_to(-wd / 2, 0)
                cr.show_text(label)
                #cr.rotate(text_rad)
                cr.restore()

            cr.new_path()

        cr.move_to(0, 0)
        theta = self.angle
        if self.ang_invert:
            theta = 360.0 - theta
        theta = self.normalize_angle(theta - self.ang_offset)

        cr.rotate(-np.radians(theta))

        # draw knob (pointer)
        r, g, b = self.knob_fg
        cr.set_source_rgba(r, g, b)
        crad2 = cradius
        cr.new_path()
        x1, y1, x2, y2 = -crad2, 0, crad2, 0
        cx1, cy1, cx2, cy2 = self.calc_vertexes(x1, y1, x2, y2,
                                                arrow_length=crad2)
        cr.move_to(x2, y2)
        cr.line_to(cx1, cy1)
        #cr.line_to(0, 0)
        cr.line_to(cx2, cy2)
        cr.close_path()
        r, g, b = self.knob_fg
        cr.set_source_rgba(r, g, b)
        cr.stroke_preserve()
        r, g, b = self.knob_fill
        cr.set_source_rgba(r, g, b)
        cr.fill()
        cr.move_to(0, 0)
        cr.arc(0, 0, abs(cx1 + cx2) * 2.1, 0, 2 * np.pi)
        cr.stroke_preserve()
        cr.fill()

        text = self.value_text
        if self.draw_value_pos == 1:
            r, g, b = self.bg
            cr.set_source_rgba(r, g, b)
            cr.move_to(0, 0)
            cr.show_text(text)

        cr.restore()

        if self.draw_value_pos == 2:
            a, b, wd, ht, i, j = cr.text_extents(text)
            r, g, b = self.fg
            cr.set_source_rgba(r, g, b)
            x, y = self.center
            cr.move_to(x - wd / 2, (y - cradius) * 0.5 + ht)
            cr.show_text(text)

    def calc_vertexes(self, start_cx, start_cy, end_cx, end_cy,
                      arrow_length=10, arrow_degrees=0.35):

        angle = np.arctan2(end_cy - start_cy, end_cx - start_cx) + np.pi

        cx1 = end_cx + arrow_length * np.cos(angle - arrow_degrees)
        cy1 = end_cy + arrow_length * np.sin(angle - arrow_degrees)
        cx2 = end_cx + arrow_length * np.cos(angle + arrow_degrees)
        cy2 = end_cy + arrow_length * np.sin(angle + arrow_degrees)

        return (cx1, cy1, cx2, cy2)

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

    def set_tracking(self, tf):
        """Set whether "value-changed" is emitted while the dial is dragged,
        and not only at the end."""
        self.tracking = tf

    def _emit_changed(self, value):
        if not self._dragging or self.tracking:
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

        # for drawing value
        self.label_style = 1
        self.draw_value_pos = 2

        # setup axis orientation to match value
        self.ang_offset = 140.0
        self.ang_invert = True
        self.min_ang_deg = 0.0
        self.max_ang_deg = 260.0
        self.set_labels([("min", 0.0), ("max", 260.0)])

        self.set_limits(0.0, 100.0, 1.0)

    def angle_action(self, x, y, ang_deg):
        if ang_deg > (self.max_ang_deg + 360.0) / 2:
            # in the part without values, but closer to the smallest one
            ang_deg = 0.0
        self._set_value(self._angle_to_value(ang_deg))

    def step(self, num):
        value = step_between(self.value, num * self.inc_val,
                             self.min_val, self.max_val, wrap=self.wrap)
        if value != self.value:
            self._set_value(value)

    def go_to_limit(self, last):
        value = self.max_val if last else self.min_val
        if value != self.value:
            self._set_value(value)

    def _show_value(self, value):
        self.value = value
        self.value_text = "%.2f" % self.value
        self.finalize_angle(self._value_to_angle(value))

    def _set_value(self, value):
        if value < self.min_val or value > self.max_val:
            raise ValueError("value '{}' is out of range".format(value))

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
        value = np.clip(value, self.min_val, self.max_val)
        return value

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

        self._show_value(min(max(self.value, min_val), max_val))


class IndexDialMixin(DialMixin):
    """A dial for choosing one of the values given to `set_labels`."""

    def init_dial(self):
        super().init_dial()

        self.idx = 0
        self.label_style = 1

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
