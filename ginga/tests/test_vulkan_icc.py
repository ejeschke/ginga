"""Tests of the conversion to the output ICC profile by the Vulkan renderer:
in the fragment shader (matrix/TRC profiles), or of the frame read back
(e.g. with soft proofing), and of the colors of the background and
graphics (sRGB).

Requires the optional ``vulkan`` binding + a device (Lavapipe suffices).
"""
import logging

import numpy as np
import pytest

pytest.importorskip('vulkan')
from ginga import ImageView, AstroImage, RGBImage      # noqa: E402
from ginga.canvas.CanvasObject import get_canvas_types  # noqa: E402
from ginga.util import rgb_cms                          # noqa: E402
from ginga.vulkan import vkcore                         # noqa: E402
from ginga.vulkan.CanvasRenderVk import CanvasRendererGPU  # noqa: E402

pytestmark = pytest.mark.skipif(not rgb_cms.have_cms,
                                reason="needs PIL.ImageCms")

get_canvas_types()
logger = logging.getLogger('test_vulkan_icc')

BG = (0.2, 0.4, 0.6)
FILL = (1.0, 1.0, 0.0)


class VulkanView(ImageView.ImageViewBase):

    def __init__(self):
        super().__init__(logger=logger)
        self.rgb_order = 'RGB'
        self.defer_redraw = False
        self.renderer = CanvasRendererGPU(self)

    def reschedule_redraw(self, time_sec):
        self.delayed_redraw()

    def update_widget(self):
        pass

    def configure_window(self, width, height):
        self.configure(width, height)


@pytest.fixture(scope='module')
def device():
    try:
        vkcore.VulkanContext(prefer_cpu=True).destroy()
    except vkcore.VulkanError as e:
        pytest.skip("no usable Vulkan device: %s" % e)


@pytest.fixture
def working(monkeypatch):
    # (the bundled profiles, which are matrix/TRC profiles)
    monkeypatch.setattr(rgb_cms, 'working_profile', 'ProPhoto')
    monkeypatch.setattr(rgb_cms, '_color_cache', {})


def render(kind, profile, proof=None, viewer=None):
    """A colormapped (or RGB) image, an RGB image over it, a shape and the
    background."""
    v = viewer
    if v is None:
        v = VulkanView()
        v.set_desired_size(200, 150)
        v.configure(200, 150)
        v.enable_autozoom('off')
        v.enable_autocuts('off')
        v.set_bg(*BG)
        yy, xx = np.indices((100, 120))
        if kind == 'mono':
            img = AstroImage.AstroImage(logger=logger)
            img.set_data((np.sin(xx / 9) + np.cos(yy / 7)).astype(np.float32))
            v.set_color_map('rainbow3')
            v.set_image(img)
            v.cut_levels(-2, 2)
        else:
            rgb = np.dstack([xx * 2, yy * 2, xx + yy]).astype(np.uint8)
            v.set_image(RGBImage.RGBImage(data_np=rgb, logger=logger))
            v.cut_levels(0, 255)
        canvas = v.get_canvas()
        tile = np.random.default_rng(0).integers(0, 256, (30, 40, 3),
                                                 dtype=np.uint8)
        canvas.add(canvas.get_draw_class('image')(
            10, 10, RGBImage.RGBImage(data_np=tile)))
        canvas.add(canvas.get_draw_class('rectangle')(
            150, 10, 190, 40, color='yellow', fill=True, fillcolor='yellow',
            coord='window'))
        v.scale_to(1, 1)
        v.set_pan(80, 50)
    v.get_settings().set(icc_output_profile=profile, icc_proof_profile=proof)
    v.redraw_now(whence=0)
    return v, v.renderer.get_surface_as_array('RGB')


def regions(arr):
    # (the image, the RGB image over it, the shape, the background)
    return (arr[60:90, 60:120], arr[92:108, 36:62], arr[25, 170],
            arr[148, 2])


def expected_color(rgb, profile, proof=None):
    return np.rint(np.array(rgb_cms.convert_color(rgb, 'sRGB', profile,
                                                  proof_name=proof)) * 255)


@pytest.mark.parametrize('kind', ['mono', 'rgb'])
@pytest.mark.parametrize('profile,proof,mode,atol',
                         [('DisplayP3', None, 'shader', 1),
                          ('sRGB', None, 'shader', 1),
                          ('DisplayP3', 'sRGB', 'frame', 0)])
def test_convert(device, working, kind, profile, proof, mode, atol):
    _, plain = render(kind, None)
    v, res = render(kind, profile, proof)
    assert v.renderer._icc_mode == mode
    # the images: as their colors converted from the working profile
    exp = rgb_cms.convert_profile_fromto(plain, 'ProPhoto', profile,
                                         proof_name=proof)
    for r, e in list(zip(regions(res), regions(exp)))[:2]:
        np.testing.assert_allclose(r.astype(int), e.astype(int), atol=atol)
    # the shape and the background: from sRGB
    _, _, shape, bg = regions(res)
    # (in the frame mode, they go through the working profile at 8 bits)
    atol = 0 if mode == 'shader' else 2
    np.testing.assert_allclose(shape, expected_color(FILL, profile, proof),
                               atol=atol)
    np.testing.assert_allclose(bg, expected_color(BG, profile, proof),
                               atol=atol)


def test_unconverted(device, working, monkeypatch):
    # nothing is converted without an output (or working) profile
    _, plain = render('mono', None)
    _, _, shape, bg = regions(plain)
    np.testing.assert_array_equal(shape, [255, 255, 0])
    np.testing.assert_array_equal(bg, np.rint(np.array(BG) * 255))
    monkeypatch.setattr(rgb_cms, 'working_profile', None)
    v, res = render('mono', 'DisplayP3')
    assert v.renderer._icc_mode is None
    np.testing.assert_array_equal(res, plain)


def test_profile_change(device, working):
    # the conversion follows the settings
    v, plain = render('mono', None)
    for profile, proof in (('DisplayP3', None), ('sRGB', None),
                           ('DisplayP3', 'sRGB'), (None, None)):
        v, res = render('mono', profile, proof, viewer=v)
        _, exp = render('mono', profile, proof)
        np.testing.assert_array_equal(res, exp)
    np.testing.assert_array_equal(res, plain)
