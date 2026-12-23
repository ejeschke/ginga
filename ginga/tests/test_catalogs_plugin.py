"""Tests of the search area of the Catalogs plugin."""

import logging
from unittest import mock

import numpy as np
import pytest
from astropy.io import fits

from ginga.AstroImage import AstroImage
from ginga.pilw.ImageViewPil import CanvasView
from ginga.tests.test_orientation import make_cd, make_image

logger = logging.getLogger('test_catalogs_plugin')
logger.addHandler(logging.NullHandler())


def make_plugin(image):
    from ginga.rv.plugins.Catalogs import Catalogs
    viewer = CanvasView(logger)
    viewer.configure_surface(200, 200)
    viewer.set_image(image)
    plugin = Catalogs.__new__(Catalogs)
    plugin.logger = logger
    plugin.fv = mock.Mock()
    plugin.fitsimage = viewer
    plugin.dc = viewer.get_canvas().get_draw_classes()
    plugin.canvas = plugin.dc.DrawingCanvas()
    plugin.canvas.set_surface(viewer)
    plugin._update_widgets = mock.Mock()
    return plugin


def set_area(plugin, kind):
    """Set the search area to a shape centered on the image."""
    wd, ht = plugin.fitsimage.get_data_size()
    if kind == 'rectangle':
        obj = plugin.dc.Rectangle(0, 0, wd, ht)
    else:
        obj = plugin.dc.Circle(wd // 2, ht // 2, ht // 4)
    plugin.areatag = plugin.canvas.add(obj)
    plugin.redo()


@pytest.mark.parametrize('kind', ['rectangle', 'circle'])
def test_search_area(kind):
    """The search is centered on the area."""
    plugin = make_plugin(make_image(**make_cd(0)))
    set_area(plugin, kind)
    plugin.fv.show_error.assert_not_called()
    params, = plugin._update_widgets.call_args.args
    assert params['ra_deg'] == pytest.approx(150.0, abs=0.001)
    assert params['dec_deg'] == pytest.approx(20.0, abs=0.001)


@pytest.mark.parametrize('kind', ['rectangle', 'circle'])
@pytest.mark.parametrize('from_fits', [True, False])
def test_no_wcs(kind, from_fits):
    """The pixels of an image with no WCS aren't taken for coordinates
    (issue #374)."""
    data = np.zeros((100, 100))
    if from_fits:
        # (astropy makes a WCS even if the header has no WCS keywords)
        image = AstroImage(logger=logger)
        image.load_hdu(fits.PrimaryHDU(data))
    else:
        image = AstroImage(data, logger=logger)
    plugin = make_plugin(image)
    set_area(plugin, kind)
    errmsg, = plugin.fv.show_error.call_args.args
    assert errmsg.endswith("the image has no WCS")
    plugin._update_widgets.assert_not_called()
