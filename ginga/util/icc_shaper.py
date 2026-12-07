#
# icc_shaper.py -- color conversion between matrix/TRC RGB ICC profiles
#                  with numpy, at any bit depth.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
"""Color conversion between "matrix/TRC" (also called "matrix-shaper") RGB
ICC profiles, with numpy.

Such a profile describes an RGB color space by a tone reproduction curve
(TRC) for each channel, which makes the values linear, and a matrix (the
XYZ of the three primaries) from linear RGB to the XYZ profile connection
space.  Practically all working space and display profiles are of this
kind (sRGB, Adobe RGB, Display P3, Rec. 2020, ProPhoto RGB, ...).

Pillow's ``ImageCms`` (LittleCMS) converts only 8-bit images; this module
converts images of any integer depth (e.g. 16-bit) or floating point
images (values nominally 0.0-1.0), with float32 arithmetic.  For these
profiles the perceptual, relative colorimetric and saturation intents give
the same result (the colors outside the destination gamut are clipped, or,
for floating point images, optionally kept: see convert()), and the
absolute colorimetric intent also adjusts for the media white points.
Black point compensation makes no difference (the black of these profiles
is 0).  Soft proofing is not supported.
"""
import struct

import numpy as np

__all__ = ['ShaperError', 'ShaperProfile', 'convert']


D50 = np.array([0.9642, 1.0, 0.8249])


class ShaperError(Exception):
    pass


def _s15f16(buf, offset, n):
    return np.array(struct.unpack_from('>{}i'.format(n), buf, offset),
                    dtype=float) / 65536.0


class Curve:
    """A tone reproduction curve (TRC): device value -> linear value, both
    0.0-1.0.

    Unclipped (``clip=False``), values outside 0.0-1.0 are converted as
    LittleCMS converts them in floating point: a parametric curve is
    extended by its formula (e.g. sRGB's linear segment below 0, and its
    power function above 1), a gamma curve by its power function above 1
    (with values below 0 taken as 0), and a table is clipped.
    """

    def __init__(self, buf):
        sig = buf[:4]
        if sig == b'curv':
            n = struct.unpack_from('>I', buf, 8)[0]
            if n == 0:
                self.kind, self.params = 'gamma', (1.0,)
            elif n == 1:
                gamma = struct.unpack_from('>H', buf, 12)[0] / 256.0
                self.kind, self.params = 'gamma', (gamma,)
            else:
                tbl = np.array(struct.unpack_from('>{}H'.format(n), buf, 12),
                               dtype=float) / 65535.0
                if np.any(np.diff(tbl) < 0):
                    raise ShaperError("tone curve is not monotonic")
                self.kind, self.params = 'table', (tbl,)
                self._inv = self._inverse_table(tbl)
        elif sig == b'para':
            ftype = struct.unpack_from('>H', buf, 8)[0]
            nparams = {0: 1, 1: 3, 2: 4, 3: 5, 4: 7}.get(ftype, None)
            if nparams is None:
                raise ShaperError("unknown parametric curve type {}".format(
                    ftype))
            p = list(_s15f16(buf, 12, nparams))
            # all as type 4: Y = (aX+b)^g + e for X >= d, else cX + f
            g = p[0]
            if ftype == 0:
                a, b, c, d, e, f = 1.0, 0.0, 0.0, 0.0, 0.0, 0.0
            elif ftype == 1:
                a, b = p[1], p[2]
                c, d, e, f = 0.0, -b / a, 0.0, 0.0
            elif ftype == 2:
                a, b, cc = p[1], p[2], p[3]
                c, d, e, f = 0.0, -b / a, cc, cc
            elif ftype == 3:
                a, b, c, d = p[1:5]
                e, f = 0.0, 0.0
            else:
                a, b, c, d, e, f = p[1:7]
            self.kind, self.params = 'para', (g, a, b, c, d, e, f)
        else:
            raise ShaperError("unsupported tone curve type {!r}".format(sig))

    @staticmethod
    def _inverse_table(tbl):
        # The table may have runs of equal values (e.g. zeros at the
        # start): the inverse of a run is its middle, except that of the
        # lowest value is its start and that of the highest its end (so
        # that black and white stay black and white)
        x = np.linspace(0.0, 1.0, len(tbl))
        vals, first, counts = np.unique(tbl, return_index=True,
                                        return_counts=True)
        x_first, x_last = x[first], x[first + counts - 1]
        x_inv = (x_first + x_last) / 2
        x_inv[0], x_inv[-1] = x_first[0], x_last[-1]
        return vals, x_inv

    def forward(self, x, clip=True):
        """Device values `x` (0.0-1.0) -> linear values."""
        if clip or self.kind == 'table':
            x = np.clip(x, 0.0, 1.0)
        if self.kind == 'gamma':
            return np.power(np.maximum(x, 0.0), self.params[0])
        if self.kind == 'table':
            tbl = self.params[0]
            return np.interp(x, np.linspace(0.0, 1.0, len(tbl)), tbl)
        g, a, b, c, d, e, f = self.params
        lin = np.power(np.maximum(a * x + b, 0.0), g) + e
        return np.where(x >= d, lin, c * x + f)

    def inverse(self, y, clip=True):
        """Linear values `y` (0.0-1.0) -> device values (0.0-1.0)."""
        if clip or self.kind == 'table':
            y = np.clip(y, 0.0, 1.0)
        if self.kind == 'gamma':
            g = self.params[0]
            if g == 1.0:
                return np.maximum(y, 0.0)
            return np.power(np.maximum(y, 0.0), np.float32(1.0 / g))
        if self.kind == 'table':
            vals, x_inv = self._inv
            if len(vals) == 1:
                return np.zeros_like(y)
            return np.interp(y, vals, x_inv)
        g, a, b, c, d, e, f = (np.float32(v) for v in self.params)
        # the linear value at the break point d
        y_d = (a * d + b) ** g + e if a * d + b > 0 else e
        with np.errstate(divide='ignore', invalid='ignore'):
            upper = (np.power(np.maximum(y - e, 0), np.float32(1.0) / g) -
                     b) / a
            lower = (y - f) / c if c != 0 else np.zeros_like(y)
        x = np.where(y >= y_d, upper, lower)
        if clip:
            return np.clip(x, 0.0, 1.0)
        return x


class ShaperProfile:
    """A matrix/TRC RGB ICC profile, read from its bytes."""

    def __init__(self, icc_bytes):
        buf = bytes(icc_bytes)
        if len(buf) < 132 or buf[36:40] != b'acsp':
            raise ShaperError("not an ICC profile")
        if buf[16:20] != b'RGB ' or buf[20:24] != b'XYZ ':
            raise ShaperError("not an RGB profile with an XYZ connection "
                              "space")
        ntags = struct.unpack_from('>I', buf, 128)[0]
        tags = {}
        for i in range(ntags):
            sig, off, size = struct.unpack_from('>4sII', buf, 132 + 12 * i)
            tags[sig] = buf[off:off + size]
        needed = [b'rXYZ', b'gXYZ', b'bXYZ', b'rTRC', b'gTRC', b'bTRC']
        if not all(sig in tags for sig in needed):
            raise ShaperError("not a matrix/TRC profile")

        def xyz(sig):
            tag = tags[sig]
            if tag[:4] != b'XYZ ':
                raise ShaperError("bad XYZ tag")
            return _s15f16(tag, 8, 3)

        # linear RGB -> XYZ (D50)
        self.matrix = np.array([xyz(b'rXYZ'), xyz(b'gXYZ'),
                                xyz(b'bXYZ')]).T
        if abs(np.linalg.det(self.matrix)) < 1e-9:
            raise ShaperError("singular colorant matrix")
        # the media white point, for the absolute colorimetric intent
        version = buf[8]
        if version < 4 and buf[12:16] == b'mntr':
            # as LittleCMS: the white point of a v2 display profile is
            # taken to be D50 (its colors are adapted to D50)
            self.white = D50
        else:
            self.white = xyz(b'wtpt') if b'wtpt' in tags else D50
        self.curves = [Curve(tags[sig]) for sig in (b'rTRC', b'gTRC',
                                                    b'bTRC')]


def _lut(curve, depth):
    """The linear values of all the `depth`-bit device values."""
    n = 2 ** depth
    return curve.forward(np.arange(n) / (n - 1)).astype(np.float32)


def convert(data, src, dst, intent='relative_colorimetric', out=None,
            clip=True):
    """Convert `data` from profile `src` to profile `dst`.

    Parameters
    ----------
    data : ndarray
        The image: RGB or RGBA (an alpha channel is passed through), of an
        unsigned integer type (scaled from its range) or floating point
        (nominally 0.0-1.0).

    src, dst : `ShaperProfile`
        The profiles.

    intent : str
        The rendering intent; only 'absolute_colorimetric' makes a
        difference.

    out : ndarray or None
        Where to put the result (the same shape and type as `data`; it
        may be `data`).

    clip : bool
        For floating point data: whether to clip the result to 0.0-1.0
        (the colors outside the destination gamut).  If False, values
        outside 0.0-1.0 (in the input, or out of gamut) are kept, as far
        as the tone curves allow (see `Curve`), so that such colors
        survive a conversion back.  Integer data is always clipped.

    Returns
    -------
    out : ndarray
        The converted image, of the same type as `data`.
    """
    if data.ndim != 3 or data.shape[2] not in (3, 4):
        raise ShaperError("data is not RGB[A]")
    dtype = data.dtype
    if np.issubdtype(dtype, np.unsignedinteger):
        maxv = np.iinfo(dtype).max
    elif np.issubdtype(dtype, np.floating):
        maxv = None
    else:
        raise ShaperError("can't convert data of type {}".format(dtype))
    clip = clip or maxv is not None

    mat = np.linalg.inv(dst.matrix)
    if intent == 'absolute_colorimetric':
        mat = mat @ np.diag(src.white / dst.white)
    mat = (mat @ src.matrix).astype(np.float32)

    if out is None:
        out = np.empty_like(data)
    ht, wd = data.shape[:2]

    # linear RGB, of the source
    lin = np.empty((ht, wd, 3), dtype=np.float32)
    for i, curve in enumerate(src.curves):
        if maxv is not None and maxv <= 65535:
            # by table
            lut = _lut(curve, int(np.log2(maxv + 1)))
            np.take(lut, data[..., i], out=lin[..., i])
        else:
            x = data[..., i].astype(np.float32)
            if maxv is not None:
                x /= maxv
            lin[..., i] = curve.forward(x, clip=clip)

    # linear RGB, of the destination
    lin = lin @ mat.T

    for i, curve in enumerate(dst.curves):
        y = curve.inverse(lin[..., i], clip=clip)
        if maxv is not None:
            y = np.rint(y * maxv)
        out[..., i] = y
    if data.shape[2] == 4 and out is not data:
        out[..., 3] = data[..., 3]
    return out
