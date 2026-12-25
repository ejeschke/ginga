"""Unit Tests for the cmap.py functions"""

import re

import numpy as np
import pytest

import ginga.cmap
from ginga.cmap import ColorMap


class TestCmap:

    def setup_class(self):
        pass

    def test_ColorMap_init(self):
        test_clst = tuple([(x, x, x)
                           for x in np.linspace(0, 1, ginga.cmap.min_cmap_len)])
        test_color_map = ColorMap('test-name', test_clst)

        expected = 'test-name'
        actual = test_color_map.name
        assert expected == actual

        expected = ginga.cmap.min_cmap_len
        actual = len(test_color_map.clst)
        assert expected == actual

        expected = (0.0, 0.0, 0.0)
        actual = test_color_map.clst[0]
        assert np.allclose(expected, actual)

        expected = (1.0, 1.0, 1.0)
        actual = test_color_map.clst[-1]
        assert np.allclose(expected, actual)

    def test_ColorMap_init_exception(self):
        # a ColorMap needs one of clst / ctrl_pts / fn
        from ginga.cmap import ColorMapError
        with pytest.raises(ColorMapError):
            ColorMap('test-name')

    def test_cmaps(self):
        count = 0
        for attribute_name in dir(ginga.cmap):
            if attribute_name.startswith('cmap_'):
                count = count + 1

        expected = count
        actual = len(ginga.cmap.cmaps)  # Can include matplotlib colormaps
        assert expected <= actual

    def test_add_cmap(self):
        test_clst = tuple([(x, x, x)
                           for x in np.linspace(0, 1, ginga.cmap.min_cmap_len)])
        ginga.cmap.add_cmap('test-name', test_clst)

        expected = ColorMap('test-name', test_clst)
        actual = ginga.cmap.cmaps['test-name']
        assert expected.name == actual.name
        assert expected.clst == actual.clst

        # Teardown
        del ginga.cmap.cmaps['test-name']

    def test_add_cmap_exception(self):
        # a colormap now accepts any length >= 2 (interpolated as needed);
        # fewer than 2 entries is the error case
        test_clst = ((0.5, 0.5, 0.5), )
        with pytest.raises(ValueError):
            ginga.cmap.add_cmap('test-name', test_clst)

    def test_add_cmap_two_entries(self):
        # a 2-entry map is valid and interpolates to any resolution
        ginga.cmap.add_cmap('test-2', ((0.0, 0.0, 0.0), (1.0, 1.0, 1.0)))
        cm = ginga.cmap.cmaps['test-2']
        mid = cm.get_colors(3)[1]
        assert np.allclose(mid, (0.5, 0.5, 0.5))
        del ginga.cmap.cmaps['test-2']

    def test_get_cmap(self):
        test_clst = tuple([(x, x, x)
                           for x in np.linspace(0, 1, ginga.cmap.min_cmap_len)])
        ginga.cmap.add_cmap('test-name', test_clst)

        expected = ColorMap('test-name', test_clst)
        actual = ginga.cmap.get_cmap('test-name')
        assert expected.name == actual.name
        assert expected.clst == actual.clst

        # Teardown
        del ginga.cmap.cmaps['test-name']

    def test_get_cmap_exception(self):
        with pytest.raises(KeyError):
            ginga.cmap.get_cmap('non-existent-name')

    def test_get_names(self):
        names = []
        for attribute_name in dir(ginga.cmap):
            if attribute_name.startswith('cmap_'):
                names.append(attribute_name[5:])

        expected = set(names)
        actual = set(ginga.cmap.get_names())  # Can include matplotlib names
        assert expected <= actual

    # TODO: Add tests for matplotlib functions


class TestColorMapResolution:
    """Resolution-independent sampling via ColorMap.get_colors()."""

    def test_get_colors_identity(self):
        # sampling a discrete map at its own length returns it unchanged
        cm = ginga.cmap.get_cmap('rainbow')
        got = cm.get_colors(ginga.cmap.min_cmap_len)
        ref = np.asarray(cm.clst, dtype=float)[:, :3]
        assert got.shape == ref.shape
        np.testing.assert_allclose(got, ref)

    def test_get_colors_interpolates(self):
        cm = ginga.cmap.get_cmap('rainbow')
        clst = np.asarray(cm.clst, dtype=float)
        hi = cm.get_colors(65536)
        assert hi.shape == (65536, 3)
        # endpoints preserved; values stay in range
        np.testing.assert_allclose(hi[0], clst[0, :3])
        np.testing.assert_allclose(hi[-1], clst[-1, :3])
        assert hi.min() >= 0.0 and hi.max() <= 1.0

    def test_from_control_points(self):
        cm = ColorMap.from_control_points(
            'cp', [(0.0, (0, 0, 0)), (0.5, (1, 0, 0)), (1.0, (1, 1, 1))])
        c = cm.get_colors(5)
        np.testing.assert_allclose(c[0], (0, 0, 0))
        np.testing.assert_allclose(c[2], (1, 0, 0))     # midpoint control
        np.testing.assert_allclose(c[4], (1, 1, 1))
        # a discrete .clst is derived for backward compatibility
        assert len(cm.clst) == ginga.cmap.min_cmap_len

    def test_from_function(self):
        cm = ColorMap.from_function(
            'fn', lambda x: np.stack([x, x, x], axis=-1))
        c = cm.get_colors(3)
        np.testing.assert_allclose(c, [(0, 0, 0), (0.5, 0.5, 0.5),
                                       (1, 1, 1)])

    def test_matplotlib_cmap_smooth_and_mpl_free(self):
        mpl = pytest.importorskip('matplotlib')
        if not ginga.cmap.has_cmap('viridis'):
            pytest.skip('viridis not registered')
        cm = ginga.cmap.get_cmap('viridis')
        # captured as a discrete list -- retains no matplotlib reference
        assert cm._fn is None
        # 256-sample reproduces matplotlib's native lookup table
        old = mpl.colormaps['viridis'](np.arange(256) / 255.0)[:, :3]
        np.testing.assert_allclose(cm.get_colors(256), old, atol=1e-12)
        # interpolates to higher resolution (not re-quantized to 256)
        assert len(np.unique(cm.get_colors(65536), axis=0)) > 256


class TestDS9Colormaps:
    """The DS9-derived maps are stored as authoritative piecewise-linear
    control points (see ``cmap._ds9_segmented``)."""

    names = ['gray', 'ramp', 'red', 'green', 'blue', 'heat',
             'ds9_cool', 'ds9_a', 'ds9_b', 'ds9_bb', 'ds9_he']

    def test_backed_by_control_points(self):
        for name in self.names:
            cm = ginga.cmap.get_cmap(name)
            assert cm._ctrl_pts is not None, name
            assert cm._fn is None, name

    def test_endpoints_and_range(self):
        for name in self.names:
            colors = ginga.cmap.get_cmap(name).get_colors(256)
            assert colors.shape == (256, 3)
            assert colors.min() >= 0.0 and colors.max() <= 1.0

    def test_gray_is_linear_ramp(self):
        colors = ginga.cmap.get_cmap('gray').get_colors(256)
        ramp = np.linspace(0.0, 1.0, 256)
        for c in range(3):
            np.testing.assert_allclose(colors[:, c], ramp, atol=1e-6)

    def test_red_has_no_blue_or_green(self):
        # authoritative DS9 'red' is a pure red ramp (the old baked array had
        # a spurious ~2/255 blue tail)
        colors = ginga.cmap.get_cmap('red').get_colors(256)
        assert colors[:, 1].max() == 0.0
        assert colors[:, 2].max() == 0.0
        np.testing.assert_allclose(colors[:, 0], np.linspace(0, 1, 256),
                                   atol=1e-6)

    def test_resolution_independent(self):
        # sampling at higher resolution yields more distinct colors (no 256 cap)
        cm = ginga.cmap.get_cmap('ds9_a')
        assert len(np.unique(cm.get_colors(4096), axis=0)) > 256

# END


class TestColorMapFiles:
    """Color maps read from files (YAML, and the DS9 .sao and .lut
    formats)."""

    def _write(self, tmp_path, fname, text):
        path = tmp_path / fname
        path.write_text(text)
        return path

    def _colors(self, cm, n=11):
        return cm.get_colors(n)

    def test_yaml_several_maps(self, tmp_path):
        path = self._write(tmp_path, 'maps.yml', """
- name: evenly
  colors: [black, '#ff0000', [1.0, 1.0, 1.0]]
- name: at_nodes
  nodes: [0.0, 0.8, 1.0]
  colors: [black, red, white]
- name: bands
  colors: [red, green, blue, white]
  interpolate: false
- name: channels
  description: a jump in red at 0.5
  red: [[0, 0], [0.5, 0, 1], [1, 1]]
  green: [[0, 0], [1, 1]]
  blue: [[0, 1], [1, 0]]
""")
        cms = {cm.name: cm for cm in ginga.cmap.read_cmaps(path)}
        assert sorted(cms) == ['at_nodes', 'bands', 'channels', 'evenly'], \
            "every color map of the file should be read"

        x = np.linspace(0, 1, 5)
        ev = cms['evenly'].get_colors(5)
        assert np.allclose(ev[:, 0], [0, 0.5, 1, 1, 1]), \
            "colors without nodes should be spread evenly and interpolated"
        assert np.allclose(ev[:, 1], [0, 0, 0, 0.5, 1])

        an = cms['at_nodes'].get_colors(11)
        assert np.isclose(an[8, 0], 1.0) and np.isclose(an[4, 0], 0.5), \
            "colors should be at their nodes, interpolated between them"

        bd = cms['bands'].get_colors(8)
        expected = [(1, 0, 0)] * 2 + [(0, 1, 0)] * 2 + [(0, 0, 1)] * 2 + \
            [(1, 1, 1)] * 2
        assert np.allclose(bd, expected, atol=0.01), \
            "interpolate: false should show the colors as equal bands"

        ch = cms['channels']
        vals = ch.get_colors(1001)
        assert np.isclose(vals[499, 0], 0.0, atol=0.01) and \
            np.isclose(vals[501, 0], 1.0, atol=0.01), \
            "[x, y0, y1] should make a jump from y0 to y1 at x"
        assert np.allclose(ch.get_colors(5)[:, 2], 1 - x), \
            "a channel should interpolate between its points"
        assert np.allclose(ch.clst[0], (0, 0, 1)) and \
            len(ch.clst) == ginga.cmap.min_cmap_len, \
            "a color map from a file should have the usual clst"

    def test_yaml_single_map(self, tmp_path):
        path = self._write(tmp_path, 'one.yaml',
                           "name: one\ncolors: [black, white]\n")
        assert [cm.name for cm in ginga.cmap.read_cmaps(path)] == ['one'], \
            "a file can hold just one color map, as a mapping"

    @pytest.mark.parametrize('text, msg', [
        ("- colors: [black, white]", "needs a 'name'"),
        ("- name: a\n  colors: [black]", "at least 2 colors"),
        ("- name: a\n  colors: [black, nosuchcolor]", "unknown color"),
        ("- name: a\n  colors: [black, [2, 0, 0]]", "numbers in 0..1"),
        ("- name: a\n  colors: [black, white]\n  nodes: [0, 0.5]",
         "positions must go from 0 to 1"),
        ("- name: a\n  colors: [black, white]\n  nodes: [0]",
         "as many 'nodes'"),
        ("- name: a\n  colors: [black, white]\n  nodes: [0, 1]\n"
         "  interpolate: false", "'nodes' needs interpolation"),
        ("- name: a\n  red: [[0, 0], [1, 1]]", "all of 'red'"),
        ("- name: a\n  red: [[0, 0], [1, 1]]\n  green: [[0, 0], [1, 1]]\n"
         "  blue: [[0, 1], [0.6, 0], [0.4, 1], [1, 1]]", "without decreasing"),
        ("- name: a\n  colours: [black, white]", "unknown key(s): colours"),
        ("- name: a\n  colors: [black, white]\n- name: a\n"
         "  colors: [white, black]", "more than once"),
        ("- name: a\n  colors: [black, white\n", "not valid YAML"),
        ("just text", "needs a color map"),
    ])
    def test_yaml_errors(self, tmp_path, text, msg):
        path = self._write(tmp_path, 'bad.yml', text)
        with pytest.raises(ginga.cmap.ColorMapError, match=re.escape(msg)):
            ginga.cmap.read_cmaps(path)

    def test_ds9_sao(self, tmp_path):
        # DS9's "heat", as DS9 writes it
        path = self._write(tmp_path, 'myheat.sao', """\
# SAOimage color table
PSEUDOCOLOR
RED:
(0.0,0.0)(0.34,1.0)(1.0,1.0)
GREEN:
(0.0,0.0)(1.0,1.0)
BLUE:
(0.0,0.0)(0.65,0.0)(0.98,1.0)(1.0,1.0)
""")
        (cm,) = ginga.cmap.read_cmaps(path)
        assert cm.name == 'myheat', "a .sao map should be named after its file"
        assert np.allclose(cm.get_colors(256), ginga.cmap.get_cmap(
            'heat').get_colors(256), atol=1e-6), \
            "DS9's heat read from a .sao file should match ginga's heat"

    def test_ds9_sao_points_held_to_ends(self, tmp_path):
        path = self._write(tmp_path, 'part.sao',
                           "RED:\n(0.2,0.5)(0.8,1)\nGREEN:\n(0,0)(1,1)\n"
                           "BLUE:\n(0,0)(1,0)\n")
        (cm,) = ginga.cmap.read_cmaps(path)
        red = cm.get_colors(11)[:, 0]
        assert np.isclose(red[0], 0.5) and np.isclose(red[-1], 1.0), \
            "as in DS9, the end values of a channel should hold to 0 and 1"

    def test_ds9_sao_error(self, tmp_path):
        path = self._write(tmp_path, 'bad.sao', "RED:\n(0,0)(1,1)\n")
        with pytest.raises(ginga.cmap.ColorMapError, match='GREEN'):
            ginga.cmap.read_cmaps(path)

    def test_ds9_lut(self, tmp_path):
        path = self._write(tmp_path, 'mylut.lut',
                           "0.0 0.0 0.0\n0.5 0.25 1.0\n1.0 1.0 1.0\n")
        (cm,) = ginga.cmap.read_cmaps(path)
        assert cm.name == 'mylut', "a .lut map should be named after its file"
        assert np.allclose(cm.get_colors(3), [[0, 0, 0], [0.5, 0.25, 1],
                                              [1, 1, 1]]), \
            "the colors of a .lut file should be read"

        path = self._write(tmp_path, 'bytes.lut', "0 0 0\n255 128 0\n")
        (cm,) = ginga.cmap.read_cmaps(path)
        assert np.allclose(cm.get_colors(2)[1], (1, 128 / 255, 0)), \
            "a .lut with values to 255 should be scaled to 0..1"

        path = self._write(tmp_path, 'bad.lut', "0 0 0\n1 1\n")
        with pytest.raises(ginga.cmap.ColorMapError, match='line 2'):
            ginga.cmap.read_cmaps(path)

    def test_load_cmaps_dir(self, tmp_path):
        d = tmp_path / 'colormaps'
        d.mkdir()
        self._write(d, 'a.yml', "- name: test_user_a\n  colors: [red, blue]\n"
                    "- name: test_user_b\n  colors: [blue, red]\n")
        self._write(d, 'b.lut', "0 0 0\n1 1 1\n")
        self._write(d, 'c.yml', "- name: test_user_c\n  colors: [red]\n")
        self._write(d, 'notes.txt', "not a color map")
        try:
            with pytest.warns(UserWarning, match='c.yml'):
                names = ginga.cmap.load_cmaps_dir(d)
            assert names == ['test_user_a', 'test_user_b', 'b'], \
                "the valid files should be loaded, in the order of their names"
            assert all(ginga.cmap.has_cmap(n) for n in names), \
                "the loaded color maps should be added"
            assert not ginga.cmap.has_cmap('test_user_c'), \
                "a file that isn't valid should be skipped"
            assert 'test_user_a' in ginga.cmap.get_names()
        finally:
            for name in ('test_user_a', 'test_user_b', 'b'):
                ginga.cmap.cmaps.pop(name, None)

        assert ginga.cmap.load_cmaps_dir(tmp_path / 'nosuchdir') == [], \
            "a missing folder should add nothing"

    def test_load_cmaps_replaces(self, tmp_path):
        path = self._write(tmp_path, 'gray.yml',
                           "name: test_replace\ncolors: [red, blue]\n")
        ginga.cmap.add_cmap('test_replace', [(0, 0, 0), (1, 1, 1)])
        try:
            assert ginga.cmap.load_cmaps(path) == ['test_replace']
            assert np.allclose(ginga.cmap.get_cmap('test_replace').clst[0],
                               (1, 0, 0)), \
                "a loaded color map should replace one of the same name"
        finally:
            ginga.cmap.cmaps.pop('test_replace', None)

    def test_unknown_suffix(self, tmp_path):
        path = self._write(tmp_path, 'map.json', "{}")
        with pytest.raises(ginga.cmap.ColorMapError, match='format'):
            ginga.cmap.read_cmaps(path)


def test_missing_cmap_falls_back_to_gray():
    from ginga.misc import Settings, log
    from ginga.RGBMap import RGBMapper
    logger = log.get_logger('test', null=True)
    settings = Settings.SettingGroup(logger=logger)
    settings.set(color_map='no_such_color_map')
    rgbmap = RGBMapper(logger, settings=settings)
    assert rgbmap.get_cmap().name == 'gray', \
        "a missing color map (e.g. in saved preferences) should fall " \
        "back to gray"


def test_rv_adds_user_cmaps(tmp_path):
    # what the reference viewer does at startup (no GUI toolkit needed)
    from ginga.misc import log
    from ginga.rv.main import add_user_cmaps
    cmap_dir = tmp_path / 'colormaps'
    cmap_dir.mkdir()
    (cmap_dir / 'mine.yml').write_text(
        "name: test_rv_user\ncolors: [red, blue]\n")
    try:
        names = add_user_cmaps(str(tmp_path), log.get_logger('test', null=True))
        assert names == ['test_rv_user'] and \
            ginga.cmap.has_cmap('test_rv_user'), \
            "the color maps in the colormaps folder of the configuration " \
            "folder should be added"
    finally:
        ginga.cmap.cmaps.pop('test_rv_user', None)
    assert add_user_cmaps(str(tmp_path / 'nosuch'),
                          log.get_logger('test', null=True)) == [], \
        "without a colormaps folder nothing should be added"
