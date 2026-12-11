"""Tests of the WCSMatch plugin."""

import logging
from unittest import mock

import numpy as np
import pytest

from ginga.misc import Bunch, Settings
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


def make_plugin(match_by='wcs', **viewers):
    plugin = WCSMatch.__new__(WCSMatch)
    plugin.logger = logger
    plugin.fv = Shell(**viewers)
    plugin.gui_up = True
    plugin.settings = Settings.SettingGroup()
    plugin.match_by = match_by
    plugin.ref_channel = plugin._cur_opn_viewer = None
    plugin.w = Bunch.Bunch(match_by=mock.Mock())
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


def test_reference_image_loaded_later():
    """Matching starts when an image is loaded into the reference channel
    (it was chosen when the channel was empty)."""
    va = CanvasView(logger)
    va.configure_surface(200, 200)
    vb = make_viewer(**make_cd(30))
    plugin = make_plugin(a=va, b=vb)
    plugin._set_reference_channel('a')
    va.set_image(make_image(**make_cd(70)))
    va.scale_to(1, 1)
    va.rotate(10)
    plugin.rotset(va, plugin.fv.get_channel('a'))
    check_same(va, vb)


def get_axes(viewer):
    """The angles on the screen of the X and Y axes of the data."""
    pts = np.array([(50.0, 50.0), (60.0, 50.0), (50.0, 60.0)])
    pts = viewer.trcat.RotationFlipTransform(viewer).to_(
        viewer.tform['data_to_cartesian'].to_(pts))
    x_axis, y_axis = pts[1] - pts[0], pts[2] - pts[0]
    return np.degrees([np.arctan2(*x_axis[::-1]), np.arctan2(*y_axis[::-1])])


def check_pixel_lock(viewer1, viewer2):
    np.testing.assert_allclose(viewer2.get_pan(coord='data'),
                               viewer1.get_pan(coord='data'), atol=1e-6)
    np.testing.assert_allclose(viewer2.get_scale_xy(),
                               viewer1.get_scale_xy(), rtol=1e-6)
    np.testing.assert_allclose(viewer2.get_rotation(),
                               viewer1.get_rotation(), atol=1e-6)
    assert viewer2.get_transforms() == viewer1.get_transforms()


def test_pixel():
    """Lock the views by pixel, whatever (if any) WCS the images have."""
    va = make_viewer(**make_cd(0))
    vb = make_viewer(**make_cd(30, scale_x=2 * S, scale_y=3 * S))
    vc = make_viewer(**make_cd(50))
    vc.get_image().wcs.wcs = None
    plugin = make_plugin(match_by='pixel', a=va, b=vb, c=vc)
    va.set_pan(30.0, 40.0)
    va.scale_to(2.5, 2.5)
    va.rotate(33)
    va.transform(True, False, True)
    plugin._set_reference_channel('a')
    check_pixel_lock(va, vb)
    check_pixel_lock(va, vc)

    # a change in any channel is copied to the others
    channel = plugin.fv.get_channel('b')
    vb.set_pan(70.0, 20.0)
    plugin.panset(vb, channel)
    vb.scale_to(0.5, 0.75)
    plugin.zoomset(vb, channel)
    vb.rotate(-120)
    plugin.rotset(vb, channel)
    vb.transform(False, True, False)
    plugin.xfmset(vb, channel)
    check_pixel_lock(vb, va)
    check_pixel_lock(vb, vc)


def test_pixel_mirrored():
    """Can't match both axes, so the Y axis is the same."""
    va, vb = make_viewer(**make_cd(0)), make_viewer(**make_cd(30))
    plugin = make_plugin(match_by='pixel', a=va, b=vb)
    plugin._match.update(transforms=False)
    va.transform(True, False, False)
    plugin._set_reference_channel('a')
    va.rotate(20)
    plugin.rotset(va, plugin.fv.get_channel('a'))
    diff = get_axes(va)[1] - get_axes(vb)[1]
    np.testing.assert_allclose((diff + 180) % 360 - 180, 0, atol=1e-6)


def test_set_match_by():
    """Changing how the views are matched matches them again."""
    va, vb = make_viewer(**make_cd(0)), make_viewer(**make_cd(30))
    plugin = make_plugin(a=va, b=vb)
    plugin._set_reference_channel('a')
    check_same(va, vb)
    assert abs(vb.get_rotation() - va.get_rotation()) > 1

    plugin.set_match_by('pixel')
    check_pixel_lock(va, vb)
    assert plugin.settings.get('match_by') == 'pixel'
    plugin.w.match_by.set_index.assert_called_with(1)

    plugin.set_match_by('wcs')
    check_same(va, vb)
    with pytest.raises(ValueError):
        plugin.set_match_by('sky')
