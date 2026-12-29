"""Tests of drawing images on a canvas."""
import logging

import numpy as np
import pytest

pytest.importorskip("PIL")

from ginga.AstroImage import AstroImage  # noqa: E402
from ginga.pilw.ImageViewPil import CanvasView  # noqa: E402

logger = logging.getLogger("TestCanvasImage")

WD, HT = 300, 240


def _block_position(scale, pan, pos, obj_scale=1.0):
    """Draw an image at ``pos`` that has a block of bright pixels.

    Returns the position of the center of the block in the window, and the
    one that it should have.
    """
    viewer = CanvasView(logger)
    viewer.configure_surface(WD, HT)
    viewer.set_bg(0, 0, 0)
    viewer.get_settings().set(autocuts='off', autozoom='off',
                              autocenter='off')
    viewer.set_image(AstroImage(np.zeros((200, 200), dtype=np.float32),
                                logger=logger))
    viewer.cut_levels(0, 255)
    viewer.set_color_map('gray')
    viewer.scale_to(scale, scale)
    viewer.set_pan(*pan)

    data = np.zeros((200, 200), dtype=np.float32)
    data[100:105, 100:105] = 255
    canvas = viewer.get_canvas()
    NormImage = canvas.get_draw_class('normimage')
    canvas.add(NormImage(pos[0], pos[1], AstroImage(data, logger=logger),
                         scale_x=obj_scale, scale_y=obj_scale))
    viewer.redraw_now(whence=0)

    arr = viewer.get_image_as_array()[..., 0].astype(float)
    yi, xi = np.indices(arr.shape)
    ctr = np.array([(arr * xi).sum(), (arr * yi).sum()]) / arr.sum()
    # (the position of an image is that of the center of its first pixel,
    # less the difference of scale)
    off = 102.5 * obj_scale - 0.5
    x, y = pos[0] + off, pos[1] + off
    return ctr, np.asarray(viewer.get_canvas_xy(x, y), dtype=float)


@pytest.mark.parametrize('scale', [4.0, 9.0])
@pytest.mark.parametrize('obj_scale', [1.0, 1.5])
@pytest.mark.parametrize('frac', [0.0, 0.2, 0.5, 0.9])
def test_clipped_image_position(scale, obj_scale, frac):
    """An image is in the right place when its corner is not visible."""
    pos = (10 + frac, 20 + frac)
    for pan_frac in (0.0, 0.3, 0.7):
        ctr = np.array(pos) + 102.5 * obj_scale + pan_frac
        res, expected = _block_position(scale, ctr, pos, obj_scale=obj_scale)
        # to about a pixel of the window
        np.testing.assert_allclose(res, expected, rtol=0, atol=1.6)
