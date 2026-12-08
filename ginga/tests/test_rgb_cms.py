"""Tests of ICC color profile handling (ginga.util.rgb_cms), the loading of
images into the working profile, and the conversion to an output profile
when they are drawn.

The tests don't depend on the profiles that may be installed in
``~/.ginga/profiles``: they make their own (an "Adobe RGB"-like profile is
written by `make_rgb_profile`) and use Pillow's built-in sRGB profile.
"""
import logging
import os
import struct
import tempfile
from io import BytesIO

import numpy as np
import pytest
from PIL import Image

from ginga.AstroImage import AstroImage
from ginga.RGBImage import RGBImage
from ginga.canvas.CanvasObject import get_canvas_types
from ginga.misc import Bunch
from ginga.pilw.ImageViewPil import CanvasView
from ginga.util import rgb_cms
from ginga.util.io import io_rgb

pytestmark = pytest.mark.skipif(not rgb_cms.have_cms,
                                reason="needs PIL.ImageCms")
if rgb_cms.have_cms:
    from PIL import ImageCms

get_canvas_types()
logger = logging.getLogger('test_rgb_cms')

D50 = np.array([0.9642, 1.0, 0.8249])
BRADFORD = np.array([[0.8951, 0.2664, -0.1614],
                     [-0.7502, 1.7135, 0.0367],
                     [0.0389, -0.0685, 1.0296]])
D65 = (0.3127, 0.3290)
ADOBE = ([(0.64, 0.33), (0.21, 0.71), (0.15, 0.06)], D65, 563 / 256)
# a wide gamut, like Rec. 2020
WIDE = ([(0.708, 0.292), (0.170, 0.797), (0.131, 0.046)], D65, 2.4)


def make_rgb_profile(path, primaries, white, gamma, table=False):
    """Write a (v2, matrix/TRC) RGB ICC profile.

    The tone curves are the power `gamma`, given as a number or (`table`)
    as a table of 1024 values.

    `primaries` are the xy chromaticities of R, G and B, `white` that of
    the white point and `gamma` the exponent of the tone curves.
    """
    def xyz(x, y):
        return np.array([x / y, 1.0, (1 - x - y) / y])

    def s15(v):
        return struct.pack('>i', int(round(v * 65536)))

    prim = np.array([xyz(*xy) for xy in primaries]).T
    wht = xyz(*white)
    mat = prim * np.linalg.solve(prim, wht)
    # adapt the primaries to the D50 of the profile connection space
    lms_s, lms_d = BRADFORD @ wht, BRADFORD @ D50
    mat = np.linalg.inv(BRADFORD) @ np.diag(lms_d / lms_s) @ BRADFORD @ mat

    def xyz_tag(v):
        return b'XYZ \0\0\0\0' + b''.join(s15(c) for c in v)

    if table:
        tbl = np.round(np.linspace(0, 1, 1024) ** gamma * 65535)
        curv = (b'curv\0\0\0\0' + struct.pack('>I', len(tbl)) +
                struct.pack('>{}H'.format(len(tbl)), *tbl.astype(int)))
    else:
        curv = (b'curv\0\0\0\0' +
                struct.pack('>IH', 1, int(round(gamma * 256))) + b'\0\0')
    text = b'test profile\0'
    desc = (b'desc\0\0\0\0' + struct.pack('>I', len(text)) + text +
            struct.pack('>IIHB', 0, 0, 0, 0) + b'\0' * 67)
    desc += b'\0' * (-len(desc) % 4)
    tags = [(b'desc', desc), (b'wtpt', xyz_tag(D50)),
            (b'rXYZ', xyz_tag(mat[:, 0])), (b'gXYZ', xyz_tag(mat[:, 1])),
            (b'bXYZ', xyz_tag(mat[:, 2])),
            (b'rTRC', curv), (b'gTRC', curv), (b'bTRC', curv)]
    offset = 128 + 4 + 12 * len(tags)
    table, data = b'', b''
    for sig, tag in tags:
        table += sig + struct.pack('>II', offset + len(data), len(tag))
        data += tag
    header = (struct.pack('>I', offset + len(data)) + b'\0' * 4 +
              struct.pack('>I', 0x02100000) + b'mntrRGB XYZ ' + b'\0' * 12 +
              b'acsp' + b'\0' * 28 + b''.join(s15(c) for c in D50) +
              b'\0' * 48)
    assert len(header) == 128
    with open(path, 'wb') as out_f:
        out_f.write(header + struct.pack('>I', len(tags)) + table + data)


@pytest.fixture(scope='module')
def profile_files(tmp_path_factory):
    path = tmp_path_factory.mktemp('profiles')
    files = {}
    for name, args in (('TestAdobe', ADOBE), ('TestWide', WIDE)):
        files[name] = os.path.join(path, name + '.icc')
        make_rgb_profile(files[name], *args)
    return files


@pytest.fixture
def cms(profile_files, monkeypatch):
    """Use (only) the test profiles, 'TestAdobe' as working profile, and
    fresh caches."""
    profiles = {name: Bunch.Bunch(name=name, path=path)
                for name, path in profile_files.items()}
    monkeypatch.setattr(rgb_cms, 'profile_dict', profiles)
    monkeypatch.setattr(rgb_cms, 'working_profile', 'TestAdobe')
    monkeypatch.setattr(rgb_cms, 'icc_transform_dict', {})
    monkeypatch.setattr(rgb_cms, '_profile_cache', {})
    monkeypatch.setattr(rgb_cms, '_shaper_cache', {})
    monkeypatch.setattr(rgb_cms, '_lcms2_transform_dict', {})
    monkeypatch.setattr(rgb_cms, '_color_cache', {})
    # (see the deep fixture)
    monkeypatch.setattr(rgb_cms, 'use_lcms2', False)
    monkeypatch.setattr(rgb_cms, 'rendering_intent', 'perceptual')
    return profile_files


@pytest.fixture(params=['shaper', 'lcms2'])
def deep(request, cms, monkeypatch):
    """The ways to convert data of more than 8 bits per channel: with
    icc_shaper, and with python-lcms2 (if installed)."""
    if request.param == 'lcms2':
        if not rgb_cms.have_lcms2:
            pytest.skip("needs python-lcms2")
        monkeypatch.setattr(rgb_cms, 'use_lcms2', True)
    return request.param


def random_rgb(shape, seed=0):
    return np.random.default_rng(seed).integers(0, 256, shape, dtype=np.uint8)


def reference(image_np, from_prof, to_prof):
    """Convert an RGB(A) array directly with Pillow."""
    rgb = Image.fromarray(np.ascontiguousarray(image_np[..., :3]))
    out = np.asarray(ImageCms.profileToProfile(rgb, from_prof, to_prof,
                                               outputMode='RGB'))
    if image_np.shape[2] == 4:
        out = np.dstack([out, image_np[..., 3]])
    return out


def srgb():
    return ImageCms.createProfile('sRGB')


def srgb_shaper():
    """The 'sRGB' profile as used by rgb_cms (here: Pillow's built-in)."""
    return 'sRGB'


def _srgb_decode(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def _srgb_encode(y):
    return np.where(y <= 0.0031308, y * 12.92,
                    1.055 * np.power(y, 1 / 2.4) - 0.055)


def _matrix(prof):
    """Linear RGB -> XYZ of a profile, from Pillow's reading of it."""
    if prof == 'sRGB':
        # (from its bytes, as rgb_cms reads it: a profile made in memory
        # has primaries that are not rounded to the s15.16 numbers of a
        # profile file, which makes a difference at 16 bits)
        builtin = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB'))
        prof = ImageCms.ImageCmsProfile(BytesIO(builtin.tobytes()))
    elif not isinstance(prof, ImageCms.ImageCmsProfile):
        prof = ImageCms.ImageCmsProfile(prof)
    p = prof.profile
    return np.array([p.red_colorant[0], p.green_colorant[0],
                     p.blue_colorant[0]]).T


def assert_close(res, exp, atol=1):
    """(float32 arithmetic may round some values differently)"""
    assert res.dtype == exp.dtype and res.shape == exp.shape
    assert np.abs(res.astype(np.int64) - exp).max() <= atol


def exact_convert(data, src, dst, src_gamma=None, dst_gamma=None):
    """Convert integer RGB data between matrix/TRC profiles in float64,
    independently of icc_shaper: the tone curves are the powers
    `src_gamma` and `dst_gamma`, or the sRGB curve for None."""
    maxv = np.iinfo(data.dtype).max
    # (as the gammas are stored in the profiles: see make_rgb_profile())
    if src_gamma is not None:
        src_gamma = round(src_gamma * 256) / 256
    if dst_gamma is not None:
        dst_gamma = round(dst_gamma * 256) / 256
    x = data[..., :3] / maxv
    lin = _srgb_decode(x) if src_gamma is None else x ** src_gamma
    mat = np.linalg.inv(_matrix(dst)) @ _matrix(src)
    lin = np.clip(lin @ mat.T, 0.0, 1.0)
    y = _srgb_encode(lin) if dst_gamma is None else lin ** (1 / dst_gamma)
    out = np.rint(y * maxv).astype(data.dtype)
    if data.shape[2] == 4:
        out = np.dstack([out, data[..., 3]])
    return out


class TestConvert:

    @pytest.mark.parametrize('depth', [3, 4])
    def test_convert(self, cms, depth):
        data = random_rgb((50, 70, depth))
        data_in = data.copy()
        res = rgb_cms.convert_profile_fromto(data, 'sRGB', 'TestWide')
        np.testing.assert_array_equal(data, data_in)
        assert res.shape == data.shape and res.dtype == np.uint8
        exp = reference(data, srgb(), cms['TestWide'])
        np.testing.assert_array_equal(res, exp)
        # the conversion does change the colors
        assert np.abs(res.astype(int) - data).mean() > 5

    def test_views(self, cms):
        # non-contiguous input, e.g. a cutout or a slice of channels
        data = random_rgb((60, 80, 4))
        view = data[5:45, 10:70, :3]
        res = rgb_cms.convert_profile_fromto(view, 'sRGB', 'TestAdobe')
        np.testing.assert_array_equal(
            res, reference(np.ascontiguousarray(view), srgb(),
                           cms['TestAdobe']))

    def test_round_trip(self, cms):
        data = random_rgb((40, 40, 3))
        res = rgb_cms.convert_profile_fromto(data, 'sRGB', 'TestAdobe')
        res = rgb_cms.convert_profile_fromto(res, 'TestAdobe', 'sRGB')
        diff = np.abs(res.astype(int) - data)
        # (the dark colors lose most from the 8-bit quantization)
        assert diff.mean() < 0.5 and diff.max() <= 12

    def test_threads(self, cms, monkeypatch):
        # a large image is transformed in bands, in parallel, with the
        # same result
        data = random_rgb((700, 900, 4))
        monkeypatch.setattr(rgb_cms, 'num_threads', 1)
        one = rgb_cms.convert_profile_fromto(data, 'TestAdobe', 'TestWide')
        monkeypatch.setattr(rgb_cms, 'num_threads', 4)
        monkeypatch.setattr(rgb_cms, '_min_band_pixels', 1000)
        many = rgb_cms.convert_profile_fromto(data, 'TestAdobe', 'TestWide')
        np.testing.assert_array_equal(one, many)

    def test_intents(self, cms):
        data = random_rgb((30, 30, 3))
        for intent in rgb_cms.get_intents():
            res = rgb_cms.convert_profile_fromto(data, 'TestWide', 'sRGB',
                                                 to_intent=intent,
                                                 use_black_pt=True)
            assert res is not data and res.shape == data.shape

    def test_proof(self, cms):
        # soft proofing: simulate on sRGB how a TestWide image will look
        # in TestAdobe
        data = random_rgb((30, 30, 3))
        res = rgb_cms.convert_profile_fromto(
            data, 'TestWide', 'sRGB', proof_name='TestAdobe',
            proof_intent='relative_colorimetric')
        tr = ImageCms.buildProofTransform(
            cms['TestWide'], srgb(), cms['TestAdobe'], 'RGB', 'RGB',
            proofRenderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
            flags=ImageCms.Flags.SOFTPROOFING)
        exp = np.asarray(ImageCms.applyTransform(Image.fromarray(data), tr))
        np.testing.assert_array_equal(res, exp)
        # and it is different from the conversion without proofing
        plain = rgb_cms.convert_profile_fromto(data, 'TestWide', 'sRGB')
        assert not np.array_equal(res, plain)

    @pytest.mark.parametrize('data', [
        np.zeros((10, 10), dtype=np.uint8),
        np.zeros((10, 10, 2), dtype=np.uint8),
        np.zeros((10, 10, 2), dtype=np.uint16),
        np.zeros((10, 10, 3), dtype=np.int16)])
    def test_unconvertible(self, cms, data):
        # data that can't be converted is returned as it is
        assert rgb_cms.convert_profile_fromto(data, 'sRGB',
                                              'TestAdobe') is data

    def test_errors(self, cms):
        data = random_rgb((10, 10, 3))
        # an unknown profile leaves the data unconverted
        assert rgb_cms.convert_profile_fromto(data, 'sRGB', 'Nope') is data
        with pytest.raises(rgb_cms.ColorManagerError):
            rgb_cms.get_transform('sRGB', 'Nope')
        with pytest.raises(rgb_cms.ColorManagerError):
            rgb_cms.get_profile('Nope')

    def test_no_cms(self, cms, monkeypatch):
        monkeypatch.setattr(rgb_cms, 'have_cms', False)
        with pytest.raises(rgb_cms.ColorManagerError):
            rgb_cms.get_transform('sRGB', 'TestAdobe')

    def test_transform_cache(self, cms):
        tr = rgb_cms.get_transform('sRGB', 'TestAdobe')
        assert rgb_cms.get_transform('sRGB', 'TestAdobe') is tr
        assert rgb_cms.get_transform('sRGB', 'TestAdobe', mode='RGBA') is not tr
        assert rgb_cms.get_transform('sRGB', 'TestAdobe',
                                     to_intent='saturation') is not tr

    def test_rendering_intent(self, cms):
        rgb_cms.set_rendering_intent('relative_colorimetric')
        assert rgb_cms.rendering_intent == 'relative_colorimetric'
        rgb_cms.set_rendering_intent(2)
        assert rgb_cms.get_intent(rgb_cms.rendering_intent) == 2
        for bad in ('nope', 7):
            with pytest.raises(rgb_cms.ColorManagerError):
                rgb_cms.set_rendering_intent(bad)
        assert rgb_cms.get_intent('perceptual') == 0

    def test_builtin_srgb(self, cms):
        # there is an sRGB profile, even without a profile file for it
        assert 'sRGB' not in rgb_cms.profile_dict
        assert rgb_cms.have_profile('sRGB')
        assert rgb_cms.get_profiles() == ['TestAdobe', 'TestWide', 'sRGB']


class TestDeprecated:
    """The old conversion helpers still work, with a warning."""

    def test_helpers(self, cms):
        data = random_rgb((10, 12, 3))
        with pytest.warns(DeprecationWarning, match='to_image'):
            img = rgb_cms.to_image(data)
        with pytest.warns(DeprecationWarning, match='from_image'):
            np.testing.assert_array_equal(rgb_cms.from_image(img), data)
        exp = reference(data, cms['TestWide'], cms['TestAdobe'])
        with pytest.warns(DeprecationWarning) as record:
            res = rgb_cms.convert_profile_numpy(data, cms['TestWide'],
                                                cms['TestAdobe'],
                                                'perceptual')
        # (one warning: not also those of the helpers it uses)
        assert len(record) == 1
        np.testing.assert_array_equal(res, exp)
        transform = rgb_cms.get_transform('TestWide', 'TestAdobe')
        with pytest.warns(DeprecationWarning,
                          match='convert_profile_numpy_transform'):
            res = rgb_cms.convert_profile_numpy_transform(data, transform)
        np.testing.assert_array_equal(res, exp)
        with pytest.warns(DeprecationWarning, match='get_transform_key'):
            rgb_cms.get_transform_key('a', 'b', 0, None, None, 0)


class TestCanProfile:

    def test_can_profile(self, cms, monkeypatch):
        mgr = rgb_cms.ColorManager(logger)
        assert mgr.can_profile()
        # not without a working profile (or one that doesn't exist)
        monkeypatch.setattr(rgb_cms, 'working_profile', None)
        assert not mgr.can_profile()
        monkeypatch.setattr(rgb_cms, 'working_profile', 'NoSuchProfile')
        assert not mgr.can_profile()


class TestToWorking:

    def test_srgb(self, cms):
        # an image without a profile is taken to be sRGB
        data = random_rgb((40, 50, 4))
        res = rgb_cms.ColorManager(logger).profile_to_working_numpy(data, {})
        np.testing.assert_array_equal(
            res, reference(data, srgb(), cms['TestAdobe']))

    def test_working_srgb(self, cms, monkeypatch):
        monkeypatch.setattr(rgb_cms, 'working_profile', 'sRGB')
        data = random_rgb((40, 50, 3))
        res = rgb_cms.ColorManager(logger).profile_to_working_numpy(data, {})
        assert res is data

    def test_no_working_profile(self, cms, monkeypatch):
        monkeypatch.setattr(rgb_cms, 'working_profile', None)
        data = random_rgb((40, 50, 3))
        res = rgb_cms.ColorManager(logger).profile_to_working_numpy(data, {})
        assert res is data

    def test_embedded(self, cms):
        data = random_rgb((40, 50, 3))
        with open(cms['TestWide'], 'rb') as in_f:
            icc = in_f.read()
        names = rgb_cms.get_profiles()
        tmpfiles = set(os.listdir(tempfile.gettempdir()))
        res = rgb_cms.ColorManager(logger).profile_to_working_numpy(
            data, dict(icc_profile=icc))
        np.testing.assert_array_equal(
            res, reference(data, cms['TestWide'], cms['TestAdobe']))
        # the profile is not added to the profiles that can be chosen,
        # and no temporary file is left behind
        assert rgb_cms.get_profiles() == names
        assert set(os.listdir(tempfile.gettempdir())) <= tmpfiles

    def test_bad_embedded(self, cms):
        data = random_rgb((40, 50, 3))
        res = rgb_cms.ColorManager(logger).profile_to_working_numpy(
            data, dict(icc_profile=b'not a profile'))
        assert res is data

    @pytest.mark.parametrize('kwds', [dict(ColorSpace=2),
                                      dict(ColorSpace=0xffff)])
    def test_exif_adobe(self, cms, monkeypatch, kwds):
        # EXIF says it's Adobe RGB: it is converted from 'AdobeRGB'
        rgb_cms.set_profile_alias('AdobeRGB', 'TestAdobe')
        monkeypatch.setattr(rgb_cms, 'working_profile', 'TestWide')
        data = random_rgb((40, 50, 3))
        clr_mgr = rgb_cms.ColorManager(logger)
        res = clr_mgr.profile_to_working_numpy(data, kwds)
        np.testing.assert_array_equal(
            res, reference(data, cms['TestAdobe'], cms['TestWide']))

    def test_exif_adobe_no_profile(self, cms):
        # ...but without an Adobe RGB profile, it is not converted (and
        # not taken to be sRGB)
        data = random_rgb((40, 50, 3))
        res = rgb_cms.ColorManager(logger).profile_to_working_numpy(
            data, dict(ColorSpace=2))
        assert res is data

    def test_exif_colorspace(self):
        class IfdTag:
            values = [65535]

        assert rgb_cms.get_exif_colorspace({}) is None
        assert rgb_cms.get_exif_colorspace(dict(ColorSpace=1)) == 1
        assert rgb_cms.get_exif_colorspace(
            {'EXIF ColorSpace': IfdTag()}) == 0xffff


class TestLoad:
    """Images are converted to the working profile when they are loaded."""

    def _load(self, path, how):
        if how == 'opencv':
            if not io_rgb.have_opencv:
                pytest.skip("needs OpenCv")
            opener = io_rgb.OpenCvFileHandler(logger)
        else:
            opener = io_rgb.PillowFileHandler(logger)
        opener.open_file(path)
        return opener.load_idx(0)

    @pytest.mark.parametrize('how', ['pillow', 'opencv'])
    def test_load_srgb(self, cms, tmp_path, how):
        data = random_rgb((40, 50, 4))
        path = os.path.join(tmp_path, 'image.png')
        Image.fromarray(data).save(path)
        img = self._load(path, how)
        assert img.get_order() == 'RGBA'
        np.testing.assert_array_equal(
            img.get_data(), reference(data, srgb(), cms['TestAdobe']))

    def test_load_embedded(self, cms, tmp_path):
        data = random_rgb((40, 50, 3))
        path = os.path.join(tmp_path, 'image.png')
        with open(cms['TestWide'], 'rb') as in_f:
            Image.fromarray(data).save(path, icc_profile=in_f.read())
        img = self._load(path, 'pillow')
        np.testing.assert_array_equal(
            img.get_data(), reference(data, cms['TestWide'],
                                      cms['TestAdobe']))

    def test_load_exif(self, cms, tmp_path, monkeypatch):
        # the EXIF ColorSpace tag (in the Exif IFD) is read
        rgb_cms.set_profile_alias('AdobeRGB', 'TestAdobe')
        monkeypatch.setattr(rgb_cms, 'working_profile', 'TestWide')
        path = os.path.join(tmp_path, 'image.jpg')
        exif = Image.Exif()
        exif.get_ifd(0x8769)[0xa001] = 0xffff   # ColorSpace: uncalibrated
        image_pil = Image.fromarray(random_rgb((40, 50, 3)))
        image_pil.save(path, exif=exif, quality=95)
        data = np.asarray(Image.open(path))
        img = self._load(path, 'pillow')
        assert img.get_header()['ColorSpace'] == 0xffff
        np.testing.assert_array_equal(
            img.get_data(), reference(data, cms['TestAdobe'],
                                      cms['TestWide']))

    def test_load_16bit(self, cms, deep, tmp_path):
        # a 16-bit image is converted at 16 bits
        data = random_rgb((40, 50, 3)).astype(np.uint16) * 257 + 100
        path = os.path.join(tmp_path, 'image.png')
        io_rgb.write_png(path, data)
        img = self._load(path, 'opencv')
        res = img.get_data()
        assert res.dtype == np.uint16
        assert_close(
            res, exact_convert(data, srgb_shaper(), cms['TestAdobe'],
                               None, 2.2))
        assert rgb_cms.get_image_profile(img.get_header()) == 'TestAdobe'


class TestDisplay:
    """The viewer converts what it shows from the working profile to the
    output profile."""

    def _render(self, rot=0.0, flip=False, profile=None):
        v = CanvasView(logger=logger)
        v.configure(200, 150)
        v.enable_autozoom('off')
        v.enable_autocuts('off')
        # (black in any profile: the background color is sRGB, see
        # TestUIColors)
        v.set_bg(0.0, 0.0, 0.0)
        v.set_color_map('rainbow3')
        yy, xx = np.indices((150, 200))
        img = AstroImage(logger=logger)
        img.set_data((np.sin(xx / 20) + np.cos(yy / 15)).astype(np.float32))
        v.set_image(img)
        canvas = v.get_canvas()
        rgba = random_rgb((40, 60, 4))
        rgba[..., 3] = 160
        canvas.add(canvas.get_draw_class('image')(20, 30,
                                                  RGBImage(data_np=rgba)))
        v.cut_levels(-2, 2)
        v.scale_to(1.5, 1.5)
        v.rotate(rot)
        v.transform(flip, False, False)
        v.get_settings().set(icc_output_profile=profile)
        v.redraw_now(whence=0)
        return v

    @pytest.mark.parametrize('rot,flip', [(0.0, False), (0.0, True),
                                          (30.0, False)])
    def test_output_profile(self, cms, rot, flip):
        v = self._render(rot, flip, None)
        plain = v.renderer.get_surface_as_array('RGBA')
        v = self._render(rot, flip, 'TestWide')
        res = v.renderer.get_surface_as_array('RGBA')
        assert res.shape == plain.shape
        np.testing.assert_array_equal(
            res, reference(plain, cms['TestAdobe'], cms['TestWide']))

        # change of output profile
        v.get_settings().set(icc_output_profile='sRGB')
        v.redraw_now(whence=2.7)
        res = v.renderer.get_surface_as_array('RGBA')
        np.testing.assert_array_equal(
            res, reference(plain, cms['TestAdobe'], srgb()))

        # ...and none
        v.get_settings().set(icc_output_profile=None)
        v.redraw_now(whence=2.7)
        np.testing.assert_array_equal(v.renderer.get_surface_as_array('RGBA'),
                                      plain)

    def test_profile_change_callback(self, cms):
        # changing the profile setting redraws the viewer
        v = self._render(profile=None)
        plain = v.renderer.get_surface_as_array('RGBA')
        v.get_settings().set(icc_output_profile='TestWide')
        v.redraw_now()
        np.testing.assert_array_equal(
            v.renderer.get_surface_as_array('RGBA'),
            reference(plain, cms['TestAdobe'], cms['TestWide']))


class TestUIColors:
    """The colors of the graphics and the background, which are sRGB, are
    converted to the output profile too."""

    def _render(self, profile):
        v = CanvasView(logger=logger)
        v.configure(60, 40)
        v.set_bg(0.2, 0.4, 0.6)
        v.get_settings().set(icc_output_profile=profile)
        canvas = v.get_canvas()
        canvas.add(canvas.get_draw_class('rectangle')(
            5, 5, 25, 25, color='red', fill=True, fillcolor='red',
            coord='window'))
        v.redraw_now(whence=0)
        return v

    def _colors(self, v):
        arr = v.renderer.get_surface_as_array('RGB').astype(int)
        # (the shape, the background)
        return arr[15, 15], arr[35, 50]

    def _expected(self, rgb, profile):
        rgb = rgb_cms.convert_color(rgb, 'sRGB', profile)
        return np.rint(np.array(rgb) * 255)

    def test_convert_color(self, cms):
        # (as an image)
        rgb = (0.2, 0.4, 0.6)
        res = rgb_cms.convert_color(rgb, 'sRGB', 'TestWide')
        exp = reference(np.array([[[51, 102, 153]]], np.uint8), srgb(),
                        cms['TestWide'])[0, 0] / 255
        np.testing.assert_allclose(res, exp, atol=0.6 / 255)
        # (cached)
        assert rgb_cms.convert_color(rgb, 'sRGB', 'TestWide') is res
        # (unconvertible: as it is)
        assert rgb_cms.convert_color(rgb, 'sRGB', 'NoSuchProfile') == rgb

    def test_colors(self, cms):
        shape, bg = self._colors(self._render(None))
        np.testing.assert_array_equal(shape, [255, 0, 0])
        np.testing.assert_array_equal(bg, [51, 102, 153])
        shape, bg = self._colors(self._render('TestWide'))
        np.testing.assert_allclose(shape,
                                   self._expected((1, 0, 0), 'TestWide'),
                                   atol=1)
        # (the background goes through the working profile, at 8 bits)
        np.testing.assert_allclose(bg,
                                   self._expected((0.2, 0.4, 0.6), 'TestWide'),
                                   atol=2)

    def test_no_working_profile(self, cms, monkeypatch):
        # nothing is converted without a working profile
        monkeypatch.setattr(rgb_cms, 'working_profile', None)
        shape, bg = self._colors(self._render('TestWide'))
        np.testing.assert_array_equal(shape, [255, 0, 0])
        np.testing.assert_array_equal(bg, [51, 102, 153])

    def test_profile_change(self, cms):
        # the background is remade when it is converted differently
        v = self._render('TestWide')
        v.get_settings().set(icc_output_profile=None)
        v.redraw_now(whence=0)
        shape, bg = self._colors(v)
        np.testing.assert_array_equal(bg, [51, 102, 153])
        v.get_settings().set(icc_output_profile='TestWide')
        v.redraw_now(whence=0)
        shape, bg = self._colors(v)
        np.testing.assert_allclose(bg,
                                   self._expected((0.2, 0.4, 0.6), 'TestWide'),
                                   atol=2)


class TestBundled:
    """The profiles distributed with Ginga."""

    names = ['AdobeCompat', 'DisplayP3', 'ProPhoto', 'Rec2020', 'sRGB']

    def test_find(self):
        profiles = rgb_cms.find_profiles([rgb_cms.bundled_profile_dir],
                                         aliases=rgb_cms.profile_aliases)
        assert sorted(profiles) == sorted(self.names + ['AdobeRGB'])
        assert profiles['AdobeRGB'] is profiles['AdobeCompat']
        for name in self.names:
            ImageCms.ImageCmsProfile(profiles[name].path)

    def test_user_profiles(self, tmp_path):
        # the user's profiles take precedence, also over an alias
        for name in ('sRGB', 'AdobeRGB', 'Mine'):
            make_rgb_profile(os.path.join(tmp_path, name + '.icc'), *ADOBE)
        profiles = rgb_cms.find_profiles([rgb_cms.bundled_profile_dir,
                                          str(tmp_path)],
                                         aliases=rgb_cms.profile_aliases)
        assert sorted(profiles) == sorted(self.names + ['AdobeRGB', 'Mine'])
        for name in ('sRGB', 'AdobeRGB', 'Mine'):
            assert os.path.dirname(profiles[name].path) == str(tmp_path)
        assert (os.path.dirname(profiles['AdobeCompat'].path) ==
                rgb_cms.bundled_profile_dir)

    def test_installed(self):
        # they are among the profiles that can be chosen
        assert set(self.names + ['AdobeRGB']) <= set(rgb_cms.get_profiles())

    @pytest.mark.parametrize('name,other', [('sRGB', None),
                                            ('AdobeCompat', ADOBE)])
    def test_colors(self, name, other, tmp_path):
        # the bundled sRGB is Pillow's, and AdobeCompat is Adobe RGB
        path = os.path.join(rgb_cms.bundled_profile_dir, name + '.icc')
        if other is None:
            other_prof = srgb()
        else:
            other_prof = os.path.join(tmp_path, 'other.icc')
            make_rgb_profile(other_prof, *other)
        data = random_rgb((60, 60, 3))
        res = reference(data, srgb(), path).astype(int)
        exp = reference(data, srgb(), other_prof).astype(int)
        assert np.abs(res - exp).max() <= 4


class TestPipelineStages:
    """The stages of the Pipeline plugin that handle color profiles."""

    def _pipeline(self, image, icc_in=None, icc_out=None):
        from ginga.util.pipeline import Pipeline
        from ginga.util.stages.iccprof import ICCProf
        from ginga.util.stages.input import Input
        from ginga.util.stages.output import Output
        stages = [Input()]
        if icc_out is not None:
            iccprof = ICCProf()
            iccprof.icc_input_profile = icc_in
            iccprof.icc_output_profile = icc_out
            stages.append(iccprof)
        stages.append(Output())
        pipeline = Pipeline(logger, stages)
        stages[0].set_image(image)
        return pipeline

    def _load(self, path):
        opener = io_rgb.PillowFileHandler(logger)
        opener.open_file(path)
        return opener.load_idx(0)

    def _save(self, pipeline, tmp_path, fmt='png'):
        output = pipeline[-1]
        data = pipeline.get_data(output)
        path = os.path.join(tmp_path, 'out.' + fmt)
        output._save_as(path, data, format=fmt)
        with Image.open(path) as saved_pil:
            icc = saved_pil.info.get('icc_profile')
            saved = np.asarray(saved_pil)
        if fmt == 'png' and data.dtype != np.uint8:
            # (saved as 16-bit, which Pillow reads as 8-bit)
            if not io_rgb.have_opencv:
                pytest.skip("needs OpenCv")
            import cv2
            saved = cv2.imread(path, cv2.IMREAD_UNCHANGED)[..., ::-1]
        return data, saved, icc

    def _profile_bytes(self, path):
        with open(path, 'rb') as in_f:
            return in_f.read()

    def test_header_profile(self, cms, tmp_path):
        # after the conversion to the working profile on loading, the
        # header has the working profile, not the embedded one
        data = random_rgb((30, 40, 3))
        path = os.path.join(tmp_path, 'image.png')
        Image.fromarray(data).save(
            path, icc_profile=self._profile_bytes(cms['TestWide']))
        img = self._load(path)
        assert (img.get_header()['icc_profile'] ==
                self._profile_bytes(cms['TestAdobe']))
        # (which is recognized as that profile)
        assert rgb_cms.get_image_profile(img.get_header()) == 'TestAdobe'

    def test_header_profile_unconverted(self, cms, tmp_path, monkeypatch):
        monkeypatch.setattr(rgb_cms, 'working_profile', None)
        path = os.path.join(tmp_path, 'image.png')
        icc = self._profile_bytes(cms['TestWide'])
        Image.fromarray(random_rgb((30, 40, 3))).save(path, icc_profile=icc)
        assert self._load(path).get_header()['icc_profile'] == icc

    def test_save_working_profile(self, cms, tmp_path):
        # without an ICC profile stage, the data (in the working profile)
        # is saved with the working profile
        path = os.path.join(tmp_path, 'image.png')
        Image.fromarray(random_rgb((30, 40, 3))).save(path)
        img = self._load(path)
        data, saved, icc = self._save(self._pipeline(img), tmp_path)
        np.testing.assert_array_equal(saved, data)
        assert icc == self._profile_bytes(cms['TestAdobe'])

    def test_save_no_profile(self, cms, tmp_path, monkeypatch):
        # an image without a profile is saved without one
        monkeypatch.setattr(rgb_cms, 'working_profile', None)
        path = os.path.join(tmp_path, 'image.png')
        Image.fromarray(random_rgb((30, 40, 3))).save(path)
        data, saved, icc = self._save(self._pipeline(self._load(path)),
                                      tmp_path)
        assert icc is None

    @pytest.mark.parametrize('fmt', ['png', 'jpeg'])
    def test_save_converted(self, cms, tmp_path, fmt):
        # converted by an ICC profile stage, the data is saved with the
        # profile it was converted to; the built-in sRGB too
        path = os.path.join(tmp_path, 'image.png')
        rgba = random_rgb((30, 40, 4))
        Image.fromarray(rgba).save(path)
        img = self._load(path)
        for out_prof, exp_prof in (('TestWide', cms['TestWide']),
                                   ('sRGB', srgb())):
            pipeline = self._pipeline(img, 'working', out_prof)
            data, saved, icc = self._save(pipeline, tmp_path, fmt=fmt)
            np.testing.assert_array_equal(
                data, reference(img.get_data(), cms['TestAdobe'], exp_prof))
            assert icc == rgb_cms.get_profile_bytes(out_prof)
            if fmt == 'png':
                np.testing.assert_array_equal(saved, data)
            else:
                assert saved.shape == data.shape[:2] + (3,)

    def test_16bit(self, cms, deep, tmp_path):
        # 16-bit data is converted at 16 bits, and saved as such
        data16 = random_rgb((30, 40, 3)).astype(np.uint16) * 257 + 100
        img = RGBImage(data_np=data16, logger=logger)
        pipeline = self._pipeline(img, 'TestWide', 'TestAdobe')
        data, saved, icc = self._save(pipeline, tmp_path)
        assert data.dtype == np.uint16
        assert_close(
            data, exact_convert(data16, cms['TestWide'], cms['TestAdobe'],
                                2.4, 2.2))
        np.testing.assert_array_equal(saved, data)
        assert icc == rgb_cms.get_profile_bytes('TestAdobe')

        # (and without conversion)
        pipeline = self._pipeline(img)
        data, saved, icc = self._save(pipeline, tmp_path)
        assert data.dtype == np.uint16
        np.testing.assert_array_equal(saved, data16)

    def test_16bit_proof(self, cms, deep):
        # with soft proofing, 16-bit data is converted at 16 bits with
        # python-lcms2; otherwise it is reduced to 8 bits (rather than
        # wrapping around)
        from ginga.util.stages.render import to_depth
        data16 = random_rgb((30, 40, 3)).astype(np.uint16) * 257 + 100
        img = RGBImage(data_np=data16, logger=logger)
        pipeline = self._pipeline(img, 'TestWide', 'sRGB')
        pipeline[1].icc_proof_profile = 'TestAdobe'
        pipeline.run_all()
        data = pipeline.get_data(pipeline[1])
        data8 = to_depth(data16, np.uint8)
        exp8 = rgb_cms.convert_profile_fromto(data8, 'TestWide', 'sRGB',
                                              proof_name='TestAdobe')
        if deep == 'lcms2':
            import lcms2
            assert data.dtype == np.uint16
            prof = [lcms2.Profile(rgb_cms.get_profile_bytes(name))
                    for name in ('TestWide', 'sRGB', 'TestAdobe')]
            tr = lcms2.Transform(prof[0], prof[1], intent=0, proof=prof[2],
                                 proof_intent=0, optimize=False)
            np.testing.assert_array_equal(data, tr.apply(data16))
        else:
            assert data.dtype == np.uint8
            np.testing.assert_array_equal(data, exp8)

    def test_removed_stage(self, cms, tmp_path):
        # the profile of the saved data follows the stages in the pipeline
        path = os.path.join(tmp_path, 'image.png')
        Image.fromarray(random_rgb((30, 40, 3))).save(path)
        pipeline = self._pipeline(self._load(path), 'working', 'TestWide')
        iccprof = pipeline[1]
        pipeline.remove(iccprof)
        pipeline.run_from(pipeline[-1])
        data, saved, icc = self._save(pipeline, tmp_path)
        assert icc == self._profile_bytes(cms['TestAdobe'])


def save_png16(path, data16, icc_profile=None):
    """Save 16-bit RGB data (which Pillow can't) as a PNG file, with an
    embedded ICC profile."""
    io_rgb.write_png(path, data16, icc_profile=icc_profile)


@pytest.mark.skipif(not io_rgb.have_opencv, reason="needs OpenCv")
class TestOpenCv:
    """The OpenCv loader gets the profile of an image with Pillow."""

    def _load(self, path):
        opener = io_rgb.OpenCvFileHandler(logger)
        opener.open_file(path)
        return opener.load_idx(0)

    @pytest.mark.parametrize('fmt', ['png', 'tif', 'jpg'])
    def test_embedded(self, cms, tmp_path, fmt):
        path = os.path.join(tmp_path, 'image.' + fmt)
        with open(cms['TestWide'], 'rb') as in_f:
            Image.fromarray(random_rgb((30, 40, 3))).save(
                path, icc_profile=in_f.read(), quality=95)
        data = np.asarray(Image.open(path).convert('RGB'))
        img = self._load(path)
        exp = reference(data, cms['TestWide'], cms['TestAdobe'])
        # (OpenCv may decode a JPEG file a little differently)
        atol = 3 if fmt == 'jpg' else 0
        np.testing.assert_allclose(img.get_data(), exp, atol=atol)
        assert rgb_cms.get_image_profile(img.get_header()) == 'TestAdobe'

    def test_exif_colorspace(self, cms, tmp_path, monkeypatch):
        rgb_cms.set_profile_alias('AdobeRGB', 'TestAdobe')
        monkeypatch.setattr(rgb_cms, 'working_profile', 'TestWide')
        path = os.path.join(tmp_path, 'image.jpg')
        exif = Image.Exif()
        exif.get_ifd(0x8769)[0xa001] = 0xffff   # ColorSpace: uncalibrated
        image_pil = Image.fromarray(random_rgb((30, 40, 3)))
        image_pil.save(path, exif=exif, quality=95)
        data = np.asarray(Image.open(path))
        img = self._load(path)
        np.testing.assert_allclose(
            img.get_data(), reference(data, cms['TestAdobe'],
                                      cms['TestWide']), atol=3)

    @pytest.mark.parametrize('with_profile', [False, True])
    def test_16bit(self, cms, deep, tmp_path, with_profile, monkeypatch):
        # a 16-bit image is converted at 16 bits from its profile
        data16 = random_rgb((30, 40, 3)).astype(np.uint16) * 257 + 100
        path = os.path.join(tmp_path, 'image.png')
        icc = self._profile_bytes(cms['TestWide']) if with_profile else None
        save_png16(path, data16, icc)
        img = self._load(path)
        assert img.get_order() == 'RGB'
        src = cms['TestWide'] if with_profile else srgb_shaper()
        assert_close(
            img.get_data(), exact_convert(data16, src, cms['TestAdobe'],
                                          2.4 if with_profile else None,
                                          2.2))
        assert rgb_cms.get_image_profile(img.get_header()) == 'TestAdobe'

        # without a working profile, it is loaded as it is, with its
        # profile in the header
        monkeypatch.setattr(rgb_cms, 'working_profile', None)
        img = self._load(path)
        np.testing.assert_array_equal(img.get_data(), data16)
        assert img.get_header().get('icc_profile', None) == icc
        assert (rgb_cms.get_image_profile(img.get_header()) ==
                ('TestWide' if with_profile else None))

    def test_16bit_pipeline(self, cms, deep, tmp_path, monkeypatch):
        # the ICC profile stage converts a 16-bit image (not converted on
        # loading) from its own profile at 16 bits, and it is saved as a
        # 16-bit image with the profile it was converted to
        monkeypatch.setattr(rgb_cms, 'working_profile', None)
        data16 = random_rgb((30, 40, 3)).astype(np.uint16) * 257 + 100
        path = os.path.join(tmp_path, 'image.png')
        save_png16(path, data16, self._profile_bytes(cms['TestWide']))
        img = self._load(path)
        stages = TestPipelineStages()
        pipeline = stages._pipeline(img, 'image', 'TestAdobe')
        data, saved, icc = stages._save(pipeline, tmp_path)
        exp = exact_convert(data16, cms['TestWide'], cms['TestAdobe'],
                            2.4, 2.2)
        assert_close(data, exp)
        np.testing.assert_array_equal(saved, data)
        assert icc == self._profile_bytes(cms['TestAdobe'])

    def _profile_bytes(self, path):
        with open(path, 'rb') as in_f:
            return in_f.read()


class TestICCProfStage:
    """The input profile of the ICC profile stage."""

    @pytest.mark.parametrize('icc_in,from_prof', [('image', 'srgb'),
                                                  ('working', 'TestAdobe'),
                                                  ('TestWide', 'TestWide')])
    def test_input_profile(self, cms, icc_in, from_prof, monkeypatch):
        # an image without a profile (not converted on loading) is sRGB
        data = random_rgb((30, 40, 3))
        img = RGBImage(data_np=data, logger=logger)
        pipeline = TestPipelineStages()._pipeline(img, icc_in, 'TestWide')
        res = pipeline.get_data(pipeline[1])
        prof = srgb() if from_prof == 'srgb' else cms[from_prof]
        if icc_in == 'TestWide':
            assert res is data
        else:
            np.testing.assert_array_equal(
                res, reference(data, prof, cms['TestWide']))
        # (and the data is then in the output profile)
        assert pipeline[-1].get_data_profile() == 'TestWide'

    def test_default(self):
        from ginga.util.stages.iccprof import ICCProf
        assert ICCProf().icc_input_profile == 'image'

    def test_chain(self, cms):
        # a second stage takes the profile the first converted to
        from ginga.util.pipeline import Pipeline
        from ginga.util.stages.iccprof import ICCProf
        from ginga.util.stages.input import Input
        from ginga.util.stages.output import Output
        data = random_rgb((30, 40, 3))
        stages = [Input(), ICCProf(), ICCProf(), Output()]
        stages[1].icc_output_profile = 'TestWide'
        stages[2].icc_output_profile = 'TestAdobe'
        pipeline = Pipeline(logger, stages)
        stages[0].set_image(RGBImage(data_np=data, logger=logger))
        wide = reference(data, srgb(), cms['TestWide'])
        np.testing.assert_array_equal(pipeline.get_data(stages[1]), wide)
        np.testing.assert_array_equal(
            pipeline.get_data(stages[2]),
            reference(wide, cms['TestWide'], cms['TestAdobe']))
        assert stages[3].get_data_profile() == 'TestAdobe'
        # bypassing the first: the second converts from sRGB
        stages[1].bypass(True)
        pipeline.run_all()
        np.testing.assert_array_equal(
            pipeline.get_data(stages[2]),
            reference(data, srgb(), cms['TestAdobe']))


class TestUnbounded:
    """Floating point data converted without clipping (as the ICC profile
    stage of the Pipeline plugin does), with the bundled profiles, whose
    parametric tone curves are extended beyond 0.0-1.0."""

    @pytest.fixture
    def bundled(self, cms):
        for name in ('sRGB', 'ProPhoto'):
            path = os.path.join(rgb_cms.bundled_profile_dir, name + '.icc')
            rgb_cms.profile_dict['B' + name] = Bunch.Bunch(
                name='B' + name, path=path)

    def _data(self):
        rng = np.random.default_rng(5)
        return rng.uniform(0.0, 1.0, (60, 80, 4)).astype(np.float32)

    def test_round_trip(self, deep, bundled):
        # colors of a wide gamut converted to a narrower one and back
        data = self._data()
        narrow = rgb_cms.convert_profile_fromto(data, 'BProPhoto', 'BsRGB',
                                                clip=False)
        assert narrow.min() < -0.1 and narrow.max() > 1.0
        back = rgb_cms.convert_profile_fromto(narrow, 'BsRGB', 'BProPhoto',
                                              clip=False)
        np.testing.assert_allclose(back, data, atol=2e-5)
        # (clipped, they don't)
        clipped = rgb_cms.convert_profile_fromto(data, 'BProPhoto', 'BsRGB')
        assert clipped.min() == 0.0 and clipped.max() == 1.0
        np.testing.assert_allclose(clipped[..., :3],
                                   np.clip(narrow[..., :3], 0.0, 1.0),
                                   atol=2e-5)
        # (alpha is passed through)
        np.testing.assert_array_equal(narrow[..., 3], data[..., 3])

    def test_input_out_of_range(self, deep, bundled):
        # values outside 0.0-1.0 are converted by the curves' formulas
        data = self._data()[..., :3] * 1.6 - 0.3
        res = rgb_cms.convert_profile_fromto(data, 'BsRGB', 'BProPhoto',
                                             clip=False)
        back = rgb_cms.convert_profile_fromto(res, 'BProPhoto', 'BsRGB',
                                              clip=False)
        np.testing.assert_allclose(back, data, atol=1e-4)

    @pytest.mark.skipif(not rgb_cms.have_lcms2, reason="needs python-lcms2")
    def test_as_lcms2(self, cms, bundled, monkeypatch):
        # icc_shaper converts as LittleCMS does (also a gamma curve, which
        # takes negative values as 0)
        data = self._data()[..., :3] * 1.6 - 0.3
        for src, dst in (('BProPhoto', 'BsRGB'), ('BsRGB', 'TestAdobe'),
                         ('TestAdobe', 'BsRGB')):
            res = {}
            for use in (False, True):
                monkeypatch.setattr(rgb_cms, 'use_lcms2', use)
                res[use] = rgb_cms.convert_profile_fromto(data, src, dst,
                                                          clip=False)
            np.testing.assert_allclose(res[False], res[True], atol=1e-4)

    def test_integer_clipped(self, deep, bundled):
        # integer data is clipped all the same
        data = (self._data()[..., :3] * 65535).astype(np.uint16)
        np.testing.assert_array_equal(
            rgb_cms.convert_profile_fromto(data, 'BProPhoto', 'BsRGB',
                                           clip=False),
            rgb_cms.convert_profile_fromto(data, 'BProPhoto', 'BsRGB'))

    def test_pipeline(self, deep, bundled, tmp_path):
        # the ICC profile stage keeps them; the output stage clips them
        data = self._data()[..., :3]
        img = RGBImage(data_np=data, logger=logger)
        pipeline = TestPipelineStages()._pipeline(img, 'BProPhoto', 'BsRGB')
        res = pipeline.get_data(pipeline[1])
        assert res.dtype == np.float32
        assert res.min() < -0.1 and res.max() > 1.0
        _, saved, _ = TestPipelineStages()._save(pipeline, tmp_path)
        assert saved.dtype == np.uint16
        np.testing.assert_allclose(saved / 65535, np.clip(res, 0.0, 1.0),
                                   atol=1e-5)


class TestPreview:
    """The viewer of the Pipeline plugin's preview stage (which draws the
    data with the Clip auto cuts and no color mapping) draws data of any
    depth."""

    def _draw(self, data):
        from ginga import AutoCuts, RGBMap
        v = CanvasView(logger=logger)
        v.configure(data.shape[1], data.shape[0])
        v.set_rgbmap(RGBMap.PassThruRGBMapper(logger))
        v.set_autocuts(AutoCuts.Clip(logger=logger))
        v.set_image(RGBImage(data_np=data, logger=logger))
        v.scale_to(1.0, 1.0)
        v.redraw_now(whence=0)
        return v.renderer.get_surface_as_array('RGB').astype(int)

    def test_depths(self):
        data8 = random_rgb((40, 60, 3))
        exp = self._draw(data8)
        np.testing.assert_array_equal(exp, data8)
        data16 = data8.astype(np.uint16) * 257
        np.testing.assert_array_equal(self._draw(data16), exp)
        data = (data8 / 255).astype(np.float32)
        np.testing.assert_array_equal(self._draw(data), exp)
        # floating point values outside 0.0-1.0 are drawn as 0.0 or 1.0
        data[:20] = data[:20] * 1.5 - 0.25
        np.testing.assert_array_equal(
            self._draw(data), self._draw(np.clip(data, 0.0, 1.0)))


class TestShaper:
    """Color conversion at any depth between matrix/TRC profiles
    (ginga.util.icc_shaper), as used by rgb_cms for data of more than 8
    bits per channel."""

    def _shaper(self, path):
        from ginga.util import icc_shaper
        with open(path, 'rb') as in_f:
            return icc_shaper.ShaperProfile(in_f.read())

    def test_curves(self, tmp_path):
        # the inverse of each kind of tone curve: power, table and
        # parametric (the bundled profiles)
        path = os.path.join(tmp_path, 'table.icc')
        make_rgb_profile(path, *ADOBE, table=True)
        bundled = os.path.join(rgb_cms.bundled_profile_dir, 'sRGB.icc')
        x = np.linspace(0, 1, 4097)
        for prof, kind in ((self._shaper(path), 'table'),
                           (self._shaper(bundled), 'para')):
            curve = prof.curves[0]
            assert curve.kind == kind
            # (away from the start of the table, which is flat: its first
            # values round to 0)
            ok = curve.forward(x) > 1e-4 if kind == 'table' else x >= 0
            np.testing.assert_allclose(curve.inverse(curve.forward(x))[ok],
                                       x[ok], atol=2e-5)
            # black and white stay black and white
            np.testing.assert_allclose(curve.inverse(np.array([0.0, 1.0])),
                                       [0.0, 1.0], atol=1e-7)
        # the parametric sRGB curve is the sRGB formula
        curve = self._shaper(bundled).curves[0]
        np.testing.assert_allclose(curve.forward(x), _srgb_decode(x),
                                   atol=1e-5)

    @pytest.mark.parametrize('dtype', [np.uint8, np.uint16])
    def test_exact(self, cms, dtype):
        from ginga.util import icc_shaper
        maxv = np.iinfo(dtype).max
        data = np.random.default_rng(3).integers(0, maxv, (50, 60, 4),
                                                 endpoint=True).astype(dtype)
        res = icc_shaper.convert(data, self._shaper(cms['TestWide']),
                                 self._shaper(cms['TestAdobe']))
        assert_close(res, exact_convert(data, cms['TestWide'],
                                        cms['TestAdobe'], 2.4, 2.2))
        # (alpha is passed through)
        np.testing.assert_array_equal(res[..., 3], data[..., 3])

    def test_float(self, cms):
        from ginga.util import icc_shaper
        data16 = random_rgb((50, 60, 3)).astype(np.uint16) * 257
        data = (data16 / 65535).astype(np.float32)
        res = icc_shaper.convert(data, self._shaper(cms['TestWide']),
                                 self._shaper(cms['TestAdobe']))
        assert res.dtype == np.float32
        exp = exact_convert(data16, cms['TestWide'], cms['TestAdobe'],
                            2.4, 2.2) / 65535
        np.testing.assert_allclose(res, exp, atol=2e-5)

    def test_lcms(self, cms):
        # 8-bit data: as LittleCMS (which, at 8 bits, is a little less
        # accurate for dark colors)
        from ginga.util import icc_shaper
        data = random_rgb((100, 100, 3))
        for src, dst in (('TestWide', 'TestAdobe'), ('TestAdobe', 'TestWide')):
            res = icc_shaper.convert(data, self._shaper(cms[src]),
                                     self._shaper(cms[dst])).astype(int)
            diff = np.abs(res - reference(data, cms[src], cms[dst]))
            assert diff.mean() < 0.05 and diff.max() <= 6

    def test_absolute(self, cms):
        # for v2 display profiles, the media white is taken to be D50 (as
        # LittleCMS does), so absolute is as relative colorimetric
        from ginga.util import icc_shaper
        data = random_rgb((40, 40, 3)).astype(np.uint16) * 257
        src, dst = self._shaper(cms['TestWide']), self._shaper(cms['TestAdobe'])
        np.testing.assert_array_equal(
            icc_shaper.convert(data, src, dst, intent='absolute_colorimetric'),
            icc_shaper.convert(data, src, dst))

    def test_not_shaper(self, cms, tmp_path):
        # a profile that is not matrix/TRC RGB (e.g. Lab) is not used for
        # data of more than 8 bits per channel
        from ginga.util import icc_shaper
        lab = ImageCms.ImageCmsProfile(ImageCms.createProfile('LAB'))
        with pytest.raises(icc_shaper.ShaperError):
            icc_shaper.ShaperProfile(lab.tobytes())
        path = os.path.join(tmp_path, 'Lab.icc')
        lab.profile.profile_description  # (it is a valid profile)
        with open(path, 'wb') as out_f:
            out_f.write(lab.tobytes())
        rgb_cms.profile_dict['Lab'] = Bunch.Bunch(name='Lab', path=path)
        assert rgb_cms.get_shaper('Lab') is None
        data = random_rgb((10, 10, 3)).astype(np.uint16)
        assert rgb_cms.convert_profile_fromto(data, 'TestWide', 'Lab') is data

    @pytest.mark.parametrize('dtype', [np.uint16, np.float32])
    def test_rgb_cms(self, cms, deep, dtype, monkeypatch):
        # rgb_cms converts 16-bit and float data (in bands on several
        # threads)
        data16 = random_rgb((700, 900, 4)).astype(np.uint16) * 257
        exp = exact_convert(data16, cms['TestWide'], cms['TestAdobe'],
                            2.4, 2.2)
        data = data16 if dtype == np.uint16 else (data16 / 65535).astype(dtype)
        res = rgb_cms.convert_profile_fromto(data, 'TestWide', 'TestAdobe')
        assert res.dtype == dtype
        if dtype == np.uint16:
            assert_close(res, exp)
        else:
            np.testing.assert_allclose(res, exp / 65535, atol=3e-5)
        monkeypatch.setattr(rgb_cms, 'num_threads', 4)
        monkeypatch.setattr(rgb_cms, '_min_band_pixels', 1000)
        np.testing.assert_array_equal(
            rgb_cms.convert_profile_fromto(data, 'TestWide', 'TestAdobe'),
            res)
        # soft proofing needs python-lcms2
        res = rgb_cms.convert_profile_fromto(data, 'TestWide', 'TestAdobe',
                                             proof_name='sRGB')
        assert (res is data) == (deep == 'shaper')
