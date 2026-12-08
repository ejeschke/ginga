#
# rgb_cms.py -- RGB color management handling.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#

import os
import sys
import glob
import hashlib
from io import BytesIO
from concurrent.futures import ThreadPoolExecutor
import threading
import warnings
import numpy as np

from ginga.misc import Bunch
from ginga.util import icc_shaper

from . import paths

from PIL import Image
# How about color management (ICC profile) support?
have_cms = False
have_pil_lcms = False

try:
    import PIL.ImageCms as ImageCms
    have_pil_lcms = True
    have_cms = True
except ImportError:
    pass

# python-lcms2 (optional) converts images of more than 8 bits per channel
# (Pillow converts only 8-bit images)
try:
    import lcms2
    have_lcms2 = True
except ImportError:
    have_lcms2 = False
# use it, if it is installed
use_lcms2 = have_lcms2
_lcms2_dtypes = (np.dtype(np.uint16), np.dtype(np.float16),
                 np.dtype(np.float32), np.dtype(np.float64))

basedir = paths.ginga_home

# Holds the profile files: name -> Bunch(name=, path=)
profile_dict = {}
rendering_intent = 'perceptual'
intents = dict(perceptual=0)

# The working profile, if there is one
working_profile = None

# Holds transforms
icc_transform_dict = {}

# Holds opened profiles (ImageCmsProfile), by name: those of profile_dict,
# profiles embedded in images (see add_embedded_profile()) and the
# built-in sRGB profile
_profile_cache = {}
# Holds profiles as icc_shaper.ShaperProfile (or None), by name
_shaper_cache = {}
# Holds python-lcms2 transforms
_lcms2_transform_dict = {}
# Holds converted single colors (see convert_color())
_color_cache = {}
_color_cache_max = 4096

# Number of threads used to apply a transform to a large image (in bands
# of rows); 1 for none.  There are no threads under Pyodide.
num_threads = 1 if sys.platform == 'emscripten' else min(8, os.cpu_count() or 1)
# images smaller than this (in pixels) are transformed in one piece
_min_band_pixels = 256 * 1024
_pool = None
_pool_lock = threading.Lock()


class ColorManagerError(Exception):
    pass


class ColorManager:

    def __init__(self, logger):
        self.logger = logger

    def can_profile(self):
        """Can (and should) images be converted to the working profile?
        Only if there is color management and a working profile is set
        (see `working_profile`)."""
        return (have_cms and working_profile is not None and
                have_profile(working_profile))

    def profile_to_working_numpy(self, image_np, kwds, intent=None):
        """Convert an RGB[A] image (8-bit) to the working profile.

        The image is assumed to be in sRGB, unless it has an embedded
        profile (``kwds['icc_profile']``) or its EXIF color space says it
        is Adobe RGB.  Returns the converted image, or `image_np` itself
        if it can't be or need not be converted.
        """
        shp = image_np.shape
        if len(shp) != 3 or shp[2] not in (3, 4):
            self.logger.info("Not an RGB image; leaving image unprofiled.")
            return image_np

        # If we have a working color profile then handle any embedded
        # profile or color space information, if possible
        if not have_cms:
            self.logger.info("No CMS is installed; leaving image unprofiled.")
            return image_np

        if not have_profile(working_profile):
            self.logger.info(
                "No working profile defined; leaving image unprofiled.")
            return image_np

        if not (np.issubdtype(image_np.dtype, np.unsignedinteger) or
                np.issubdtype(image_np.dtype, np.floating)):
            self.logger.info("Cannot profile images of type {}; leaving "
                             "image unprofiled.".format(image_np.dtype))
            return image_np

        if intent is None:
            intent = rendering_intent

        # Assume sRGB image, unless we learn to the contrary
        in_profile = 'sRGB'
        if 'icc_profile' in kwds:
            self.logger.debug("image has embedded color profile")
            try:
                in_profile = add_embedded_profile(kwds['icc_profile'])
            except Exception as e:
                self.logger.warning("Can't read embedded color profile: "
                                    "{!r}; leaving image unprofiled".format(e))
                return image_np

        else:
            # see if there is any EXIF tag about the colorspace
            csp = get_exif_colorspace(kwds)
            if csp in (0x2, 0xffff):
                # NOTE: 0xffff is really "uncalibrated" and should be
                # combined with a test of EXIF tag 0x0001
                # ('InteropIndex') == 'R03'
                self.logger.debug("hmm..this looks like an AdobeRGB image")
                in_profile = 'AdobeRGB'
                if not have_profile(in_profile):
                    self.logger.warning(
                        "Image seems to be Adobe RGB, but there is no "
                        "'AdobeRGB' profile; leaving image unprofiled")
                    return image_np

        if in_profile == working_profile:
            return image_np

        out_np = convert_profile_fromto(image_np, in_profile,
                                        working_profile, to_intent=intent,
                                        logger=self.logger)
        if out_np is not image_np:
            self.logger.info("converted from profile (%s) to profile (%s)" % (
                in_profile, working_profile))
        return out_np

    def profile_to_working_pil(self, image_pil, kwds, intent=None):
        image_np = np.asarray(image_pil)
        out_np = self.profile_to_working_numpy(image_np, kwds, intent=intent)
        if out_np is image_np:
            return image_pil
        return Image.fromarray(out_np)

# --- Color Management conversion functions ---


def _deprecated(name, instead):
    warnings.warn("rgb_cms.{}() is deprecated and will be removed in a "
                  "future release; use {} instead".format(name, instead),
                  DeprecationWarning, stacklevel=3)


def _to_image(image_np, flip_y=True):
    if flip_y:
        image_np = np.flipud(image_np)
    return Image.fromarray(image_np)


def _from_image(image_pil, flip_y=True):
    image_np = np.array(image_pil)
    if flip_y:
        image_np = np.flipud(image_np)
    return image_np


def to_image(image_np, flip_y=True):
    """Deprecated: use ``PIL.Image.fromarray()`` (and ``np.flipud()``)."""
    _deprecated('to_image', 'PIL.Image.fromarray()')
    return _to_image(image_np, flip_y=flip_y)


def from_image(image_pil, flip_y=True):
    """Deprecated: use ``np.array()`` (and ``np.flipud()``)."""
    _deprecated('from_image', 'numpy.array()')
    return _from_image(image_pil, flip_y=flip_y)


def convert_profile_pil(image_pil, inprof_path, outprof_path, intent_name,
                        inPlace=False):
    """Deprecated: use convert_profile_fromto() (with profile names)."""
    _deprecated('convert_profile_pil', 'convert_profile_fromto()')
    return _convert_profile_pil(image_pil, inprof_path, outprof_path,
                                intent_name, inPlace=inPlace)


def _convert_profile_pil(image_pil, inprof_path, outprof_path, intent_name,
                         inPlace=False):
    if not have_cms:
        return image_pil

    image_out = ImageCms.profileToProfile(image_pil, inprof_path,
                                          outprof_path,
                                          renderingIntent=intents[intent_name],
                                          outputMode='RGB', inPlace=inPlace,
                                          flags=0)
    if inPlace:
        return image_pil
    return image_out


def convert_profile_pil_transform(image_pil, transform, inPlace=False):
    """Deprecated: use apply_transform() (or convert_profile_fromto())."""
    _deprecated('convert_profile_pil_transform', 'apply_transform()')
    return _convert_profile_pil_transform(image_pil, transform,
                                          inPlace=inPlace)


def _convert_profile_pil_transform(image_pil, transform, inPlace=False):
    if not have_cms:
        return image_pil

    image_out = ImageCms.applyTransform(image_pil, transform, inPlace)
    if inPlace:
        return image_pil
    return image_out


def cmyk_to_srgb(image_pil, icc_profile, intent_name=None):
    """Convert a CMYK Pillow image to sRGB, using the color profile
    `icc_profile` (the bytes of an ICC profile, e.g. embedded in the
    image file).  Returns a new image in 'RGB' mode.
    """
    if not have_cms:
        raise ColorManagerError("Color management (PIL.ImageCms) is "
                                "not available")
    if intent_name is None:
        intent_name = rendering_intent
    inprof = ImageCms.ImageCmsProfile(BytesIO(icc_profile))
    outprof = get_profile('sRGB')
    return ImageCms.profileToProfile(image_pil, inprof, outprof,
                                     renderingIntent=get_intent(intent_name),
                                     outputMode='RGB')


def convert_profile_numpy(image_np, inprof_path, outprof_path, intent_name):
    """Deprecated: use convert_profile_fromto() (with profile names)."""
    _deprecated('convert_profile_numpy', 'convert_profile_fromto()')
    if not have_cms:
        return image_np

    in_image_pil = _to_image(image_np)
    out_image_pil = _convert_profile_pil(in_image_pil, inprof_path,
                                         outprof_path, intent_name)
    image_out = _from_image(out_image_pil)
    return image_out


def convert_profile_numpy_transform(image_np, transform):
    """Deprecated: use apply_transform() (or convert_profile_fromto())."""
    _deprecated('convert_profile_numpy_transform', 'apply_transform()')
    if not have_cms:
        return image_np

    in_image_pil = _to_image(image_np)
    _convert_profile_pil_transform(in_image_pil, transform, inPlace=True)
    image_out = _from_image(in_image_pil)
    return image_out


def _transform_key(from_name, to_name, to_intent, proof_name,
                   proof_intent, flags, mode='RGB'):
    return (from_name, to_name, to_intent, proof_name, proof_intent, flags,
            mode)


def get_transform_key(from_name, to_name, to_intent, proof_name,
                      proof_intent, flags, mode='RGB'):
    """Deprecated (internal)."""
    _deprecated('get_transform_key', 'get_transform()')
    return _transform_key(from_name, to_name, to_intent, proof_name,
                          proof_intent, flags, mode=mode)


def get_transform(from_name, to_name, to_intent='perceptual',
                  proof_name=None, proof_intent=None,
                  use_black_pt=False, mode='RGB'):
    """Get a transform between the profiles named `from_name` and
    `to_name` (see get_profile()), for images in Pillow mode `mode`
    ('RGB' or 'RGBA'; alpha is passed through).  Transforms are cached.
    """
    global icc_transform_dict

    if not have_cms:
        raise ColorManagerError("Either pillow is not installed, or there is "
                                "no ICC support in this version of pillow")

    flags = 0
    if proof_name is not None:
        flags |= _get_flag('SOFTPROOFING')
        if proof_intent is None:
            proof_intent = 'perceptual'
    if use_black_pt:
        flags |= _get_flag('BLACKPOINTCOMPENSATION')

    key = _transform_key(from_name, to_name, to_intent, proof_name,
                         proof_intent, flags, mode)

    try:
        output_transform = icc_transform_dict[key]

    except KeyError:
        # try to build transform on the fly
        try:
            if proof_name is not None:
                output_transform = ImageCms.buildProofTransform(
                    get_profile(from_name), get_profile(to_name),
                    get_profile(proof_name), mode, mode,
                    renderingIntent=get_intent(to_intent),
                    proofRenderingIntent=get_intent(proof_intent),
                    flags=flags)
            else:
                output_transform = ImageCms.buildTransform(
                    get_profile(from_name), get_profile(to_name),
                    mode, mode,
                    renderingIntent=get_intent(to_intent),
                    flags=flags)

            # cache it so we don't have to build it later
            icc_transform_dict[key] = output_transform

        except Exception as e:
            raise ColorManagerError("Failed to build profile transform: {!r}".format(e))

    return output_transform


def _get_flag(name):
    # supporting multiple versions of Pillow...sigh..
    if hasattr(ImageCms, 'Flags'):
        # Pillow >= 10
        return int(ImageCms.Flags[name])
    return ImageCms.FLAGS[name]


def _get_pool():
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ThreadPoolExecutor(max_workers=num_threads,
                                       thread_name_prefix='rgb_cms')
        return _pool


def apply_transform(image_np, transform):
    """Apply an ICC `transform` (see get_transform()) to an image.

    `image_np` is an 8-bit RGB or RGBA array (with the mode the transform
    was built for).  Returns a new array; large images are transformed in
    bands of rows, in parallel (see `num_threads`).
    """
    out = np.array(image_np, dtype=np.uint8, order='C')
    ht, wd = out.shape[:2]

    def _apply(band):
        image_pil = Image.fromarray(band)
        ImageCms.applyTransform(image_pil, transform, True)
        # NOTE: Pillow may share the memory of `band` (e.g. for RGBA),
        # in which case this is a copy onto itself
        band[...] = np.asarray(image_pil)

    n = min(num_threads, max(1, (ht * wd) // _min_band_pixels), ht)
    if n <= 1:
        _apply(out)
    else:
        bands = np.array_split(out, n, axis=0)
        # (list() to wait for all of them, and to raise any error)
        list(_get_pool().map(_apply, bands))
    return out


def get_shaper(name):
    """Get the profile named `name` (see get_profile()) as a
    `~ginga.util.icc_shaper.ShaperProfile`, or None if it is not a
    matrix/TRC RGB profile."""
    try:
        return _shaper_cache[name]
    except KeyError:
        pass
    try:
        shaper = icc_shaper.ShaperProfile(get_profile_bytes(name))
    except icc_shaper.ShaperError:
        shaper = None
    _shaper_cache[name] = shaper
    return shaper


def apply_shaper(image_np, src, dst, intent='perceptual', clip=True):
    """Convert an RGB or RGBA image of any depth from the matrix/TRC
    profile `src` to `dst` (see icc_shaper.convert()).  Returns a new
    array; large images are converted in bands of rows, in parallel (see
    `num_threads`).
    """
    out = np.empty_like(image_np)
    ht, wd = image_np.shape[:2]
    n = min(num_threads, max(1, (ht * wd) // _min_band_pixels), ht)
    if n <= 1:
        return icc_shaper.convert(image_np, src, dst, intent=intent, out=out,
                                  clip=clip)

    rows = np.array_split(np.arange(ht), n)

    def _apply(idx):
        sl = slice(idx[0], idx[-1] + 1)
        icc_shaper.convert(image_np[sl], src, dst, intent=intent,
                           out=out[sl], clip=clip)

    # (list() to wait for all of them, and to raise any error)
    list(_get_pool().map(_apply, rows))
    return out


def convert_profile_fromto(image_np, from_name, to_name,
                           to_intent='perceptual',
                           proof_name=None, proof_intent=None,
                           use_black_pt=False, logger=None, clip=True):
    """Convert an RGB or RGBA image from the profile `from_name` to
    `to_name` (names as for get_profile()).  Returns a new array, or
    `image_np` itself if it can't be converted.

    An 8-bit image is converted with Pillow (LittleCMS).  An image of
    more bits per channel (unsigned integers), or of floating point values
    (nominally 0.0-1.0), is converted at its depth: with python-lcms2
    (LittleCMS), if it is installed (see `use_lcms2`), or else with
    icc_shaper, if both profiles are matrix/TRC RGB profiles and there is
    no soft proofing.

    The colors of the result outside the destination gamut are clipped,
    unless the image is of floating point values and `clip` is False:
    then values outside 0.0-1.0 are kept (as far as the profiles' tone
    curves allow), so that such colors survive a later conversion to a
    wider gamut (e.g. in an editing workflow).  The viewer displays such
    values as 0.0 or 1.0 (they are clipped by the cut levels).
    """
    if image_np.ndim != 3 or image_np.shape[2] not in (3, 4):
        if logger is not None:
            logger.info("Can only profile RGB[A] images; "
                        "leaving image unprofiled.")
        return image_np

    if image_np.dtype != np.uint8:
        return _convert_deep(image_np, from_name, to_name, to_intent,
                             proof_name, proof_intent, use_black_pt, logger,
                             clip)

    # a 4th channel is taken as alpha, which is passed through
    mode = 'RGB' if image_np.shape[2] == 3 else 'RGBA'
    try:
        output_transform = get_transform(from_name, to_name,
                                         to_intent=to_intent,
                                         proof_name=proof_name,
                                         proof_intent=proof_intent,
                                         use_black_pt=use_black_pt,
                                         mode=mode)

        return apply_transform(image_np, output_transform)

    except Exception as e:
        if logger is not None:
            logger.warning("Error converting profile from '{}' to '{}': {!r}".format(
                from_name, to_name, e))
            logger.warning("Leaving image unprofiled")
        return image_np


def _get_lcms2_transform(from_name, to_name, to_intent, proof_name,
                         proof_intent, use_black_pt):
    key = (from_name, to_name, get_intent(to_intent), proof_name,
           None if proof_name is None else get_intent(proof_intent),
           bool(use_black_pt))
    try:
        return _lcms2_transform_dict[key]
    except KeyError:
        pass
    kwargs = dict(intent=key[2], bpc=key[5],
                  # NOTE: LittleCMS's optimization (precalculated tables)
                  # is far less accurate than 16 bits: up to ~10% of the
                  # range off
                  optimize=False)
    if proof_name is not None:
        kwargs.update(proof=lcms2.Profile(get_profile_bytes(proof_name)),
                      proof_intent=key[4])
    try:
        transform = lcms2.Transform(lcms2.Profile(get_profile_bytes(from_name)),
                                    lcms2.Profile(get_profile_bytes(to_name)),
                                    **kwargs)
    except Exception as e:
        raise ColorManagerError("Failed to build profile transform: {!r}".format(e))
    _lcms2_transform_dict[key] = transform
    return transform


def _convert_deep(image_np, from_name, to_name, to_intent, proof_name,
                  proof_intent, use_black_pt, logger, clip=True):
    # convert an image of more than 8 bits per channel: with LittleCMS
    # (python-lcms2), if it is installed, or else with icc_shaper
    def _cant(msg):
        if logger is not None:
            logger.info("{}; leaving image unprofiled.".format(msg))
        return image_np

    dtype = image_np.dtype
    if not (np.issubdtype(dtype, np.unsignedinteger) or
            np.issubdtype(dtype, np.floating)):
        return _cant("Can't profile images of type {}".format(dtype))
    if proof_name is not None and proof_intent is None:
        proof_intent = 'perceptual'

    if use_lcms2 and dtype in _lcms2_dtypes:
        try:
            transform = _get_lcms2_transform(from_name, to_name, to_intent,
                                             proof_name, proof_intent,
                                             use_black_pt)
            # (it is applied on several threads: see lcms2.set_threads())
            out = transform.apply(np.ascontiguousarray(image_np))
            if clip and np.issubdtype(dtype, np.floating):
                # LittleCMS converts floating point values "unbounded":
                # clip the colors outside the destination gamut, as for
                # integer data
                np.clip(out[..., :3], 0.0, 1.0, out=out[..., :3])
            return out

        except Exception as e:
            if logger is not None:
                logger.warning("Error converting profile from '{}' to '{}': "
                               "{!r}".format(from_name, to_name, e))
            return _cant("Conversion failed")

    if proof_name is not None:
        return _cant("Can't soft proof images of more than 8 bits per "
                     "channel without python-lcms2")
    try:
        src, dst = get_shaper(from_name), get_shaper(to_name)
    except ColorManagerError as e:
        return _cant(str(e))
    if src is None or dst is None:
        return _cant("Can only profile images of more than 8 bits per "
                     "channel between matrix/TRC RGB profiles without "
                     "python-lcms2")
    return apply_shaper(image_np, src, dst, intent=get_intent_name(to_intent),
                        clip=clip)


def get_shaper_tables(from_name, to_name, to_intent='perceptual',
                      proof_name=None, size=1024):
    """The tables for a GPU shader to convert colors from the profile
    `from_name` to `to_name`, if both are matrix/TRC RGB profiles and there
    is no soft proofing (otherwise None).

    The conversion is: linearize each channel (``r, g, b``) with the source
    tone curves, multiply by a 3x3 matrix, clip to 0.0-1.0 and encode each
    channel with the destination tone curves.  The result is a float32
    array of shape ``(2 * size + 3, 4)``:

    - rows ``0`` to ``size - 1``: the linear values of the source curves
      at ``size`` device values evenly spaced from 0.0 to 1.0 (in columns
      0-2, for r, g and b);
    - rows ``size`` to ``2 * size - 1``: the device values of the
      destination curves at linear values ``u ** 2`` for ``size`` values
      ``u`` evenly spaced from 0.0 to 1.0 (the table is indexed by the
      square root of the linear value, which spreads the dark values,
      where the curves are steep);
    - rows ``2 * size`` to ``2 * size + 2``: the columns of the matrix.

    Interpolated linearly, the tables give colors within about 0.15 of an
    8-bit level of the exact conversion (see icc_shaper).
    """
    if proof_name is not None:
        return None
    src, dst = get_shaper(from_name), get_shaper(to_name)
    if src is None or dst is None:
        return None
    mat = np.linalg.inv(dst.matrix)
    if get_intent_name(to_intent) == 'absolute_colorimetric':
        mat = mat @ np.diag(src.white / dst.white)
    mat = mat @ src.matrix
    u = np.linspace(0.0, 1.0, size)
    out = np.zeros((2 * size + 3, 4), dtype=np.float32)
    for i in range(3):
        out[:size, i] = src.curves[i].forward(u)
        out[size:2 * size, i] = dst.curves[i].inverse(u ** 2)
        out[2 * size + i, :3] = mat[:, i]
    return out


def convert_color(rgb, from_name, to_name, to_intent='perceptual',
                  proof_name=None, proof_intent=None, use_black_pt=False):
    """Convert a single color `rgb` (r, g, b, as floats 0.0-1.0) from the
    profile `from_name` to `to_name` (see convert_profile_fromto()).
    Returns the converted (r, g, b), or `rgb` itself if it can't be
    converted.  The results are cached."""
    rgb = tuple(float(v) for v in rgb[:3])
    if proof_name is not None and proof_intent is None:
        proof_intent = 'perceptual'
    key = (rgb, from_name, to_name, get_intent(to_intent), proof_name,
           None if proof_name is None else get_intent(proof_intent),
           bool(use_black_pt))
    try:
        return _color_cache[key]
    except KeyError:
        pass
    kwargs = dict(to_intent=to_intent, proof_name=proof_name,
                  proof_intent=proof_intent, use_black_pt=use_black_pt)
    # at 16 bits, if possible (see convert_profile_fromto())
    arr = np.rint(np.clip(np.array([[rgb]]), 0.0, 1.0) * 65535).astype(
        np.uint16)
    res = convert_profile_fromto(arr, from_name, to_name, **kwargs)
    if res is not arr:
        out = tuple(float(v) for v in res[0, 0] / 65535)
    else:
        arr = np.rint(arr / 257).astype(np.uint8)
        res = convert_profile_fromto(arr, from_name, to_name, **kwargs)
        if res is arr:
            return rgb
        out = tuple(float(v) for v in res[0, 0] / 255)
    if len(_color_cache) >= _color_cache_max:
        _color_cache.clear()
    _color_cache[key] = out
    return out


def set_rendering_intent(intent):
    """
    Sets the color management attribute rendering intent.

    Parameters
    ----------
    intent: str or int
      The name of an intent (see get_intents()), or its number:
      0: perceptual, 1: relative colorimetric, 2: saturation,
      3: absolute colorimetric
    """
    global rendering_intent
    get_intent(intent)
    rendering_intent = intent


def get_intent(intent):
    """Get the number (as used by Pillow) of a rendering intent, given by
    name (see get_intents()) or number."""
    if isinstance(intent, str):
        try:
            return intents[intent]
        except KeyError:
            raise ColorManagerError("No rendering intent '{}'".format(intent))
    if int(intent) not in (0, 1, 2, 3):
        raise ColorManagerError("No rendering intent {}".format(intent))
    return int(intent)


def get_intent_name(intent):
    """Get the name of a rendering intent, given by name or number."""
    num = get_intent(intent)
    for name, val in intents.items():
        if val == num:
            return name
    return intent


def get_profile(name):
    """Get the (opened) color profile named `name`.

    This is one of the profile files (see get_profiles()), a profile
    embedded in an image (see add_embedded_profile()) or 'sRGB', which is
    built in if there is no profile file of that name.
    """
    try:
        return _profile_cache[name]
    except KeyError:
        pass
    if name in profile_dict:
        profile = ImageCms.ImageCmsProfile(profile_dict[name].path)
    elif name == 'sRGB' and have_cms:
        profile = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB'))
    else:
        raise ColorManagerError("No color profile '{}'".format(name))
    _profile_cache[name] = profile
    return profile


def get_profile_bytes(name):
    """Get the ICC profile named `name` (see get_profile()) as bytes, e.g.
    to embed it in an image file."""
    if name in profile_dict:
        with open(profile_dict[name].path, 'rb') as in_f:
            return in_f.read()
    return get_profile(name).tobytes()


def get_image_profile(header):
    """Get the name of the color profile of an RGB image, from its
    `header` (see add_embedded_profile()), or None if it has none (and
    should be taken to be sRGB)."""
    icc_profile = header.get('icc_profile', None)
    if icc_profile is None or not have_cms:
        return None
    return add_embedded_profile(icc_profile)


def _get_known_profile(digest):
    """Get the name of the profile file (see get_profiles()) whose md5
    digest is `digest`, or None."""
    for name, bnch in profile_dict.items():
        if 'md5' not in bnch:
            try:
                with open(bnch.path, 'rb') as in_f:
                    bnch.md5 = hashlib.md5(in_f.read()).hexdigest()  # nosec
            except OSError:
                bnch.md5 = None
        if bnch.md5 == digest:
            return name
    return None


def add_embedded_profile(icc_profile):
    """Make a profile embedded in an image (the bytes of an ICC profile)
    available to the conversion functions, and return the name to use
    for it.  This is the name of a profile file, if it is the same as
    one (e.g. the working profile, if the image was converted to it);
    otherwise it is made up (and not added to the profiles listed by
    get_profiles()).
    """
    digest = hashlib.md5(icc_profile).hexdigest()  # nosec
    name = _get_known_profile(digest)
    if name is not None:
        return name
    # NOTE: is there a way to get a name for this embedded profile?
    # make up a unique name
    name = 'embedded-' + digest
    if name not in _profile_cache:
        _profile_cache[name] = ImageCms.ImageCmsProfile(BytesIO(icc_profile))
    return name


def get_exif_colorspace(kwds):
    """Get the value of the EXIF ColorSpace tag from the keywords of an
    image (as read by Pillow or exifread), or None."""
    for key in ('ColorSpace', 'EXIF ColorSpace'):
        if key in kwds:
            val = kwds[key]
            # exifread gives an IfdTag
            val = getattr(val, 'values', val)
            if isinstance(val, (list, tuple)):
                val = val[0] if len(val) > 0 else None
            try:
                return int(val)
            except (TypeError, ValueError):
                return None
    return None


# The profiles distributed with Ginga (see ginga/profiles/README.txt)
bundled_profile_dir = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), 'profiles')
# The user's profiles
user_profile_dir = os.path.join(basedir, "profiles")
# Other names for profiles, which apply if there is no profile file of
# that name
profile_aliases = dict(AdobeRGB='AdobeCompat')


def find_profiles(dirs, aliases=None):
    """Find the ICC profiles (``*.icc`` files) in the folders `dirs`.

    Returns a dict of profile name (the file name without ``.icc``) ->
    Bunch(name=, path=).  A profile in a later folder takes precedence
    over one of the same name in an earlier one.  `aliases` is a dict of
    other names for the profiles, added where there is no profile of that
    name.
    """
    profiles = {}
    for dirname in dirs:
        for path in sorted(glob.glob(os.path.join(dirname, "*.icc"))):
            profname = os.path.splitext(os.path.basename(path))[0]
            profiles[profname] = Bunch.Bunch(name=profname,
                                             path=os.path.abspath(path))
    if aliases is not None:
        for alias, profname in aliases.items():
            if alias not in profiles and profname in profiles:
                profiles[alias] = profiles[profname]
    return profiles


# Look up all the profiles available: the bundled ones and the user's
profile_dict.update(find_profiles([bundled_profile_dir, user_profile_dir],
                                  aliases=profile_aliases))

if have_pil_lcms:
    d = dict(absolute_colorimetric=ImageCms.Intent.ABSOLUTE_COLORIMETRIC,
             perceptual=ImageCms.Intent.PERCEPTUAL,
             relative_colorimetric=ImageCms.Intent.RELATIVE_COLORIMETRIC,
             saturation=ImageCms.Intent.SATURATION)
    intents.update(d)

    # Build transforms for profile conversions for which we have profiles


def have_profile(name):
    """Is there a profile named `name` (a profile file, or the built-in
    sRGB)?"""
    return name in profile_dict or (name == 'sRGB' and have_cms)


def get_profiles():
    """Get the names of the profiles: those of the profile files (the
    bundled ones and the user's) and their aliases, and 'sRGB'."""
    names = set(profile_dict.keys())
    if have_cms:
        names.add('sRGB')
    return sorted(names)


def get_intents():
    names = list(intents.keys())
    names.sort()
    return names


def set_profile_alias(alias, profname):
    global profile_dict
    profile_dict[alias] = profile_dict[profname]
    _profile_cache.pop(alias, None)
    _shaper_cache.pop(alias, None)
    _color_cache.clear()
    for key in list(_lcms2_transform_dict):
        if alias in (key[0], key[1], key[3]):
            del _lcms2_transform_dict[key]
