"""Tests of the WCS compass in other coordinate systems than the image's
(the 'system' parameter of a Compass; issue #38)."""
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


def _image(ctype1, ctype2, crval, cdelt1=-0.001):
    hdr = fits.Header()
    hdr.update(CTYPE1=ctype1, CTYPE2=ctype2, CRVAL1=crval[0],
               CRVAL2=crval[1], CRPIX1=100.5, CRPIX2=100.5, CDELT1=cdelt1,
               CDELT2=0.001, CUNIT1='deg', CUNIT2='deg')
    image = AstroImage(logger=logging.getLogger("TestCompass"))
    image.load_hdu(fits.PrimaryHDU(np.zeros((200, 200)), header=hdr))
    return image


def _angle(x, y, x2, y2):
    # direction on the image, in degrees counterclockwise from +x
    return math.degrees(math.atan2(y2 - y, x2 - x)) % 360


def _expected(image, x, y, frame, native):
    """The directions on the image of north and east of `frame`, found by
    moving a little along latitude and longitude with astropy."""
    lon, lat = image.pixtoradec(x, y)
    c = SkyCoord(lon * u.deg, lat * u.deg, frame=native).transform_to(frame)
    dirs = []
    for dlon, dlat in ((0, 1e-3), (1e-3, 0)):
        c2 = SkyCoord(c.spherical.lon + dlon * u.deg,
                      c.spherical.lat + dlat * u.deg,
                      frame=frame).transform_to(native)
        x2, y2 = image.radectopix(c2.spherical.lon.deg, c2.spherical.lat.deg)
        dirs.append(_angle(x, y, x2, y2))
    return dirs


def _arms(points):
    x, y, xn, yn, xe, ye = points
    return (_angle(x, y, xn, yn), _angle(x, y, xe, ye),
            math.hypot(xn - x, yn - y), math.hypot(xe - x, ye - y))


@pytest.mark.parametrize('ctypes, crval, native, system', [
    # an equatorial image near the Galactic center
    (('RA---TAN', 'DEC--TAN'), (266.4, -28.9), 'icrs', 'galactic'),
    (('RA---TAN', 'DEC--TAN'), (266.4, -28.9), 'icrs', 'icrs'),
    (('RA---TAN', 'DEC--TAN'), (266.4, -28.9), 'icrs',
     'geocentricmeanecliptic'),
    # a galactic image
    (('GLON-TAN', 'GLAT-TAN'), (0.0, 0.0), 'galactic', 'icrs'),
    (('GLON-TAN', 'GLAT-TAN'), (0.0, 0.0), 'galactic', 'galactic'),
    # across RA = 0
    (('RA---TAN', 'DEC--TAN'), (0.0, 10.0), 'icrs', 'galactic'),
])
def test_arms_point_along_the_system(ctypes, crval, native, system):
    image = _image(*ctypes, crval)
    x, y = 99.5, 99.5
    north, east, len_n, len_e = _arms(
        wcs.calc_compass_system(image, x, y, 20.0, system))
    exp_north, exp_east = _expected(image, x, y, system, native)
    assert north == pytest.approx(exp_north, abs=0.05)
    assert east == pytest.approx(exp_east, abs=0.05)
    assert (len_n, len_e) == pytest.approx((20.0, 20.0))


def test_galactic_differs_from_equatorial():
    image = _image('RA---TAN', 'DEC--TAN', (266.4, -28.9))
    north_eq = _arms(wcs.calc_compass_radius(image, 99.0, 99.0, 20.0))[0]
    north_gal = _arms(wcs.calc_compass_system(image, 99.0, 99.0, 20.0,
                                              'galactic'))[0]
    assert north_eq == pytest.approx(90.0, abs=0.05)
    # the angle between equatorial and galactic north there
    assert north_gal == pytest.approx(31.4, abs=0.1)


def test_east_is_left_with_north_up():
    # (the usual orientation of the sky: x decreasing to the east)
    image = _image('RA---TAN', 'DEC--TAN', (150.0, 2.0))
    north, east, _, _ = _arms(wcs.calc_compass_system(image, 99.0, 99.0,
                                                      20.0, 'icrs'))
    assert north == pytest.approx(90.0, abs=0.05)
    assert east == pytest.approx(180.0, abs=0.05)
    # and right when the image is flipped
    image = _image('RA---TAN', 'DEC--TAN', (150.0, 2.0), cdelt1=0.001)
    east = _arms(wcs.calc_compass_system(image, 99.0, 99.0, 20.0,
                                         'icrs'))[1]
    assert east == pytest.approx(0.0, abs=0.05) or \
        east == pytest.approx(360.0, abs=0.05)


@pytest.mark.parametrize('system, labels', [
    (None, ('N', 'E')),
    ('icrs', ('N', 'E')),
    ('fk5', ('N', 'E')),
    ('galactic', ('b', 'l')),
    ('supergalactic', ('b', 'l')),
    ('geocentricmeanecliptic', ('β', 'λ')),
    # (the name the starlink WCS wrapper uses)
    ('ecliptic', ('β', 'λ')),
])
def test_compass_labels(system, labels):
    assert wcs.compass_labels(system) == labels


class TestCompassObject:
    """A Compass drawn on a viewer that has no channel or settings of the
    reference viewer: it uses only its own 'system' parameter."""

    def draw(self, image, **kwargs):
        from ginga.canvas.types.astro import Compass
        viewer = CanvasView(logger=logging.getLogger("TestCompass"))
        viewer.configure(200, 200)
        viewer.set_image(image)
        texts, arms = [], []
        renderer = viewer.renderer
        setup_cr = renderer.setup_cr

        def setup(shape):
            cr = setup_cr(shape)
            draw_text, draw_line = cr.draw_text, cr.draw_line

            def text(cx, cy, text, **kw):
                texts.append(text)
                return draw_text(cx, cy, text, **kw)

            def line(cx1, cy1, cx2, cy2, **kw):
                arms.append(_angle(cx1, -cy1, cx2, -cy2))
                return draw_line(cx1, cy1, cx2, cy2, **kw)

            cr.draw_text, cr.draw_line = text, line
            return cr

        renderer.setup_cr = setup
        viewer.get_canvas().add(Compass(99.5, 99.5, 30.0, **kwargs))
        # (only what one redraw draws)
        texts.clear()
        arms.clear()
        viewer.redraw_now(whence=0)
        return texts, arms

    def test_default_is_the_images_system(self):
        assert self.draw(_image('RA---TAN', 'DEC--TAN', (10.0, 20.0))) \
            == (['N', 'E'], [pytest.approx(90.0, abs=0.1),
                             pytest.approx(180.0, abs=0.1)])
        # a galactic image is labeled as such
        texts, arms = self.draw(_image('GLON-TAN', 'GLAT-TAN', (0.0, 0.0)))
        assert texts == ['b', 'l']

    def test_galactic_on_an_equatorial_image(self):
        image = _image('RA---TAN', 'DEC--TAN', (266.4, -28.9))
        texts, arms = self.draw(image, system='galactic')
        assert texts == ['b', 'l']
        assert arms[0] == pytest.approx(31.4, abs=0.2)

    def test_ecliptic(self):
        image = _image('RA---TAN', 'DEC--TAN', (266.4, -28.9))
        texts, _ = self.draw(image, system='barycentricmeanecliptic')
        assert texts == ['β', 'λ']

    def test_unknown_system(self):
        image = _image('RA---TAN', 'DEC--TAN', (266.4, -28.9))
        texts, _ = self.draw(image, system='nonesuch')
        assert texts == ['BAD WCS']


def test_compass_has_a_system_parameter():
    from ginga.canvas.types.astro import Compass
    param = [p for p in Compass.get_params_metadata()
             if p.name == 'system'][0]
    assert param.default is None
    assert param.valid[0] is None and 'galactic' in param.valid
    assert Compass(0, 0, 1).system is None
    assert Compass(0, 0, 1, system='fk5').system == 'fk5'
