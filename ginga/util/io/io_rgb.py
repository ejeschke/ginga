#
# io_rgb.py -- RGB image file handling.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import time
import mimetypes
import warnings
from io import BytesIO

import numpy as np
from PIL import Image
from PIL import ExifTags
from PIL.ExifTags import TAGS

from ginga.BaseImage import Header, ImageError
from ginga.util import iohelper, rgb_cms
from ginga.util.io import io_base
from ginga.misc import Bunch
from ginga import trcalc

# optional imports
try:
    # do we have opencv available?
    import cv2
    have_opencv = True
except ImportError:
    have_opencv = False

try:
    # for the WCS of images with AVM (Astronomy Visualization Metadata)
    from pyavm import AVM
    have_avm = True
except ImportError:
    have_avm = False

try:
    # for opening HEIC (Apple image) files)
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass
# For testing...
#have_opencv = False
#have_avm = False


def load_file(filepath, idx=None, logger=None, **kwargs):
    """
    Load an object from a RGB file.

    """
    opener = RGBFileHandler(logger)
    return opener.load_file(filepath, **kwargs)


def write_png(filepath, data_np, icc_profile=None, compress_level=6):
    """Write an 8-bit or 16-bit image (gray, gray with alpha, RGB or RGBA)
    as a PNG file, with an embedded ICC profile (the bytes of one).

    Unlike Pillow, this writes 16-bit RGB[A] images.
    """
    import struct
    import zlib

    data_np = np.asarray(data_np)
    if data_np.dtype not in (np.uint8, np.uint16):
        raise ImageError("Can only write 8 or 16-bit images as PNG")
    if data_np.ndim == 2:
        data_np = data_np[..., np.newaxis]
    ht, wd, depth = data_np.shape
    color_type = {1: 0, 2: 4, 3: 2, 4: 6}.get(depth, None)
    if color_type is None:
        raise ImageError("Can't write an image of {} channels as PNG".format(
            depth))
    bit_depth = data_np.dtype.itemsize * 8

    def chunk(kind, body):
        return (struct.pack('>I', len(body)) + kind + body +
                struct.pack('>I', zlib.crc32(kind + body) & 0xffffffff))

    # rows of big-endian samples, each preceded by a filter type (0: none)
    rows = data_np.astype(data_np.dtype.newbyteorder('>'), copy=False)
    rows = rows.reshape(ht, wd * depth).view(np.uint8)
    raw = np.empty((ht, rows.shape[1] + 1), dtype=np.uint8)
    raw[:, 0] = 0
    raw[:, 1:] = rows

    png = [b'\x89PNG\r\n\x1a\n',
           chunk(b'IHDR', struct.pack('>IIBBBBB', wd, ht, bit_depth,
                                      color_type, 0, 0, 0))]
    if icc_profile is not None:
        png.append(chunk(b'iCCP', b'ICC profile\0\0' +
                         zlib.compress(icc_profile)))
    png.append(chunk(b'IDAT', zlib.compress(raw.tobytes(), compress_level)))
    png.append(chunk(b'IEND', b''))
    with open(filepath, 'wb') as out_f:
        out_f.write(b''.join(png))


def pillow_reduces_depth(image_pil):
    """Does Pillow read the image (opened, not yet loaded) with fewer bits
    per channel than the file has?  It does for 16-bit RGB[A] (and gray
    with alpha) images, e.g. PNG, TIFF and PPM files, which it reads as
    8-bit.  (16-bit gray images it reads at full depth.)
    """
    if image_pil.mode.startswith('I') or image_pil.mode == 'F':
        return False
    for tile in getattr(image_pil, 'tile', None) or []:
        args = tile[3]
        if isinstance(args, str):
            args = (args,)
        if not isinstance(args, tuple) or len(args) == 0:
            continue
        if isinstance(args[0], str) and ';16' in args[0]:
            return True
        if (image_pil.format == 'PPM' and len(args) > 1 and
                isinstance(args[1], int) and args[1] > 255):
            # (the maximum value of a PPM/PGM file)
            return True
    return False


def file_reduces_depth(filepath):
    """Does Pillow read the image file `filepath` with fewer bits per
    channel than it has?  (see pillow_reduces_depth())"""
    try:
        with Image.open(filepath) as image_pil:
            return pillow_reduces_depth(image_pil)
    except Exception:
        return False


def narrow_int32(data_np):
    """Return 32-bit integer data as 16-bit, if it fits.

    Gray images with 32-bit integer pixels often hold 16-bit values
    (e.g. some 16-bit PNG and TIFF files).
    """
    if (data_np.dtype in (np.int32, np.uint32) and data_np.size > 0 and
            data_np.min() >= 0 and data_np.max() <= 65535):
        data_np = data_np.astype(np.uint16)
    return data_np


class BaseRGBFileHandler(io_base.BaseIOHandler):

    name = 'RGB'

    def __init__(self, logger):
        super(BaseRGBFileHandler, self).__init__(logger)

        self._path = None
        self.fileinfo = None

        self.clr_mgr = rgb_cms.ColorManager(self.logger)

    def _profile_to_working(self, data_np, kwds):
        """Convert RGB[A] data to the working color profile, if one is set
        (see rgb_cms), from the profile described by the header `kwds`.
        If it is converted, the header then holds the working profile."""
        out_np = self.clr_mgr.profile_to_working_numpy(data_np, kwds)
        if out_np is not data_np:
            # the data is now in the working profile
            kwds['icc_profile'] = rgb_cms.get_profile_bytes(
                rgb_cms.working_profile)
        return out_np

    def load_file(self, filespec, dstobj=None, **kwargs):
        info = iohelper.get_fileinfo(filespec)
        if not info.ondisk:
            raise ValueError("File does not appear to be on disk: %s" % (
                info.url))

        filepath = info.filepath
        if dstobj is None:
            # Put here to avoid circular import
            from ginga.RGBImage import RGBImage
            dstobj = RGBImage(logger=self.logger)

        header = Header()
        metadata = {'header': header, 'path': filepath}

        data_np = self.imload(filepath, metadata)

        dstobj.set_data(data_np, metadata=metadata,
                        order=metadata.get('order', None))

        if dstobj.name is not None:
            dstobj.set(name=dstobj.name)
        else:
            name = iohelper.name_image_from_path(filepath, idx=None)
            dstobj.set(name=name)

        dstobj.set(path=filepath, idx=None, image_loader=self.load_file)
        return dstobj

    def open_file(self, filespec, **kwargs):
        self._path = filespec
        return self

    def close(self):
        self._path = None

    def __len__(self):
        return 1

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    def __del__(self):
        self.close()

    def load_idx_cont(self, idx_spec, loader_cont_fn, **kwargs):

        # TODO: raise an error if idx_spec doesn't match a single image
        idx = 0
        if idx_spec is not None and idx_spec != '':
            idx = int(idx_spec)

        data_obj = self.load_idx(idx, **kwargs)

        # call continuation function
        loader_cont_fn(data_obj)

    def imload(self, filepath, metadata):
        """Load an image file, guessing the format, and return a numpy
        array containing an RGB image.  If EXIF keywords can be read
        they are returned in the metadata.
        """
        start_time = time.time()
        typ, enc = mimetypes.guess_type(filepath)
        if not typ:
            typ = 'image/jpeg'
        typ, subtyp = typ.split('/')
        self.logger.debug("MIME type is %s/%s" % (typ, subtyp))

        data_np = self._imload(filepath, metadata)

        end_time = time.time()
        self.logger.debug("loading time %.4f sec" % (end_time - start_time))
        return data_np

    def imresize(self, data, new_wd, new_ht, method='bilinear'):
        """Scale an image in numpy array _data_ to the specified width and
        height.  A smooth scaling is preferred.
        """
        start_time = time.time()

        newdata = self._imresize(data, new_wd, new_ht, method=method)

        end_time = time.time()
        self.logger.debug("scaling time %.4f sec" % (end_time - start_time))

        return newdata

    def _get_avm_header(self, filepath, shape):
        """Get the WCS (and some descriptive keywords) of an image file
        that has AVM (Astronomy Visualization Metadata) with spatial
        information, as a FITS header (AstroHeader), or None.  `shape` is
        the shape of the image's data, which may be smaller than the image
        the WCS was made for."""
        if not have_avm:
            return None
        try:
            # (Pillow reads the XMP packet of JPEG, PNG and TIFF files)
            with Image.open(filepath) as image_pil:
                xmp = image_pil.info.get('xmp', None)
        except Exception:
            return None
        if not xmp:
            return None
        if isinstance(xmp, str):
            xmp = xmp.encode('utf-8')
        if b'Spatial.' not in xmp:
            return None

        try:
            with warnings.catch_warnings():
                # (e.g. about assuming the ICRS or an equinox of 2000)
                warnings.simplefilter('ignore')
                avm = AVM.from_xml(xmp)
                wcs = avm.to_wcs()
                ht, wd = shape[:2]
                ref_dim = avm.Spatial.ReferenceDimension
                if ref_dim is not None and tuple(ref_dim) != (wd, ht):
                    # the WCS is of an image of another size (e.g. the
                    # original): scale it (not with pyavm's target_shape,
                    # which is half a pixel off, and doesn't scale a CD
                    # matrix)
                    scale_x, scale_y = wd / ref_dim[0], ht / ref_dim[1]
                    if abs(scale_x - scale_y) > 0.01 * scale_x:
                        raise ValueError("the image of {}x{} is not a "
                                         "scaled one of {}x{}".format(
                                             wd, ht, *ref_dim))
                    scale = np.array([scale_x, scale_y])
                    # (the edges of the image are at pixel 0.5 and N+0.5)
                    wcs.wcs.crpix = (wcs.wcs.crpix - 0.5) * scale + 0.5
                    if wcs.wcs.has_cd():
                        wcs.wcs.cd = wcs.wcs.cd / scale
                    else:
                        wcs.wcs.cdelt = wcs.wcs.cdelt / scale
                wcs_hdr = wcs.to_header()

        except Exception as e:
            self.logger.warning("Can't make a WCS of the AVM metadata of "
                                "'{}': {}".format(filepath, e))
            return None

        from ginga.AstroImage import AstroHeader
        hdr = AstroHeader()
        for card in wcs_hdr.cards:
            hdr.set_card(card.keyword, card.value, comment=card.comment)
        hdr.set_card('NAXIS', 2)
        hdr.set_card('NAXIS1', wd)
        hdr.set_card('NAXIS2', ht)
        for kwd, avm_kwd in (('OBJECT', 'Subject.Name'),
                             ('TELESCOP', 'Facility'),
                             ('INSTRUME', 'Instrument')):
            val = getattr(avm, avm_kwd.split('.')[0])
            if '.' in avm_kwd:
                val = getattr(val, avm_kwd.split('.')[1])
            if val:
                if isinstance(val, (list, tuple)):
                    # (e.g. one per color channel: without repeats)
                    val = ', '.join(dict.fromkeys([str(v) for v in val]))
                hdr.set_card(kwd, str(val), comment='from AVM ' + avm_kwd)
        quality = avm.Spatial.Quality
        if quality is not None and quality != 'Full':
            self.logger.info("the AVM WCS of '{}' is of quality "
                             "'{}'".format(filepath, quality))
        return hdr

    def _make_image(self, data_np, metadata, filepath, wcs_ok=True):
        """Make the data object of an image: an AstroImage, with the WCS
        of its AVM metadata, if it has one (see _get_avm_header()) and
        `wcs_ok`, else an RGBImage (with this handler as its io)."""
        hdr = None
        if wcs_ok:
            hdr = self._get_avm_header(filepath, data_np.shape)
        if hdr is None:
            from ginga.RGBImage import RGBImage
            data_obj = RGBImage(data_np=data_np, metadata=metadata,
                                logger=self.logger,
                                order=metadata.get('order', None))
            data_obj.io = self
            return data_obj

        # AstroImage has the FITS convention: the first row of the data is
        # at the bottom (as the pixel coordinates of the AVM WCS), while an
        # RGB image file has it at the top
        data_np = np.ascontiguousarray(data_np[::-1])
        kwds = metadata.get('header', {})
        orient = kwds.get('Orientation', None)
        if orient is not None:
            del kwds['Orientation']
        if orient not in (None, 1):
            # (its WCS is of the pixels as stored)
            self.logger.warning("ignoring the EXIF orientation ({}) of "
                                "'{}', which has a WCS".format(orient,
                                                               filepath))
        # (the other metadata, e.g. EXIF tags or the ICC profile, which
        # can't be FITS cards, are left out of the WCS by the WCS wrapper)
        for kwd, val in kwds.items():
            if kwd not in hdr:
                hdr[kwd] = val

        from ginga.AstroImage import AstroImage
        data_obj = AstroImage(logger=self.logger)
        data_obj.set_data(data_np, order=metadata.get('order', None))
        data_obj.axisdim = list(data_np.shape[:2])
        data_obj.naxispath = []
        metadata = dict(metadata, header=hdr)
        data_obj.update_metadata(metadata)
        self.logger.info("'{}' has a WCS (AVM): loaded as an "
                         "AstroImage".format(filepath))
        return data_obj

    def get_thumb(self, filepath):
        """Get the thumbnail embedded in the EXIF data of an image file, as
        an array, or None if it has none."""
        try:
            with Image.open(filepath) as image_pil:
                ifd1 = image_pil.getexif().get_ifd(ExifTags.IFD.IFD1)
                # (the offset is from the TIFF header, which follows the
                # 6 bytes of b'Exif\0\0')
                offset = ifd1[0x0201]          # JPEGInterchangeFormat
                length = ifd1[0x0202]          # JPEGInterchangeFormatLength
                buf = image_pil.info['exif'][6 + offset:6 + offset + length]
            with Image.open(BytesIO(buf)) as thumb_pil:
                return np.array(thumb_pil)

        except Exception:
            return None

    def _get_header(self, image_pil, kwds):
        if hasattr(image_pil, 'getexif'):
            info = image_pil.getexif()
            if info is not None:
                for tag, value in info.items():
                    kwd = TAGS.get(tag, tag)
                    kwds[kwd] = value

                # the tags of the Exif IFD (e.g. ColorSpace, exposure)
                # are in a separate directory
                try:
                    exif_ifd = info.get_ifd(ExifTags.IFD.Exif)
                except Exception:
                    exif_ifd = {}
                for tag, value in exif_ifd.items():
                    kwd = TAGS.get(tag, tag)
                    if kwd == 'MakerNote':
                        # (vendor specific binary data)
                        continue
                    kwds[kwd] = value

        else:
            self.logger.warning("can't get EXIF data; no getexif() method")

        # is there an embedded color profile?
        if 'icc_profile' in image_pil.info:
            kwds['icc_profile'] = image_pil.info['icc_profile']

    def get_buffer(self, data_np, header, format, output=None):
        """Get image as a buffer in (format).
        Format should be 'jpeg', 'png', etc.
        """
        image = Image.fromarray(data_np)
        buf = output
        if buf is None:
            buf = BytesIO()
        image.save(buf, format)
        return buf

    def get_frame(self, num):
        raise NotImplementedError("subclass should implement this method")

    def get_directory(self):
        return self.hdu_db

    def get_info_idx(self, idx):
        return self.hdu_db[idx]


class OpenCvFileHandler(BaseRGBFileHandler):
    """For loading common RGB image formats (e.g. JPEG, etc).
    """

    name = 'OpenCv'
    mimetypes = ['image/jpeg',
                 'image/tiff',
                 'image/png',
                 'image/gif',
                 'image/x-portable-pixmap',
                 'image/ppm',
                 'image/x-portable-anymap',
                 'image/pnm',
                 'image/x-portable-bitmap',
                 'image/pbm',
                 'image/x-portable-graymap',
                 'image/x-portable-greymap',
                 'image/pgm',
                 'image/vnd.microsoft.icon',
                 'image/bmp',
                 'image/x-tga',
                 'video/x-msvideo',
                 'video/mp4',
                 'video/quicktime',
                 'video/x-matroska']

    @classmethod
    def check_availability(cls):
        import cv2   # noqa

    def open_file(self, filespec, **kwargs):

        info = iohelper.get_fileinfo(filespec)
        if not info.ondisk:
            raise ImageError("File does not appear to be on disk: %s" % (
                info.url))

        self.fileinfo = info
        filepath = info.filepath

        self._path = filepath
        self.rgb_f = cv2.VideoCapture(filepath)

        idx = 0
        extver_db = {}
        self.hdu_info = []
        self.hdu_db = {}
        self.numframes = int(self.rgb_f.get(cv2.CAP_PROP_FRAME_COUNT))
        self.logger.debug("number of frames: {}".format(self.numframes))

        name = "image{}".format(idx)
        extver = 0
        # prepare a record of pertinent info about the HDU for
        # lookups by numerical index or (NAME, EXTVER)
        # NOTE: dtype is uint8 even though we may later read it at a higher
        # bit depth--because there doesn't seem to be a straightforward way
        # to know the bit depth before reading the data, unfortunately
        d = Bunch.Bunch(index=idx, name=name, extver=extver,
                        dtype='uint8', htype='imagehdu')
        self.hdu_info.append(d)
        # different ways of accessing this HDU:
        # by numerical index
        self.hdu_db[idx] = d
        # by (hduname, extver)
        key = (name, extver)
        if key not in self.hdu_db:
            self.hdu_db[key] = d

        self.extver_db = extver_db
        return self

    def close(self):
        self._path = None
        if getattr(self, 'rgb_f', None) is not None:
            self.rgb_f.release()
        self.rgb_f = None

    def __len__(self):
        return len(self.hdu_info)

    def load_idx(self, idx, **kwargs):
        if self.rgb_f is None:
            raise ValueError("Please call open_file() first!")

        if idx is None:
            idx = 0

        metadata = dict()
        if idx == 0:
            data_np = self.imload(self.fileinfo.filepath, metadata)
        else:
            raise IndexError(f"index {idx} out of range")

        data_obj = self._make_image(data_np, metadata,
                                    self.fileinfo.filepath,
                                    wcs_ok=(self.numframes <= 1))
        if data_obj.io is self:
            # (an RGBImage)
            data_obj.axisdim = [self.numframes] + list(data_np.shape[:2])
            data_obj.naxispath = [0, 0, 0]

        name = self.fileinfo.name + '[{}]'.format(idx)
        data_obj.set(name=name, path=self.fileinfo.filepath, idx=idx)

        return data_obj

    def get_frame(self, num, metadata=None):
        if self.rgb_f is None:
            if self.fileinfo is None:
                raise ValueError("Please call open_file() first!")
            # re-open file/stream, if not open already
            self._path = self.fileinfo.filepath
            self.rgb_f = cv2.VideoCapture(self._path)

        if num < 0 or num >= self.numframes:
            raise IndexError(f"Frame outside valid range of 0-{self.numframes}")

        self.rgb_f.set(cv2.CAP_PROP_POS_FRAMES, num)
        okay, data_np = self.rgb_f.read()
        if not okay:
            raise IndexError(f"Error reading frame {num}")

        data_np = self._reorder_array(data_np, metadata=metadata)

        return data_np

    def save_file_as(self, filepath, data_np, header):
        # TODO: save keyword metadata!
        if not have_opencv:
            raise ImageError("Install 'opencv' to be able to save images")

        # First choice is OpenCv, because it supports high-bit depth
        # multiband images
        cv2.imwrite(filepath, data_np)

    def _imload(self, filepath, metadata):
        if not have_opencv:
            raise ImageError("Install 'opencv' to be able to load images")

        # OpenCv supports high-bit depth multiband images if you use
        # IMREAD_UNCHANGED, which also ignores the EXIF orientation (the
        # data is not rotated: the viewer does it, see auto_orient()).
        # NOTE: IMREAD_UNCHANGED (-1) can't be combined with other flags:
        # e.g. adding IMREAD_IGNORE_ORIENTATION (128) gives 127, which
        # asks for a reduced size, color image
        data_np = cv2.imread(filepath, cv2.IMREAD_UNCHANGED)
        if data_np is None:
            self.rgb_f.set(cv2.CAP_PROP_POS_FRAMES, 0)
            okay, data_np = self.rgb_f.read()
            if not okay:
                raise IndexError("Error reading frame 0")

        return self._process_opencv_array(data_np, metadata, filepath)

    def _process_opencv_array(self, data_np, metadata, filepath):

        kwds = metadata.get('header', None)
        if kwds is None:
            kwds = Header()
            metadata['header'] = kwds

        # OpenCv doesn't "do" image metadata, so we punt to Pillow
        self._get_pillow_info(filepath, kwds)

        data_np = self._reorder_array(data_np, metadata)

        return data_np

    def _get_pillow_info(self, filepath, kwds):
        """Get the metadata of the file (EXIF tags, embedded ICC profile)
        with Pillow, which reads it (but not the image data) also from
        files whose data it can't read, e.g. 16-bit RGB PNG and TIFF
        files."""
        try:
            with Image.open(filepath) as image_pil:
                self._get_header(image_pil, kwds)

        except Exception as e:
            # e.g. a format Pillow doesn't know (a video)
            self.logger.debug("Can't get the metadata of '{}' with "
                              "Pillow: {}".format(filepath, e))

    def _reorder_array(self, data_np, metadata=None):
        """Put the channels of an image read by OpenCv in the order Ginga
        uses, record that order in `metadata` and convert the image to
        the working color profile, if possible.
        """
        if data_np.ndim == 3 and data_np.shape[2] == 1:
            data_np = data_np.reshape(data_np.shape[:2])
        data_np = narrow_int32(data_np)

        if data_np.ndim == 2:
            order = 'M'
        elif data_np.shape[2] == 2:
            # gray with alpha
            order = 'MA'
        else:
            # opencv returns BGR images, whereas PIL and others return RGB
            order = 'RGB' if data_np.shape[2] == 3 else 'RGBA'
            data_np = trcalc.reorder_image(order, data_np, 'BGR' + order[3:])

        if metadata is not None:
            metadata['order'] = order

            # convert to working color profile, if can
            if order in ('RGB', 'RGBA') and self.clr_mgr.can_profile():
                kwds = metadata.get('header', None)
                if kwds is None:
                    kwds = Header()
                    metadata['header'] = kwds
                data_np = self._profile_to_working(data_np, kwds)

        return data_np

    def _imresize(self, data, new_wd, new_ht, method='bilinear'):
        # TODO: take into account the method parameter
        if not have_opencv:
            raise ImageError("Install 'opencv' to be able to resize RGB images")

        # First choice is OpenCv, because it supports high-bit depth
        # multiband images
        newdata = cv2.resize(data, dsize=(new_wd, new_ht),
                             interpolation=cv2.INTER_CUBIC)

        return newdata


class PillowFileHandler(BaseRGBFileHandler):
    """For loading common RGB image formats (e.g. JPEG, etc).
    """
    name = 'Pillow'
    mimetypes = ['image/jpeg',
                 'image/png',
                 'image/tiff',
                 'image/gif',
                 'image/x-portable-pixmap',
                 'image/ppm',
                 'image/x-portable-anymap',
                 'image/pnm',
                 'image/x-portable-bitmap',
                 'image/pbm',
                 'image/x-portable-graymap',
                 'image/x-portable-greymap',
                 'image/pgm',
                 'image/bmp',
                 'image/x-tga',
                 'image/x-icns',
                 'image/vnd.microsoft.icon',
                 'image/heif']

    @classmethod
    def check_availability(cls):
        from PIL import Image    # noqa

    @classmethod
    def check_file(cls, filepath):
        """Should this opener be offered for the file `filepath`?  Not if
        Pillow would read it with fewer bits per channel than it has (e.g.
        a 16-bit RGB image) and OpenCv, which reads it at full depth, is
        available (the Pillow opener hands it to OpenCv then)."""
        return not (have_opencv and file_reduces_depth(filepath))

    def _deep_handler(self, image_pil, filepath):
        """An OpenCv opener for the file, if Pillow would read it with fewer
        bits per channel than it has (e.g. a 16-bit RGB image), or None."""
        if not pillow_reduces_depth(image_pil):
            return None
        if not have_opencv:
            self.logger.warning("'{}' has more than 8 bits per channel, "
                                "but will be read with 8 (install 'opencv' "
                                "to read it at full depth)".format(filepath))
            return None
        self.logger.info("'{}' has more than 8 bits per channel: reading "
                         "it with OpenCv".format(filepath))
        return OpenCvFileHandler(self.logger).open_file(filepath)

    def open_file(self, filespec, **kwargs):

        info = iohelper.get_fileinfo(filespec)
        if not info.ondisk:
            raise ImageError("File does not appear to be on disk: %s" % (
                info.url))

        self.fileinfo = info
        filepath = info.filepath

        self._path = filepath
        self.rgb_f = Image.open(filepath)
        # an OpenCv opener for an image of more than 8 bits per channel
        self._deep = self._deep_handler(self.rgb_f, filepath)
        if self._deep is not None:
            # (Pillow won't read the data, and so won't close the file)
            self.rgb_f.close()

        idx = 0
        extver_db = {}
        self.hdu_info = []
        self.hdu_db = {}
        if hasattr(self.rgb_f, 'n_frames'):
            self.numframes = self.rgb_f.n_frames - 1
        else:
            self.numframes = 0
        self.logger.debug("number of frames: {}".format(self.numframes))

        name = "image{}".format(idx)
        extver = 0
        # prepare a record of pertinent info about the HDU for
        # lookups by numerical index or (NAME, EXTVER)
        d = Bunch.Bunch(index=idx, name=name, extver=extver,
                        dtype='uint8', htype='imagehdu')
        self.hdu_info.append(d)
        # different ways of accessing this HDU:
        # by numerical index
        self.hdu_db[idx] = d
        # by (hduname, extver)
        key = (name, extver)
        if key not in self.hdu_db:
            self.hdu_db[key] = d

        self.extver_db = extver_db
        return self

    def close(self):
        self._path = None
        self.rgb_f = None
        if getattr(self, '_deep', None) is not None:
            self._deep.close()
            self._deep = None

    def __len__(self):
        return len(self.hdu_info)

    def get_frame(self, num, metadata=None):
        if self.rgb_f is None:
            if self.fileinfo is None:
                raise ValueError("Please call open_file() first!")
            # re-open file, if not open already
            self._path = self.fileinfo.filepath
            self.rgb_f = Image.open(self._path)

        if num < 0 or num >= self.numframes:
            raise IndexError(f"Frame outside valid range of 0-{self.numframes}")

        # NOTE: pillow does not seem to be consistent on supporting
        # 0-based indexing on RGB images--it seems to depend on whether
        # there is a "base image"
        #self.rgb_f.seek(num)
        self.rgb_f.seek(num + 1)

        image_pil = self.rgb_f
        return self._process_image(image_pil, metadata=metadata)

    def save_file_as(self, filepath, data_np, header):
        # TODO: save keyword metadata!
        img = Image.fromarray(data_np)

        # pillow is not happy saving images to JPG with an alpha channel
        img = img.convert('RGB')

        img.save(filepath)

    def load_idx(self, idx, **kwargs):
        if self.rgb_f is None:
            raise ValueError("Please call open_file() first!")

        if idx is None:
            idx = 0

        if idx > 0:
            raise IndexError(f"index {idx} out of range")

        if getattr(self, '_deep', None) is not None:
            # (see open_file())
            return self._deep.load_idx(idx, **kwargs)

        kwds = Header()
        metadata = dict(header=kwds)

        if self.numframes > 0:
            self.rgb_f.seek(idx + 1)

        image_pil = self.rgb_f
        data_np = self._process_image(image_pil, metadata=metadata)

        data_obj = self._make_image(data_np, metadata,
                                    self.fileinfo.filepath,
                                    wcs_ok=(self.numframes == 0))
        name = self.fileinfo.name + '[{}]'.format(idx)
        if data_obj.io is self:
            # (an RGBImage)
            data_obj.axisdim = [self.numframes] + list(data_np.shape[:2])
            data_obj.naxispath = [0, 0, 0]
            data_obj.set(header=kwds)
        data_obj.set(name=name, path=self.fileinfo.filepath, idx=idx)

        return data_obj

    def _imload(self, filepath, metadata):
        image_pil = Image.open(filepath)
        deep = self._deep_handler(image_pil, filepath)
        if deep is not None:
            # (Pillow won't read the data, and so won't close the file)
            image_pil.close()
            try:
                return deep._imload(filepath, metadata)
            finally:
                deep.close()
        data_np = self._process_image(image_pil, metadata=metadata)
        return data_np

    def _process_image(self, image_pil, metadata=None):
        if metadata is not None:
            kwds = metadata.get('header', None)
            if kwds is None:
                kwds = Header()
                metadata['header'] = kwds
        else:
            kwds = Header()

        try:
            self._get_header(image_pil, kwds)
        except Exception as e:
            self.logger.warning("Failed to get image metadata: {!r}".format(e))

        image_pil, order = self._normalize_mode(image_pil, kwds)

        # convert from PIL to numpy
        data_np = np.array(image_pil)

        # convert to working color profile, if can
        if order in ('RGB', 'RGBA') and self.clr_mgr.can_profile():
            data_np = self._profile_to_working(data_np, kwds)

        data_np = narrow_int32(data_np)

        if metadata is not None:
            metadata['order'] = order
        return data_np

    def _normalize_mode(self, image_pil, kwds):
        """Convert a Pillow image to a mode whose data Ginga can use as is.

        Gray images (with or without alpha) are kept as gray, RGB(A) as
        RGB(A), and anything else (palette, bilevel, CMYK, YCbCr, ...) is
        converted to RGB or RGBA.  Returns the (possibly new) image and
        the channel order of its data: 'M', 'MA', 'RGB' or 'RGBA'.
        """
        mode = image_pil.mode
        if mode in ('RGB', 'RGBA'):
            return image_pil, mode
        if mode == 'LA':
            return image_pil, 'MA'
        if mode in ('L', 'F', 'I') or mode.startswith('I;16'):
            return image_pil, 'M'
        if mode == '1':
            return image_pil.convert('L'), 'M'
        if mode == 'La':
            # premultiplied alpha
            return image_pil.convert('LA'), 'MA'

        if mode == 'CMYK' and 'icc_profile' in kwds:
            # convert with the embedded (CMYK) profile; the result is sRGB,
            # so the profile no longer applies
            try:
                image_pil = rgb_cms.cmyk_to_srgb(image_pil,
                                                 kwds['icc_profile'])
                del kwds['icc_profile']
                return image_pil, 'RGB'
            except Exception as e:
                self.logger.warning("Failed to convert CMYK image with its "
                                    "color profile: {!r}".format(e))

        has_alpha = ('A' in mode or 'a' in mode or
                     (mode in ('P', 'L', 'RGB') and
                      'transparency' in image_pil.info))
        order = 'RGBA' if has_alpha else 'RGB'
        return image_pil.convert(order), order

    def _imresize(self, data, new_wd, new_ht, method='bilinear'):
        # TODO: take into account the method parameter

        image_pil = Image.fromarray(data)
        image_pil = image_pil.resize((new_wd, new_ht), Image.BICUBIC)
        newdata = np.array(image_pil)

        return newdata


RGBFileHandler = PillowFileHandler
