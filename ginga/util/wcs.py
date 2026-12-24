#
# wcs.py -- calculations based on world coordinate system.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
"""This module handles calculations based on world coordinate system."""
import math
import re
from collections import OrderedDict

import numpy as np

from ginga.misc import Bunch, log
from ginga.util.wcsmod import common

__all__ = ['hmsToDeg', 'dmsToDeg', 'decTimeToDeg', 'degToHms', 'degToDms',
           'arcsecToDeg', 'hmsStrToDeg', 'dmsStrToDeg',
           'trans_coeff', 'eqToEq2000',
           'get_orientation',
           'get_xy_rotation_and_scale', 'get_rotation_and_scale',
           'get_relative_matrix', 'get_relative_orientation',
           'simple_wcs', 'deg2fmt', 'dispos',
           'deltaStarsRaDecDeg1', 'deltaStarsRaDecDeg2', 'get_starsep_RaDecDeg',
           'add_offset_radec', 'get_RaDecOffsets', 'lon_to_deg', 'lat_to_deg',
           'ra_deg_to_str', 'dec_deg_to_str',
           ]


class WCSError(Exception):
    pass


degPerHMSHour = 15.0        # 360/24
degPerHMSMin = 0.25         # 360.0/24/60
degPerHMSSec = 1.0 / 240.0  # 360.0/24/60/60

degPerDmsMin = 1.0 / 60.0
degPerDmsSec = 1.0 / 3600.0

HMSHourPerDeg = 1.0 / 15.0
HMSMinPerDeg = 4.0
HMSSecPerDeg = 240.0


def hmsToDeg(h, m, s):
    """Convert RA hours, minutes, seconds into an angle in degrees."""
    return h * degPerHMSHour + m * degPerHMSMin + s * degPerHMSSec


def dmsToDeg(sign, deg, min, sec):
    """Convert dec sign, degrees, minutes, seconds into a signed angle in
    degrees."""
    return sign * (deg + min * degPerDmsMin + sec * degPerDmsSec)


def decTimeToDeg(sign_sym, deg, min, sec):
    """Convert dec sign, degrees, minutes, seconds into a signed angle in
    degrees.

    ``sign_sym`` may represent negative as either '-' or numeric -1."""
    if sign_sym == -1 or sign_sym == '-':
        sign = -1
    else:
        sign = 1
    return dmsToDeg(sign, deg, min, sec)


def degToHms(ra):
    """Converts the ra (in degrees) to HMS three tuple.
    H and M are in integer and the S part is in float.
    An RA outside of [0, 360) is wrapped into that range.
    """
    if not math.isfinite(ra):
        raise WCSError("RA (%f) is not a finite number" % (ra))
    ra = ra % 360.0
    rah = ra / degPerHMSHour
    ramin = (ra % degPerHMSHour) * HMSMinPerDeg
    rasec = (ra % degPerHMSMin) * HMSSecPerDeg
    return (int(rah), int(ramin), rasec)


def degToDms(dec, isLatitude=True):
    """Convert the dec, in degrees, to an (sign,D,M,S) tuple.
    D and M are integer, and sign and S are float.
    """
    if not math.isfinite(dec):
        raise WCSError("DEC (%f) is not a finite number" % (dec))
    if isLatitude and not -90.0 <= dec <= 90.0:
        raise WCSError("DEC (%f) is not between -90 and 90" % (dec))

    if dec < 0.0:
        sign = -1.0
    else:
        sign = 1.0
    dec = dec * sign

    mnt, sec = divmod(dec * 3600, 60)
    deg, mnt = divmod(mnt, 60)

    return (int(sign), int(deg), int(mnt), sec)


def arcsecToDeg(arcsec):
    """Convert numeric arcseconds (aka DMS seconds) to degrees of arc.
    """
    return arcsec * degPerDmsSec


def hmsStrToDeg(ra):
    """Convert a string representation of RA into a float in degrees."""
    hour, min, sec = ra.split(':')
    ra_deg = hmsToDeg(int(hour), int(min), float(sec))
    return ra_deg


def dmsStrToDeg(dec):
    """Convert a string representation of DEC into a float in degrees."""
    sign_deg, min, sec = dec.split(':')
    sign = sign_deg[0:1]
    if sign not in ('+', '-'):
        sign = '+'
        deg = sign_deg
    else:
        deg = sign_deg[1:]
    dec_deg = decTimeToDeg(sign, int(deg), int(min), float(sec))
    return dec_deg


def ra_deg_to_str(ra_deg, precision=3, format='%02d:%02d:%02d.%03d'):
    if ra_deg > 360.0:
        ra_deg = math.fmod(ra_deg, 360.0)
    ra_hour, ra_min, ra_sec = degToHms(ra_deg)

    frac_sec, ra_sec = math.modf(ra_sec)
    frac_sec = int(frac_sec * 10 ** precision)
    return format % (ra_hour, ra_min, ra_sec, frac_sec)


def dec_deg_to_str(dec_deg, precision=2, format='%s%02d:%02d:%02d.%02d'):
    sign, dec_degree, dec_min, dec_sec = degToDms(dec_deg)
    if sign > 0:
        sign_sym = '+'
    else:
        sign_sym = '-'
    frac_sec, dec_sec = math.modf(dec_sec)
    frac_s = int(frac_sec * 10 ** precision)
    return format % (sign_sym, int(dec_degree), int(dec_min), dec_sec,
                     frac_s)


def trans_coeff(eq, x, y, z):
    """This function is provided by MOKA2 Development Team (1996.xx.xx)
    and used in SOSS system."""
    tt = (eq - 2000.0) / 100.0

    zeta = 2306.2181 * tt + 0.30188 * tt * tt + 0.017998 * tt * tt * tt
    zetto = 2306.2181 * tt + 1.09468 * tt * tt + 0.018203 * tt * tt * tt
    theta = 2004.3109 * tt - 0.42665 * tt * tt - 0.041833 * tt * tt * tt

    zeta = math.radians(zeta) / 3600.0
    zetto = math.radians(zetto) / 3600.0
    theta = math.radians(theta) / 3600.0

    p11 = (math.cos(zeta) * math.cos(theta) * math.cos(zetto) -
           math.sin(zeta) * math.sin(zetto))
    p12 = (-math.sin(zeta) * math.cos(theta) * math.cos(zetto) -
           math.cos(zeta) * math.sin(zetto))
    p13 = -math.sin(theta) * math.cos(zetto)
    p21 = (math.cos(zeta) * math.cos(theta) * math.sin(zetto) +
           math.sin(zeta) * math.cos(zetto))
    p22 = (-math.sin(zeta) * math.cos(theta) * math.sin(zetto) +
           math.cos(zeta) * math.cos(zetto))
    p23 = -math.sin(theta) * math.sin(zetto)
    p31 = math.cos(zeta) * math.sin(theta)
    p32 = -math.sin(zeta) * math.sin(theta)
    p33 = math.cos(theta)

    return (p11, p12, p13, p21, p22, p23, p31, p32, p33)


def eqToEq2000(ra_deg, dec_deg, eq):
    """Convert Eq to Eq 2000."""
    ra_rad = math.radians(ra_deg)
    dec_rad = math.radians(dec_deg)

    x = math.cos(dec_rad) * math.cos(ra_rad)
    y = math.cos(dec_rad) * math.sin(ra_rad)
    z = math.sin(dec_rad)

    p11, p12, p13, p21, p22, p23, p31, p32, p33 = trans_coeff(eq, x, y, z)

    x0 = p11 * x + p21 * y + p31 * z
    y0 = p12 * x + p22 * y + p32 * z
    z0 = p13 * x + p23 * y + p33 * z

    new_dec = math.asin(z0)
    if x0 == 0.0:
        new_ra = math.pi / 2.0
    else:
        new_ra = math.atan(y0 / x0)

    if ((y0 * math.cos(new_dec) > 0.0 and x0 * math.cos(new_dec) <= 0.0) or
            (y0 * math.cos(new_dec) <= 0.0 and x0 * math.cos(new_dec) < 0.0)):
        new_ra += math.pi

    elif new_ra < 0.0:
        new_ra += 2.0 * math.pi

    #new_ra = new_ra * 12.0 * 3600.0 / math.pi
    new_ra_deg = new_ra * 12.0 / math.pi * 15.0

    #new_dec = new_dec * 180.0 * 3600.0 / math.pi
    new_dec_deg = new_dec * 180.0 / math.pi

    return (new_ra_deg, new_dec_deg)


def _get_wcs_and_point(image, x=None, y=None):
    """Get the WCS wrapper for `image` (an image or a FITS header) and a data
    coordinate in it, for `get_xy_rotation_and_scale`.
    """
    if hasattr(image, 'pixtoradec'):
        # <-- an image
        if getattr(image, 'wcs', None) is None:
            raise common.WCSError("Image has no WCS")
        if x is None or y is None:
            wd, ht = image.get_size()
            x, y = (wd - 1) / 2.0, (ht - 1) / 2.0
        return image.wcs, [x, y] + list(getattr(image, 'revnaxis', []))

    # <-- a header
    from ginga.util import wcsmod
    wcs = wcsmod.WCS(log.NullLogger())
    wcs.load_header(image)
    if not wcs.has_valid_wcs():
        raise common.WCSError("Can't make a WCS from the header")

    # the WCS can have more axes than the two we use
    naxis = max([2] + [int(m.group(1)) for m in
                       (re.match(r'^(?:CTYPE|CRPIX|CRVAL|CDELT|NAXIS)(\d+)$',
                                 str(kwd)) for kwd in image.keys()) if m])
    naxis = max(naxis, int(image.get('NAXIS', 2)),
                int(image.get('WCSAXES', 2)))
    idxs = [float(image.get('CRPIX%d' % (i + 1), 0.0)) - 1.0
            for i in range(naxis)]
    if x is not None and y is not None:
        idxs[:2] = [x, y]
    return wcs, idxs


def get_orientation(image, x=None, y=None):
    """Measure the orientation of an image, using its WCS.

    The parameters are those of `get_xy_rotation_and_scale`; see
    `ginga.util.wcsmod.common.BaseWCS.get_orientation` for the result.
    """
    wcs, idxs = _get_wcs_and_point(image, x=x, y=y)
    return wcs.get_orientation(idxs)


def get_xy_rotation_and_scale(image, x=None, y=None):
    """Measure the rotation and scale of each axis of an image, using its WCS.

    Parameters
    ----------
    image
        AstroImage based object, or a FITS header (a dict-like object).
        An image is preferred, because not every WCS can be made from a
        header.

    x, y : float, optional
        Data coordinates of the point at which to measure.
        The default is the center of an image, or the reference pixel of
        a header.

    Returns
    -------
    result : tuple of ((xrot, yrot), (cdelt1, cdelt2))
        The rotation of the X and Y axes in degrees, and the size of a pixel
        along the X and Y axes in degrees.  ``cdelt1`` is negative if east is
        to the left when north is up, and ``cdelt2`` is always positive.

    Raises
    ------
    ginga.util.wcsmod.common.WCSError
        There is no usable WCS.

    """
    ort = get_orientation(image, x=x, y=y)

    return ((ort.rot_x_deg, ort.rot_y_deg),
            (ort.parity * ort.scale_x, ort.scale_y))


def get_rotation_and_scale(image, skew_threshold=0.001, x=None, y=None):
    """Measure the rotation and scale of an image, using its WCS.

    This is like `get_xy_rotation_and_scale`, but returns a tuple of
    ``(rot, cdelt1, cdelt2)``, and raises a `ValueError` if the rotations of
    the axes differ by more than `skew_threshold` degrees.
    """
    ((xrot, yrot),
     (cdelt1, cdelt2)) = get_xy_rotation_and_scale(image, x=x, y=y)

    if math.fabs(common.wrap_angle(xrot - yrot)) > skew_threshold:
        raise ValueError("Skew detected: xrot=%.4f yrot=%.4f" % (
            xrot, yrot))

    return (yrot, cdelt1, cdelt2)


def get_relative_matrix(image, ref_image):
    """Get the matrix that converts a small offset in pixels of an image to
    one in pixels of a reference image, using their WCSs.

    It is measured at the center of `image`, if that is in or near the
    reference image; otherwise, at the center of each image.

    Parameters
    ----------
    image
        AstroImage based object

    ref_image
        AstroImage based object

    Returns
    -------
    matrix : array
        A (2, 2) array
        (see `~ginga.util.wcsmod.common.decompose_matrix`).

    """
    wcs, idxs = _get_wcs_and_point(image)
    ref_wcs, ref_idxs = _get_wcs_and_point(ref_image)

    # Find the same point of the sky in the reference image.  Don't go far
    # outside of that, because a WCS with distortion is not valid there
    try:
        world = wcs.pixtoradec(idxs)
        axes, ref_axes = wcs.get_sky_axes(), ref_wcs.get_sky_axes()
        if axes is not None and ref_axes is not None:
            if (axes[0] < axes[1]) != (ref_axes[0] < ref_axes[1]):
                # only one of them has latitude first
                world = world[::-1]
        pt = ref_wcs.radectopix(world[0], world[1], naxispath=ref_idxs[2:])
        size = ref_image.get_size()
        if all(-size[i] <= pt[i] <= 2 * size[i] for i in (0, 1)):
            ref_idxs[:2] = pt
    except common.WCSError:
        pass

    return wcs.get_relative_matrix(idxs, ref_wcs, ref_idxs)


def get_relative_orientation(image, ref_image):
    """Computes the relative orientation and scale of an image to a reference
    image.

    Parameters
    ----------
    image
        AstroImage based object

    ref_image
        AstroImage based object

    Returns
    -------
    result
        Bunch object containing the relative scale in x and y
        (``rscale_x``, ``rscale_y``), the relative rotation in degrees
        (``rrot_deg``) and whether the image is a mirror image relative to
        the reference (``flip_x``).  To match the reference, the image should
        be scaled, then flipped in X if ``flip_x`` is true, and then rotated
        *clockwise* by ``rrot_deg``.

    """
    matrix = get_relative_matrix(image, ref_image)
    scale_x, scale_y, flip_x, rot_deg = common.decompose_matrix(matrix)

    return Bunch.Bunch(rscale_x=scale_x, rscale_y=scale_y,
                       rrot_deg=-rot_deg, flip_x=flip_x)


def simple_wcs(px_x, px_y, ra_deg, dec_deg, px_scale_deg_px, rot_deg,
               cdbase=[1, 1]):
    """Calculate a set of WCS keywords for a 2D simple instrument FITS
    file with a 'standard' RA/DEC pixel projection.

    Parameters
    ----------
    px_x
        (ZERO-based) reference pixel of field in X
        (usually center of field)

    px_y
        (ZERO-based) reference pixel of field in Y
        (usually center of field)

    ra_deg
        RA (in deg) for the reference point

    dec_deg
        DEC (in deg) for the reference point

    px_scale_deg_px
        Pixel scale (deg/pixel); can be a tuple for different x,y scales

    rot_deg
        Rotation angle of the field (in deg)

    cdbase
        CD base

    Returns
    -------
    res : dict
        Ordered dictionary object containing WCS headers.

    """
    # center of the projection
    crpix = (px_x + 1, px_y + 1)  # pixel position (WCS is 1 based)
    crval = (ra_deg, dec_deg)  # RA, Dec (degrees)

    # image scale in deg/pix
    cdelt = np.array(cdbase) * np.array(px_scale_deg_px)

    # Create rotation matrix for position angle of north (radians E of N)
    rot_rad = np.radians(rot_deg)
    cpa = np.cos(rot_rad)
    spa = np.sin(rot_rad)
    # a) clockwise rotation
    pc = np.array([[cpa, spa], [-spa, cpa]])
    # b) counter clockwise
    #pc = np.array([[cpa, -spa], [spa, cpa]])

    # The scales are those of the pixel axes, but CDELT applies to the axes
    # after the rotation, so allow for that if they are different
    scale_x, scale_y = np.abs(cdelt)
    pc[0, 1] *= scale_y / scale_x
    pc[1, 0] *= scale_x / scale_y

    #cd = pc * cdelt

    res = OrderedDict((('CRVAL1', crval[0]),
                       ('CRVAL2', crval[1]),
                       ('CRPIX1', crpix[0]),
                       ('CRPIX2', crpix[1]),
                       ('CUNIT1', 'deg'),
                       ('CUNIT2', 'deg'),
                       ('CTYPE1', 'RA---TAN'),
                       ('CTYPE2', 'DEC--TAN'),
                       ('RADESYS', 'FK5'),
                       # Either PC + CDELT or CD should appear
                       # PC + CDELT seems to be the preferred approach
                       # according to the Calabretta papers
                       ('CDELT1', cdelt[0]),
                       ('CDELT2', cdelt[1]),
                       ('PC1_1', pc[0, 0]),
                       ('PC1_2', pc[0, 1]),
                       ('PC2_1', pc[1, 0]),
                       ('PC2_2', pc[1, 1])
                       ## ('CD1_1' , cd[0, 0]),
                       ## ('CD1_2' , cd[0, 1]),
                       ## ('CD2_1' , cd[1, 0]),
                       ## ('CD2_2' , cd[1, 1]),
                       ))
    return res


def deg2fmt(ra_deg, dec_deg, format):
    """Format coordinates."""

    rhr, rmn, rsec = degToHms(ra_deg)
    dsgn, ddeg, dmn, dsec = degToDms(dec_deg)

    if format == 'hms':
        return rhr, rmn, rsec, dsgn, ddeg, dmn, dsec

    elif format == 'str':
        frac_sec, rsec = math.modf(rsec)
        frac_sec = int(frac_sec * 1000)
        ra_txt = '%d:%02d:%02d.%03d' % (rhr, rmn, rsec, frac_sec)
        if dsgn < 0:
            dsgn = '-'
        else:
            dsgn = '+'
        frac_sec, dsec = math.modf(dsec)
        frac_s = int(frac_sec * 100)
        dec_txt = '%s%d:%02d:%02d.%02d' % (dsgn, ddeg, dmn, dsec, frac_sec)
        return ra_txt, dec_txt


def dispos(dra0, decd0, dra, decd):
    """Compute distance and position angle solving a spherical
    triangle (no approximations).

    Source/credit: Skycat
    Author: A.P. Martinez

    Parameters
    ----------
    dra0 : float
        Center RA in decimal degrees.

    decd0 : float
        Center DEC in decimal degrees.

    dra : float
        Point RA in decimal degrees.

    decd : float
        Point DEC in decimal degrees.

    Returns
    -------
    phi : float
        Phi in degrees (East of North).

    dist : float
        Distance in arcmin.

    """
    radian = 180.0 / math.pi

    # coord transformed in radians
    alf = dra / radian
    alf0 = dra0 / radian
    del_ = decd / radian
    del0 = decd0 / radian

    sd0 = math.sin(del0)
    sd = math.sin(del_)
    cd0 = math.cos(del0)
    cd = math.cos(del_)
    cosda = math.cos(alf - alf0)
    cosd = sd0 * sd + cd0 * cd * cosda
    dist = math.acos(cosd)
    phi = 0.0
    if dist > 0.0000004:
        sind = math.sin(dist)
        cospa = (sd * cd0 - cd * sd0 * cosda) / sind
        #if cospa > 1.0:
        #    cospa=1.0
        if math.fabs(cospa) > 1.0:
            # 2005-06-02: fix from awicenec@eso.org
            cospa = cospa / math.fabs(cospa)
        sinpa = cd * math.sin(alf - alf0) / sind
        phi = math.acos(cospa) * radian
        if sinpa < 0.0:
            phi = 360.0 - phi
    dist *= radian
    dist *= 60.0
    if decd0 == 90.0:
        phi = 180.0
    if decd0 == -90.0:
        phi = 0.0
    return (phi, dist)


def deltaStarsRaDecDeg1(ra1_deg, dec1_deg, ra2_deg, dec2_deg):
    """Spherical triangulation."""
    phi, dist = dispos(ra1_deg, dec1_deg, ra2_deg, dec2_deg)
    return arcsecToDeg(dist * 60.0)


def deltaStarsRaDecDeg2(ra1_deg, dec1_deg, ra2_deg, dec2_deg):
    ra1_rad = math.radians(ra1_deg)
    dec1_rad = math.radians(dec1_deg)
    ra2_rad = math.radians(ra2_deg)
    dec2_rad = math.radians(dec2_deg)

    sep_rad = math.acos(math.cos(90.0 - dec1_rad) * math.cos(90.0 - dec2_rad) +
                        math.sin(90.0 - dec1_rad) * math.sin(90.0 - dec2_rad) *
                        math.cos(ra1_rad - ra2_rad))
    res = math.degrees(sep_rad)
    return res


# Use spherical triangulation
deltaStarsRaDecDeg = deltaStarsRaDecDeg1
"""Use spherical triangulation."""


def get_starsep_RaDecDeg(ra1_deg, dec1_deg, ra2_deg, dec2_deg):
    """Calculate separation."""
    sep = deltaStarsRaDecDeg(ra1_deg, dec1_deg, ra2_deg, dec2_deg)
    sgn, deg, mn, sec = degToDms(sep)
    if deg != 0:
        txt = '%02d:%02d:%06.3f' % (deg, mn, sec)
    else:
        txt = '%02d:%06.3f' % (mn, sec)
    return txt


def add_offset_radec(ra_deg, dec_deg, delta_deg_ra, delta_deg_dec):
    """
    Algorithm to compute RA/Dec from RA/Dec base position plus tangent
    plane offsets.
    """
    # To radians
    x = math.radians(delta_deg_ra)
    y = math.radians(delta_deg_dec)
    raz = math.radians(ra_deg)
    decz = math.radians(dec_deg)

    sdecz = math.sin(decz)
    cdecz = math.cos(decz)

    d = cdecz - y * sdecz

    ra2 = math.atan2(x, d) + raz
    # Normalize ra into the range 0 to 2*pi
    twopi = math.pi * 2
    ra2 = math.fmod(ra2, twopi)
    if ra2 < 0.0:
        ra2 += twopi
    dec2 = math.atan2(sdecz + y * cdecz, math.sqrt(x * x + d * d))

    # back to degrees
    ra2_deg = math.degrees(ra2)
    dec2_deg = math.degrees(dec2)

    return (ra2_deg, dec2_deg)


def calc_offset_radec(ra_deg, dec_deg, ra2_deg, dec2_deg):
    """
    Compute the tangent plane offsets of RA/Dec position
    (`ra2_deg`, `dec2_deg`) from RA/Dec base position (`ra_deg`,
    `dec_deg`), in degrees: the inverse of :py:func:`add_offset_radec`
    (the offsets are those for which it gives the position).

    The offsets are those of the gnomonic (tangent plane) projection of the
    position about the base position, so they are angles on the sky only
    near it; a position 90 degrees or more from the base position has no
    such offsets.
    """
    raz = np.radians(ra_deg)
    decz = np.radians(dec_deg)
    ra2 = np.radians(ra2_deg)
    dec2 = np.radians(dec2_deg)

    sdecz, cdecz = np.sin(decz), np.cos(decz)
    sdec2, cdec2 = np.sin(dec2), np.cos(dec2)
    dra = ra2 - raz
    cdra = np.cos(dra)

    # cosine of the angle between the positions
    denom = sdec2 * sdecz + cdec2 * cdecz * cdra
    x = cdec2 * np.sin(dra) / denom
    y = (sdec2 * cdecz - cdec2 * sdecz * cdra) / denom

    return (np.degrees(x), np.degrees(y))


def get_RaDecOffsets(ra1_deg, dec1_deg, ra2_deg, dec2_deg):
    """Calculate offset."""
    delta_ra_deg = ra1_deg - ra2_deg
    adj = math.cos(math.radians(dec2_deg))
    if delta_ra_deg > 180.0:
        delta_ra_deg = (delta_ra_deg - 360.0) * adj
    elif delta_ra_deg < -180.0:
        delta_ra_deg = (delta_ra_deg + 360.0) * adj
    else:
        delta_ra_deg *= adj

    delta_dec_deg = dec1_deg - dec2_deg
    return (delta_ra_deg, delta_dec_deg)


def calc_midpoint_radec(ra1, dec1, ra2, dec2):
    delta_ra = ra2 - ra1
    bx = np.cos(dec2) * np.cos(delta_ra)
    by = np.cos(dec2) * np.sin(delta_ra)
    dec_term1 = np.sin(dec1) + np.sin(dec2)
    dec_term2 = np.sqrt(np.power((np.cos(dec1) + bx), 2) +
                        np.power(by, 2))
    dec_mid = np.arctan2(dec_term1, dec_term2)
    ra_mid = ra1 + np.arctan2(by, np.cos(dec1) + bx)
    return (ra_mid, dec_mid)


def lon_to_deg(lon):
    """Convert longitude to degrees."""
    if isinstance(lon, str) and (':' in lon):
        # TODO: handle other coordinate systems
        lon_deg = hmsStrToDeg(lon)
    else:
        lon_deg = float(lon)
    return lon_deg


def lat_to_deg(lat):
    """Convert latitude to degrees."""
    if isinstance(lat, str) and (':' in lat):
        # TODO: handle other coordinate systems
        lat_deg = dmsStrToDeg(lat)
    else:
        lat_deg = float(lat)
    return lat_deg


def _datapts(image, pts):
    """Data points (N, 2) of an image, with its indexes of any further
    axes (as `AstroImage.pixtoradec` gives them)."""
    pts = np.atleast_2d(np.asarray(pts, dtype=float))[:, :2]
    naxispath = list(getattr(image, 'revnaxis', None) or [])
    if naxispath:
        pts = np.hstack((pts, np.tile(np.asarray(naxispath, dtype=float),
                                      (len(pts), 1))))
    return pts


def sky_coords(image, pts, system=None):
    """Return the longitudes and the latitudes (arrays, in degrees) of the
    data points `pts` (N, 2) of `image` in the coordinate system `system`
    (e.g. 'icrs', 'galactic'), or in that of the image's WCS if it is None.
    """
    datapt = _datapts(image, pts)
    if system is None:
        wcspt = np.atleast_2d(np.asarray(
            image.wcs.datapt_to_wcspt(datapt, coords='data'), dtype=float))
        axes = None
        if hasattr(image.wcs, 'get_sky_axes'):
            axes = image.wcs.get_sky_axes()
        lon, lat = axes if axes is not None else (0, 1)
        return wcspt[:, lon], wcspt[:, lat]

    try:
        coord = image.wcs.datapt_to_system(datapt, system=system,
                                           coords='data')
    except NotImplementedError:
        # (a WCS wrapper that converts only one point at a time)
        res = np.asarray([image.wcs.pixtosystem(list(pt), system=system,
                                                coords='data')
                          for pt in datapt], dtype=float)
        return res[:, 0], res[:, 1]
    sph = coord.spherical
    return (np.atleast_1d(sph.lon.deg).astype(float),
            np.atleast_1d(sph.lat.deg).astype(float))


def sky_to_data(image, lon, lat, system=None, guess=None, tol=1e-6,
                maxiter=20):
    """Return the data points (N, 2) of `image` at longitudes `lon` and
    latitudes `lat` (degrees) in the coordinate system `system` (None:
    that of the image's WCS).

    This works with any coordinate system that the WCS converts to,
    iterating from the data points `guess` (N, 2), e.g. the center of the
    image if it is None.

    Raises
    ------
    WCSError
        If the points can't be found.
    """
    lon = np.atleast_1d(np.asarray(lon, dtype=float))
    lat = np.atleast_1d(np.asarray(lat, dtype=float))
    num = len(lon)
    if guess is None:
        ht, wd = image.shape[:2]
        guess = [(wd * 0.5, ht * 0.5)]
    xy = np.array(np.broadcast_to(np.asarray(guess, dtype=float)[:, :2],
                                  (num, 2)))
    step = 0.5

    def dlon(a, b):
        # difference in longitude, across 0/360
        return (a - b + 180.0) % 360.0 - 180.0

    for i in range(maxiter):
        # the points and steps along x and y from them, all at once
        pts = np.vstack((xy, xy + (step, 0.0), xy + (0.0, step)))
        lons, lats = sky_coords(image, pts, system=system)
        l0, lx, ly = lons[:num], lons[num:2 * num], lons[2 * num:]
        b0, bx, by = lats[:num], lats[num:2 * num], lats[2 * num:]

        cos_b = np.cos(np.radians(b0))
        jac = np.empty((num, 2, 2))
        jac[:, 0, 0] = dlon(lx, l0) * cos_b / step
        jac[:, 0, 1] = dlon(ly, l0) * cos_b / step
        jac[:, 1, 0] = (bx - b0) / step
        jac[:, 1, 1] = (by - b0) / step
        resid = np.stack((dlon(lon, l0) * cos_b, lat - b0), axis=-1)
        try:
            delta = np.linalg.solve(jac, resid[..., None])[..., 0]
        except np.linalg.LinAlgError as e:
            raise WCSError("Can't find the data points: %s" % (str(e)))
        if not np.all(np.isfinite(delta)):
            raise WCSError("Can't find the data points")
        xy += delta
        if np.max(np.abs(delta)) < tol:
            return xy

    raise WCSError("Can't find the data points: no convergence")


def is_equatorial(system):
    """Whether the coordinate system named `system` (e.g. 'icrs') is one
    whose longitude is usually given in hours (i.e. not galactic or
    ecliptic)."""
    return compass_labels(system) == ('N', 'E')


def get_ruler_distances(image, p1, p2, system=None, legs='pixel',
                        num_pts=21):
    """Get the distance calculated between two points.  A Bunch of
    results is returned, containing pixel values and distance values
    if the image contains a valid WCS.

    Parameters
    ----------
    image : `~ginga.BaseImage.BaseImage` or None
        The image.

    p1, p2 : tuple of float
        The ends of the ruler (data coordinates).

    system : str or None, optional
        The coordinate system (e.g. 'icrs', 'galactic') of the coordinates
        of the ends, and of the legs along longitude and latitude; None
        (the default) for that of the image's WCS.

    legs : {'pixel', 'wcs'}, optional
        The directions of the two legs of the right triangle that the
        ruler makes: along the pixel axes, X then Y (the default), or along
        longitude, then latitude, of the coordinate system.

    num_pts : int, optional
        The number of points of each leg (``xleg`` and ``yleg``) when
        they are along longitude and latitude, which are curves.

    Returns
    -------
    res : `~ginga.misc.Bunch.Bunch`
        ``dh_deg``, ``dx_deg`` and ``dy_deg``: the lengths of the diagonal
        and of the two legs, in degrees (None without a WCS); ``ra_org``
        and ``dec_org``, ``ra_dst`` and ``dec_dst``, and ``ra_heel`` and
        ``dec_heel``: the longitude and latitude of the ends and of the
        corner of the legs in the coordinate system, which is
        ``system``; ``dx_pix``, ``dy_pix`` and ``dh_pix``: the lengths in
        pixels; ``heel_x`` and ``heel_y``: the corner; and ``xleg`` and
        ``yleg``: the data points (N, 2) of the legs, to draw them.
    """
    x1, y1 = p1[:2]
    x2, y2 = p2[:2]

    dx, dy = x2 - x1, y2 - y1
    res = Bunch.Bunch(x1=x1, y1=y1, x2=x2, y2=y2,
                      theta=np.arctan2(y2 - y1, x2 - x1),
                      dx_pix=dx, dy_pix=dy,
                      dh_pix=np.sqrt(dx**2 + dy**2),
                      heel_x=x2, heel_y=y1,
                      xleg=np.array([(x1, y1), (x2, y1)], dtype=float),
                      yleg=np.array([(x2, y1), (x2, y2)], dtype=float),
                      legs='pixel', system=system,
                      ra_org=None, dec_org=None,
                      ra_dst=None, dec_dst=None,
                      ra_heel=None, dec_heel=None,
                      dx_deg=None, dy_deg=None, dh_deg=None)

    if image is None or getattr(image, 'wcs', None) is None:
        return res

    if system is None:
        res.system = getattr(image.wcs, 'coordsys', None)

    # Calculate the longitude and latitude of the ends
    try:
        lons, lats = sky_coords(image, [(x1, y1), (x2, y2)], system=system)
        lon_org, lon_dst = float(lons[0]), float(lons[1])
        lat_org, lat_dst = float(lats[0]), float(lats[1])
        res.ra_org, res.dec_org = lon_org, lat_org
        res.ra_dst, res.dec_dst = lon_dst, lat_dst
        res.dh_deg = deltaStarsRaDecDeg(lon_org, lat_org, lon_dst, lat_dst)
    except Exception:
        return res

    try:
        if legs == 'wcs':
            # legs along longitude (at the latitude of the origin), then
            # along latitude (at the longitude of the destination): they
            # are curves on the image
            dlon = (lon_dst - lon_org + 180.0) % 360.0 - 180.0
            frac = np.linspace(0.0, 1.0, num_pts)
            xleg_lon = lon_org + dlon * frac
            xleg_lat = np.full(num_pts, lat_org)
            yleg_lon = np.full(num_pts, lon_dst)
            yleg_lat = lat_org + (lat_dst - lat_org) * frac

            # start from the points along the pixel legs
            guess = np.vstack((
                res.xleg[0] + (res.xleg[1] - res.xleg[0]) * frac[:, None],
                res.yleg[0] + (res.yleg[1] - res.yleg[0]) * frac[:, None]))
            pts = sky_to_data(image, np.concatenate((xleg_lon, yleg_lon)),
                              np.concatenate((xleg_lat, yleg_lat)),
                              system=system, guess=guess)
            # (the ends are those of the ruler)
            pts[0] = (x1, y1)
            pts[-1] = (x2, y2)
            res.xleg, res.yleg = pts[:num_pts], pts[num_pts:]
            res.heel_x, res.heel_y = (float(v) for v in res.yleg[0])
            res.xleg[-1] = res.yleg[0]
            res.legs = 'wcs'

            res.ra_heel, res.dec_heel = lon_dst, lat_org
            # the lengths of the legs: along the parallel, and along the
            # meridian
            res.dx_deg = abs(dlon) * math.cos(math.radians(lat_org))
            res.dy_deg = abs(lat_dst - lat_org)
            res.dx_pix = float(np.sum(np.hypot(*np.diff(res.xleg,
                                                        axis=0).T)))
            res.dy_pix = float(np.sum(np.hypot(*np.diff(res.yleg,
                                                        axis=0).T)))
        else:
            # "heel" point making a right triangle
            lons, lats = sky_coords(image, [(x2, y1)], system=system)
            lon_heel, lat_heel = float(lons[0]), float(lats[0])
            res.ra_heel, res.dec_heel = lon_heel, lat_heel

            res.dx_deg = deltaStarsRaDecDeg(lon_org, lat_org,
                                            lon_heel, lat_heel)
            res.dy_deg = deltaStarsRaDecDeg(lon_heel, lat_heel,
                                            lon_dst, lat_dst)
    except Exception:
        pass

    return res


def get_starsep_XY(image, x1, y1, x2, y2):
    # source point
    ra_org, dec_org = image.pixtoradec(x1, y1)

    # destination point
    ra_dst, dec_dst = image.pixtoradec(x2, y2)

    return get_starsep_RaDecDeg(ra_org, dec_org, ra_dst, dec_dst)


def calc_radius_xy(image, x, y, radius_deg):
    """Calculate a radius (in pixels) from the point (x, y) to a circle
    defined by radius in degrees.
    """
    # calculate ra/dec of x,y pixel
    ra_deg, dec_deg = image.pixtoradec(x, y)

    # Calculate position 1 degree from the given one
    # NOTE: this needs to add in DEC, not RA
    ra2_deg, dec2_deg = add_offset_radec(ra_deg, dec_deg,
                                         0.0, 1.0)

    # Calculate the length of this segment--it is pixels/deg
    x2, y2 = image.radectopix(ra2_deg, dec2_deg)
    px_per_deg_e = math.sqrt(math.fabs(x2 - x)**2 + math.fabs(y2 - y)**2)

    # calculate radius based on desired radius_deg
    radius_px = px_per_deg_e * radius_deg
    return radius_px


def calc_radius_deg2pix(image, ra_deg, dec_deg, delta_deg,
                        equinox=None):
    x, y = image.radectopix(ra_deg, dec_deg, equinox=equinox)
    return calc_radius_xy(image, x, y, delta_deg)


def add_offset_xy(image, x, y, delta_deg_x, delta_deg_y):
    # calculate ra/dec of x,y pixel
    ra_deg, dec_deg = image.pixtoradec(x, y)

    # add offsets
    ra2_deg, dec2_deg = add_offset_radec(ra_deg, dec_deg,
                                         delta_deg_x, delta_deg_y)

    # then back to new pixel coords
    x2, y2 = image.radectopix(ra2_deg, dec2_deg)

    return (x2, y2)


def calc_radius_center(image, delta_deg):
    return calc_radius_xy(image,
                          float(image.width / 2.0),
                          float(image.height / 2.0),
                          delta_deg)


def calc_compass(image, x, y, len_deg_e, len_deg_n):

    # Get east and north coordinates
    xe, ye = add_offset_xy(image, x, y, len_deg_e, 0.0)
    xn, yn = add_offset_xy(image, x, y, 0.0, len_deg_n)

    return (x, y, xn, yn, xe, ye)


def calc_compass_radius(image, x, y, radius_px):
    # Define an angular length we can use to determine the pixel scale
    # along east and north - we want to make sure we use a small length so
    # that the offset points still fall inside the image in case they have
    # a bounding box set.

    delta = 0.1 / 3600  # 0.1 arcsec

    xe, ye = add_offset_xy(image, x, y, delta, 0.0)
    xn, yn = add_offset_xy(image, x, y, 0.0, delta)

    # now calculate the length in pixels of those arcs
    # (planar geometry is good enough here)
    px_per_delta_e = math.sqrt(math.fabs(ye - y)**2 + math.fabs(xe - x)**2)
    px_per_delta_n = math.sqrt(math.fabs(yn - y)**2 + math.fabs(xn - x)**2)

    # now calculate the arm length in degrees for each arm
    # (this produces same-length arms)
    len_deg_e = radius_px / px_per_delta_e * delta
    len_deg_n = radius_px / px_per_delta_n * delta

    return calc_compass(image, x, y, len_deg_e, len_deg_n)


def calc_compass_system(image, x, y, radius_px, system):
    """Calculate the points of a compass whose arms point along the lines
    of latitude and longitude of the coordinate system `system` (e.g.
    'icrs', 'galactic'), rather than of the image's own (see
    :py:func:`calc_compass_radius`).

    Parameters
    ----------
    image : `~ginga.AstroImage.AstroImage`
        The image, with a WCS.

    x, y : float
        The center of the compass (0-based data coordinates).

    radius_px : float
        The length of the arms, in pixels.

    system : str
        The name of a coordinate system that the image's WCS can convert
        to (see `ginga.util.wcsmod.coord_types`).

    Returns
    -------
    x, y, xn, yn, xe, ye : float
        The center, and the ends of the arms that point to increasing
        latitude ("north") and to increasing longitude ("east").

    Raises
    ------
    WCSError
        If the directions can't be calculated, e.g. at a pole.
    """
    # how longitude and latitude change for a small step along x and along
    # y on the image, around the center
    step = 0.5
    naxispath = list(getattr(image, 'revnaxis', []))
    lon0, lat0 = image.wcs.pixtosystem([x, y] + naxispath, system=system,
                                       coords='data')
    lon_x, lat_x = image.wcs.pixtosystem([x + step, y] + naxispath,
                                         system=system, coords='data')
    lon_y, lat_y = image.wcs.pixtosystem([x, y + step] + naxispath,
                                         system=system, coords='data')

    def dlon(lon):
        # difference in longitude from the center, across 0/360
        return (lon - lon0 + 180.0) % 360.0 - 180.0

    # rows: offset to the east and to the north on the sky (degrees on a
    # plane tangent at the center), columns: per pixel along x and along y
    cos_lat = math.cos(math.radians(lat0))
    jac = np.array([[dlon(lon_x) * cos_lat, dlon(lon_y) * cos_lat],
                    [lat_x - lat0, lat_y - lat0]]) / step
    if not np.all(np.isfinite(jac)) or abs(np.linalg.det(jac)) < 1e-20:
        raise WCSError("Can't calculate the directions of the '%s' "
                       "coordinate system here" % (system))

    # the directions on the image of north and east
    inv = np.linalg.inv(jac)
    north = inv @ np.array([0.0, 1.0])
    east = inv @ np.array([1.0, 0.0])
    xn, yn = np.array([x, y]) + north / np.hypot(*north) * radius_px
    xe, ye = np.array([x, y]) + east / np.hypot(*east) * radius_px
    return (x, y, float(xn), float(yn), float(xe), float(ye))


def compass_labels(system):
    """Return the labels of the arms of a compass in the coordinate system
    `system` (e.g. 'icrs', 'galactic'): those of latitude ("north") and of
    longitude ("east"), as a tuple.  They are ``('b', 'l')`` for galactic
    coordinates, ``('\u03b2', '\u03bb')`` (beta, lambda) for ecliptic
    coordinates, and ``('N', 'E')`` for any other (e.g. equatorial).
    """
    name = '' if system is None else str(system).lower()
    if 'galactic' in name:
        # galactic, supergalactic, galacticlsr
        return ('b', 'l')
    if 'ecliptic' in name:
        return ('\u03b2', '\u03bb')
    return ('N', 'E')


def calc_compass_center(image):
    # calculate center of data
    x = float(image.width) / 2.0
    y = float(image.height) / 2.0

    # radius we want the arms to be (approx 1/4 the smallest dimension)
    radius_px = float(min(image.width, image.height)) / 4.0

    return calc_compass_radius(image, x, y, radius_px)
