"""Test the choice of renderer of a viewer: a warning is logged when the
renderer asked for in the ``renderer`` setting can't be used."""
import logging

import pytest

from ginga import ImageView
from ginga.misc import Settings

logger = logging.getLogger('test_renderer_choice')
# Qt applications made by the tests
_apps = []


class StubRenderer:
    def __init__(self, name):
        self.kind = name


class StubViewer(ImageView.ImageViewBase):
    """A viewer whose renderers in `usable` can be used."""

    def __init__(self, usable, renderer=None):
        settings = Settings.SettingGroup()
        if renderer is not None:
            settings.set(renderer=renderer)
        self.usable = usable
        super().__init__(logger=logger, settings=settings)

    def choose_renderer(self, name):
        if name not in self.usable:
            raise ImportError("no package for %s" % (name))
        self.renderer = StubRenderer(name)


def warnings(caplog):
    return [r.getMessage() for r in caplog.records
            if r.levelno == logging.WARNING]


@pytest.mark.parametrize('renderer', [None, 'pil', 'opengl'])
def test_no_warning(caplog, renderer):
    # no preference, a usable renderer, or 'opengl' (which is asked for
    # with the type of widget)
    viewer = StubViewer(['pil', 'agg'], renderer=renderer)
    with caplog.at_level(logging.DEBUG, logger=logger.name):
        name = viewer.choose_renderer_from(
            [renderer or 'pil', 'pil', 'agg'])
    assert name == 'pil' and viewer.renderer.kind == 'pil', \
        "the first usable renderer is chosen: %s" % (name,)
    assert warnings(caplog) == [], \
        "no warning without a renderer asked for that can't be used: " \
        "%s" % (warnings(caplog),)


def test_warning_for_unusable_renderer(caplog):
    viewer = StubViewer(['pil', 'agg'], renderer='vulkan')
    with caplog.at_level(logging.DEBUG, logger=logger.name):
        name = viewer.choose_renderer_from(['vulkan', 'pil', 'agg'])
    assert name == 'pil', "the next usable renderer is chosen: %s" % (name,)
    assert warnings(caplog) == [
        "Renderer 'vulkan' can't be used (no package for vulkan); "
        "using 'pil'"], \
        "a warning says why the renderer asked for can't be used, and " \
        "which is used: %s" % (warnings(caplog),)


def test_warning_for_renderer_not_tried(caplog):
    # e.g. an OpenGL widget, which can only use the 'opengl' renderer
    viewer = StubViewer(['opengl'], renderer='pil')
    with caplog.at_level(logging.DEBUG, logger=logger.name):
        name = viewer.choose_renderer_from(['opengl'])
    assert name == 'opengl', "the renderer is chosen: %s" % (name,)
    assert warnings(caplog) == [
        "Renderer 'pil' can't be used (not available for this viewer); "
        "using 'opengl'"], \
        "a warning says the renderer asked for isn't available: %s" % (
            warnings(caplog),)


def test_no_usable_renderer(caplog):
    viewer = StubViewer([], renderer='vulkan')
    assert viewer.choose_renderer_from(['vulkan', 'pil']) is None, \
        "None is returned when no renderer can be used"


def test_qt_viewer_warning(caplog):
    # the warning from a real viewer
    pytest.importorskip('qtpy')
    try:
        from ginga.qtw.QtHelp import QtGui
        from ginga.qtw.ImageViewQt import ImageViewQt
    except Exception:                        # pragma: no cover
        pytest.skip("no usable qt binding")
    # (a reference is kept, or the application is deleted at once)
    app = QtGui.QApplication.instance()
    if app is None:
        app = QtGui.QApplication([])
        _apps.append(app)
    settings = Settings.SettingGroup()
    settings.set(renderer='nosuchrenderer')
    with caplog.at_level(logging.DEBUG, logger=logger.name):
        viewer = ImageViewQt(logger=logger, settings=settings)
    assert viewer.renderer.kind == 'qt', \
        "the qt viewer falls back to its qt renderer: %s" % (
            viewer.renderer.kind,)
    res = warnings(caplog)
    assert len(res) == 1 and res[0].startswith(
        "Renderer 'nosuchrenderer' can't be used (") and \
        res[0].endswith("); using 'qt'"), \
        "the qt viewer warns that the renderer asked for can't be used: " \
        "%s" % (res,)
