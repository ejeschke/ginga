"""Tests of the Pick plugin's calculation of encircled and ensquared
energy (EE) on the full image, rather than on the pick cutout (issue #940).
"""
import logging

import numpy as np
import pytest

from ginga.AstroImage import AstroImage
from ginga.canvas.types.image import NormImage
from ginga.pilw.ImageViewPil import CanvasView
from ginga.util import iqcalc

pytest.importorskip('scipy')

logger = logging.getLogger('test_pick_ee')


def star_data(ht, wd, x, y, sigma=2.0):
    yi, xi = np.mgrid[0:ht, 0:wd]
    return 10.0 + 1000.0 * np.exp(-((xi - x) ** 2 + (yi - y) ** 2) /
                                  (2 * sigma ** 2))


def make_vip(*placed):
    """A viewer showing each (data, x, y) as an image placed at x, y on its
    canvas, like a collage."""
    viewer = CanvasView(logger=logger)
    viewer.set_desired_size(200, 200)
    canvas = viewer.get_canvas()
    for i, (data, x, y) in enumerate(placed):
        image = AstroImage(data, logger=logger)
        image.set(name='image%d' % i)
        if i == 0:
            viewer.set_image(image)
        else:
            img = NormImage(x, y, image)
            # (as Collage marks the images it places)
            img.is_data = True
            canvas.add(img)
    return viewer.get_vip()


def make_pick(ee_total_radius=10.0):
    from ginga.rv.plugins.Pick import Pick
    pick = Pick.__new__(Pick)
    pick.logger = logger
    pick.iqcalc = iqcalc.IQCalc(logger=logger)
    pick.ee_total_radius = ee_total_radius
    return pick


def objects(*xy):
    from ginga.misc.Bunch import Bunch
    return [Bunch(objx=x, objy=y, background=10.0) for x, y in xy]


def test_ee_full_image():
    """EE is measured on the image, so it doesn't matter where the object
    is in the pick area."""
    pick = make_pick()
    vip = make_vip((star_data(100, 100, 50.3, 49.6), 0, 0))
    qs, = objects((50.3, 49.6))
    ee_sq_fn, ee_circ_fn = pick.get_ee_fns(vip, qs)
    assert ee_sq_fn is not None and ee_circ_fn is not None
    assert ee_circ_fn(9) == pytest.approx(1.0, abs=0.01)
    assert ee_sq_fn(9) == pytest.approx(1.0, abs=0.01)
    assert 0.3 < ee_circ_fn(2) < 0.8


def test_ee_off_image():
    """No EE if the EE box goes off the image."""
    pick = make_pick()
    vip = make_vip((star_data(100, 100, 4, 50), 0, 0))
    qs, = objects((4.0, 50.0))
    assert pick.get_ee_fns(vip, qs) == (None, None)


def test_ee_collage():
    """With a collage, EE is measured across images, but not over a gap
    between them."""
    pick = make_pick()
    data = star_data(100, 200, 98, 50)
    # the star is split between two adjacent images
    vip = make_vip((data[:, :100], 0, 0), (data[:, 100:], 100, 0))
    qs, = objects((98.0, 50.0))
    ee_sq_fn, ee_circ_fn = pick.get_ee_fns(vip, qs)
    assert ee_circ_fn is not None
    assert ee_circ_fn(9) == pytest.approx(1.0, abs=0.01)

    # with a gap between the two images
    vip = make_vip((data[:, :100], 0, 0), (data[:, 105:], 105, 0))
    assert pick.get_ee_fns(vip, qs) == (None, None)
