"""Tests that every binding of every mode works with the event objects that
the viewer widgets pass to the low-level callbacks ('key-press', 'scroll'
etc.), for an image viewer and for a plot viewer.
"""

import logging
import os
import subprocess
import sys

import pytest

pytest.importorskip('qtpy')
pytest.importorskip('matplotlib')

try:
    from qtpy import QtWidgets               # noqa: F401
except Exception:                            # pragma: no cover
    # qtpy can be installed without a usable binding
    pytest.skip("no usable qt binding", allow_module_level=True)


def send_all(viewer, errors):
    """Send the events for all of the bindings of `viewer`, by calling the
    callbacks that its widget would.

    Parameters
    ----------
    viewer : a Ginga viewer
        The viewer, which has something to show

    errors : list of str
        The errors logged so far; the callbacks log theirs

    Returns
    -------
    made : dict
        How many bindings were tried for each mode

    failed : list of tuple
        The mode, modifiers, trigger and error of those that failed
    """
    from ginga import events

    bm = viewer.get_bindmap()
    buttons = {alias: code for code, alias in bm.btnmap.items()}
    made, failed = {}, []

    def send(name, event):
        viewer.make_ui_callback_viewer(viewer, name, event)

    for (mode, modifiers, trigger), emap in list(bm.eventmap.items()):
        bm.reset_mode(viewer)
        if mode is not None:
            bm.set_mode(mode, mode_type='locked')
        bm._modifiers = modifiers
        bm._button = 0
        viewer.last_win_x, viewer.last_win_y = 60, 70
        viewer.last_data_x, viewer.last_data_y = 4.0, 5.0
        errors.clear()
        pos = dict(data_x=4.0, data_y=5.0, viewer=viewer)

        prefix, what = trigger[:3], trigger[3:]
        if prefix == 'kp_':
            send('key-press', events.KeyEvent(key=what, state='down', **pos))
            send('key-release', events.KeyEvent(key=what, state='up', **pos))
        elif prefix == 'ms_':
            btn = buttons[what]
            for name, state in (('button-press', 'down'), ('motion', 'move'),
                                ('button-release', 'up')):
                send(name, events.PointEvent(button=btn, state=state, **pos))
        elif prefix == 'sc_':
            for direction in (0.0, 180.0):
                send('scroll', events.ScrollEvent(
                    state='scroll', direction=direction, amount=15.0, **pos))
        elif prefix == 'pa_':
            for state in ('start', 'move', 'stop'):
                send('pan', events.PanEvent(state=state, delta_x=3.0,
                                            delta_y=2.0, **pos))
        elif prefix == 'pi_':
            for state in ('start', 'move', 'stop'):
                send('pinch', events.PinchEvent(state=state, rot_deg=2.0,
                                                scale=1.1, **pos))
        else:
            raise ValueError(f"unknown kind of trigger '{trigger}'")

        made[mode] = made.get(mode, 0) + 1
        if len(errors) > 0:
            failed.append((mode, sorted(modifiers), trigger, emap.name,
                           errors[0]))
    return made, failed


def run(kind):
    """Make a viewer of the given kind, and send it all the events."""
    import numpy as np
    from astropy.io import fits
    import ginga.toolkit
    ginga.toolkit.use('qt')
    from ginga.gw import Plot, Viewers, Widgets
    from ginga.AstroImage import AstroImage
    from ginga.plot.PlotView import CanvasView as PlotViewer
    from ginga.plot.Plotable import Plotable

    errors = []

    class Handler(logging.Handler):
        def emit(self, record):
            errors.append(record.getMessage())

    logger = logging.getLogger('test_mode_events')
    logger.propagate = False
    logger.addHandler(Handler(level=logging.ERROR))
    app = Widgets.Application(logger=logger)      # noqa: F841

    if kind == 'image':
        viewer = Viewers.CanvasView(logger=logger)
        viewer.get_bindings().enable_all(True)
        viewer.configure_surface(200, 200)
        image = AstroImage(logger=logger)
        # (a cube, for the mode that steps through the slices)
        image.load_hdu(fits.PrimaryHDU(
            np.arange(3000.0).reshape((3, 20, 50))))
        viewer.set_image(image)
    else:
        viewer = PlotViewer(logger=logger)
        viewer.get_bindings().enable_all(True)
        widget = Plot.PlotWidget(viewer)          # noqa: F841
        viewer.set_window_size(200, 200)
        plot = Plotable(logger=logger)
        x = np.arange(10.0)
        plot.set_titles(title='Test', x_axis='x', y_axis='y')
        canvas = plot.get_canvas()
        canvas.add(viewer.dc.Path(np.array([x, x ** 2]).T, color='black'))
        viewer.set_dataobj(plot)
    assert errors == [], errors

    made, failed = send_all(viewer, errors)
    print(sum(made.values()), 'bindings in', len(made), 'modes')
    for item in failed:
        print('FAILED:', *item)
    return 1 if len(failed) > 0 or len(made) < 2 else 0


@pytest.mark.parametrize('kind', ['image', 'plot'])
def test_mode_events(kind):
    # NOTE: in a process of its own, because a toolkit has to be chosen,
    # which is for the whole process
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
    res = subprocess.run([sys.executable, '-c',
                          'import sys; from ginga.tests import '
                          f'test_mode_events as t; sys.exit(t.run("{kind}"))'],
                         capture_output=True, text=True, timeout=120, env=env)
    assert res.returncode == 0, res.stdout + res.stderr


@pytest.mark.parametrize('dx, dy, expected', [
    (0, 5, 'up'), (3, 5, 'up'), (-3, 5, 'up'),
    (0, -5, 'down'), (3, -5, 'down'), (-3, -5, 'down')])
def test_pan_gesture_direction(dx, dy, expected):
    """A pan gesture that is used like scrolling goes up or down, also if
    it isn't exactly vertical."""
    from unittest import mock
    from ginga.events import PanEvent
    from ginga.modes.mode_base import Mode
    event = Mode._pa_synth_scroll_event(
        mock.Mock(), PanEvent(state='move', delta_x=dx, delta_y=dy))
    assert Mode.get_direction(None, event.direction) == expected
