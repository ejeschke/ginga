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
from PIL import Image, ImageOps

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


RGB16 = RGB.astype(np.uint16) * 257


@pytest.fixture(scope='module')
def deep_dir(tmp_path_factory):
    """16-bit RGB and RGBA images (which Pillow reads as 8-bit), as PNG,
    TIFF and PPM files, and 8-bit and 16-bit gray ones. (The 16-bit TIFF
    and PPM files are written by OpenCv, so only if it is installed.)"""
    path = tmp_path_factory.mktemp('rgb16')
    io_rgb.write_png(os.path.join(path, 'RGB16.png'), RGB16)
    if io_rgb.have_opencv:
        import cv2
        for name in ('RGB16.tif', 'RGB16.ppm'):
            cv2.imwrite(os.path.join(path, name), RGB16[..., ::-1])
    rgba16 = np.dstack([RGB16, ALPHA.astype(np.uint16) * 257])
    io_rgb.write_png(os.path.join(path, 'RGBA16.png'), rgba16)
    Image.fromarray(RGB).save(os.path.join(path, 'RGB8.png'))
    Image.fromarray(RGB).save(os.path.join(path, 'RGB8.tif'))
    Image.fromarray(GRAY.astype(np.uint16) * 257).save(
        os.path.join(path, 'I16.png'))
    return path


def test_pillow_reduces_depth(deep_dir):
    names = ['RGB16.png', 'RGBA16.png']
    if io_rgb.have_opencv:
        names += ['RGB16.tif', 'RGB16.ppm']
    for name in names:
        assert io_rgb.file_reduces_depth(os.path.join(deep_dir, name)), name
    for name in ('RGB8.png', 'RGB8.tif', 'I16.png'):
        assert not io_rgb.file_reduces_depth(os.path.join(deep_dir, name))


@pytest.mark.skipif(not io_rgb.have_opencv, reason="needs OpenCv")
@pytest.mark.parametrize('how', ['load_file', 'load_idx'])
@pytest.mark.parametrize('name', ['RGB16.png', 'RGB16.tif', 'RGB16.ppm',
                                  'RGBA16.png'])
def test_pillow_hands_16bit_to_opencv(deep_dir, name, how, monkeypatch):
    # the Pillow opener reads a 16-bit RGB image at 16 bits with OpenCv
    monkeypatch.setattr(rgb_cms, 'working_profile', None)
    img = load(os.path.join(deep_dir, name), how)
    data = img.get_data()
    assert data.dtype == np.uint16
    np.testing.assert_array_equal(data[..., :3], RGB16)
    assert img.get_order() == ('RGBA' if name == 'RGBA16.png' else 'RGB')


def test_pillow_16bit_without_opencv(deep_dir, monkeypatch):
    # without OpenCv, Pillow reads it as 8-bit (as before)
    monkeypatch.setattr(io_rgb, 'have_opencv', False)
    monkeypatch.setattr(rgb_cms, 'working_profile', None)
    img = load(os.path.join(deep_dir, 'RGB16.png'), 'load_idx')
    assert img.get_data().dtype == np.uint8
    np.testing.assert_allclose(img.get_data(), RGB, atol=1)


@pytest.mark.skipif(not io_rgb.have_opencv, reason="needs OpenCv")
def test_filter_openers(deep_dir, monkeypatch):
    # only OpenCv is offered for a 16-bit RGB file; an 8-bit (or 16-bit
    # gray) file can still be opened by either (the reference viewer asks
    # which)
    from ginga.util import loader
    openers = loader.get_openers('image/png')
    names = {bnch.opener.name for bnch in openers}
    assert {'Pillow', 'OpenCv'} <= names

    def offered(name):
        return {bnch.opener.name for bnch in loader.filter_openers(
            openers, os.path.join(deep_dir, name))}

    assert 'Pillow' not in offered('RGB16.png')
    assert 'OpenCv' in offered('RGB16.png')
    assert offered('RGB8.png') == names
    assert offered('I16.png') == names
    # (an opener isn't removed if it would leave none)
    pillow = [bnch for bnch in openers if bnch.opener.name == 'Pillow']
    assert loader.filter_openers(pillow, os.path.join(deep_dir, 'RGB16.png')) == pillow
    # without OpenCv, Pillow is offered
    monkeypatch.setattr(io_rgb, 'have_opencv', False)
    assert offered('RGB16.png') == names


@pytest.mark.parametrize('how', ['pillow', 'opencv'])
@pytest.mark.parametrize('orient', range(1, 9))
def test_auto_orient(tmp_path, how, orient):
    # an image with an EXIF orientation is shown upright
    if how == 'opencv' and not io_rgb.have_opencv:
        pytest.skip("needs OpenCv")
    exif = Image.Exif()
    exif[0x0112] = orient
    path = str(tmp_path / 'orient.png')
    Image.fromarray(RGB).save(path, exif=exif)
    with Image.open(path) as image_pil:
        exp = np.asarray(ImageOps.exif_transpose(image_pil).convert('RGB'))

    cls = dict(pillow=io_rgb.PillowFileHandler,
               opencv=io_rgb.OpenCvFileHandler)[how]
    img = cls(logger).load_file(path)
    # (the data is not rotated by the loader)
    np.testing.assert_array_equal(img.get_data(), RGB)

    v = CanvasView(logger=logger)
    v.configure(200, 150)
    v.set_bg(0.0, 0.0, 0.0)
    v.enable_autozoom('off')
    v.enable_autocuts('off')
    v.enable_auto_orient(True)
    v.set_image(img)
    v.cut_levels(0, 255)
    v.scale_to(1, 1)
    v.redraw_now(whence=0)
    arr = v.renderer.get_surface_as_array('RGB')
    ys, xs = np.nonzero(np.any(arr != 0, axis=2))
    res = arr[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    # (within a level, from the drawing)
    np.testing.assert_allclose(res.astype(int), exp, atol=1)


def test_header_same(tmp_path):
    # both loaders give the same metadata (with Pillow)
    if not io_rgb.have_opencv:
        pytest.skip("needs OpenCv")
    exif = Image.Exif()
    exif[0x0112] = 6                       # Orientation
    exif[0x010f] = 'Ginga'                 # Make
    exif.get_ifd(0x8769)[0xa001] = 1       # ColorSpace: sRGB
    path = str(tmp_path / 'exif.jpg')
    Image.fromarray(RGB).save(path, exif=exif)
    hdrs = [cls(logger).load_file(path).get_header()
            for cls in (io_rgb.PillowFileHandler, io_rgb.OpenCvFileHandler)]
    assert dict(hdrs[0]) == dict(hdrs[1])
    assert hdrs[1]['Orientation'] == 6
    assert hdrs[1]['Make'] == 'Ginga'
    assert hdrs[1]['ColorSpace'] == 1


class TestAVM:
    """Images with a WCS in their AVM (Astronomy Visualization Metadata)
    are loaded as an AstroImage with that WCS."""

    def _wcs(self, shape):
        from astropy.wcs import WCS
        ht, wd = shape
        w = WCS(naxis=2)
        w.wcs.ctype = ['RA---TAN', 'DEC--TAN']
        w.wcs.crval = [150.0, 2.0]
        w.wcs.crpix = [wd / 2 + 0.5, ht / 4 + 0.5]
        w.wcs.cdelt = [-0.001 * 60 / wd, 0.001 * 60 / wd]
        w.wcs.radesys = 'ICRS'
        w.wcs.equinox = 2000.0
        return w

    def _write(self, path, data, wcs_shape=None):
        """Write `data` (FITS order: the first row at the bottom) to an
        image file, with the AVM of a WCS (of an image of `wcs_shape`)."""
        pyavm = pytest.importorskip('pyavm')
        if wcs_shape is None:
            wcs_shape = data.shape[:2]
        w = self._wcs(wcs_shape)
        base = path + '.base' + os.path.splitext(path)[1]
        Image.fromarray(data[::-1]).save(base, quality=100)
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            avm = pyavm.AVM.from_wcs(w, shape=wcs_shape)
        avm.Subject.Name = ['M 42']
        avm.Facility = ['HST', 'Spitzer', 'HST']
        avm.embed(base, path)
        return w

    @pytest.mark.parametrize('ext', ['png', 'jpg'])
    @pytest.mark.parametrize('how', ['pillow', 'opencv'])
    def test_wcs(self, tmp_path, ext, how):
        from ginga.util import loader
        data = np.zeros((HT, WD, 3), np.uint8)
        data[5, 12] = 255
        path = str(tmp_path / ('avm.' + ext))
        w = self._write(path, data)
        img = load(path, how)
        assert isinstance(img, AstroImage)
        # (the data is in the FITS order)
        assert np.unravel_index(np.argmax(img.get_data()[..., 0]),
                                (HT, WD)) == (5, 12)
        ra, dec = img.pixtoradec(12, 5)
        np.testing.assert_allclose((ra, dec), w.all_pix2world([[12, 5]], 0)[0],
                                   rtol=1e-12)
        hdr = img.get_header()
        assert hdr['OBJECT'] == 'M 42'
        # (without repeats)
        assert hdr['TELESCOP'] == 'HST, Spitzer'
        # (and by the loader)
        img2 = loader.load_data(path, logger=logger)
        assert isinstance(img2, AstroImage)

    def test_rescaled(self, tmp_path):
        # the WCS is of an image twice the size
        data = np.zeros((HT, WD, 3), np.uint8)
        path = str(tmp_path / 'avm.png')
        w = self._write(path, data, wcs_shape=(HT * 2, WD * 2))
        img = load(path, 'pillow')
        # pixel (x, y) is pixel (2x + 0.5, 2y + 0.5) of the larger image
        np.testing.assert_allclose(img.pixtoradec(12, 5),
                                   w.all_pix2world([[24.5, 10.5]], 0)[0],
                                   rtol=1e-12)
        # (also with a CD matrix)
        w.wcs.cd = np.diag(w.wcs.cdelt) @ np.array([[0.8, -0.6], [0.6, 0.8]])
        import warnings
        pyavm = pytest.importorskip('pyavm')
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            avm = pyavm.AVM.from_wcs(w, shape=(HT * 2, WD * 2))
            avm.Spatial.Scale = None
            avm.Spatial.Rotation = None
            avm.Spatial.CDMatrix = w.wcs.cd.flatten().tolist()
        avm.embed(path + '.base.png', str(tmp_path / 'cd.png'))
        img = load(str(tmp_path / 'cd.png'), 'pillow')
        np.testing.assert_allclose(img.pixtoradec(12, 5),
                                   w.all_pix2world([[24.5, 10.5]], 0)[0],
                                   rtol=1e-12)

    @pytest.mark.parametrize('orient', [1, 6])
    def test_orientation(self, tmp_path, orient, caplog):
        # the EXIF orientation is not used: the WCS is of the pixels as
        # stored (a warning, unless it is the default)
        path = str(tmp_path / 'avm.png')
        exif = Image.Exif()
        exif[0x0112] = orient
        self._write(path, RGB[::-1])
        with Image.open(path) as image_pil:
            image_pil.load()
            info = dict(image_pil.info)
        Image.fromarray(RGB).save(path, exif=exif, pnginfo=_xmp_info(info))
        with caplog.at_level(logging.WARNING, logger=logger.name):
            img = load(path, 'pillow')
        assert isinstance(img, AstroImage)
        assert 'Orientation' not in img.get_header()
        assert ('EXIF orientation' in caplog.text) == (orient != 1)
        res = _draw(img, False)
        exp = _draw(RGBImage(data_np=RGB, logger=logger), False)
        np.testing.assert_array_equal(res, exp)

    def test_drawn(self, tmp_path):
        # it is drawn as the RGB image would be
        path = str(tmp_path / 'avm.png')
        self._write(path, RGB[::-1])
        img = load(path, 'pillow')
        assert isinstance(img, AstroImage)
        res = _draw(img, False)
        exp = _draw(RGBImage(data_np=RGB, logger=logger), False)
        np.testing.assert_array_equal(res, exp)

    def test_without(self, tmp_path, monkeypatch):
        # without AVM, or pyavm, an RGBImage
        path = str(tmp_path / 'avm.png')
        self._write(path, RGB)
        monkeypatch.setattr(io_rgb, 'have_avm', False)
        assert isinstance(load(path, 'pillow'), RGBImage)
        monkeypatch.undo()
        Image.fromarray(RGB).save(str(tmp_path / 'plain.png'))
        assert isinstance(load(str(tmp_path / 'plain.png'), 'pillow'),
                          RGBImage)


def _xmp_info(info):
    # (a PNG chunk with the XMP packet of `info`)
    from PIL import PngImagePlugin
    pnginfo = PngImagePlugin.PngInfo()
    xmp = info['xmp']
    pnginfo.add_itxt('XML:com.adobe.xmp',
                     xmp.decode('utf-8') if isinstance(xmp, bytes) else xmp)
    return pnginfo


def test_fits_header():
    # the WCS is made of the items of a header that can be FITS cards
    from ginga.util.wcsmod import common
    from ginga.AstroImage import AstroHeader
    hdr = AstroHeader()
    for kwd, val in dict(CTYPE1='RA---TAN', CRVAL1=150.0, NAXIS=2,
                         icc_profile=b'\x00\x01', ExifImageWidth=60,
                         Make='Ginga').items():
        hdr[kwd] = val
    hdr['FNumber'] = Image.Exif   # (not a FITS value)
    fhdr = common.fits_header(hdr)
    # (all of the keywords are kept; only values that can't be in a FITS
    # card are left out)
    assert list(fhdr.keys()) == ['CTYPE1', 'CRVAL1', 'NAXIS',
                                 'ExifImageWidth', 'MAKE']
