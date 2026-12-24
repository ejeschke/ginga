"""Tests of the coordinate system and the format of the grid of WCSAxes,
which follow those chosen for the viewer (its ``wcs_coords`` and
``wcs_display`` settings) unless given (issue #504)."""

import logging
import re

import numpy as np
import pytest
from astropy.io import fits

from ginga.AstroImage import AstroImage
from ginga.canvas.types.astro import WCSAxes
from ginga.pilw.ImageViewPil import CanvasView
from ginga.util import wcs

logger = logging.getLogger('test_wcsaxes')
logger.addHandler(logging.NullHandler())

# (the seconds, and their fraction, are shown only if the spacing of the
# lines needs them)
SEXAGESIMAL_HOURS = re.compile(r'^\d\d:\d\d(:\d\d(\.\d+)?)?$')
SEXAGESIMAL_DEGREES = re.compile(r'^\d\d\d:\d\d(:\d\d(\.\d+)?)?$')
SEXAGESIMAL_LAT = re.compile(r'^[+-]\d\d:\d\d(:\d\d(\.\d+)?)?$')
DEGREES = re.compile(r'^\d+(\.\d+)?$')
DEGREES_LAT = re.compile(r'^[+-]\d+(\.\d+)?$')


def make_image(ctype=('RA---TAN', 'DEC--TAN'), crval=(150.0, 20.0)):
    hdr = fits.Header()
    hdr.update(CTYPE1=ctype[0], CTYPE2=ctype[1], CRVAL1=crval[0],
               CRVAL2=crval[1], CRPIX1=100.5, CRPIX2=100.5, CDELT1=-0.001,
               CDELT2=0.001, CUNIT1='deg', CUNIT2='deg')
    if ctype[0].startswith('RA'):
        hdr['RADESYS'] = 'ICRS'
    image = AstroImage(logger=logger)
    image.load_hdu(fits.PrimaryHDU(np.zeros((200, 200), dtype=np.float32),
                                   header=hdr))
    return image


def make_viewer(image, **settings):
    viewer = CanvasView(logger)
    viewer.configure_surface(400, 400)
    viewer.set_image(image)
    viewer.get_settings().set(**settings)
    return viewer


def draw_axes(viewer, **kwargs):
    """Draw a WCSAxes in `viewer`; return its lines and its labels (of the
    lines of constant longitude, then of constant latitude)."""
    axes = WCSAxes(**kwargs)
    viewer.get_canvas().add(axes)
    viewer.redraw_now(whence=0)
    return axes, *split(axes)


def split(axes):
    paths = [obj for obj in axes.objects if obj.kind == 'path']
    labels = [obj for obj in axes.objects if obj.kind == 'text']
    lon_lbls = [obj.text for obj in labels if obj.crdaxis == 1]
    lat_lbls = [obj.text for obj in labels if obj.crdaxis == 0]
    return paths, lon_lbls, lat_lbls


def assert_grid_in(image, paths, system):
    """Each line of the grid is one of constant longitude or latitude in
    coordinate system `system`."""
    assert len(paths) > 0, "the grid has lines"
    for path in paths:
        lon, lat = wcs.sky_coords(image, path.points, system=system)
        # (across longitude 0/360)
        lon = (lon - lon[0] + 180.0) % 360.0 - 180.0
        dev_arcsec = min(np.ptp(lon), np.ptp(lat)) * 3600
        assert dev_arcsec < 1e-3, \
            "each line is one of constant %s longitude or latitude" % (system)


def test_follows_viewer_settings():
    """By default, the grid is in the coordinate system and the format
    chosen for the viewer."""
    image = make_image()
    for system in ('icrs', 'galactic'):
        viewer = make_viewer(image, wcs_coords=system,
                             wcs_display='sexagesimal')
        axes, paths, lon_lbls, lat_lbls = draw_axes(viewer)
        assert axes.get_system_and_format(viewer) == (system, 'sexagesimal'), \
            "the system and format are those of the viewer"
        assert_grid_in(image, paths, system)
        lon_pat = SEXAGESIMAL_HOURS if system == 'icrs' else SEXAGESIMAL_DEGREES
        assert all(lon_pat.match(lbl) for lbl in lon_lbls), \
            "longitude in hours for icrs, in degrees for galactic: %s" % lon_lbls
        assert all(SEXAGESIMAL_LAT.match(lbl) for lbl in lat_lbls), \
            "sexagesimal latitude: %s" % lat_lbls

    viewer = make_viewer(image, wcs_coords='fk5', wcs_display='degrees')
    axes, paths, lon_lbls, lat_lbls = draw_axes(viewer)
    assert_grid_in(image, paths, 'fk5')
    assert all(DEGREES.match(lbl) for lbl in lon_lbls), \
        "longitude in decimal degrees: %s" % lon_lbls
    assert all(DEGREES_LAT.match(lbl) for lbl in lat_lbls), \
        "latitude in signed decimal degrees: %s" % lat_lbls


def test_defaults_without_viewer_settings():
    """A viewer that has no WCS settings gets a grid in ICRS, labeled in
    sexagesimal (as before there were settings)."""
    image = make_image()
    viewer = CanvasView(logger)
    viewer.configure_surface(400, 400)
    viewer.set_image(image)
    for name in ('wcs_coords', 'wcs_display'):
        assert viewer.get_settings().get(name, None) is None, \
            "a plain viewer has no %s setting" % (name)
    axes, paths, lon_lbls, lat_lbls = draw_axes(viewer)
    assert axes.get_system_and_format(viewer) == ('icrs', 'sexagesimal'), \
        "ICRS and sexagesimal without settings"
    assert_grid_in(image, paths, 'icrs')
    assert all(SEXAGESIMAL_HOURS.match(lbl) for lbl in lon_lbls), \
        "RA in hours: %s" % lon_lbls


def test_parameters_override_viewer_settings():
    """The system and format given to the object override those of the
    viewer."""
    image = make_image()
    viewer = make_viewer(image, wcs_coords='icrs', wcs_display='sexagesimal')
    axes, paths, lon_lbls, lat_lbls = draw_axes(viewer, system='galactic',
                                                format='degrees')
    assert axes.get_system_and_format(viewer) == ('galactic', 'degrees'), \
        "the parameters are used"
    assert_grid_in(image, paths, 'galactic')
    assert all(DEGREES.match(lbl) for lbl in lon_lbls), \
        "longitude in decimal degrees: %s" % lon_lbls

    # only the one that is not given comes from the viewer
    axes = WCSAxes(format='degrees')
    assert axes.get_system_and_format(viewer) == ('icrs', 'degrees'), \
        "the system comes from the viewer, the format from the parameter"


@pytest.mark.parametrize('system', ['icrs', 'galactic'])
def test_image_not_in_icrs(system):
    """A grid is drawn on an image whose WCS is not ICRS (it had no lines:
    the grid was found in ICRS and taken for the image's own coordinates)."""
    image = make_image(ctype=('GLON-TAN', 'GLAT-TAN'), crval=(120.0, 10.0))
    viewer = make_viewer(image, wcs_coords=system)
    axes, paths, lon_lbls, lat_lbls = draw_axes(viewer)
    assert_grid_in(image, paths, system)


def test_redrawn_when_settings_change():
    """The grid is made again when the settings of the viewer change."""
    image = make_image()
    viewer = make_viewer(image, wcs_coords='icrs', wcs_display='sexagesimal')
    axes, paths, lon_lbls, lat_lbls = draw_axes(viewer)
    assert all(SEXAGESIMAL_HOURS.match(lbl) for lbl in lon_lbls), \
        "RA in hours: %s" % lon_lbls

    viewer.get_settings().set(wcs_coords='galactic', wcs_display='degrees')
    viewer.redraw_now(whence=0)
    paths, lon_lbls, lat_lbls = split(axes)
    assert_grid_in(image, paths, 'galactic')
    assert all(DEGREES.match(lbl) for lbl in lon_lbls), \
        "the labels follow the new settings: %s" % lon_lbls


def test_label_precision():
    """Labels in degrees have enough decimals to tell the lines apart."""
    image = make_image()
    viewer = make_viewer(image, wcs_coords='icrs', wcs_display='degrees')
    axes, paths, lon_lbls, lat_lbls = draw_axes(viewer)
    for lbls in (lon_lbls, lat_lbls):
        assert len(set(lbls)) == len(lbls), \
            "the labels of the lines differ: %s" % lbls


def test_dec_deg_to_str_fraction():
    """dec_deg_to_str shows the fraction of the seconds (it always showed
    00)."""
    dec = 20.0 + 3.0 / 60 + 48.43 / 3600
    assert wcs.dec_deg_to_str(dec) == '+20:03:48.43', \
        "the fraction of a second is shown"
    assert wcs.dec_deg_to_str(-dec) == '-20:03:48.43', \
        "the sign and the fraction of a second are shown"


def messages(axes):
    return [obj for obj in axes.objects
            if obj.kind == 'text' and obj.crdaxis is None]


def assert_message(viewer, axes, text):
    """`axes` shows only `text`, in the middle of `viewer` (issue #505)."""
    assert [obj.text for obj in axes.objects] == [text], \
        "only %r is shown, in place of the grid" % (text)
    msg, = messages(axes)
    cr = viewer.renderer.setup_cr(msg)
    cr.set_font_from_shape(msg)
    wd_px, ascent, descent = cr.text_metrics(msg.text)
    win_wd, win_ht = viewer.get_window_size()
    assert msg.x + wd_px * 0.5 == pytest.approx(win_wd * 0.5), \
        "the message is centered across the viewer"
    assert msg.y - (ascent - descent) * 0.5 == pytest.approx(win_ht * 0.5), \
        "the message is centered up and down the viewer"


def drawn(viewer):
    viewer.redraw_now(whence=0)
    return viewer.renderer.get_surface_as_array('RGB').copy()


@pytest.mark.parametrize('from_fits', [True, False])
def test_no_wcs_message(from_fits):
    """An image with no WCS gets "NO WCS" in place of the grid, and it is
    drawn."""
    data = np.zeros((200, 200), dtype=np.float32)
    image = AstroImage(logger=logger)
    if from_fits:
        # (astropy makes a WCS even if the header has no WCS keywords)
        image.load_hdu(fits.PrimaryHDU(data))
    else:
        image.set_data(data)
    viewer = make_viewer(image)
    viewer.set_bg(0, 0, 0)
    viewer.cut_levels(0, 1)
    before = drawn(viewer)
    axes = WCSAxes(color='white')
    viewer.get_canvas().add(axes)
    after = drawn(viewer)
    assert_message(viewer, axes, 'NO WCS')
    assert not np.array_equal(before, after), "the message is drawn"

    # it is not a label, so it is not hidden with them
    axes.show_label = False
    axes.sync_state()
    assert messages(axes)[0].alpha == 1.0, "the message is still shown"
    assert np.array_equal(drawn(viewer), after), "the message is still drawn"


def test_bad_wcs_message_to_sky(monkeypatch):
    """"BAD WCS" is shown if the WCS fails to give the sky coordinates of
    the view."""
    image = make_image()

    def fail(*args, **kwargs):
        raise wcs.WCSError("conversion failed")

    monkeypatch.setattr(image.wcs, 'datapt_to_system', fail)
    viewer = make_viewer(image)
    axes, paths, lon_lbls, lat_lbls = draw_axes(viewer)
    assert_message(viewer, axes, 'BAD WCS')


def test_bad_wcs_message_to_data(monkeypatch):
    """"BAD WCS" is shown if the WCS fails to give the data points of every
    line of the grid."""
    image = make_image()

    def fail(*args, **kwargs):
        raise wcs.WCSError("conversion failed")

    monkeypatch.setattr(wcs, 'sky_to_data', fail)
    viewer = make_viewer(image)
    axes, paths, lon_lbls, lat_lbls = draw_axes(viewer)
    assert_message(viewer, axes, 'BAD WCS')


def test_no_message_with_good_wcs():
    """A good WCS gets the grid, and no message."""
    viewer = make_viewer(make_image())
    axes, paths, lon_lbls, lat_lbls = draw_axes(viewer)
    assert len(paths) > 0 and messages(axes) == [], \
        "the grid is drawn without a message"


def test_viewers_sharing_a_canvas(monkeypatch):
    """Viewers that share a canvas (e.g. a channel's and the Pan plugin's)
    each get a grid in their own coordinate system, and drawing one doesn't
    make the grid of the other again."""
    image = make_image()
    main = make_viewer(image, wcs_coords='galactic', wcs_display='degrees')
    other = CanvasView(logger)
    other.configure_surface(200, 200)
    other.set_canvas(main.get_canvas())
    other.set_image(image)
    calls = []
    calc_axes = WCSAxes._calc_axes

    def counted(self, viewer, *args):
        calls.append(viewer)
        return calc_axes(self, viewer, *args)

    # (a canvas object keeps its attributes apart, so the method is
    # replaced in the class)
    monkeypatch.setattr(WCSAxes, '_calc_axes', counted)
    axes = WCSAxes()
    # (adding it draws it in both viewers)
    main.get_canvas().add(axes)
    for viewer in (main, other, main, other):
        viewer.redraw_now(whence=0)
        paths, lon_lbls, lat_lbls = split(axes)
        if viewer is main:
            assert all(DEGREES.match(lbl) for lbl in lon_lbls), \
                "galactic degrees in the main viewer: %s" % lon_lbls
        else:
            assert all(SEXAGESIMAL_HOURS.match(lbl) for lbl in lon_lbls), \
                "ICRS hours in the other viewer: %s" % lon_lbls
    assert calls == [main, other], \
        "each viewer's grid is made once, not again for each redraw"

    axes.clear_grids()
    main.redraw_now(whence=0)
    assert calls == [main, other, main], \
        "clear_grids() makes the grid again"


def make_view(crval, cdelt=0.001, wcs_display='sexagesimal'):
    image = make_image(crval=crval)
    image.wcs.wcs.wcs.cdelt = (-cdelt, cdelt)
    viewer = make_viewer(image, wcs_coords='icrs', wcs_display=wcs_display)
    return image, viewer


def test_across_longitude_zero():
    """A view across RA 0/360 gets a grid over just that view, labeled
    continuously across 0."""
    image, viewer = make_view((0.02, 20.0))
    axes, paths, lon_lbls, lat_lbls = draw_axes(viewer)
    assert_grid_in(image, paths, 'icrs')
    assert any(lbl.startswith('23:59') for lbl in lon_lbls) and \
        any(lbl.startswith('00:00') for lbl in lon_lbls), \
        "lines on both sides of RA 0: %s" % lon_lbls
    assert len(lon_lbls) <= axes.num_ra + 2, \
        "the lines of RA span the view, not the whole sky: %s" % lon_lbls


@pytest.mark.parametrize('dec', [89.95, -89.97])
def test_pole_in_view(dec):
    """A view of a pole gets lines of RA all around it, meeting at it, and
    circles of declination about it, drawn only in the view."""
    image, viewer = make_view((30.0, dec))
    axes, paths, lon_lbls, lat_lbls = draw_axes(viewer)
    assert sorted(lon_lbls) == ['%02d:00' % h for h in range(0, 24, 3)], \
        "lines of RA every 3 hours about the pole: %s" % lon_lbls
    assert len(lat_lbls) > 0 and \
        all(lbl.startswith('+89' if dec > 0 else '-89') for lbl in lat_lbls), \
        "circles of declination about the pole: %s" % lat_lbls
    (x1, y1), (x2, y2) = viewer.get_limits()
    for path in paths:
        lon, lat = wcs.sky_coords(image, path.points, system='icrs')
        dlon = (lon - lon[0] + 180.0) % 360.0 - 180.0
        assert min(np.ptp(dlon), np.ptp(lat)) * 3600 < 0.01, \
            "each line is one of constant RA or declination"
        assert np.all((path.points[:, 0] >= x1) & (path.points[:, 0] <= x2) &
                      (path.points[:, 1] >= y1) & (path.points[:, 1] <= y2)), \
            "lines are drawn only in the view"
        seg = np.hypot(*np.diff(path.points, axis=0).T)
        assert seg.max() < 30, \
            "a line that leaves the view isn't joined across the gap"


@pytest.mark.parametrize('wcs_display', ['sexagesimal', 'degrees'])
def test_round_steps(wcs_display):
    """The lines are at round values, evenly spaced, and labeled no more
    precisely than their spacing needs."""
    image, viewer = make_view((150.0, 20.0), cdelt=0.025,
                              wcs_display=wcs_display)
    axes, paths, lon_lbls, lat_lbls = draw_axes(viewer)
    if wcs_display == 'degrees':
        lons = sorted(float(lbl) for lbl in lon_lbls)
        lats = sorted(float(lbl) for lbl in lat_lbls)
    else:
        def value(lbl):
            parts = [abs(float(part)) for part in lbl.split(':')]
            val = sum(part / 60.0 ** i for i, part in enumerate(parts))
            return -val if lbl.startswith('-') else val
        lons = sorted(value(lbl) * 15.0 for lbl in lon_lbls)
        lats = sorted(value(lbl) for lbl in lat_lbls)
        assert all(len(lbl.split(':')) == 2 for lbl in lon_lbls + lat_lbls), \
            "labels of lines whole minutes apart have no seconds"
    for vals in (lons, lats):
        steps = np.diff(vals)
        assert len(vals) >= 3 and np.allclose(steps, steps[0]), \
            "the lines are evenly spaced: %s" % vals
        assert np.allclose(np.asarray(vals) / steps[0],
                           np.round(np.asarray(vals) / steps[0])), \
            "the lines are at multiples of their spacing: %s" % vals


def test_labels_round_up():
    """Labels round up into the next minute, degree or hour (not, e.g.,
    "19:59:60")."""
    from ginga.canvas.types.astro import _lat_label, _lon_label
    assert _lat_label(19.9999999, 'dms', 1.0 / 60) == '+20:00', \
        "the latitude rounds up to the next degree"
    assert _lat_label(-19.9999999, 'dms', 1.0 / 3600) == '-20:00:00', \
        "a negative latitude rounds up to the next degree"
    assert _lon_label(359.9999999, 'hms', 15.0 / 60) == '00:00', \
        "RA rounds up to 0 hours"
    assert _lon_label(359.9999999, 'dms', 1.0) == '000:00', \
        "a longitude rounds up to 0 degrees"
    assert _lon_label(359.9999999, 'decimal', 0.1) == '0.0', \
        "a decimal longitude rounds up to 0"


def make_plugin(viewer, **settings):
    """A WCSAxes plugin for `viewer`, with plugin settings `settings`."""
    from unittest import mock
    from ginga.canvas.CanvasObject import get_canvas_types
    from ginga.misc import Settings
    from ginga.rv.plugins.WCSAxes import WCSAxes as WCSAxesPlugin

    prefs = Settings.Preferences(basefolder='/nonexistent', logger=logger)
    prefs.create_category('plugin_WCSAxes').set(**settings)
    fv = mock.Mock(logger=logger)
    fv.get_preferences.return_value = prefs
    fv.get_draw_classes.return_value = get_canvas_types()
    plugin = WCSAxesPlugin(fv, viewer)
    # (what build_gui() sets up for the choices)
    plugin.system_names = plugin._choices('system')
    plugin.format_names = plugin._choices('format')
    viewer.get_canvas().add(plugin.canvas)
    return plugin


def test_plugin_controls():
    """The plugin's WCS Coords and WCS Display choices: "Channel" (the
    default) follows the channel's settings, and another choice overrides
    them."""
    image = make_image()
    viewer = make_viewer(image, wcs_coords='icrs', wcs_display='sexagesimal')
    plugin = make_plugin(viewer)
    axes = plugin.axes
    assert (axes.system, axes.format) == (None, None), \
        "the grid follows the channel by default"
    viewer.redraw_now(whence=0)
    assert axes.get_system_and_format(viewer) == ('icrs', 'sexagesimal'), \
        "the channel's system and format"

    # choose galactic and degrees for the grid
    plugin.set_wcs_coords_cb(None, plugin.system_names.index('galactic') + 1)
    plugin.set_wcs_display_cb(None, plugin.format_names.index('degrees') + 1)
    viewer.redraw_now(whence=0)
    paths, lon_lbls, lat_lbls = split(axes)
    assert_grid_in(image, paths, 'galactic')
    assert all(DEGREES.match(lbl) for lbl in lon_lbls), \
        "the grid is labeled in degrees: %s" % lon_lbls

    # a change of the channel's settings doesn't change the choices
    viewer.get_settings().set(wcs_coords='fk5', wcs_display='sexagesimal')
    viewer.redraw_now(whence=0)
    assert axes.get_system_and_format(viewer) == ('galactic', 'degrees'), \
        "the choices made in the plugin override the channel's"

    # back to "Channel"
    plugin.set_wcs_coords_cb(None, 0)
    plugin.set_wcs_display_cb(None, 0)
    viewer.redraw_now(whence=0)
    paths, lon_lbls, lat_lbls = split(axes)
    assert_grid_in(image, paths, 'fk5')
    assert all(SEXAGESIMAL_HOURS.match(lbl) for lbl in lon_lbls), \
        "the grid follows the channel again: %s" % lon_lbls


def test_plugin_settings():
    """The plugin's wcs_coords and wcs_display settings (e.g. from
    plugin_WCSAxes.cfg) set the grid's, even ones that Preferences doesn't
    offer."""
    viewer = make_viewer(make_image(), wcs_coords='icrs')
    plugin = make_plugin(viewer, wcs_coords='galactic', wcs_display='degrees')
    assert (plugin.axes.system, plugin.axes.format) == ('galactic', 'degrees'), \
        "the settings set the system and format of the grid"

    plugin = make_plugin(viewer, wcs_coords='nosuchsystem')
    assert plugin.system_names[-1] == 'nosuchsystem', \
        "a system not offered in Preferences is offered too"
    plugin.set_wcs_coords_cb(None, 0)
    plugin.set_wcs_coords_cb(None, len(plugin.system_names))
    assert plugin.axes.system == 'nosuchsystem', \
        "it can be chosen again after choosing another"
