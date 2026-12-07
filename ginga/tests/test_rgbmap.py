"""Unit tests for RGBMap.RGBMapper color-depth (resolution) handling.

These cover the decoupling of the pseudocolor *distribution resolution*
(``color_depth``) from the RGB *output* depth (``bpp``): the color/
intensity/distribution tables are sized to ``2 ** color_depth`` while the
produced RGB stays at ``2 ** bpp`` (8-bit for the display).
"""

import logging

import numpy as np
import pytest

from ginga.RGBMap import RGBMapper
from ginga.misc import Settings

logger = logging.getLogger('test_rgbmap')


def _mapper(bpp=8, color_depth=None, cmap='rainbow', algo='linear'):
    rgb = RGBMapper(logger, bpp=bpp, color_depth=color_depth)
    rgb.set_color_algorithm(algo)
    rgb.set_color_map(cmap)
    return rgb


def _distinct(rgb):
    """Number of distinct output colors across the whole index range."""
    n = rgb.get_hash_size()
    out = rgb.get_rgb_array(np.arange(n, dtype=np.uint32))
    return len(np.unique(out[:, :3], axis=0))


class TestColorDepth:

    def test_default_is_8bit(self):
        rgb = _mapper(bpp=8)
        assert rgb.bpp == 8 and rgb.color_depth == 8
        assert rgb.maxc == 255 and rgb.res_maxc == 255
        assert rgb.get_hash_size() == 256
        out = rgb.get_rgb_array(np.arange(256, dtype=np.uint32))
        assert out.dtype == np.uint8
        assert out[:, :3].max() <= 255

    def test_decoupled_resolution_keeps_8bit_output(self):
        rgb = _mapper(bpp=8, color_depth=12)
        # resolution is 12-bit, output stays 8-bit
        assert rgb.color_depth == 12
        assert rgb.res_maxc == 4095 and rgb.maxc == 255
        assert rgb.get_hash_size() == 4096
        out = rgb.get_rgb_array(np.arange(4096, dtype=np.uint32))
        assert out.dtype == np.uint8
        assert out[:, :3].max() <= 255

    def test_higher_depth_more_distinct_colors(self):
        # a colorful map gains many more distinct colors with higher depth
        d8 = _distinct(_mapper(color_depth=8, cmap='rainbow'))
        d12 = _distinct(_mapper(color_depth=12, cmap='rainbow'))
        assert d8 <= 256
        assert d12 > 2 * d8

    def test_gray_barely_affected_by_depth(self):
        # a short-RGB-path map (gray) can't gain much beyond 256 8-bit colors
        d8 = _distinct(_mapper(color_depth=8, cmap='gray'))
        d12 = _distinct(_mapper(color_depth=12, cmap='gray'))
        assert abs(d12 - d8) <= 5

    def test_color_depth_clamped_to_bpp(self):
        rgb = _mapper(bpp=8)
        rgb.set_color_depth(4)
        assert rgb.color_depth == 8 and rgb.res_maxc == 255

    def test_set_color_depth_preserves_colormap_and_roundtrips(self):
        rgb = _mapper(bpp=8, cmap='rainbow')
        d8 = _distinct(rgb)
        rgb.set_color_depth(12)
        d12 = _distinct(rgb)
        # color map preserved (still colorful) and resolution increased
        assert d12 > 2 * d8
        # going back reproduces the original 8-bit result exactly
        rgb.set_color_depth(8)
        assert _distinct(rgb) == d8

    def test_settings_drive_color_depth(self):
        st = Settings.SettingGroup(logger=logger)
        st.set(color_depth=12)
        rgb = RGBMapper(logger, settings=st)
        assert rgb.color_depth == 12 and rgb.res_maxc == 4095
        assert rgb.maxc == 255

    def test_output_stays_uint8_across_depths(self):
        for cd in (8, 10, 12, 16):
            rgb = _mapper(bpp=8, color_depth=cd)
            out = rgb.get_rgb_array(
                np.arange(rgb.get_hash_size(), dtype=np.uint32))
            assert out.dtype == np.uint8

    @pytest.mark.parametrize('bpp,out_dtype', [(8, np.uint8), (16, np.uint16)])
    def test_output_dtype_follows_bpp(self, bpp, out_dtype):
        rgb = _mapper(bpp=bpp)
        out = rgb.get_rgb_array(
            np.arange(rgb.get_hash_size(), dtype=np.uint32))
        assert out.dtype == out_dtype

    def test_get_rgb_index_range(self):
        rgb = _mapper(bpp=8, color_depth=12)
        # valid indices span the resolution range
        assert len(rgb.get_rgb(0)) == 3
        assert len(rgb.get_rgb(rgb.res_maxc)) == 3
        with pytest.raises(Exception):
            rgb.get_rgb(rgb.res_maxc + 1)


def _index_image(rgb, dtype=np.uint32, shape=(37, 53)):
    """An image of indexes covering the whole range, plus some out of it."""
    n = rgb.get_hash_size()
    rng = np.random.default_rng(42)
    hi = min(np.iinfo(dtype).max, 2 * n)
    idx = rng.integers(0, hi, size=shape, endpoint=True).astype(dtype)
    idx.ravel()[:min(n, idx.size)] = np.arange(min(n, idx.size))
    return idx


class TestLookupTable:
    """The fast path of get_rgb_array() (one take through a table) must
    give exactly what the general path gives."""

    def _check(self, rgb, idx, order):
        expected = rgb._get_rgb_array(idx, order=order)
        out = rgb.get_rgb_array(idx, order=order)
        assert rgb._lut is not None
        assert out.dtype == expected.dtype
        assert out.shape == expected.shape
        np.testing.assert_array_equal(out, expected)
        return out

    @pytest.mark.parametrize('bpp,color_depth', [(8, 8), (8, 12), (8, 16),
                                                 (16, 16)])
    @pytest.mark.parametrize('order', ['RGBA', 'BGRA', 'ARGB', 'RGB', 'BGR'])
    def test_matches_general_path(self, bpp, color_depth, order):
        rgb = _mapper(bpp=bpp, color_depth=color_depth, cmap='rainbow3')
        self._check(rgb, _index_image(rgb), order)

    @pytest.mark.parametrize('algo', ['linear', 'log', 'power', 'sqrt',
                                      'squared', 'asinh', 'sinh'])
    def test_distributions(self, algo):
        rgb = _mapper(cmap='heat', algo=algo)
        self._check(rgb, _index_image(rgb), 'RGBA')

    @pytest.mark.parametrize('dtype', [np.uint8, np.uint16, np.uint32,
                                       np.uint64, np.int16, np.int64])
    def test_index_dtypes(self, dtype):
        rgb = _mapper(cmap='heat')
        idx = _index_image(rgb, dtype=dtype)
        if np.issubdtype(dtype, np.signedinteger):
            idx[0, :5] = -np.arange(1, 6)
        if dtype == np.uint64:
            # e.g. a NaN cast to uint64
            idx[0, :3] = [2 ** 63, 2 ** 64 - 1, 2 ** 32]
        self._check(rgb, idx, 'RGBA')

    def test_table_follows_changes(self):
        rgb = _mapper(cmap='gray')
        idx = _index_image(rgb)
        first = self._check(rgb, idx, 'RGBA')
        changes = [lambda: rgb.set_color_map('rainbow3'),
                   lambda: rgb.set_intensity_map('neg'),
                   lambda: rgb.set_color_algorithm('log'),
                   lambda: rgb.t_.set(contrast=0.8, brightness=0.3),
                   lambda: rgb.t_.set(color_map_rot_pct=0.25),
                   lambda: rgb.invert_cmap(),
                   lambda: rgb.set_hash_size(1024),
                   lambda: rgb.set_color_depth(12),
                   ]
        for change in changes:
            change()
            out = self._check(rgb, _index_image(rgb), 'RGBA')
            assert not np.array_equal(out, first)
            first = out
        # the table is cached while nothing changes
        lut = rgb._lut
        rgb.get_rgb_array(idx, order='RGBA')
        assert rgb._lut is lut

    def test_histeq_uses_general_path(self):
        rgb = _mapper(cmap='heat', algo='histeq')
        idx = _index_image(rgb)
        out = rgb.get_rgb_array(idx, order='RGBA')
        assert rgb._lut is None
        np.testing.assert_array_equal(
            out, rgb._get_rgb_array(idx, order='RGBA'))
