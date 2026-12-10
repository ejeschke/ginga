import hashlib
import logging

import numpy as np
import pytest

from ginga import trcalc


class TestTrcalc:

    def _2ddata(self, shape, data_np=None):
        if data_np is None:
            data_np = np.asarray([min(i, j)
                                  for i in range(shape[0])
                                  for j in range(shape[1])])
        data_np = data_np.reshape(shape)
        return data_np

    def _3ddata(self, shape, data_np=None):
        if data_np is None:
            data_np = np.asarray([min(i, j, k)
                                  for i in range(shape[0])
                                  for j in range(shape[1])
                                  for k in range(shape[2])])
        data_np = data_np.reshape(shape)
        return data_np

    def test_get_scaled_cutout_wdht_view(self):

        data = self._2ddata((10, 10))
        p1 = (2, 2)
        p2 = (4, 4)
        nd = (8, 10)

        view, scales = trcalc.get_scaled_cutout_wdht_view(data.shape,
                                                          p1[0], p1[1],
                                                          p2[0], p2[1],
                                                          nd[0], nd[1])
        new_data = trcalc.fancy_index(data, view)
        assert new_data.shape == (10, 8)
        assert isinstance(new_data[0, 0], np.integer)
        res = 'dc025d4e14db5529c581cbe24f0616721bb33f63aabcfcc0d432edf00d8cdc2d'
        m = hashlib.sha256()
        m.update(str(new_data.tolist()).encode())
        assert m.hexdigest() == res

    def test_get_scaled_cutout_wdhtdp_view(self):

        data = self._3ddata((10, 10, 10))
        p1 = (0, 0, 0)
        p2 = (9, 9, 9)
        nd = (4, 4, 4)

        view, scales = trcalc.get_scaled_cutout_wdhtdp_view(data.shape,
                                                            p1, p2, nd)
        new_data = trcalc.fancy_index(data, view)
        assert new_data.shape == (4, 4, 4)
        assert isinstance(new_data[0, 0, 0], np.integer)
        res = 'c01c00af06fb2dc5c8cd6cf96927ba6ddd8d2caba3fc33074c9eaab5cc0ac498'
        m = hashlib.sha256()
        m.update(str(new_data.tolist()).encode())
        assert m.hexdigest() == res


def _overlay_ref(dstarr, pos, srcarr, dst_order, src_order, alpha, fill):
    """Straightforward overlay, to check trcalc.overlay_image_2d_np()."""
    dst = dstarr.astype(float)
    dmax = float(np.iinfo(dstarr.dtype).max
                 if np.issubdtype(dstarr.dtype, np.integer) else 1.0)
    smax = float(np.iinfo(srcarr.dtype).max
                 if np.issubdtype(srcarr.dtype, np.integer) else 1.0)
    x0, y0 = pos
    ht, wd = srcarr.shape[:2]
    for y in range(ht):
        for x in range(wd):
            dy, dx = y0 + y, x0 + x
            if not (0 <= dy < dst.shape[0] and 0 <= dx < dst.shape[1]):
                continue
            px = dict(zip(src_order, srcarr[y, x].astype(float)))
            a = px['A'] / smax if 'A' in src_order else alpha
            if fill and 'A' in dst_order:
                dst[dy, dx, dst_order.index('A')] = dmax
            for c in 'RGB':
                i = dst_order.index(c)
                dst[dy, dx, i] = a * px[c] + (1.0 - a) * dst[dy, dx, i]
    return dst.astype(dstarr.dtype)


class TestOverlay:

    def _check(self, dst_order, src_order, src_alpha=None, fill=True,
               alpha=1.0, pos=(3, 2), dtype=np.uint8, src_shape=(6, 7)):
        rng = np.random.default_rng(7)
        mx = np.iinfo(dtype).max
        dstarr = rng.integers(0, mx, (10, 12, len(dst_order)),
                              endpoint=True).astype(dtype)
        srcarr = rng.integers(0, mx, src_shape + (len(src_order),),
                              endpoint=True).astype(dtype)
        if 'A' in src_order:
            a_idx = src_order.index('A')
            srcarr[..., a_idx] = mx if src_alpha is None else src_alpha
        expected = _overlay_ref(dstarr, pos, srcarr, dst_order, src_order,
                                alpha, fill)
        out = trcalc.overlay_image_2d_np(dstarr.copy(), pos, srcarr,
                                         dst_order=dst_order,
                                         src_order=src_order,
                                         alpha=alpha, fill=fill)
        # the blend is computed in floating point and truncated
        np.testing.assert_allclose(out.astype(float), expected, atol=1)
        if src_alpha is None and alpha == 1.0:
            np.testing.assert_array_equal(out, expected)

    def test_opaque_same_order(self):
        self._check('RGBA', 'RGBA')
        self._check('BGRA', 'BGRA')
        self._check('ARGB', 'ARGB')

    def test_opaque_same_order_16bit(self):
        self._check('RGBA', 'RGBA', dtype=np.uint16)

    def test_opaque_no_fill_keeps_dst_alpha(self):
        self._check('RGBA', 'RGBA', fill=False)

    def test_opaque_other_order(self):
        self._check('RGBA', 'BGRA')
        self._check('BGRA', 'RGBA')

    def test_opaque_clipped_at_edges(self):
        self._check('RGBA', 'RGBA', pos=(-2, -3))
        self._check('RGBA', 'RGBA', pos=(8, 7))

    def test_partial_alpha_blends(self):
        self._check('RGBA', 'RGBA', src_alpha=128)
        self._check('RGBA', 'RGBA', src_alpha=254)

    def test_no_src_alpha(self):
        self._check('RGBA', 'RGB')
        self._check('RGBA', 'RGB', alpha=0.5)
        self._check('RGB', 'RGB')


class TestInterpolationFallback:
    """Without OpenCV, only 8-bit data can be smoothly interpolated."""

    args = (0, 0, 9, 9)

    @pytest.fixture(autouse=True)
    def no_opencv(self, monkeypatch):
        monkeypatch.setattr(trcalc, 'have_opencv', False)
        monkeypatch.setattr(trcalc, '_use', None)
        monkeypatch.setattr(trcalc, '_warned_interpolation', False)

    @pytest.mark.parametrize('func, size', [
        (trcalc.get_scaled_cutout_basic, (3.0, 3.0)),
        (trcalc.get_scaled_cutout_wdht, (30, 30))])
    def test_fallback(self, func, size, caplog):
        logger = logging.getLogger("TestInterpolationFallback")
        data = np.random.default_rng(1).random((10, 10))
        basic, _ = func(data, *self.args, *size)
        for i in range(3):
            res, scales = func(data, *self.args, *size,
                               interpolation='bicubic', logger=logger)
            assert scales == (3.0, 3.0)
            np.testing.assert_array_equal(res, basic)
        # warns only once
        assert len([rec for rec in caplog.records
                    if rec.levelno == logging.WARNING]) == 1

        # 8-bit data is still interpolated
        data = (data * 255).astype(np.uint8)
        basic, _ = func(data, *self.args, *size)
        res, _ = func(data, *self.args, *size, interpolation='bicubic')
        assert res.shape == basic.shape
        assert not np.array_equal(res, basic)

    def test_unknown_method(self):
        with pytest.raises(ValueError):
            trcalc.get_scaled_cutout_basic(np.zeros((10, 10)), *self.args,
                                           2.0, 2.0, interpolation='nonesuch')
