"""Tests of loading RGB (and gray) image files with ginga.util.io.io_rgb.

Images are written in each of the common Pillow modes, loaded both ways
(``RGBImage.load_file()`` and ``open_file()``/``load_idx()``), and checked
for the channel order, type and values of their data, and that they are
drawn with the expected colors.
"""
import logging
import os

import numpy as np
import pytest
from PIL import Image

from ginga.AstroImage import AstroImage
from ginga.RGBImage import RGBImage
from ginga.canvas.CanvasObject import get_canvas_types
from ginga.pilw.ImageViewPil import CanvasView
from ginga.util import rgb_cms
from ginga.util.io import io_rgb

get_canvas_types()
logger = logging.getLogger('test_io_rgb')

HT, WD = 40, 60
yy, xx = np.indices((HT, WD))
RGB = np.dstack([xx * 255 // (WD - 1), yy * 255 // (HT - 1),
                 np.full((HT, WD), 64)]).astype(np.uint8)
GRAY = np.asarray(Image.fromarray(RGB).convert('L'))
ALPHA = (xx * 255 // (WD - 1)).astype(np.uint8)


def _images():
    """name -> (Pillow image, expected order, expected data)"""
    rgb_pil = Image.fromarray(RGB)
    gray_pil = Image.fromarray(GRAY)
    rgba = np.dstack([RGB, ALPHA])
    gray16 = GRAY.astype(np.uint16) * 257
    bilevel = GRAY > 127
    palette = rgb_pil.convert('P', palette=Image.Palette.ADAPTIVE, colors=256)
    return {
        'RGB.png': (rgb_pil, 'RGB', RGB),
        'RGBA.png': (Image.fromarray(rgba), 'RGBA', rgba),
        'L.png': (gray_pil, 'M', GRAY),
        'LA.png': (Image.merge('LA', (gray_pil, Image.fromarray(ALPHA))),
                   'MA', np.dstack([GRAY, ALPHA])),
        'I16.png': (Image.fromarray(gray16), 'M', gray16),
        'I.tif': (Image.fromarray(gray16.astype(np.int32)), 'M', gray16),
        'F.tif': (Image.fromarray(GRAY.astype(np.float32) / 255), 'M',
                  GRAY.astype(np.float32) / 255),
        '1.png': (Image.fromarray(bilevel), 'M',
                  np.where(bilevel, 255, 0).astype(np.uint8)),
        'P.png': (palette, 'RGB', np.asarray(palette.convert('RGB'))),
        'PT.png': (_with_transparency(palette), 'RGBA',
                   np.asarray(_with_transparency(palette).convert('RGBA'))),
        'CMYK.tif': (rgb_pil.convert('CMYK'), 'RGB',
                     np.asarray(rgb_pil.convert('CMYK').convert('RGB'))),
        'YCbCr.tif': (rgb_pil.convert('YCbCr'), 'RGB',
                      np.asarray(rgb_pil.convert('YCbCr').convert('RGB'))),
    }


def _with_transparency(palette):
    img = palette.copy()
    # make the color of the first pixel transparent
    img.info['transparency'] = img.getpixel((0, 0))
    return img


IMAGES = _images()


@pytest.fixture(scope='module')
def image_dir(tmp_path_factory):
    path = tmp_path_factory.mktemp('rgb')
    for name, (img, _, _) in IMAGES.items():
        kwargs = {}
        if 'transparency' in img.info:
            kwargs['transparency'] = img.info['transparency']
        img.save(os.path.join(path, name), **kwargs)
    return path


def load(path, how):
    if how == 'load_file':
        img = RGBImage(logger=logger)
        img.load_file(path)
        return img
    if how == 'opencv':
        if not io_rgb.have_opencv:
            pytest.skip("needs OpenCv")
        opener = io_rgb.OpenCvFileHandler(logger)
    else:
        opener = io_rgb.PillowFileHandler(logger)
    opener.open_file(path)
    return opener.load_idx(0)


def expected_image(name, how):
    _, order, expected = IMAGES[name]
    if how == 'opencv' and order == 'MA':
        # OpenCv gives gray with alpha as BGRA
        order = 'RGBA'
        expected = expected[..., [0, 0, 0, 1]]
    elif how == 'opencv' and name == 'CMYK.tif':
        # and a CMYK TIFF as BGRA, with an opaque alpha
        order = 'RGBA'
        expected = np.dstack([expected, np.full(expected.shape[:2], 255,
                                                dtype=expected.dtype)])
    return order, expected


@pytest.mark.parametrize('how', ['load_file', 'load_idx', 'opencv'])
@pytest.mark.parametrize('name', list(IMAGES))
def test_load(image_dir, name, how):
    order, expected = expected_image(name, how)
    img = load(os.path.join(image_dir, name), how)
    data = img.get_data()
    assert img.get_order() == order
    assert img.has_alpha() == ('A' in order) == img.hasAlpha
    assert data.dtype == expected.dtype
    assert data.shape == expected.shape
    np.testing.assert_allclose(data.astype(float), expected.astype(float),
                               atol=1)


def _draw(img, as_canvas_image):
    v = CanvasView(logger=logger)
    v.configure(WD, HT)
    v.enable_autozoom('off')
    v.enable_autocuts('off')
    v.set_bg(0, 0, 0)
    data = img.get_data()
    if as_canvas_image:
        main = AstroImage(logger=logger)
        main.set_data(np.zeros((HT, WD), dtype=np.float32))
        v.set_image(main)
        canvas = v.get_canvas()
        canvas.add(canvas.get_draw_class('image')(0, 0, img))
        v.set_pan(WD / 2 - 0.5, HT / 2 - 0.5)
    else:
        v.set_image(img)
        # the cut levels must span the range of the data type
        hi = (1.0 if data.dtype.kind == 'f' else np.iinfo(data.dtype).max)
        v.cut_levels(0, hi)
    v.scale_to(1.0, 1.0)
    v.redraw_now(whence=0)
    res = v.renderer.get_surface_as_array('RGB').astype(float)
    if as_canvas_image:
        # data row 0 is at the bottom (the viewer orients its own image,
        # an RGB image, with row 0 at the top: see 'auto_orient')
        res = np.flipud(res)
    return res


@pytest.mark.parametrize('how', ['load_idx', 'opencv'])
@pytest.mark.parametrize('as_canvas_image', [False, True])
@pytest.mark.parametrize('name', list(IMAGES))
def test_draw(image_dir, name, as_canvas_image, how):
    order, expected = expected_image(name, how)
    img = load(os.path.join(image_dir, name), how)
    res = _draw(img, as_canvas_image)

    # expected colors, 8-bit, over a black background
    exp = expected.astype(float)
    if expected.dtype == np.uint16:
        exp = exp / 257
    elif expected.dtype.kind == 'f':
        exp = exp * 255
    if exp.ndim == 2:
        exp = np.dstack([exp, exp, exp])
    elif exp.shape[2] == 2:
        exp = np.dstack([exp[..., 0]] * 3 + [exp[..., 1]])
    if exp.shape[2] == 4:
        exp = exp[..., :3] * exp[..., 3:] / 255
    np.testing.assert_allclose(res, exp, atol=3)


def test_cmyk_with_profile(tmp_path):
    # a CMYK image with an embedded profile is converted to sRGB with
    # that profile
    prof_path = '/usr/share/color/icc/colord/FOGRA39L_coated.icc'
    if not (rgb_cms.have_cms and os.path.exists(prof_path)):
        pytest.skip("needs PIL.ImageCms and a CMYK color profile")
    from PIL import ImageCms
    cmyk = ImageCms.profileToProfile(Image.fromarray(RGB),
                                     ImageCms.createProfile('sRGB'),
                                     prof_path, outputMode='CMYK')
    path = os.path.join(tmp_path, 'cmyk.jpg')
    with open(prof_path, 'rb') as in_f:
        cmyk.save(path, icc_profile=in_f.read(), quality=98)

    img = load(path, 'load_idx')
    assert img.get_order() == 'RGB'
    # the profile no longer applies to the (sRGB) data
    assert 'icc_profile' not in img.get_header()
    with_profile = np.abs(img.get_data().astype(int) - RGB).mean()
    plain = np.abs(np.asarray(Image.open(path).convert('RGB')).astype(int) -
                   RGB).mean()
    assert with_profile < 15 and with_profile < plain


@pytest.mark.parametrize('shape,order', [((HT, WD), 'M'),
                                         ((HT, WD, 1), 'M'),
                                         ((HT, WD, 2), 'MA'),
                                         ((HT, WD, 3), 'RGB'),
                                         ((HT, WD, 4), 'RGBA')])
def test_opencv_reorder(shape, order):
    # OpenCv gives BGR[A] data
    rng = np.random.default_rng(1)
    data = rng.integers(0, 255, shape, endpoint=True).astype(np.uint8)
    opener = io_rgb.OpenCvFileHandler(logger)
    metadata = {}
    res = opener._reorder_array(data, metadata=metadata)
    assert metadata['order'] == order
    if order in ('RGB', 'RGBA'):
        expected = data[..., [2, 1, 0] + ([3] if order == 'RGBA' else [])]
    else:
        expected = data.reshape(shape[:2]) if order == 'M' else data
    if rgb_cms.ColorManager(logger).can_profile():
        # (the image may be converted to the working profile)
        np.testing.assert_allclose(res.astype(int), expected.astype(int),
                                   atol=8)
    else:
        np.testing.assert_array_equal(res, expected)
