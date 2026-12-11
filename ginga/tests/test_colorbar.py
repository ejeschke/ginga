"""Tests for the canvas ColorBar rendering across color depths.

The color bar must render the *whole* color map regardless of the
distribution resolution (``color_depth``), and must not draw more color
swatches than the bar is wide (which would be both wrong and slow at
color depths > 8).
"""

import logging
import warnings

import numpy as np
import pytest

from ginga.pilw.ImageViewPil import CanvasView
from ginga.canvas.types import utils
from ginga import cmap as gcmap
from ginga import RGBMap


class TestColorBar:

    def setup_class(self):
        self.logger = logging.getLogger("TestColorBar")

    def _make_viewer(self, width=512, height=36, cmap='rainbow'):
        v = CanvasView(logger=self.logger)
        v.configure_surface(width, height)
        v.enable_autozoom('off')
        v.enable_autocuts('off')
        v.cut_levels(0.0, 100.0)
        rgbmap = v.get_rgbmap()
        rgbmap.set_cmap(gcmap.get_cmap(cmap))
        cbar = utils.ColorBar(offset=0, height=height, rgbmap=rgbmap,
                              showrange=False)
        v.get_canvas().add(cbar, tag='colorbar')
        return v, rgbmap

    def _mid_row(self, v):
        v.redraw_now(whence=0)
        arr = v.get_image_as_array()[:, :, :3]
        return arr[arr.shape[0] // 2]

    def test_spans_full_colormap_at_all_depths(self):
        # the ends of the bar are the ends of the color map, regardless
        # of color depth
        v, rgbmap = self._make_viewer()
        rgbmap.set_color_depth(8)
        row8 = self._mid_row(v)
        first8, last8 = row8[0].astype(int), row8[-1].astype(int)
        # The ends must land on the *same ends of the color map* at every
        # depth.  We allow a small tolerance rather than exact equality: the
        # map is sampled at a different resolution per depth and the very last
        # pixel column is subject to rasterization rounding, so the endpoint
        # color can wobble by a few levels across platforms.  The original bug
        # (only ~1/16 of the map shown) put the far end on a completely
        # different hue, hundreds of levels away, so this still catches it.
        for depth in (10, 12, 16):
            rgbmap.set_color_depth(depth)
            row = self._mid_row(v)
            assert np.allclose(row[0].astype(int), first8, atol=16)
            assert np.allclose(row[-1].astype(int), last8, atol=16)

    def test_higher_depth_shows_more_distinct_colors(self):
        # a wide bar reveals more of a colorful map's gradient at higher depth
        v, rgbmap = self._make_viewer(width=512, cmap='rainbow')
        rgbmap.set_color_depth(8)
        d8 = len(np.unique(self._mid_row(v), axis=0))
        rgbmap.set_color_depth(12)
        d12 = len(np.unique(self._mid_row(v), axis=0))
        assert d12 > d8

    def test_swatches_bounded_by_bar_width(self):
        # distinct colors can never exceed the bar's pixel width, even at
        # very high color depth (this is what keeps drawing fast)
        width = 300
        v, rgbmap = self._make_viewer(width=width, cmap='rainbow')
        rgbmap.set_color_depth(16)
        distinct = len(np.unique(self._mid_row(v), axis=0))
        assert distinct <= width

    def test_showrange_renders_without_error(self):
        v = CanvasView(logger=self.logger)
        v.configure_surface(512, 48)
        v.enable_autozoom('off')
        v.enable_autocuts('off')
        v.cut_levels(0.0, 100.0)
        rgbmap = v.get_rgbmap()
        rgbmap.set_cmap(gcmap.get_cmap('rainbow'))
        cbar = utils.ColorBar(offset=0, height=36, rgbmap=rgbmap,
                              showrange=True)
        v.get_canvas().add(cbar, tag='colorbar')
        for depth in (8, 12, 16):
            rgbmap.set_color_depth(depth)
            v.redraw_now(whence=0)
            # just assert we produced an image of the expected shape
            arr = v.get_image_as_array()
            assert arr.shape[0] > 0 and arr.shape[1] == 512


@pytest.mark.parametrize('cls,args', [
    (utils.ColorBar, ()),
    (utils.DrawableColorBarP, ((0.2, 0.4), (0.8, 0.6))),
    (utils.DrawableColorBar, (0.2, 0.4, 0.8, 0.6))])
def test_optimize_is_deprecated(cls, args):
    # it has no effect: passing it, with any value, warns once, at
    # the caller; not passing it does not warn
    for value in (True, False):
        with pytest.warns(DeprecationWarning, match="optimize") as record:
            cls(*args, optimize=value)
        assert len(record) == 1
        assert record[0].filename == __file__

    with warnings.catch_warnings():
        warnings.simplefilter('error')
        cls(*args)


class TestColorMapName:
    """The color map of a drawable color bar: `rgbmap`, `cm_name` or that
    of the viewer, in that order."""

    # NOTE: use only color maps that are built in to Ginga; others (e.g.
    # 'viridis') are there only if matplotlib is installed

    def setup_method(self):
        self.errors = []
        self.viewer = CanvasView(logger=logging.getLogger("TestColorMapName"))
        # (the message, formatted as logging would)
        self.viewer.logger.error = lambda msg, *args, **kw: \
            self.errors.append((msg % args if args else msg,))
        self.viewer.configure(300, 60)
        self.viewer.cut_levels(0.0, 100.0)
        self.viewer.set_color_map('heat')

    def bar(self, **kwargs):
        kwargs.setdefault('showrange', False)
        obj = utils.DrawableColorBar(0, 0, 256, 60, coord='window',
                                     linewidth=0, **kwargs)
        self.viewer.get_canvas().add(obj)
        return obj

    def shows(self, name):
        self.viewer.redraw_now(whence=0)
        arr = self.viewer.renderer.get_surface_as_array('RGB')
        row = arr[30, 10:246].astype(int)
        colors = np.asarray(gcmap.get_cmap(name).get_colors(256)) * 255
        return np.abs(row - colors[10:246]).max() <= 12

    def test_default_follows_viewer(self):
        # (including as the Drawing plugin makes one, from the metadata)
        param = [p for p in utils.DrawableColorBar.get_params_metadata()
                 if p.name == 'cm_name'][0]
        assert param.default is None
        assert None in param.valid and 'rainbow' in param.valid
        self.bar(cm_name=param.default)
        assert self.shows('heat')
        self.viewer.set_color_map('rainbow')
        assert self.shows('rainbow')

    def test_cm_name(self):
        obj = self.bar(cm_name='rainbow')
        assert self.shows('rainbow')
        # the viewer's is not affected, nor followed
        assert self.viewer.get_rgbmap().get_cmap().name == 'heat'
        self.viewer.set_color_map('gray')
        assert self.shows('rainbow')
        # can be changed
        obj.cm_name = 'heat'
        assert self.shows('heat')
        obj.cm_name = None
        assert self.shows('gray')

    def test_cm_rgbmap_is_reused(self):
        obj = self.bar(cm_name='rainbow')
        rgbmap = obj.get_draw_rgbmap(self.viewer)
        assert obj.get_draw_rgbmap(self.viewer) is rgbmap
        self.viewer.get_rgbmap().set_color_depth(12)
        assert obj.get_draw_rgbmap(self.viewer) is not rgbmap

    def test_rgbmap_comes_first(self):
        rgbmap = RGBMap.RGBMapper(self.viewer.logger)
        rgbmap.set_cmap(gcmap.get_cmap('gray'))
        self.bar(cm_name='rainbow', rgbmap=rgbmap)
        assert self.shows('gray')

    def test_unknown_name(self):
        # shows the viewer's, and reports it only once
        self.bar(cm_name='no-such-map')
        assert self.shows('heat') and self.shows('heat')
        assert len(self.errors) == 1 and 'no-such-map' in self.errors[0][0]

    def test_range_is_distributed_as_in_viewer(self):
        # the labels do not depend on which color map is shown
        self.viewer.get_settings().set(color_algorithm='log')
        labels = []
        for cm_name in (None, 'rainbow'):
            self.viewer.get_canvas().delete_all_objects()
            self.bar(cm_name=cm_name, showrange=True)
            self.viewer.redraw_now(whence=0)
            arr = self.viewer.renderer.get_surface_as_array('RGB')
            labels.append(arr[-12:].copy())
        assert len(np.unique(labels[0])) > 1
        assert np.array_equal(labels[0], labels[1])
