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


def make_rgb_profile(path, primaries, white, gamma):
    """Write a (v2, matrix/TRC) RGB ICC profile.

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

    curv = (b'curv\0\0\0\0' + struct.pack('>IH', 1, int(round(gamma * 256))) +
            b'\0\0')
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
    monkeypatch.setattr(rgb_cms, 'rendering_intent', 'perceptual')
    return profile_files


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
        np.zeros((10, 10, 3), dtype=np.uint16),
        np.zeros((10, 10, 3), dtype=np.float32)])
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

    def test_load_16bit(self, cms, tmp_path):
        # (only 8-bit images are converted)
        data = random_rgb((40, 50, 3)).astype(np.uint16) * 257
        path = os.path.join(tmp_path, 'image.tif')
        if not io_rgb.have_opencv:
            pytest.skip("needs OpenCv")
        import cv2
        cv2.imwrite(path, data[..., ::-1])
        img = self._load(path, 'opencv')
        np.testing.assert_array_equal(img.get_data(), data)


class TestDisplay:
    """The viewer converts what it shows from the working profile to the
    output profile."""

    def _render(self, rot=0.0, flip=False, profile=None):
        v = CanvasView(logger=logger)
        v.configure(200, 150)
        v.enable_autozoom('off')
        v.enable_autocuts('off')
        v.set_bg(0.2, 0.3, 0.4)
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
        saved = Image.open(path)
        return data, np.asarray(saved), saved.info.get('icc_profile')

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

    def test_16bit(self, cms, tmp_path):
        # 16-bit data is reduced to 8 bits for the conversion and for
        # saving, rather than wrapping around
        from ginga.util.stages.render import to_depth
        data16 = random_rgb((30, 40, 3)).astype(np.uint16) * 257 + 100
        img = RGBImage(data_np=data16, logger=logger)
        data8 = to_depth(data16, np.uint8)
        assert np.abs(data8.astype(int) - data16 // 257).max() <= 1

        pipeline = self._pipeline(img, 'TestWide', 'TestAdobe')
        data, saved, icc = self._save(pipeline, tmp_path)
        np.testing.assert_array_equal(
            data, reference(data8, cms['TestWide'], cms['TestAdobe']))

        # (and without conversion)
        pipeline = self._pipeline(img)
        data, saved, icc = self._save(pipeline, tmp_path)
        assert data.dtype == np.uint16
        np.testing.assert_array_equal(saved, data8)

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
    import cv2
    import zlib
    cv2.imwrite(path, data16[..., ::-1])
    if icc_profile is not None:
        with open(path, 'rb') as in_f:
            png = in_f.read()
        body = b'icc\0\0' + zlib.compress(icc_profile)
        chunk = (struct.pack('>I', len(body)) + b'iCCP' + body +
                 struct.pack('>I', zlib.crc32(b'iCCP' + body) & 0xffffffff))
        # after the signature (8 bytes) and IHDR chunk (25 bytes)
        with open(path, 'wb') as out_f:
            out_f.write(png[:33] + chunk + png[33:])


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
    def test_16bit(self, cms, tmp_path, with_profile):
        # a 16-bit image is loaded as it is (it can't be converted), with
        # its profile in the header
        data16 = random_rgb((30, 40, 3)).astype(np.uint16) * 257 + 100
        path = os.path.join(tmp_path, 'image.png')
        icc = self._profile_bytes(cms['TestWide']) if with_profile else None
        save_png16(path, data16, icc)
        img = self._load(path)
        assert img.get_order() == 'RGB'
        np.testing.assert_array_equal(img.get_data(), data16)
        assert img.get_header().get('icc_profile', None) == icc
        assert (rgb_cms.get_image_profile(img.get_header()) ==
                ('TestWide' if with_profile else None))

    def test_16bit_pipeline(self, cms, tmp_path):
        # the ICC profile stage converts a 16-bit image from its own
        # profile (reduced to 8 bits), and it is saved with the profile it
        # was converted to
        data16 = random_rgb((30, 40, 3)).astype(np.uint16) * 257 + 100
        path = os.path.join(tmp_path, 'image.png')
        save_png16(path, data16, self._profile_bytes(cms['TestWide']))
        img = self._load(path)
        stages = TestPipelineStages()
        pipeline = stages._pipeline(img, 'image', 'TestAdobe')
        data, saved, icc = stages._save(pipeline, tmp_path)
        from ginga.util.stages.render import to_depth
        np.testing.assert_array_equal(
            data, reference(to_depth(data16, np.uint8), cms['TestWide'],
                            cms['TestAdobe']))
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
