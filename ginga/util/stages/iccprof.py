# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import numpy as np

from ginga.gw import Widgets
from ginga.util import rgb_cms

from .base import Stage, StageAction
from .render import to_depth

icc_profiles = list(rgb_cms.get_profiles())
icc_profiles.insert(0, None)
icc_profiles.insert(0, 'working')
# 'image': the profile of the data that reaches the stage (see
# get_data_profile())
icc_input_profiles = ['image'] + icc_profiles
icc_intents = list(rgb_cms.get_intents())


def get_data_profile(pipeline, stage):
    """Get the name of the color profile of the data that reaches `stage`
    in `pipeline`, or None if it has none (and is to be taken as sRGB).

    This is the profile of the image of the input stage (as given by its
    header: if the image was converted to the working profile when it was
    loaded, this is the working profile), unless an ICC profile stage
    before `stage` converted it.
    """
    from .input import Input
    profile = None
    for stg in pipeline:
        if stg is stage:
            break
        if stg._bypass:
            continue
        if isinstance(stg, Input) and stg.image is not None:
            profile = rgb_cms.get_image_profile(stg.image.get_header())
        elif isinstance(stg, ICCProf) and stg.out_profile is not None:
            profile = stg.out_profile
    return profile


class ICCProf(Stage):
    """Convert the given RGB data from the input ICC profile
    to the output ICC profile.

    The input profile 'image' (the default) is the profile the data is in:
    that of the image (see get_data_profile()), or sRGB if it has none.
    The profile 'working' is the working profile (see rgb_cms).  Data of
    more than 8 bits per channel is converted at its depth between
    matrix/TRC profiles (practically all RGB working space and display
    profiles) without soft proofing; otherwise it is reduced to 8 bits for
    the conversion.
    """
    _stagename = 'icc-profile'

    def __init__(self):
        super().__init__()

        self._icc_input_profile = 'image'
        self._icc_output_profile = 'working'
        self._icc_output_intent = 'perceptual'
        self._icc_proof_profile = None
        self._icc_proof_intent = 'perceptual'
        self._icc_black_point_compensation = False
        self.out_profile = None

    def build_gui(self, container):

        captions = (('Input ICC profile:', 'label', 'Input ICC profile',
                     'combobox'),
                    ('Output ICC profile:', 'label', 'Output ICC profile',
                     'combobox'),
                    ('Rendering intent:', 'label', 'Rendering intent',
                     'combobox'),
                    ('Proof ICC profile:', 'label', 'Proof ICC profile',
                     'combobox'),
                    ('Proof intent:', 'label', 'Proof intent', 'combobox'),
                    ('__x', 'spacer', 'Black point compensation', 'checkbutton'),
                    )
        w, b = Widgets.build_info(captions, orientation='vertical')
        self.w.update(b)

        value = self._icc_input_profile
        combobox = b.input_icc_profile
        for name in icc_input_profiles:
            combobox.append_text(str(name))
        try:
            index = icc_input_profiles.index(value)
            combobox.set_index(index)
        except Exception:
            pass
        combobox.add_callback('activated', self.set_icc_profile_cb)
        combobox.set_tooltip("ICC profile for the stage input ('image': "
                             "the profile of the image)")

        value = self._icc_output_profile
        combobox = b.output_icc_profile
        for name in icc_profiles:
            combobox.append_text(str(name))
        try:
            index = icc_profiles.index(value)
            combobox.set_index(index)
        except Exception:
            pass
        combobox.add_callback('activated', self.set_icc_profile_cb)
        combobox.set_tooltip("ICC profile for the stage output")

        value = self._icc_output_intent
        combobox = b.rendering_intent
        for name in icc_intents:
            combobox.append_text(name)
        try:
            index = icc_intents.index(value)
            combobox.set_index(index)
        except Exception:
            pass
        combobox.add_callback('activated', self.set_icc_profile_cb)
        combobox.set_tooltip("Rendering intent for the viewer display")

        value = self._icc_proof_profile
        combobox = b.proof_icc_profile
        for name in icc_profiles:
            combobox.append_text(str(name))
        try:
            index = icc_profiles.index(value)
            combobox.set_index(index)
        except Exception:
            pass
        combobox.add_callback('activated', self.set_icc_profile_cb)
        combobox.set_tooltip("ICC profile for soft proofing")

        value = self._icc_proof_intent
        combobox = b.proof_intent
        for name in icc_intents:
            combobox.append_text(name)
        try:
            index = icc_intents.index(value)
            combobox.set_index(index)
        except Exception:
            pass
        combobox.add_callback('activated', self.set_icc_profile_cb)
        combobox.set_tooltip("Rendering intent for soft proofing")

        value = self._icc_black_point_compensation
        b.black_point_compensation.set_state(value)
        b.black_point_compensation.add_callback(
            'activated', self.set_icc_profile_cb)
        b.black_point_compensation.set_tooltip("Use black point compensation")

        fr = Widgets.Frame()
        fr.set_widget(w)

        container.set_widget(fr)

    @property
    def icc_input_profile(self):
        return self._icc_input_profile

    @icc_input_profile.setter
    def icc_input_profile(self, val):
        self._icc_input_profile = val
        if self.gui_up:
            idx = icc_input_profiles.index(val)
            self.w.input_icc_profile.set_index(idx)

    @property
    def icc_output_profile(self):
        return self._icc_output_profile

    @icc_output_profile.setter
    def icc_output_profile(self, val):
        self._icc_output_profile = val
        if self.gui_up:
            idx = icc_profiles.index(val)
            self.w.output_icc_profile.set_index(idx)

    @property
    def icc_output_intent(self):
        return self._icc_output_intent

    @icc_output_intent.setter
    def icc_output_intent(self, val):
        self._icc_output_intent = val
        if self.gui_up:
            idx = icc_intents.index(val)
            self.w.rendering_intent.set_index(idx)

    @property
    def icc_proof_profile(self):
        return self._icc_proof_profile

    @icc_proof_profile.setter
    def icc_proof_profile(self, val):
        self._icc_proof_profile = val
        if self.gui_up:
            idx = icc_profiles.index(val)
            self.w.proof_icc_profile.set_index(idx)

    @property
    def icc_proof_intent(self):
        return self._icc_proof_intent

    @icc_proof_intent.setter
    def icc_proof_intent(self, val):
        self._icc_proof_intent = val
        if self.gui_up:
            idx = icc_intents.index(val)
            self.w.proof_intent.set_index(idx)

    @property
    def icc_black_point_compensation(self):
        return self._icc_black_point_compensation

    @icc_black_point_compensation.setter
    def icc_black_point_compensation(self, val):
        self._icc_black_point_compensation = val
        if self.gui_up:
            self.w.black_point_compensation.set_state(val)

    def set_icc_profile_cb(self, setting, idx):
        idx = self.w.input_icc_profile.get_index()
        input_profile_name = icc_input_profiles[idx]
        idx = self.w.output_icc_profile.get_index()
        output_profile_name = icc_profiles[idx]
        idx = self.w.rendering_intent.get_index()
        intent_name = icc_intents[idx]

        idx = self.w.proof_icc_profile.get_index()
        proof_profile_name = icc_profiles[idx]
        idx = self.w.proof_intent.get_index()
        proof_intent = icc_intents[idx]

        bpc = self.w.black_point_compensation.get_state()

        old = dict(icc_input_profile=self._icc_input_profile,
                   icc_output_profile=self._icc_output_profile,
                   icc_output_intent=self._icc_output_intent,
                   icc_proof_profile=self._icc_proof_profile,
                   icc_proof_intent=self._icc_proof_intent,
                   icc_black_point_compensation=self._icc_black_point_compensation)
        self._icc_input_profile = input_profile_name
        self._icc_output_profile = output_profile_name
        self._icc_output_intent = intent_name
        self._icc_proof_profile = proof_profile_name
        self._icc_proof_intent = proof_intent
        self._icc_black_point_compensation = bpc
        new = dict(icc_input_profile=self._icc_input_profile,
                   icc_output_profile=self._icc_output_profile,
                   icc_output_intent=self._icc_output_intent,
                   icc_proof_profile=self._icc_proof_profile,
                   icc_proof_intent=self._icc_proof_intent,
                   icc_black_point_compensation=self._icc_black_point_compensation)
        self.pipeline.push(StageAction(self, old, new,
                                       descr="iccprof / change"))

        self.pipeline.run_from(self)

    def run(self, prev_stage):
        data = self.pipeline.get_data(prev_stage)
        self.verify_2d(data)
        # the profile of the output, if it was converted (see
        # Output.get_data_profile())
        self.out_profile = None

        input_profile = self._icc_input_profile
        if input_profile == 'image':
            input_profile = get_data_profile(self.pipeline, self)
            if input_profile is None:
                input_profile = 'sRGB'
        elif input_profile == 'working':
            input_profile = rgb_cms.working_profile

        output_profile = self._icc_output_profile
        if output_profile == 'working':
            output_profile = rgb_cms.working_profile

        if (self._bypass or data is None or
            None in [input_profile, output_profile] or
            input_profile == output_profile):
            if not self._bypass and input_profile == output_profile:
                # (the data is in the output profile already)
                self.out_profile = output_profile
            self.pipeline.set(icc_output_profile=output_profile)
            self.pipeline.send(res_np=data)
            return

        if data.ndim != 3 or data.shape[2] not in (3, 4):
            self.logger.warning("Can only convert RGB[A] data; "
                                "stage output left unprofiled")
            self.pipeline.send(res_np=data)
            return

        kwargs = dict(to_intent=self._icc_output_intent,
                      proof_name=self._icc_proof_profile,
                      proof_intent=self._icc_proof_intent,
                      use_black_pt=self._icc_black_point_compensation,
                      logger=self.logger,
                      # keep floating point values outside 0.0-1.0 (out of
                      # gamut), for later stages (and conversions); the
                      # viewer displays them clipped, and the output stage
                      # clips them when it saves the data
                      clip=False)
        # (an alpha channel is passed through)
        arr = rgb_cms.convert_profile_fromto(data, input_profile,
                                             output_profile, **kwargs)

        if arr is data and data.dtype != np.uint8:
            # Data of more than 8 bits per channel is converted at its
            # depth between matrix/TRC profiles, without soft proofing
            # (see rgb_cms.convert_profile_fromto()); otherwise, reduce
            # it to 8 bits
            if not np.issubdtype(data.dtype, np.unsignedinteger):
                self.logger.warning("Can't convert data of type {}; stage "
                                    "output left unprofiled".format(data.dtype))
                self.pipeline.send(res_np=data)
                return
            self.logger.info("Reducing {} data to 8 bits per channel for "
                             "conversion".format(data.dtype))
            data = to_depth(data, np.uint8)
            arr = rgb_cms.convert_profile_fromto(data, input_profile,
                                                 output_profile, **kwargs)
        if arr is data:
            # (convert_profile_fromto() logged the error)
            self.logger.info("Stage output left unprofiled")
            self.pipeline.set(icc_output_profile=input_profile)
        else:
            self.out_profile = output_profile
            self.pipeline.set(icc_output_profile=output_profile)
            self.logger.debug("Converted from '%s' to '%s' profile" % (
                input_profile, output_profile))

        self.pipeline.send(res_np=arr)

    def _get_state(self):
        return dict(icc_input_profile=self._icc_input_profile,
                    icc_output_profile=self._icc_output_profile,
                    icc_output_intent=self._icc_output_intent,
                    icc_proof_profile=self._icc_proof_profile,
                    icc_proof_intent=self._icc_proof_intent,
                    icc_black_point_compensation=self._icc_black_point_compensation)

    def export_as_dict(self):
        d = super().export_as_dict()
        d.update(self._get_state())
        return d

    def import_from_dict(self, d):
        super().import_from_dict(d)
        self.icc_input_profile = d['icc_input_profile']
        self.icc_output_profile = d['icc_output_profile']
        self.icc_output_intent = d['icc_output_intent']
        self.icc_proof_profile = d['icc_proof_profile']
        self.icc_proof_intent = d['icc_proof_intent']
        self.icc_black_point_compensation = d['icc_black_point_compensation']
