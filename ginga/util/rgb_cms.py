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
import numpy as np

from ginga.misc import Bunch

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
        return have_cms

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

        if image_np.dtype != np.uint8:
            self.logger.info(
                "Cannot profile >8 bpp images; leaving image unprofiled.")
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


def to_image(image_np, flip_y=True):
    if flip_y:
        image_np = np.flipud(image_np)
    return Image.fromarray(image_np)


def from_image(image_pil, flip_y=True):
    image_np = np.array(image_pil)
    if flip_y:
        image_np = np.flipud(image_np)
    return image_np


def convert_profile_pil(image_pil, inprof_path, outprof_path, intent_name,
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
    if not have_cms:
        return image_np

    in_image_pil = to_image(image_np)
    out_image_pil = convert_profile_pil(in_image_pil,
                                        inprof_path, outprof_path, intent_name)
    image_out = from_image(out_image_pil)
    return image_out


def convert_profile_numpy_transform(image_np, transform):
    if not have_cms:
        return image_np

    in_image_pil = to_image(image_np)
    convert_profile_pil_transform(in_image_pil, transform, inPlace=True)
    image_out = from_image(in_image_pil)
    return image_out


def get_transform_key(from_name, to_name, to_intent, proof_name,
                      proof_intent, flags, mode='RGB'):
    return (from_name, to_name, to_intent, proof_name, proof_intent, flags,
            mode)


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

    key = get_transform_key(from_name, to_name, to_intent, proof_name,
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


def convert_profile_fromto(image_np, from_name, to_name,
                           to_intent='perceptual',
                           proof_name=None, proof_intent=None,
                           use_black_pt=False, logger=None):
    """Convert an 8-bit RGB or RGBA image from the profile `from_name` to
    `to_name` (names as for get_profile()).  Returns a new array, or
    `image_np` itself if it can't be converted.
    """
    if (image_np.dtype != np.uint8 or image_np.ndim != 3 or
            image_np.shape[2] not in (3, 4)):
        if logger is not None:
            logger.info("Can only profile 8 bpp RGB[A] images; "
                        "leaving image unprofiled.")
        return image_np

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
