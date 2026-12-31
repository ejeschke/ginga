"""Tests of the drawing operations of the OpenCV renderer."""
import logging

import numpy as np
import pytest

pytest.importorskip('cv2')

from ginga.canvas.CanvasObject import get_canvas_types  # noqa: E402
from ginga.cvw.ImageViewCv import CanvasView as CvView  # noqa: E402
from ginga.pilw.ImageViewPil import CanvasView as PilView  # noqa: E402

WD, HT = 200, 160


def render(shape, params, klass=CvView):
    """Return the picture of one shape on a black background, as an array of
    floats.  Raises the errors of drawing it, which a viewer only logs."""
    errors = []

    class Handler(logging.Handler):
        def emit(self, record):
            errors.append(record.getMessage())

    logger = logging.Logger('opencv-test')
    logger.addHandler(Handler(level=logging.ERROR))
    viewer = klass(logger)
    viewer.configure(WD, HT)
    viewer.set_bg(0, 0, 0)
    args, kwargs = params
    draw_class = getattr(get_canvas_types(), shape)
    viewer.get_canvas().add(draw_class(*args, coord='window', **kwargs))
    viewer.redraw_now(whence=0)
    assert errors == []
    return viewer.renderer.get_surface_as_array(order='RGB').astype(float)


def ink_box(arr):
    """Return the (x1, y1, x2, y2) of what was drawn."""
    ys, xs = np.where(arr.max(axis=2) > 100)
    return np.array([xs.min(), ys.min(), xs.max(), ys.max()])


SHAPES = [('Rectangle', (40, 40, 120, 100)), ('Circle', (80, 70, 30)),
          ('Polygon', ([(40, 40), (120, 50), (70, 110)],)),
          # partly and completely outside of the window
          ('Rectangle', (-50, -50, 90, 90)), ('Circle', (80, 70, 500)),
          ('Rectangle', (300, 300, 400, 400))]


@pytest.mark.parametrize('shape,args', SHAPES)
@pytest.mark.parametrize('alpha', [0.0, 0.5, 1.0])
def test_fill_alpha(shape, args, alpha):
    opts = dict(color='black', alpha=0.0, fill=True, fillcolor='seagreen')
    solid = render(shape, (args, dict(opts, fillalpha=1.0)))
    arr = render(shape, (args, dict(opts, fillalpha=alpha)))
    assert np.allclose(arr, solid * alpha, atol=1.0)
    if args != SHAPES[-1][1]:
        assert np.allclose(solid[70, 80], (46, 139, 87), atol=1.0)


@pytest.mark.parametrize('shape,args', SHAPES[:3] + [
    ('Path', ([(20, 20), (100, 120), (180, 30)],)),
    ('Line', (20, 20, 180, 120))])
def test_line_alpha(shape, args):
    opts = dict(color='orange', linewidth=3)
    solid = render(shape, (args, dict(opts, alpha=1.0)))
    arr = render(shape, (args, dict(opts, alpha=0.5)))
    assert solid.max() == 255
    assert np.allclose(arr, solid * 0.5, atol=1.0)


@pytest.mark.parametrize('font', ['roboto', 'fixed', 'sans', 'no such font'])
def test_text(font):
    """Text is where and as large as with the Pillow renderer."""
    params = ((30, 90, "Aghj 12"), dict(color='white', font=font, fontsize=14))
    box = ink_box(render('Text', params))
    assert np.allclose(box, ink_box(render('Text', params, PilView)), atol=1)


def test_text_alpha():
    args, opts = (30, 90, "Aghj"), dict(color='orange', fontsize=20)
    solid = render('Text', (args, opts))
    arr = render('Text', (args, dict(opts, alpha=0.5, fillalpha=0.5)))
    assert solid.max() == 255
    assert np.allclose(arr, solid * 0.5, atol=1.5)


@pytest.mark.parametrize('rot_deg', [30, 90, 180, -45])
def test_text_rotation(rot_deg):
    params = ((100, 80, "Aghj"), dict(color='white', font='roboto',
                                      fontsize=14, rot_deg=rot_deg))
    box = ink_box(render('Text', params))
    assert np.allclose(box, ink_box(render('Text', params, PilView)), atol=2)


@pytest.mark.parametrize('pos', [(-20, 90), (180, 90), (30, 3), (30, 165),
                                 (500, 500)])
def test_text_outside(pos):
    """Text that is partly or completely outside of the window."""
    arr = render('Text', ((*pos, "Aghj 12"), dict(color='white', fontsize=14)))
    assert (arr.max() > 200) == (pos != (500, 500))
