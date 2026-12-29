# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
"""
These pipeline stages are used in creating the StandardPipelineRenderer,
the default renderer for standard widget backends.

[createbg] => [overlays] => [iccprof] => [flipswap] => [rotate] => [output]

"""
import numpy as np

from ginga import trcalc, RGBImage

from .base import Stage, StageError


class CreateBg(Stage):
    """Create the background RGB image, sized to fit the area that needs to
    be painted in the viewer, and big enough so there is room to rotate it.
    """

    _stagename = 'viewer-createbg'

    def __init__(self, viewer):
        super().__init__()

        self.viewer = viewer
        self.dtype = np.uint8

    def run(self, prev_stage):
        if prev_stage is not None:
            raise StageError("'{}' in wrong location".format(self._stagename))

        if self._bypass:
            self.pipeline.send(res_np=None)
            return

        state = self.pipeline.get('state')
        win_wd, win_ht = state.win_dim

        # calc minimum size of pixel image we will generate
        # necessary to fit the window in the desired size

        # Make a square from the scaled cutout, with room to rotate
        slop = 20
        side = int(np.sqrt(win_wd**2 + win_ht**2) + slop)
        wd = ht = side

        # Find center of new array
        ncx, ncy = wd // 2, ht // 2
        depth = len(state.order)

        # make backing image with the background color (an sRGB color,
        # converted to the working profile if the window is converted to an
        # output profile: see RendererBase.convert_bg_color())
        r, g, b = self.viewer.get_bg()
        renderer = getattr(self.viewer, 'renderer', None)
        if renderer is not None:
            r, g, b = renderer.convert_bg_color((r, g, b))
            if hasattr(renderer, '_bg_icc_key'):
                renderer._bg_icc_key = renderer._get_bg_icc_key()
        res_np = trcalc.make_filled_array((ht, wd, depth), self.dtype,
                                          state.order, r, g, b, 1.0)

        self.pipeline.set(org_dim=(wd, ht), org_off=(ncx, ncy))
        self.pipeline.send(res_np=res_np)


class ICCProf(Stage):
    """Convert the given RGB data from the working ICC profile to the
    output ICC profile registered for the viewer.

    This stage comes after the rotation and converts only the part of
    the image that is shown in the window, which it passes on (trimmed);
    the Output stage then does not trim it again.
    """
    _stagename = 'viewer-icc-profiler'

    def __init__(self, viewer):
        super().__init__()

        self.viewer = viewer

    def run(self, prev_stage):
        data = self.pipeline.get_data(prev_stage)
        self.verify_2d(data)

        from ginga.util import rgb_cms

        working_profile = rgb_cms.working_profile
        t_ = self.viewer.get_settings()
        output_profile = t_.get('icc_output_profile', None)

        if (self._bypass or not rgb_cms.have_cms or
            None in [working_profile, output_profile]):
            self.pipeline.set(icc_output_profile=working_profile,
                              trimmed=False)
            self.pipeline.send(res_np=data)
            return

        # trim to the window (see Output stage)
        data = trim_to_window(self.pipeline, data)

        # get rest of necessary conversion parameters
        to_intent = t_.get('icc_output_intent', 'perceptual')
        proofprof_name = t_.get('icc_proof_profile', None)
        proof_intent = t_.get('icc_proof_intent', 'perceptual')
        use_black_pt = t_.get('icc_black_point_compensation', False)
        try:
            data = rgb_cms.convert_profile_fromto(data,
                                                  working_profile,
                                                  output_profile,
                                                  to_intent=to_intent,
                                                  proof_name=proofprof_name,
                                                  proof_intent=proof_intent,
                                                  use_black_pt=use_black_pt,
                                                  logger=self.logger)

            self.logger.debug("Converted from '%s' to '%s' profile" % (
                working_profile, output_profile))

        except Exception as e:
            self.logger.warning("Error converting output from working profile: %s" % (str(e)))
            # TODO: maybe should have a traceback here
            self.logger.info("Output left unprofiled")

        self.pipeline.set(icc_output_profile=output_profile, trimmed=True)
        self.pipeline.send(res_np=data)


class FlipSwap(Stage):
    """Flip or swap axes according the viewer settings.
    """

    _stagename = 'viewer-flipswap'

    def __init__(self, viewer):
        super().__init__()

        self.viewer = viewer

    def run(self, prev_stage):
        data = self.pipeline.get_data(prev_stage)
        self.verify_2d(data)

        xoff, yoff = self.pipeline.get('org_off')
        if not self._bypass:
            flip_x, flip_y, swap_xy = self.viewer.get_transforms()

            ht, wd = data.shape[:2]

            # Do transforms as necessary
            data = trcalc.transform(data, flip_x=flip_x, flip_y=flip_y,
                                    swap_xy=swap_xy)
            if flip_y:
                yoff = ht - yoff
            if flip_x:
                xoff = wd - xoff
            if swap_xy:
                xoff, yoff = yoff, xoff

        self.pipeline.set(off=(xoff, yoff))
        self.pipeline.send(res_np=data)


class Rotate(Stage):
    """Rotate the image according the viewer settings.
    """

    _stagename = 'viewer-rotate'

    def __init__(self, viewer):
        super().__init__()

        self.viewer = viewer

    def run(self, prev_stage):
        data = self.pipeline.get_data(prev_stage)
        self.verify_2d(data)

        if not self._bypass:
            rot_deg = self.viewer.get_rotation()

            if not np.isclose(rot_deg, 0.0):
                data = np.copy(data)
                #data = np.ascontiguousarray(data)
                data = trcalc.rotate_clip(data, -rot_deg, out=data,
                                          logger=self.logger)

            # apply other transforms
            if self.viewer._invert_y:
                # Flip Y for natural Y-axis inversion between FITS coords
                # and screen coords
                data = np.flipud(data)

        # dimensions may have changed in transformations
        ht, wd = data.shape[:2]
        xoff, yoff = self.pipeline.get('off')
        state = self.pipeline.get('state')
        ctr_x, ctr_y = state.ctr

        dst_x, dst_y = ctr_x - xoff, ctr_y - (ht - yoff)
        self.pipeline.set(dst=(dst_x, dst_y))
        self.logger.debug("ctr=%d,%d off=%d,%d dst=%d,%d cutout=%dx%d" % (
            ctr_x, ctr_y, xoff, yoff, dst_x, dst_y, wd, ht))

        win_wd, win_ht = state.win_dim
        self.logger.debug("win=%d,%d coverage=%d,%d" % (
            win_wd, win_ht, dst_x + wd, dst_y + ht))

        self.pipeline.send(res_np=data)


def trim_to_window(pipeline, data):
    """Cut out the part of the (rotated) image `data` that is shown in
    the window."""
    ht, wd = data.shape[:2]
    state = pipeline.get('state')
    win_wd, win_ht = state.win_dim
    if wd < win_wd or ht < win_ht:
        raise StageError("pipeline output doesn't cover window")

    dst_x, dst_y = pipeline.get('dst')
    if dst_x > 0 or dst_y > 0:
        raise StageError("pipeline calculated dst is not correct")

    x1, y1 = abs(dst_x), abs(dst_y)
    return data[y1:y1 + win_ht, x1:x1 + win_wd]


class Output(Stage):
    """Create the output image by trimming height and width and reordering
    channels according to viewer settings.
    """

    _stagename = 'viewer-output'

    def __init__(self, viewer):
        super().__init__()

        self.viewer = viewer

    def run(self, prev_stage):
        data = self.pipeline.get_data(prev_stage)

        ## assert (len(data.shape) == 3
        ##         and data.dtype == np.dtype(np.uint8)
        ##         and data.shape[2] in [3, 4]), \
        ##     StageError("Expecting a RGB[A] image in final stage")
        self.verify_2d(data)

        state = self.pipeline.get('state')
        out_order = state.order

        if not self._bypass:
            if not self.pipeline.get('trimmed', False):
                # cut out the part that is shown in the window
                data = trim_to_window(self.pipeline, data)

            # reorder image for renderer's desired format
            dst_order = self.viewer.renderer.get_rgb_order()
            data = trcalc.reorder_image(dst_order, data, state.order)
            data = np.ascontiguousarray(data)
            out_order = dst_order

        self.pipeline.set(out_order=out_order)
        self.pipeline.send(res_np=data)


class Overlays(Stage):
    """The Overlays stage constructs an embedded pipeline to process each
    canvas into a RGBA image.  A pipeline is run for each image that
    needs to be processed. The pipeline run depends on the type of image
    on the canvas:

    ginga.canvas.types.image.Image:

    [scale] => [reorder] => [merge]

    ginga.canvas.types.image.NormImage:

    [scale] => [reorder] => [cuts] => [rgbmap] => [merge]
    """

    _stagename = 'viewer-image-overlays'

    def __init__(self, viewer):
        super(Overlays, self).__init__()

        self.viewer = viewer

    def run(self, prev_stage):
        whence = self.pipeline.get('whence')
        dstarr = self.pipeline.get_data(self)
        if whence >= 3 and dstarr is not None:
            # if we are only overplotting (whence >= 3) then we can
            # simply use the result of the last pipeline run because
            # nothing should have changed
            self.pipeline.send(res_np=dstarr)
            return

        bgarr = self.pipeline.get_data(prev_stage)
        self.verify_2d(bgarr)

        dstarr = np.copy(bgarr)
        self.pipeline.set(dstarr=dstarr)

        p_canvas = self.viewer.get_private_canvas()
        self._overlay_images(p_canvas, whence=whence)

        self.pipeline.send(res_np=dstarr)

    def _overlay_images(self, canvas, whence=0.0):
        if not hasattr(canvas, 'objects'):
            return

        for obj in canvas.get_objects():
            if hasattr(obj, 'prepare_image'):
                obj.prepare_image(self.viewer, whence)
            elif obj.is_compound() and (obj != canvas):
                self._overlay_images(obj, whence=whence)

    def _prepare_image(self, cvs_img, cache, whence):
        from ginga.util import pipeline
        pipe = cache.get('minipipe', None)
        if pipe is None:
            stages = [Scale(self.viewer),    # 0
                      Reorder(self.viewer),  # 1
                      Merge(self.viewer)]    # 2
            pipe = pipeline.Pipeline(self.logger, stages)
            pipe.name = 'image-overlays'
            cache.minipipe = pipe
        state = self.pipeline.get('state')
        pipe.set(whence=whence, cvs_img=cvs_img, state=state,
                 dstarr=self.pipeline.get('dstarr'))
        if whence <= 0:
            pipe.run_from(pipe[0])
            return

        if not cache.visible:
            # set by Scale stage depending on image visibility in result
            return
        pipe.run_from(pipe[1])

    def _prepare_norm_image(self, cvs_img, cache, whence):
        from ginga.util import pipeline
        pipe = cache.get('minipipe', None)
        if pipe is None:
            stages = [Scale(self.viewer),    # 0
                      Reorder(self.viewer),  # 1
                      Cuts(self.viewer),     # 2
                      RGBMap(self.viewer),   # 3
                      Merge(self.viewer)]    # 4
            pipe = pipeline.Pipeline(self.logger, stages)
            pipe.name = 'image-overlays'
            cache.minipipe = pipe
        state = self.pipeline.get('state')
        pipe.set(whence=whence, cvs_img=cvs_img, state=state,
                 dstarr=self.pipeline.get('dstarr'))
        if whence <= 0:
            pipe.run_from(pipe[0])
            return

        if not cache.visible:
            # set by Scale stage depending on image visibility in result
            return
        elif whence <= 1:
            pipe.run_from(pipe[2])  # Cuts
        elif whence <= 2:
            pipe.run_from(pipe[3])  # RGBMap
        else:
            pipe.run_from(pipe[4])  # Merge


class Scale(Stage):
    """Scale the image according to the viewers scale settings.  Only the
    portions of the image that will be visible are copied and then scaled.
    """

    _stagename = 'viewer-scale'

    def __init__(self, viewer):
        super().__init__()

        self.viewer = viewer

    def run(self, prev_stage):
        #if prev_stage is not None:
        #    raise StageError(f"'{}' in wrong location".format(self._stagename))
        cvs_img = self.pipeline.get('cvs_img')
        cache = cvs_img.get_cache(self.viewer)

        image = cvs_img.get_image()
        if image is None:
            self.pipeline.send(res_np=None)
            return

        data_np = image.get_data()
        self.verify_2d(data_np)

        if cvs_img.flipy:
            # NOTE: this has to be done before finding which part of the
            # image is visible
            data_np = data_np[::-1]

        # get extent of our data coverage in the window
        # TODO: get rid of padding by fixing get_draw_bbox() which
        # doesn't quite get the coverage right at high magnifications
        pad = 1.0
        pts = np.asarray(self.viewer.get_draw_bbox()).T
        xmin = np.floor(np.nanmin(pts[0])) - pad
        ymin = np.floor(np.nanmin(pts[1])) - pad
        xmax = np.ceil(np.nanmax(pts[0])) + pad
        ymax = np.ceil(np.nanmax(pts[1])) + pad

        # NOTE: if we see NaNs here, consider the pipeline to be terminated
        # with nothing to draw
        if True in np.isnan([xmin, ymin, xmax, ymax]):
            # no overlay needed
            self.pipeline.send(res_np=None)
            cache.visible = False
            self.pipeline.stop()
            return

        xmin, ymin, xmax, ymax = int(xmin), int(ymin), int(xmax), int(ymax)

        # get destination location in data_coords
        img = cvs_img
        dst_x, dst_y = img.crdmap.to_data((img.x, img.y))

        # a canvas image can be scaled, so that each of its pixels covers
        # img.scale_x by img.scale_y data units: express the visible extent
        # in the image's own (unscaled) pixel frame, anchored at the image's
        # corner, before clipping the image against it
        obj_sx, obj_sy = img.scale_x, img.scale_y
        x1 = int(np.floor(dst_x + (xmin - dst_x) / obj_sx))
        y1 = int(np.floor(dst_y + (ymin - dst_y) / obj_sy))
        x2 = int(np.ceil(dst_x + (xmax - dst_x) / obj_sx))
        y2 = int(np.ceil(dst_y + (ymax - dst_y) / obj_sy))

        ht, wd = data_np.shape[:2]
        a1, b1, a2, b2 = 0, 0, wd - 1, ht - 1

        # calculate the cutout that we can make and scale to merge
        # onto the final image--by only cutting out what is necessary
        # this speeds scaling greatly at zoomed in sizes
        ((clip_x, clip_y), (a1, b1), (a2, b2)) = \
            trcalc.calc_image_merge_clip((x1, y1), (x2, y2),
                                         (dst_x, dst_y),
                                         (a1, b1), (a2, b2))

        # is image completely off the screen?
        if (a2 - a1 <= 0) or (b2 - b1 <= 0):
            # no overlay needed
            self.pipeline.send(res_np=None)
            cache.visible = False
            self.pipeline.stop()
            return

        cache.visible = True

        # the cutout is made of whole pixels of the image, so if the image
        # is clipped partway through a pixel then start at the beginning of
        # that pixel
        _a1, _b1 = int(np.floor(a1)), int(np.floor(b1))
        clip_x, clip_y = clip_x - (a1 - _a1), clip_y - (b1 - _b1)
        a1, b1 = _a1, _b1

        # location of the cutout, back in data coordinates
        dst_x = dst_x + (clip_x - dst_x) * obj_sx
        dst_y = dst_y + (clip_y - dst_y) * obj_sy

        # cutout and scale the piece appropriately by the viewer scale
        scale_x, scale_y = self.viewer.get_scale_xy()
        # scale additionally by scale specified in canvas image
        _scale_x, _scale_y = (scale_x * obj_sx,
                              scale_y * obj_sy)

        interp = img.interpolation
        if interp is None:
            t_ = self.viewer.get_settings()
            interp = t_.get('interpolation', 'basic')
        if interp not in trcalc.interpolation_methods:
            interp = 'basic'

        data, scales = trcalc.get_scaled_cutout_basic(data_np, a1, b1, a2, b2,
                                                      _scale_x, _scale_y,
                                                      interpolation=interp,
                                                      logger=self.logger)

        # calculate our offset from the pan position
        pan_x, pan_y = self.viewer.get_pan()
        pan_off = self.viewer.data_off
        pan_x, pan_y = pan_x + pan_off, pan_y + pan_off
        off_x, off_y = dst_x - pan_x, dst_y - pan_y
        # scale offset
        off_x *= scale_x
        off_y *= scale_y

        self.pipeline.set(offset=(off_x, off_y))

        self.pipeline.send(res_np=data)


class Reorder(Stage):
    """Reorder RGB images for the pipeline.

    Reorders multiband images for processing in the pipeline standard
    order.  Additionally, if the image has an alpha channel, then strip
    it off and save it until it is recombined later with the colorized
    output--this saves us having to deal with an alpha band in the cuts
    leveling and RGB mapping routines.
    """

    _stagename = 'viewer-reorder'

    def __init__(self, viewer):
        super(Reorder, self).__init__()

        self.viewer = viewer

    def run(self, prev_stage):
        data = self.pipeline.get_data(prev_stage)
        if data is None:
            self.pipeline.send(res_np=None)
            return
        self.verify_2d(data)

        cvs_img = self.pipeline.get('cvs_img')

        state = self.pipeline.get('state')
        image = cvs_img.get_image()
        image_order = image.get_order()

        # a monochrome image (with or without alpha, e.g. 'M' or 'MA')
        # stays monochrome: it is colored by the RGBMap stage, or made
        # gray by the Merge stage
        mono = (data.ndim == 2 or len(image_order.replace('A', '')) == 1)

        order = image_order
        if (isinstance(image, RGBImage.RGBImage) and not mono and
                image_order != state.order):
            # reorder image channels for pipeline
            data = trcalc.reorder_image(state.order, data, image_order)
            order = state.order

        # strip off alpha layer, if any
        if 'A' not in image_order:
            alpha = None

        else:
            # strip off alpha layer (which is wherever it is in the
            # order the data is now in)
            a_idx = order.index('A')
            alpha = data[..., a_idx]
            if a_idx == data.shape[-1] - 1:
                data = data[..., 0:a_idx]
            else:
                data = np.delete(data, a_idx, axis=-1)
            ht, wd, dp = data.shape
            if dp == 1:
                data = data.reshape((ht, wd))

        # currently added back on in Merge stage
        self.pipeline.set(alpha=alpha)

        self.pipeline.send(res_np=data)


def to_depth(arr, dtype):
    """Scale the values of `arr` to the range of the integer `dtype`.

    Integer values are scaled from the range of their type (negative
    values are taken as 0), floating point values from 0.0-1.0 (NaN is
    taken as 0) and booleans from False/True.  Arrays of other types,
    or if `dtype` is not an integer type, are returned unchanged.
    """
    dtype = np.dtype(dtype)
    if arr.dtype == dtype or not np.issubdtype(dtype, np.integer):
        return arr
    mx = np.iinfo(dtype).max
    if arr.dtype == np.bool_:
        return arr.astype(dtype) * dtype.type(mx)
    if np.issubdtype(arr.dtype, np.floating):
        arr = np.clip(np.nan_to_num(arr, nan=0.0), 0.0, 1.0)
        return np.round(arr * mx).astype(dtype)
    if np.issubdtype(arr.dtype, np.integer):
        if np.issubdtype(arr.dtype, np.signedinteger):
            arr = np.clip(arr, 0, None)
        return trcalc.array_convert(arr, dtype)
    return arr


class Merge(Stage):
    """Merge the processed image into the result of our stage at the
    appropriate offset and with the appropriate alpha blending.
    """

    _stagename = 'viewer-merge-overlay'

    def __init__(self, viewer):
        super().__init__()

        self.viewer = viewer

    def run(self, prev_stage):
        rgbarr = self.pipeline.get_data(prev_stage)
        if rgbarr is None:
            # nothing to merge
            return
        self.verify_2d(rgbarr)

        if rgbarr.ndim == 3 and rgbarr.shape[2] == 1:
            rgbarr = rgbarr.reshape(rgbarr.shape[:2])
        if rgbarr.ndim == 2:
            # a monochrome image that was not color mapped (e.g. an
            # 'image' canvas object): show it as gray
            rgbarr = np.dstack((rgbarr, rgbarr, rgbarr))

        if len(rgbarr.shape) != 3 or rgbarr.shape[2] < 3:
            raise StageError("Not an RGB array (shape={})".format(rgbarr.shape))

        cvs_img = self.pipeline.get('cvs_img')
        off_x, off_y = self.pipeline.get('offset')
        dstarr = self.pipeline.get('dstarr')
        state = self.pipeline.get('state')

        # dst position in the pre-transformed array should be calculated
        # from the center of the array plus offsets
        ht, wd, dp = dstarr.shape
        cvs_x = int(np.round(wd * 0.5 + off_x))
        cvs_y = int(np.round(ht * 0.5 + off_y))
        cvs_pos = (cvs_x, cvs_y)

        dst_order = state.order
        image_order = state.order

        # bring the values to the depth of the destination (e.g. a
        # 16-bit image, or one colored by a 16 bpp RGBMapper, into the
        # 8-bit output)
        rgbarr = to_depth(rgbarr, dstarr.dtype)

        # merge back in alpha layer if one was stripped off earler
        # in the pipeline
        alpha = self.pipeline.get('alpha')
        if alpha is not None and 'A' in state.order:
            a_idx = state.order.index('A')
            if rgbarr.shape[2] != 4:
                #raise StageError("RGB array lacks alpha band (shape={})".format(rgbarr.shape))
                # insert an empty alpha layer to accomodate
                rgbarr = np.insert(rgbarr, a_idx,
                                   np.zeros(rgbarr.shape[:2],
                                            dtype=rgbarr.dtype),
                                   axis=2)
            # normalize alpha array to the final output range
            alpha = to_depth(alpha, rgbarr.dtype)
            rgbarr[..., a_idx] = alpha

        # apply the alpha of the canvas object to the alpha channel,
        # if there is one (otherwise overlay_image() applies it)
        obj_alpha = 1.0 if cvs_img.alpha is None else float(cvs_img.alpha)
        if (obj_alpha < 1.0 and 'A' in state.order and
                rgbarr.shape[2] == len(state.order)):
            a_idx = state.order.index('A')
            # NOTE: rgbarr may be the cached result of an earlier stage,
            # which is merged again on a redraw: don't change it
            rgbarr = rgbarr.copy()
            rgbarr[..., a_idx] = np.round(
                rgbarr[..., a_idx] * max(obj_alpha, 0.0)).astype(rgbarr.dtype)

        # composite the image into the destination array at the
        # calculated position
        trcalc.overlay_image(dstarr, cvs_pos, rgbarr,
                             dst_order=dst_order, src_order=image_order,
                             # NOTE: alpha is only used if rgbarr has no
                             # alpha channel
                             alpha=obj_alpha, fill=True,
                             flipy=False)   # cvs_img.flipy

        cache = cvs_img.get_cache(self.viewer)
        cache.drawn = True
        #self.pipeline.send(res_np=None)


class Cuts(Stage):
    """Process the cut levels (loval, hival) for the image.

    This has the effect of mapping every input value between loval and
    hival to the range specified by the output values (vmin, vmax).
    Input values lower than loval are mapped to loval and values higher
    than hival are mapped to hival.
    """

    _stagename = 'viewer-cut-levels'

    def __init__(self, viewer):
        super().__init__()

        self.viewer = viewer

    def run(self, prev_stage):
        data = self.pipeline.get_data(prev_stage)
        if data is None:
            self.pipeline.send(res_np=None)
            return
        self.verify_2d(data)

        cvs_img = self.pipeline.get('cvs_img')

        if cvs_img.rgbmap is not None:
            rgbmap = cvs_img.rgbmap
        else:
            rgbmap = self.viewer.get_rgbmap()

        vmin = 0
        vmax = rgbmap.get_hash_size() - 1

        if cvs_img.autocuts is not None:
            autocuts = cvs_img.autocuts
        else:
            autocuts = self.viewer.autocuts

        # Apply cut levels
        if cvs_img.cuts is not None:
            loval, hival = cvs_img.cuts
        else:
            loval, hival = self.viewer.t_['cuts']

        res_np = autocuts.cut_levels(data, loval, hival,
                                     vmin=vmin, vmax=vmax)

        # NOTE: optimization to prevent multiple coercions in
        # RGBMap.  uint32 holds any hash size (ColorDist limits it to
        # 2**20) and converts a NaN the same way uint64 would (the cut
        # levels let NaN through)
        if not np.issubdtype(res_np.dtype, np.unsignedinteger):
            res_np = res_np.astype(np.uint32)

        self.pipeline.send(res_np=res_np)


class RGBMap(Stage):
    """Color map an image using a RGBMap.

    This color-maps an image according to the settings in the RGBMap
    of the image (if it has one), or the viewer (if not).
    """

    _stagename = 'viewer-rgb-mapper'

    def __init__(self, viewer):
        super().__init__()

        self.viewer = viewer

    def run(self, prev_stage):
        arr_in = self.pipeline.get_data(prev_stage)
        if arr_in is None:
            self.pipeline.send(res_np=None)
            return
        self.verify_2d(arr_in)

        cvs_img = self.pipeline.get('cvs_img')
        state = self.pipeline.get('state')

        if cvs_img.rgbmap is not None:
            rgbmap = cvs_img.rgbmap
        else:
            rgbmap = self.viewer.get_rgbmap()

        # See NOTE in Cuts
        if not np.issubdtype(arr_in.dtype, np.unsignedinteger):
            arr_in = arr_in.astype(np.uint32)

        # get RGB mapped array
        arr_out = rgbmap.get_rgb_array(arr_in, order=state.order)

        self.pipeline.send(res_np=arr_out)
