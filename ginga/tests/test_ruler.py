"""Tests of the Ruler's coordinate system ('system') and the directions of
its legs ('legs')."""
import logging
import math

import numpy as np
import pytest
from astropy.io import fits
from astropy.coordinates import SkyCoord
import astropy.units as u

from ginga.AstroImage import AstroImage
from ginga.pilw.ImageViewPil import CanvasView
from ginga.util import wcs


def _image(ctype1, ctype2, crval, rot_deg=0.0):
    hdr = fits.Header()
    c, s = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))
    hdr.update(CTYPE1=ctype1, CTYPE2=ctype2, CRVAL1=crval[0],
               CRVAL2=crval[1], CRPIX1=100.5, CRPIX2=100.5,
               CD1_1=-0.001 * c, CD1_2=0.001 * s,
               CD2_1=0.001 * s, CD2_2=0.001 * c)
    image = AstroImage(logger=logging.getLogger("TestRuler"))
    image.load_hdu(fits.PrimaryHDU(np.zeros((200, 200)), header=hdr))
    return image


@pytest.fixture
def eq_image():
    # an equatorial image near the Galactic center, rotated on the sky
    return _image('RA---TAN', 'DEC--TAN', (266.4, -28.9), rot_deg=30.0)


P1, P2 = (20.0, 30.0), (170.0, 160.0)


def test_sky_coords(eq_image):
    pts = [P1, P2]
    lon, lat = wcs.sky_coords(eq_image, pts)
    for i, (x, y) in enumerate(pts):
        assert (lon[i], lat[i]) == pytest.approx(eq_image.pixtoradec(x, y))

    glon, glat = wcs.sky_coords(eq_image, pts, system='galactic')
    c = SkyCoord(lon * u.deg, lat * u.deg, frame='icrs').galactic
    assert glon == pytest.approx(c.l.deg)
    assert glat == pytest.approx(c.b.deg)


@pytest.mark.parametrize('system', [None, 'icrs', 'galactic',
                                    'barycentricmeanecliptic'])
def test_sky_to_data(eq_image, system):
    pts = np.array([P1, P2, (100.0, 0.0)])
    lon, lat = wcs.sky_coords(eq_image, pts, system=system)
    xy = wcs.sky_to_data(eq_image, lon, lat, system=system)
    assert xy == pytest.approx(pts, abs=1e-5)


def test_pixel_legs_same_lengths_in_any_system(eq_image):
    # (an angle on the sky doesn't depend on the coordinate system)
    native = wcs.get_ruler_distances(eq_image, P1, P2)
    assert native.legs == 'pixel' and native.system == 'icrs'
    gal = wcs.get_ruler_distances(eq_image, P1, P2, system='galactic')
    for key in ('dh_deg', 'dx_deg', 'dy_deg'):
        assert gal[key] == pytest.approx(native[key], rel=1e-6)
    # but the ends are in that system
    assert gal.system == 'galactic'
    c = SkyCoord(native.ra_org * u.deg, native.dec_org * u.deg,
                 frame='icrs').galactic
    assert (gal.ra_org, gal.dec_org) == pytest.approx((c.l.deg, c.b.deg))
    # and the corner is that of the pixel axes
    assert (gal.heel_x, gal.heel_y) == (P2[0], P1[1])


@pytest.mark.parametrize('system', [None, 'galactic'])
def test_wcs_legs(eq_image, system):
    res = wcs.get_ruler_distances(eq_image, P1, P2, system=system,
                                  legs='wcs')
    assert res.legs == 'wcs'
    # the corner is at the longitude of the end, the latitude of the start
    lon, lat = wcs.sky_coords(eq_image, [(res.heel_x, res.heel_y)],
                              system=system)
    assert lon[0] == pytest.approx(res.ra_dst, abs=1e-8)
    assert lat[0] == pytest.approx(res.dec_org, abs=1e-8)
    assert (res.ra_heel, res.dec_heel) == (res.ra_dst, res.dec_org)

    # one leg is along the parallel, the other along the meridian
    assert tuple(res.xleg[0]) == P1 and tuple(res.yleg[-1]) == P2
    assert tuple(res.xleg[-1]) == tuple(res.yleg[0])
    _, lat = wcs.sky_coords(eq_image, res.xleg, system=system)
    assert lat == pytest.approx(res.dec_org, abs=1e-8)
    lon, _ = wcs.sky_coords(eq_image, res.yleg, system=system)
    assert lon == pytest.approx(res.ra_dst, abs=1e-8)

    dlon = (res.ra_dst - res.ra_org + 180) % 360 - 180
    assert res.dx_deg == pytest.approx(
        abs(dlon) * math.cos(math.radians(res.dec_org)))
    assert res.dy_deg == pytest.approx(abs(res.dec_dst - res.dec_org))
    # the diagonal is the same either way
    assert res.dh_deg == pytest.approx(
        wcs.get_ruler_distances(eq_image, P1, P2).dh_deg)


def test_wcs_legs_differ_by_system(eq_image):
    eq = wcs.get_ruler_distances(eq_image, P1, P2, legs='wcs')
    gal = wcs.get_ruler_distances(eq_image, P1, P2, system='galactic',
                                  legs='wcs')
    assert (eq.heel_x, eq.heel_y) != pytest.approx((gal.heel_x,
                                                    gal.heel_y), abs=1)
    # (on a small ruler, the legs are almost at right angles)
    for res in (eq, gal):
        assert math.hypot(res.dx_deg, res.dy_deg) == pytest.approx(
            res.dh_deg, rel=1e-3)


def test_no_wcs():
    res = wcs.get_ruler_distances(None, P1, P2, system='galactic',
                                  legs='wcs')
    assert res.dh_deg is None and res.legs == 'pixel'
    assert res.dh_pix == pytest.approx(math.hypot(150, 130))


class TestRulerObject:

    def make(self, image, **kwargs):
        from ginga.canvas.types.astro import Ruler
        viewer = CanvasView(logger=logging.getLogger("TestRuler"))
        viewer.configure(200, 200)
        viewer.set_image(image)
        obj = Ruler(*P1, *P2, **kwargs)
        viewer.get_canvas().add(obj)
        return viewer, obj

    def test_ends_by_system(self, eq_image):
        viewer, obj = self.make(eq_image)
        text = obj.get_ruler_distances(viewer)
        # sexagesimal RA and Dec
        assert text.b.startswith('17:4') and ', -2' in text.b
        obj.system = 'galactic'
        text = obj.get_ruler_distances(viewer)
        # degrees of galactic longitude and latitude
        lon, lat = (float(v) for v in text.b.split(','))
        assert (lon, lat) == pytest.approx(
            (text.res.ra_org, text.res.dec_org), abs=1e-6)

    def test_galactic_image_ends_in_degrees(self):
        # (not in hours, as though they were RA)
        viewer, obj = self.make(_image('GLON-TAN', 'GLAT-TAN', (10.0, 1.0)))
        text = obj.get_ruler_distances(viewer)
        lon, lat = (float(v) for v in text.b.split(','))
        assert lon == pytest.approx(10.08, abs=0.01)

    @pytest.mark.parametrize('legs', ['pixel', 'wcs'])
    def test_draw(self, eq_image, legs):
        viewer, obj = self.make(eq_image, legs=legs, system='galactic',
                                showplumb=True, showends=True)
        errors = []
        viewer.logger.error = lambda *args, **kw: errors.append(args)
        paths = []
        renderer = viewer.renderer
        setup_cr = renderer.setup_cr

        def setup(shape):
            cr = setup_cr(shape)
            draw_path = cr.draw_path

            def path(cpoints, **kw):
                paths.append(len(cpoints))
                return draw_path(cpoints, **kw)

            cr.draw_path = path
            return cr

        renderer.setup_cr = setup
        viewer.redraw_now(whence=0)
        assert errors == []
        if legs == 'wcs':
            # the legs are drawn as curves
            assert paths and set(paths) == {21}
        else:
            assert paths == []

    def test_params(self):
        from ginga.canvas.types.astro import Ruler
        params = {p.name: p for p in Ruler.get_params_metadata()}
        assert params['system'].default is None
        assert params['legs'].default == 'pixel'
        assert params['legs'].valid == ['pixel', 'wcs']
        obj = Ruler(0, 0, 1, 1)
        assert obj.system is None and obj.legs == 'pixel'
