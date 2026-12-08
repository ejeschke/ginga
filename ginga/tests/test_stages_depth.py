"""Tests of Pipeline plugin stages (ginga.util.stages) with data of any
depth: 8-bit, 16-bit and floating point (0.0-1.0) RGB data."""
import logging

import numpy as np
import pytest

from ginga.RGBImage import RGBImage
from ginga.misc import Bunch
from ginga.util.pipeline import Pipeline
from ginga.util.stages.base import Stage
from ginga.util.stages.chmix import ChannelMixer
from ginga.util.stages.input import Input
from ginga.util.stages.whbal import WhiteBalance

logger = logging.getLogger('test_stages_depth')

DATA8 = np.random.default_rng(0).integers(0, 256, (30, 40, 3), dtype=np.uint8)


def as_dtype(data8, dtype):
    if dtype == np.uint8:
        return data8
    if dtype == np.uint16:
        return data8.astype(np.uint16) * 257
    return (data8 / 255).astype(dtype)


def scale_of(dtype):
    """The value of 1.0 (white) in data of `dtype`."""
    if np.issubdtype(dtype, np.integer):
        return np.iinfo(dtype).max
    return 1.0


def normalized(data):
    return data.astype(float) / scale_of(data.dtype)


def run(stages, data):
    pipeline = Pipeline(logger, [Input()] + stages)
    pipeline[0].set_image(RGBImage(data_np=data, logger=logger))
    return pipeline, pipeline.get_data(stages[-1])


DTYPES = [np.uint8, np.uint16, np.float32]


class TestWhiteBalance:

    def _stage(self, white, lum, dtype):
        st = WhiteBalance()
        sc = scale_of(dtype) / 255
        st.rval, st.gval, st.bval = [v * sc for v in white]
        st.lum = lum * sc
        return st

    @pytest.mark.parametrize('dtype', DTYPES)
    def test_neutral(self, dtype):
        # the white becomes a neutral gray of luminosity lum, and the other
        # colors are scaled the same way
        data = as_dtype(DATA8, dtype)
        white = (200, 180, 150)
        lum = 0.2126 * 200 + 0.7152 * 180 + 0.0722 * 150
        data[5, 6] = as_dtype(np.array([[white]], np.uint8), dtype)[0, 0]
        st = self._stage(white, lum, dtype)
        _, res = run([st], data)
        assert res.dtype == data.dtype
        np.testing.assert_allclose(normalized(res[5, 6]), lum / 255,
                                   atol=1 / 255)
        exp = normalized(data) * lum / np.array(white)
        if dtype != np.float32:
            exp = np.clip(exp, 0.0, 1.0)
        np.testing.assert_allclose(normalized(res), exp, atol=0.6 / 255)

    def test_8bit_default(self):
        # (8-bit data overflowed: it came out black)
        _, res = run([WhiteBalance()], DATA8)
        np.testing.assert_array_equal(res, DATA8)

    def test_float_unclipped(self):
        # floating point values above 1.0 are kept
        data = as_dtype(DATA8, np.float32)
        _, res = run([self._stage((128, 128, 128), 200, np.float32)], data)
        assert res.max() > 1.5

    def test_alpha(self):
        data = np.dstack([DATA8, np.full(DATA8.shape[:2], 77, np.uint8)])
        _, res = run([self._stage((200, 180, 150), 180, np.uint8)], data)
        np.testing.assert_array_equal(res[..., 3], 77)
        _, rgb = run([self._stage((200, 180, 150), 180, np.uint8)], DATA8)
        np.testing.assert_array_equal(res[..., :3], rgb)

    @pytest.mark.parametrize('data', [DATA8[..., 0], DATA8])
    def test_unchanged(self, data):
        # gray data, or a white of 0, leaves the data unchanged
        st = self._stage((200, 0, 150), 180, np.uint8)
        if data.ndim == 2:
            st.gval = 180
        _, res = run([st], data)
        assert res is data

    def _pick(self, st, x, y):
        st.picker_obj = Bunch.Bunch(points=[(x, y)])
        st.edit_cb(None, st.picker_obj)
        return st.rval, st.gval, st.bval

    @pytest.mark.parametrize('dtype', DTYPES)
    def test_pick(self, dtype):
        data = as_dtype(DATA8, dtype)
        st = WhiteBalance()
        pipeline, _ = run([st], data)
        exp = tuple(float(v) for v in data[7, 5])
        # pixel (5, 7) covers 4.5-5.5, 6.5-7.5
        assert self._pick(st, 5.0, 7.0) == exp
        assert self._pick(st, 4.6, 7.4) == exp
        exp = tuple(float(v) for v in data[7, 4])
        assert self._pick(st, 4.4, 7.0) == exp
        # (and the picked white is used)
        res = pipeline.get_data(st)
        np.testing.assert_allclose(normalized(res[7, 4]),
                                   st.lum / scale_of(dtype), atol=1 / 255)

    @pytest.mark.parametrize('pt', [(-3.0, 4.0), (4.0, -0.6), (39.6, 4.0),
                                    (4.0, 30.0)])
    def test_pick_outside(self, pt):
        st = WhiteBalance()
        run([st], DATA8)
        before = (st.rval, st.gval, st.bval)
        assert self._pick(st, *pt) == before

    def test_pick_resized(self):
        # the point is picked on the input image: not used if a stage
        # before changed the size of the image
        class Half(Stage):
            _stagename = 'half'

            def run(self, prev_stage):
                data = self.pipeline.get_data(prev_stage)
                self.pipeline.send(res_np=data[::2, ::2])

        st = WhiteBalance()
        run([Half(), st], DATA8)
        before = (st.rval, st.gval, st.bval)
        assert self._pick(st, 3.0, 3.0) == before

    def test_pick_moved(self, caplog):
        # a flip before it: the point is picked, with a warning
        from ginga.util.stages.flipswap import FlipSwap
        flip = FlipSwap()
        flip.flip_x = True
        st = WhiteBalance()
        run([flip, st], DATA8)
        with caplog.at_level(logging.WARNING, logger=logger.name):
            assert self._pick(st, 5.0, 7.0) == tuple(
                float(v) for v in DATA8[7, -6])
        assert 'flip-swap' in caplog.text
        # (not if it is bypassed)
        caplog.clear()
        flip.bypass(True)
        with caplog.at_level(logging.WARNING, logger=logger.name):
            self._pick(st, 5.0, 7.0)
        assert 'flip-swap' not in caplog.text


class TestSharpen:

    @pytest.mark.parametrize('dtype', DTYPES)
    def test_depths(self, dtype):
        pytest.importorskip('scipy')
        pytest.importorskip('cv2')
        from ginga.util.stages.sharpen import Sharpen
        # a smooth image (so that little is clipped)
        yy, xx = np.indices((30, 40))
        data8 = np.dstack([xx * 4 + 40, yy * 5 + 30,
                           (xx + yy) * 2 + 50]).astype(np.uint8)
        data8[10:20, 15:25] = 200
        _, exp = run([Sharpen()], data8)
        _, res = run([Sharpen()], as_dtype(data8, dtype))
        assert res.dtype == dtype
        assert np.any(res != as_dtype(data8, dtype))
        np.testing.assert_allclose(np.clip(normalized(res), 0.0, 1.0),
                                   normalized(exp), atol=1 / 255)


class TestChannelMixer:

    @pytest.mark.parametrize('dtype', DTYPES)
    def test_depths(self, dtype):
        data = as_dtype(DATA8, dtype)
        _, res = run([ChannelMixer()], data)
        assert res.dtype == dtype
        assert res.shape == data.shape[:2]
        _, exp = run([ChannelMixer()], DATA8)
        np.testing.assert_allclose(normalized(res), normalized(exp),
                                   atol=1 / 255)
