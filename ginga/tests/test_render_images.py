"""Tests of drawing images on a canvas with the standard (CPU) renderer.

Images are drawn at a scale of 1 onto a viewer showing a main image of the
same size as the window, so that each image's pixels can be compared with
the values expected from its data, colors and alpha.
"""
import logging

import numpy as np
import pytest

from ginga import AutoCuts, RGBMap, trcalc
from ginga.AstroImage import AstroImage
from ginga.RGBImage import RGBImage
from ginga.canvas.CanvasObject import get_canvas_types
from ginga.pilw.ImageViewPil import CanvasView

get_canvas_types()
logger = logging.getLogger('test_render_images')

WD, HT = 120, 90
# where the test images are placed, and their size
X, Y = 20, 15
IMG_WD, IMG_HT = 50, 40


def make_viewer(bg_value=500.0):
    """A viewer with a gray main image (or a gradient, if `bg_value` is
    None) filling the window."""
    v = CanvasView(logger=logger)
    v.configure(WD, HT)
    v.enable_autozoom('off')
    v.enable_autocuts('off')
    main = AstroImage(logger=logger)
    if bg_value is None:
        yy, xx = np.indices((HT, WD))
        data = (xx * 1000.0 / WD).astype(np.float32)
    else:
        data = np.full((HT, WD), bg_value, dtype=np.float32)
    main.set_data(data)
    v.set_image(main)
    v.cut_levels(0, 1000)
    v.scale_to(1.0, 1.0)
    return v


def render(v):
    v.redraw_now(whence=0)
    return v.renderer.get_surface_as_array('RGBA').astype(float)


def image_area(arr, x=X, y=Y, wd=IMG_WD, ht=IMG_HT):
    """The part of the window where an image placed at (x, y) is drawn,
    in the order of the image's data (row 0 at the bottom)."""
    return np.flipud(arr[HT - y - ht:HT - y, x:x + wd])


def blend(fg, bg, alpha):
    alpha = np.asarray(alpha, dtype=float)
    if alpha.ndim == 2:
        alpha = alpha[..., np.newaxis]
    return alpha * fg + (1.0 - alpha) * bg


def rgb_image(rgb, alpha=None, order='RGBA', dtype=np.uint8):
    """An RGBImage of size IMG_HT x IMG_WD with the colors `rgb`, a
    (IMG_HT, IMG_WD, 3) array (or a single color) of values in 0..1,
    and the given alpha (in 0..1; a scalar or an array)."""
    mx = np.iinfo(dtype).max
    rgb = np.broadcast_to(np.asarray(rgb, dtype=float),
                          (IMG_HT, IMG_WD, 3))
    arr = np.zeros((IMG_HT, IMG_WD, len(order)), dtype=dtype)
    for i, ch in enumerate('RGB'):
        arr[..., order.index(ch)] = np.round(rgb[..., i] * mx)
    if 'A' in order:
        a = 1.0 if alpha is None else alpha
        arr[..., order.index('A')] = np.round(
            np.broadcast_to(a, (IMG_HT, IMG_WD)) * mx)
    return RGBImage(data_np=arr, order=order, logger=logger)


def random_rgb(seed=0):
    # (not multiples of 1/255, whose 16-bit values would wrap to the
    # right 8-bit ones)
    rng = np.random.default_rng(seed)
    return rng.random((IMG_HT, IMG_WD, 3))


def gradient_alpha():
    return np.broadcast_to(np.linspace(0.0, 1.0, IMG_WD), (IMG_HT, IMG_WD))


class TestImage:
    """Plain (RGB) images, i.e. the 'image' canvas type."""

    def check(self, img, rgb, alpha=1.0, obj_alpha=1.0, atol=2.0):
        v = make_viewer()
        bg = image_area(render(v))[..., :3]
        canvas = v.get_canvas()
        canvas.add(canvas.get_draw_class('image')(X, Y, img,
                                                  alpha=obj_alpha))
        res = render(v)
        # 8-bit result of the colors of the image
        fg = np.round(np.broadcast_to(rgb, (IMG_HT, IMG_WD, 3)) * 255)
        expected = blend(fg, bg, np.asarray(alpha) * obj_alpha)
        np.testing.assert_allclose(image_area(res)[..., :3], expected,
                                   atol=atol)
        # the output stays opaque
        assert np.all(res[..., 3] == 255)
        # nothing is drawn outside the image
        outside = res.copy()
        outside[HT - Y - IMG_HT:HT - Y, X:X + IMG_WD] = 0
        mask = np.ones((HT, WD), dtype=bool)
        mask[HT - Y - IMG_HT:HT - Y, X:X + IMG_WD] = False
        np.testing.assert_array_equal(outside[mask],
                                      render(make_viewer())[mask])

    @pytest.mark.parametrize('order', ['RGBA', 'BGRA', 'ARGB', 'ABGR'])
    @pytest.mark.parametrize('alpha', [1.0, 0.5, 0.0])
    def test_uniform_alpha(self, order, alpha):
        rgb = random_rgb()
        self.check(rgb_image(rgb, alpha=alpha, order=order), rgb, alpha=alpha)

    @pytest.mark.parametrize('order', ['RGBA', 'BGRA', 'ARGB'])
    def test_alpha_per_pixel(self, order):
        rgb = random_rgb()
        alpha = gradient_alpha()
        self.check(rgb_image(rgb, alpha=alpha, order=order), rgb,
                   alpha=np.round(alpha * 255) / 255)

    @pytest.mark.parametrize('order', ['RGB', 'BGR'])
    def test_no_alpha(self, order):
        rgb = random_rgb()
        self.check(rgb_image(rgb, order=order), rgb)

    @pytest.mark.parametrize('order', ['RGBA', 'RGB'])
    @pytest.mark.parametrize('obj_alpha', [0.75, 0.25, 0.0])
    def test_object_alpha(self, order, obj_alpha):
        rgb = random_rgb()
        self.check(rgb_image(rgb, order=order), rgb, obj_alpha=obj_alpha)

    def test_object_and_pixel_alpha(self):
        rgb = random_rgb()
        alpha = gradient_alpha()
        self.check(rgb_image(rgb, alpha=alpha), rgb,
                   alpha=np.round(alpha * 255) / 255, obj_alpha=0.5)

    @pytest.mark.parametrize('order', ['RGBA', 'BGRA', 'RGB'])
    @pytest.mark.parametrize('alpha', [1.0, 0.5])
    def test_16bit(self, order, alpha):
        rgb = random_rgb()
        img = rgb_image(rgb, alpha=alpha, order=order, dtype=np.uint16)
        self.check(img, rgb, alpha=alpha if 'A' in order else 1.0)

    def test_16bit_gradient_alpha(self):
        rgb = random_rgb()
        alpha = gradient_alpha()
        # the alpha is applied as the 8-bit value it is converted to
        alpha8 = np.floor(np.round(alpha * 65535) / 65535 * 255) / 255
        self.check(rgb_image(rgb, alpha=alpha, dtype=np.uint16), rgb,
                   alpha=alpha8)

    def test_redraw_does_not_reapply_alpha(self):
        # a redraw that only merges the image again (e.g. after a change
        # of an object on top of it) must give the same result
        rgb = random_rgb()
        v = make_viewer()
        canvas = v.get_canvas()
        canvas.add(canvas.get_draw_class('image')(
            X, Y, rgb_image(rgb, alpha=0.5), alpha=0.5))
        first = render(v)
        for _ in range(3):
            v.redraw_now(whence=2.1)
        v.redraw_now(whence=0.5)
        res = v.renderer.get_surface_as_array('RGBA').astype(float)
        np.testing.assert_array_equal(res, first)


class TestMonoImage:
    """Monochrome images (with or without alpha), drawn as gray."""

    def gray(self):
        return np.random.default_rng(3).random((IMG_HT, IMG_WD))

    def check_image(self, img, gray, alpha=1.0, atol=1.0):
        # as an 'image' canvas object
        v = make_viewer()
        bg = image_area(render(v))[..., :3]
        canvas = v.get_canvas()
        canvas.add(canvas.get_draw_class('image')(X, Y, img))
        res = image_area(render(v))[..., :3]
        fg = np.repeat(np.round(gray * 255)[..., np.newaxis], 3, axis=2)
        np.testing.assert_allclose(res, blend(fg, bg, alpha), atol=atol)

    @pytest.mark.parametrize('dtype', [np.uint8, np.uint16])
    def test_gray(self, dtype):
        gray = self.gray()
        mx = np.iinfo(dtype).max
        data = np.round(gray * mx).astype(dtype)
        self.check_image(RGBImage(data_np=data, logger=logger), gray)

    @pytest.mark.parametrize('dtype', [np.uint8, np.uint16])
    def test_gray_alpha(self, dtype):
        gray = self.gray()
        alpha = gradient_alpha()
        mx = np.iinfo(dtype).max
        data = np.round(np.dstack([gray, alpha]) * mx).astype(dtype)
        img = RGBImage(data_np=data, logger=logger)
        assert img.get_order() == 'MA'
        self.check_image(img, gray, alpha=np.floor(alpha * 255) / 255,
                         atol=2.0)

    def test_float(self):
        # floating point values are taken as 0.0-1.0
        gray = self.gray()
        data = gray.astype(np.float32)
        data[0, :3] = [-1.0, 2.0, np.nan]
        expected = np.clip(np.nan_to_num(data, nan=0.0), 0.0, 1.0)
        self.check_image(RGBImage(data_np=data, logger=logger), expected)

    def test_bool(self):
        data = self.gray() > 0.5
        self.check_image(RGBImage(data_np=data, logger=logger),
                         data.astype(float))

    def test_gray_alpha_as_main_image(self):
        # an 'MA' RGBImage shown as the viewer's image is colored like a
        # monochrome image, with its alpha
        gray = self.gray()
        alpha = gradient_alpha()
        data = np.round(np.dstack([gray, alpha]) * 255).astype(np.uint8)
        v = CanvasView(logger=logger)
        v.configure(IMG_WD, IMG_HT)
        v.enable_autozoom('off')
        v.enable_autocuts('off')
        v.enable_auto_orient(False)
        v.set_bg(0, 0, 0)
        v.set_image(RGBImage(data_np=data, logger=logger))
        v.cut_levels(0, 255)
        v.scale_to(1.0, 1.0)
        v.redraw_now(whence=0)
        res = np.flipud(v.renderer.get_surface_as_array('RGB')).astype(float)
        fg = np.repeat(data[..., :1].astype(float), 3, axis=2)
        # (the gray color map and the blend each round a little)
        np.testing.assert_allclose(res, blend(fg, 0.0, data[..., 1] / 255),
                                   atol=3.0)


def test_background_color_change():
    # a change of the background color is drawn without a resize
    v = CanvasView(logger=logger)
    v.configure(WD, HT)
    for color in ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0)):
        v.set_bg(*color)
        v.redraw_now(whence=0)
        res = v.renderer.get_surface_as_array('RGB')
        np.testing.assert_array_equal(res[0, 0], np.array(color) * 255)


class TestNormImage:
    """Images colored by an RGBMapper, i.e. the 'normimage' canvas type."""

    def data(self):
        yy, xx = np.indices((IMG_HT, IMG_WD))
        data = (xx * 20.0 + yy * 7.0).astype(np.float32)
        data[3:6, 4:9] = -100.0     # below the cut levels
        data[10:12, 30:40] = 5000.0  # above the cut levels
        return data

    def expected_rgb(self, rgbmap, data, cuts):
        # what the color mapping should give, by the general path of
        # the RGBMapper
        autocuts = AutoCuts.Minmax(logger)
        idx = autocuts.cut_levels(data, cuts[0], cuts[1], vmin=0,
                                  vmax=rgbmap.get_hash_size() - 1)
        rgb = rgbmap._get_rgb_array(idx.astype(np.uint32), order='RGB')
        return trcalc.array_convert(rgb, np.dtype(np.uint8)).astype(float)

    def check(self, rgbmap, obj_alpha=1.0, cuts=(0.0, 1500.0), atol=0.0):
        data = self.data()
        v = make_viewer(bg_value=None)
        bg = image_area(render(v))[..., :3]
        canvas = v.get_canvas()
        img = AstroImage(logger=logger)
        img.set_data(data)
        canvas.add(canvas.get_draw_class('normimage')(
            X, Y, img, rgbmap=rgbmap, cuts=cuts, alpha=obj_alpha,
            autocuts=AutoCuts.Minmax(logger)))
        res = image_area(render(v))[..., :3]
        fg = self.expected_rgb(rgbmap, data, cuts)
        # the data is mapped onto a range of colors
        assert len(np.unique(fg.reshape(-1, 3), axis=0)) > 20
        expected = blend(fg, bg, obj_alpha)
        np.testing.assert_allclose(res, expected, atol=atol)

    @pytest.mark.parametrize('cmap', ['gray', 'heat', 'rainbow3'])
    @pytest.mark.parametrize('dist', ['linear', 'log', 'sqrt', 'asinh',
                                      'histeq'])
    @pytest.mark.parametrize('color_depth', [8, 12, 16])
    def test_color_mapping(self, cmap, dist, color_depth):
        rgbmap = RGBMap.RGBMapper(logger, color_depth=color_depth)
        rgbmap.set_color_map(cmap)
        rgbmap.set_color_algorithm(dist)
        rgbmap.get_settings().set(contrast=0.6, brightness=0.45)
        self.check(rgbmap)

    def test_shifted_inverted_rotated(self):
        rgbmap = RGBMap.RGBMapper(logger, color_depth=12)
        rgbmap.set_color_map('rainbow3')
        rgbmap.set_intensity_map('neg')
        rgbmap.get_settings().set(contrast=0.8, brightness=0.3,
                                  color_map_rot_pct=0.25,
                                  color_map_invert=True)
        self.check(rgbmap)

    @pytest.mark.parametrize('obj_alpha', [0.5, 0.0])
    def test_object_alpha(self, obj_alpha):
        rgbmap = RGBMap.RGBMapper(logger)
        rgbmap.set_color_map('heat')
        # the alpha is applied as an 8-bit value
        self.check(rgbmap, obj_alpha=obj_alpha, atol=1.0)

    @pytest.mark.parametrize('color_depth', [16])
    def test_16bpp(self, color_depth):
        rgbmap = RGBMap.RGBMapper(logger, bpp=16, color_depth=color_depth)
        rgbmap.set_color_map('rainbow3')
        rgbmap.set_color_algorithm('log')
        self.check(rgbmap)

    def test_16bpp_matches_8bpp(self):
        # the same colors, give or take the rounding at 16 bits
        res = []
        for bpp in (8, 16):
            rgbmap = RGBMap.RGBMapper(logger, bpp=bpp, color_depth=16)
            rgbmap.set_color_map('heat')
            v = make_viewer()
            canvas = v.get_canvas()
            img = AstroImage(logger=logger)
            img.set_data(self.data())
            canvas.add(canvas.get_draw_class('normimage')(
                X, Y, img, rgbmap=rgbmap, cuts=(0.0, 1500.0)))
            res.append(image_area(render(v)))
        np.testing.assert_allclose(res[0], res[1], atol=1.0)

    def test_stacked_images(self):
        # a normimage under a translucent image and an opaque one
        v = make_viewer()
        canvas = v.get_canvas()
        rgbmap = RGBMap.RGBMapper(logger)
        rgbmap.set_color_map('heat')
        data = self.data()
        img = AstroImage(logger=logger)
        img.set_data(data)
        canvas.add(canvas.get_draw_class('normimage')(
            X, Y, img, rgbmap=rgbmap, cuts=(0.0, 1500.0),
            autocuts=AutoCuts.Minmax(logger)))
        rgb = random_rgb()
        Image = canvas.get_draw_class('image')
        canvas.add(Image(X, Y, rgb_image(rgb, alpha=0.5)))
        canvas.add(Image(X + IMG_WD // 2, Y, rgb_image(rgb, order='RGB')))
        res = image_area(render(v))[..., :3]
        under = self.expected_rgb(rgbmap, data, (0.0, 1500.0))
        expected = blend(np.round(rgb * 255), under, 128 / 255)
        half = IMG_WD // 2
        expected[:, half:] = np.round(rgb[:, :IMG_WD - half] * 255)
        np.testing.assert_allclose(res, expected, atol=1.0)
