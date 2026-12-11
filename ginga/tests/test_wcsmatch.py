"""Tests of the WCSMatch plugin."""

import logging

import numpy as np
import pytest

from ginga.misc import Bunch
from ginga.pilw.ImageViewPil import CanvasView
from ginga.rv.plugins.WCSMatch import WCSMatch
from ginga.tests.test_orientation import S, make_cd, make_image

logger = logging.getLogger('test_wcsmatch')
logger.addHandler(logging.NullHandler())


def make_viewer(**kwds):
    viewer = CanvasView(logger)
    viewer.configure_surface(200, 200)
    viewer.set_image(make_image(**kwds))
    viewer.scale_to(1, 1)
    return viewer


class Shell:
    """The parts of the reference viewer that the plugin uses."""

    def __init__(self, **viewers):
        self.channels = {name: Bunch.Bunch(name=name, fitsimage=viewer)
                         for name, viewer in viewers.items()}

    def get_channel(self, name):
        return self.channels[name]

    def get_channel_names(self):
        return list(self.channels)


def make_plugin(**viewers):
    plugin = WCSMatch.__new__(WCSMatch)
    plugin.logger = logger
    plugin.fv = Shell(**viewers)
    plugin.gui_up = True
    plugin.ref_channel = plugin.ref_image = plugin._cur_opn_viewer = None
    plugin._match = dict(pan=True, scale=True, transforms=True, rotation=True)
    return plugin


def get_directions(viewer):
    """The angles on the screen of north and east."""
    image = viewer.get_image()
    ra, dec = image.pixtoradec(99.5, 49.5)
    pts = [(99.5, 49.5), image.radectopix(ra, dec + 20 * S),
           image.radectopix(ra + 20 * S / np.cos(np.radians(dec)), dec)]
    # NOTE: not data_to_native, which rounds to a pixel
    pts = viewer.trcat.RotationFlipTransform(viewer).to_(
        viewer.tform['data_to_cartesian'].to_(np.array(pts)))
    north, east = pts[1] - pts[0], pts[2] - pts[0]
    return np.degrees([np.arctan2(*north[::-1]), np.arctan2(*east[::-1])])


def check_same(viewer1, viewer2, n=2, atol=0.1):
    diff = get_directions(viewer1)[:n] - get_directions(viewer2)[:n]
    np.testing.assert_allclose((diff + 180) % 360 - 180, 0, atol=atol)


@pytest.mark.parametrize('rot_a, rot_b', [(0, 30), (30, 0), (30, 50),
                                          (30, 30), (0, 180), (-170, 170)])
@pytest.mark.parametrize('flips', [(False, False, False),
                                   (True, False, False), (False, True, False),
                                   (True, True, False), (False, False, True),
                                   (True, False, True)])
def test_rotation(rot_a, rot_b, flips):
    va, vb = make_viewer(**make_cd(rot_a)), make_viewer(**make_cd(rot_b))
    va.transform(*flips)
    plugin = make_plugin(a=va, b=vb)
    plugin._set_reference_channel('a')
    check_same(va, vb)

    # rotate or flip either of them
    va.rotate(20)
    plugin.rotset(va, plugin.fv.get_channel('a'))
    check_same(va, vb)
    vb.rotate(75)
    plugin.rotset(vb, plugin.fv.get_channel('b'))
    check_same(va, vb)
    vb.transform(not flips[0], flips[1], flips[2])
    plugin.xfmset(vb, plugin.fv.get_channel('b'))
    check_same(va, vb)


def test_same_rotation():
    """The rotation itself is the same if the images are the same."""
    va, vb = make_viewer(**make_cd(30)), make_viewer(**make_cd(30))
    plugin = make_plugin(a=va, b=vb)
    plugin._set_reference_channel('a')
    va.rotate(200)
    plugin.rotset(va, plugin.fv.get_channel('a'))
    np.testing.assert_allclose(vb.get_rotation(), 200, atol=1e-4)


def test_scale():
    va = make_viewer(**make_cd(10))
    vb = make_viewer(**make_cd(50, scale_x=2 * S, scale_y=3 * S))
    plugin = make_plugin(a=va, b=vb)
    plugin._set_reference_channel('a')
    np.testing.assert_allclose(vb.get_scale_xy(), (2, 3), rtol=1e-4)
    check_same(va, vb)


@pytest.mark.parametrize('rot_a, rot_b', [(0, 30), (30, 0), (30, 50)])
def test_mirrored(rot_a, rot_b):
    """Can't match both axes, so north is the same."""
    va = make_viewer(**make_cd(rot_a))
    vb = make_viewer(**make_cd(rot_b, parity=1))
    plugin = make_plugin(a=va, b=vb)
    plugin._set_reference_channel('a')
    va.rotate(20)
    plugin.rotset(va, plugin.fv.get_channel('a'))
    check_same(va, vb, n=1)


def test_unusable_wcs():
    """A channel whose image has no WCS is left alone."""
    va, vb, vc = [make_viewer(**make_cd(rot)) for rot in (0, 30, 50)]
    vb.get_image().wcs.wcs = None
    plugin = make_plugin(a=va, b=vb, c=vc)
    plugin._match.update(pan=False)
    plugin._set_reference_channel('a')
    assert vb.get_rotation() == 0
    check_same(va, vc)
