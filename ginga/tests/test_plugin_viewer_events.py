"""Test that the ColorMapPicker and Histogram plugins respond to clicks and
scrolling in their viewers.  They use the high-level callbacks made by the
viewers' bindings (e.g. 'scroll-none', 'btn-down-plot2d'), which are the
same whatever the arguments of the low-level callbacks of the viewer
widgets ('scroll', 'button-press').  Real Qt events are sent to the viewers,
so that the whole path from the widget to the plugin is exercised.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

# (starts the reference viewer: see conftest.py)
pytestmark = pytest.mark.slow

try:
    import qtpy                              # noqa: F401
except Exception:                            # pragma: no cover
    # qtpy can be installed without a usable binding, which raises
    # ImportError rather than ModuleNotFoundError
    pytest.skip("no usable qt binding", allow_module_level=True)

# (the Histogram plugin's plot viewer needs matplotlib)
pytest.importorskip('matplotlib')

import ginga  # noqa: E402

# NOTE: the reference viewer runs in a process of its own, because
# ginga.rv.Control uses ginga.gw.Widgets, which can be bound to only one
# toolkit in a process.  This global plugin drives it and writes what
# happened after each event.
plugin = '''
import json
import os

import numpy as np
from qtpy import QtCore, QtGui, QtWidgets

from ginga import GingaPlugin
from ginga.AstroImage import AstroImage


def event_target(widget):
    """The Qt widget of a viewer that gets its mouse events."""
    qw = widget.get_widget()
    for w in [qw] + qw.findChildren(QtWidgets.QWidget):
        name = type(w).__name__
        if 'Render' in name or 'FigureCanvas' in name:
            return w
    return qw


def click(target, button, x, y):
    pos = QtCore.QPointF(x, y)
    gpos = QtCore.QPointF(target.mapToGlobal(pos.toPoint()))
    # (the matplotlib plot viewer takes the position of a click from the
    # last motion, as a user moves the mouse before clicking)
    QtWidgets.QApplication.sendEvent(target, QtGui.QMouseEvent(
        QtCore.QEvent.MouseMove, pos, gpos, QtCore.Qt.NoButton,
        QtCore.Qt.NoButton, QtCore.Qt.NoModifier))
    qbtn = dict(left=QtCore.Qt.LeftButton, middle=QtCore.Qt.MiddleButton,
                right=QtCore.Qt.RightButton)[button]
    for typ, btns in ((QtCore.QEvent.MouseButtonPress, qbtn),
                      (QtCore.QEvent.MouseButtonRelease, QtCore.Qt.NoButton)):
        QtWidgets.QApplication.sendEvent(target, QtGui.QMouseEvent(
            typ, pos, gpos, qbtn, btns, QtCore.Qt.NoModifier))


def scroll(target, up, x, y):
    pos = QtCore.QPointF(x, y)
    gpos = QtCore.QPointF(target.mapToGlobal(pos.toPoint()))
    QtWidgets.QApplication.sendEvent(target, QtGui.QWheelEvent(
        pos, gpos, QtCore.QPoint(0, 0), QtCore.QPoint(0, 120 if up else -120),
        QtCore.Qt.NoButton, QtCore.Qt.NoModifier, QtCore.Qt.NoScrollPhase,
        False))


class EventTest(GingaPlugin.GlobalPlugin):

    def __init__(self, fv):
        super().__init__(fv)
        self.results = {}

    def start(self):
        self.fv.gui_do_oneshot('eventtest', self.fv.gui_call, self.run)

    def colormappicker(self):
        self.fv.start_global_plugin('ColorMapPicker[G]', raise_tab=True)
        self.fv.update_pending()
        viewer = self.fv.gpmon.get_plugin('ColorMapPicker[G]').c_view
        target = event_target(viewer)
        x, y = target.width() // 2, target.height() // 2
        res = dict(start=viewer.get_pan()[1])
        scroll(target, False, x, y)
        self.fv.update_pending()
        res['down'] = viewer.get_pan()[1]
        scroll(target, True, x, y)
        self.fv.update_pending()
        res['up'] = viewer.get_pan()[1]
        self.results['ColorMapPicker'] = res

    def histogram(self):
        channel = self.fv.add_channel('Image')
        image = AstroImage(np.random.default_rng(1).normal(
            100., 10., (100, 100)), logger=self.logger)
        image.set(name='image')
        channel.add_image(image)
        self.fv.change_channel('Image')
        viewer = channel.fitsimage
        self.fv.start_local_plugin('Image', 'Histogram', None)
        self.fv.update_pending()
        pl = channel.opmon.get_plugin('Histogram')
        pl.full_image_cb()
        self.fv.update_pending()
        plot = pl.plot
        target = event_target(plot.get_ginga_widget())
        wd, ht = target.width(), target.height()
        res = dict(size=[wd, ht])
        viewer.cut_levels(90., 110.)
        for button, x in (('left', wd // 3), ('right', 2 * wd // 3)):
            click(target, button, x, ht // 2)
            self.fv.update_pending()
            res[button] = dict(cuts=list(viewer.get_cut_levels()),
                               data_x=plot.get_last_data_xy()[0])
        lo, hi = viewer.get_cut_levels()
        for name, up in (('scroll down', False), ('scroll up', True)):
            scroll(target, up, wd // 2, ht // 2)
            self.fv.update_pending()
            res[name] = list(viewer.get_cut_levels())
        res['before middle'] = list(viewer.get_cut_levels())
        click(target, 'middle', wd // 2, ht // 2)
        self.fv.update_pending()
        res['middle'] = list(viewer.get_cut_levels())
        viewer.auto_levels()
        res['auto'] = list(viewer.get_cut_levels())
        self.results['Histogram'] = res

    def run(self):
        try:
            self.colormappicker()
            self.histogram()
        except Exception as e:
            import traceback
            self.results['error'] = traceback.format_exc()
        with open(os.environ['EVENTTEST_OUT'], 'w') as f:
            json.dump(self.results, f)
        self.fv.quit()
'''


@pytest.fixture(scope='module')
def results(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp('eventtest')
    # NOTE: ginga loads the global plugin "pkg.Name" from module Name of
    # package pkg
    pkg = tmp_path / 'eventtest'
    pkg.mkdir()
    (pkg / '__init__.py').write_text('')
    (pkg / 'EventTest.py').write_text(plugin)
    out = tmp_path / 'results.json'
    # the ginga under test, and the plugin
    pythonpath = [str(tmp_path), str(Path(ginga.__file__).parents[1])]
    if 'PYTHONPATH' in os.environ:
        pythonpath.append(os.environ['PYTHONPATH'])
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen',
               PYTHONPATH=os.pathsep.join(pythonpath),
               EVENTTEST_OUT=str(out))
    cmd = [sys.executable, '-c',
           'import sys; from ginga.rv.main import _main; sys.argv = '
           '["ginga", "-t", "qt", "--modules=eventtest.EventTest", '
           '"--norestore", "--nosplash", "-g", "1200x900", '
           'f"--basedir={sys.argv[1]}"]; _main()',
           str(tmp_path / 'home')]
    res = subprocess.run(cmd, env=env, capture_output=True, encoding='utf-8',
                         timeout=120)
    assert out.exists(), "the viewer wrote no results: " + res.stderr
    results = json.loads(out.read_text())
    assert 'error' not in results, results.get('error')
    return results


def test_colormappicker_scroll(results):
    res = results['ColorMapPicker']
    assert res['down'] > res['start'], \
        "scrolling down pans down the list of color maps: %s" % res
    assert res['up'] == pytest.approx(res['start']), \
        "scrolling back up pans back up: %s" % res


def test_histogram_click_sets_cuts(results):
    res = results['Histogram']
    for button in ('left', 'right'):
        assert 50. < res[button]['data_x'] < 150., \
            "the %s click is within the image's values: %s" % (button, res)
    lo, hi = res['left']['cuts']
    assert lo == pytest.approx(res['left']['data_x']), \
        "a left click sets the low cut at the clicked value: %s" % res
    assert hi == pytest.approx(110.), \
        "a left click leaves the high cut: %s" % res
    lo2, hi2 = res['right']['cuts']
    assert hi2 == pytest.approx(res['right']['data_x']), \
        "a right click sets the high cut at the clicked value: %s" % res
    assert lo2 == pytest.approx(lo), \
        "a right click leaves the low cut: %s" % res
    assert res['middle'] == pytest.approx(res['auto']), \
        "a middle click sets the auto cut levels: %s" % res
    assert res['before middle'] != pytest.approx(res['auto']), \
        "(the cuts were not the auto ones before the middle click): %s" % res


def test_histogram_scroll_adjusts_cuts(results):
    res = results['Histogram']
    lo, hi = res['right']['cuts']
    lo_d, hi_d = res['scroll down']
    lo_u, hi_u = res['scroll up']
    assert hi_d - lo_d != pytest.approx(hi - lo), \
        "scrolling changes the gap between the cuts: %s" % res
    assert (hi_u - lo_u) != pytest.approx(hi_d - lo_d), \
        "scrolling the other way changes it back: %s" % res
    assert ((hi_d - lo_d) - (hi - lo)) * ((hi_u - lo_u) - (hi_d - lo_d)) < 0, \
        "scrolling up and down change the gap in opposite ways: %s" % res
