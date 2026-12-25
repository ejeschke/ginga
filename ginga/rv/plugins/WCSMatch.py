#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
"""
``WCSMatch`` is a global plugin for the Ginga image viewer that allows
you to roughly align images with different scales and orientations
using the images' World Coordinate System (WCS) for viewing purposes.
It can also lock the views of the channels together by pixel position.

**Plugin Type: Global**

``WCSMatch`` is a global plugin.  Only one instance can be opened.

**Usage**

To use, simply start the plugin, and from the plugin GUI select a
channel from the drop-down menu labeled "Reference Channel".  The
image contained in that channel will be used as a reference for
synchronizing the images in the other channels.

The channels will be synchronized in viewing (pan, scale (zoom),
transforms (flips) and rotation.  The checkboxes "Match Pan",
"Match Scale", "Match Transforms" and "Match Rotation" can be
checked or not to control which attributes are synchronized between
channels.

The "Match By" drop-down menu chooses how the views are matched:

- "WCS" matches the views on the sky: the same sky position is shown at
  the center of each channel, at the same angular scale and with north
  and east in the same directions, as far as possible.  Images without a
  usable WCS are left alone.
- "Pixel" locks the views by pixel position: the same pixel (data X and
  Y) is shown at the center of each channel, with the same scale,
  rotation and transforms.  The images don't need a WCS for this.

To completely "unlock" the synchronization, simply select "None"
from the "Reference Channel" drop-down menu.

Currently, there is no way to limit the channels that are affected
by the plugin.

"""
import numpy as np

from ginga import GingaPlugin
from ginga.gw import Widgets
from ginga.util import wcs
from ginga.util.wcsmod.common import (WCSError, get_matrix_rotation,
                                      wrap_angle)
from ginga.misc import Bunch
from ginga.locale.localize import _tr

__all__ = ['WCSMatch']


class WCSMatch(GingaPlugin.GlobalPlugin):

    # ways to match the views of the channels
    match_by_options = ('wcs', 'pixel')

    def __init__(self, fv):
        # superclass defines some variables for us, like logger
        super(WCSMatch, self).__init__(fv)

        self.chnames = []
        self.ref_channel = None
        self.gui_up = False
        self._cur_opn_viewer = None
        self._match = dict(pan=True, scale=True, transforms=True,
                           rotation=True)

        # get WCSMatch preferences
        prefs = self.fv.get_preferences()
        self.settings = prefs.create_category('plugin_WCSMatch')
        self.settings.add_defaults(orientation=None, match_by='wcs')
        self.settings.load(onError='silent')
        self.match_by = self.settings.get('match_by', 'wcs')
        if self.match_by not in self.match_by_options:
            self.match_by = 'wcs'

        fv.add_callback('add-channel', self.add_channel)
        fv.add_callback('delete-channel', self.delete_channel)
        fv.add_callback('rename-channel',
                        lambda *args: self.fv.gui_do(self._reset_channels_gui))

    def build_gui(self, container):
        top = Widgets.VBox()
        top.set_border_width(4)

        vbox, sw, orientation = Widgets.get_oriented_box(container,
                                                         orientation=self.settings.get('orientation', None))
        vbox.set_border_width(4)
        vbox.set_spacing(2)

        fr = Widgets.Frame(_tr("WCS Match"))

        captions = (('Reference Channel:', 'label',
                     'ref channel', 'combobox'),
                    ('Match By:', 'label', 'match by', 'combobox'),
                    ('Match Pan', 'checkbutton',
                     'Match Scale', 'checkbutton'),
                    ('Match Transforms', 'checkbutton',
                    'Match Rotation', 'checkbutton'),
                    )
        w, b = Widgets.build_info(captions, orientation=orientation)
        self.w = b

        b.ref_channel.add_callback('activated', self._set_reference_channel_cb)
        for text in (_tr("WCS"), _tr("Pixel")):
            b.match_by.append_text(text)
        b.match_by.set_index(self.match_by_options.index(self.match_by))
        b.match_by.set_tooltip(_tr("Match the views of the channels by "
                                   "their WCS (sky position) or by pixel "
                                   "position"))
        b.match_by.add_callback('activated', self._set_match_by_cb)
        self.w.match_pan.set_state(self._match['pan'])
        self.w.match_pan.set_tooltip(_tr("Match pan position of reference image"))
        self.w.match_pan.add_callback('activated',
                                      self.set_match_cb, 'pan')
        self.w.match_scale.set_state(self._match['scale'])
        self.w.match_scale.add_callback('activated',
                                        self.set_match_cb, 'scale')
        self.w.match_scale.set_tooltip(_tr("Match scale of reference image"))
        self.w.match_transforms.set_state(self._match['transforms'])
        self.w.match_transforms.add_callback('activated',
                                             self.set_match_cb, 'transforms')
        self.w.match_transforms.set_tooltip(_tr("Match transforms of reference image"))
        self.w.match_rotation.set_state(self._match['rotation'])
        self.w.match_rotation.add_callback('activated',
                                           self.set_match_cb, 'rotation')
        self.w.match_rotation.set_tooltip(_tr("Match rotation of reference image"))

        fr.set_widget(w)
        vbox.add_widget(fr, stretch=0)

        spacer = Widgets.Label('')
        vbox.add_widget(spacer, stretch=1)

        top.add_widget(sw, stretch=1)

        btns = Widgets.HBox()
        btns.set_spacing(3)

        btn = Widgets.Button(_tr("Close"))
        btn.add_callback('activated', lambda w: self.close())
        btns.add_widget(btn, stretch=0)
        btn = Widgets.Button(_tr("Help"))
        btn.add_callback('activated', lambda w: self.help())
        btns.add_widget(btn, stretch=0)
        btns.add_widget(Widgets.Label(''), stretch=1)
        top.add_widget(btns, stretch=0)

        container.add_widget(top, stretch=1)

        self.gui_up = True
        self._reset_channels_gui()

    def add_channel(self, viewer, channel):
        info = Bunch.Bunch(chinfo=channel)
        channel.extdata._wcsmatch_info = info

        # Add callbacks to the viewer for all the scale, pan, rotation and
        # transform settings changes
        chviewer = channel.fitsimage
        fitssettings = chviewer.get_settings()
        fitssettings.get_setting('scale').add_callback(
            'set', self.zoomset_cb, chviewer, info)
        fitssettings.get_setting('rot_deg').add_callback(
            'set', self.rotset_cb, chviewer, info)
        for name in ('flip_x', 'flip_y', 'swap_xy'):
            fitssettings.get_setting(name).add_callback(
                'set', self.xfmset_cb, chviewer, info)
        fitssettings.get_setting('pan').add_callback(
            'set', self.panset_cb, chviewer, info)
        self.fv.gui_do(self._reset_channels_gui)

    def delete_channel(self, viewer, channel):
        chname = channel.name
        self.logger.debug("deleting channel %s" % (chname))
        self.active = None
        self.info = None
        self.fv.gui_do(self._reset_channels_gui)

    def _reset_channels_gui(self):
        self.chnames = list(self.fv.get_channel_names())
        self.chnames.sort()
        self.chnames.insert(0, "None")
        if not self.gui_up:
            return
        self.w.ref_channel.clear()
        for chname in self.chnames:
            self.w.ref_channel.append_text(chname)
        # keep showing the reference channel (by its current name)
        idx = 0
        if (self.ref_channel is not None and
                self.ref_channel.name in self.chnames):
            idx = self.chnames.index(self.ref_channel.name)
        self.w.ref_channel.set_index(idx)

    # CALLBACKS

    def _update_all(self):
        if self.ref_channel is None:
            return
        chinfo = self.ref_channel
        chviewer = chinfo.fitsimage
        self.zoomset(chviewer, chinfo)
        self.rotset(chviewer, chinfo)
        self.xfmset(chviewer, chinfo)
        self.panset(chviewer, chinfo)

    def _set_reference_channel(self, chname):
        if chname == 'None':
            chname = None
        if chname is None:
            self.ref_channel = None
            self.logger.info("turning off channel synchronization")
            return

        chinfo = self.fv.get_channel(chname)
        self.ref_channel = chinfo
        chviewer = chinfo.fitsimage

        # reset the scale base to be identical in both axes for the
        # reference image
        chviewer.set_scale_base_xy(1.0, 1.0)

        self._update_all()

        self.logger.info("set reference channel to '%s'" % (chname))

    def _set_reference_channel_cb(self, w, idx):
        """This is the GUI callback for the control that sets the reference
        channel.
        """
        chname = self.chnames[idx]
        self._set_reference_channel(chname)

    def set_reference_channel(self, chname):
        """This is the API call to set the reference channel.
        """
        # change the GUI control to match
        idx = self.chnames.index(str(chname))
        self.w.ref_channel.set_index(idx)
        return self._set_reference_channel(chname)

    def _set_match_by_cb(self, w, idx):
        """This is the GUI callback for the control that sets how the views
        are matched.
        """
        self._set_match_by(self.match_by_options[idx])

    def _set_match_by(self, match_by):
        if match_by not in self.match_by_options:
            raise ValueError("match_by must be one of %s" % (
                str(self.match_by_options)))
        self.match_by = match_by
        self.settings.set(match_by=match_by)
        self.logger.info("matching views by %s" % (match_by))
        self._update_all()

    def set_match_by(self, match_by):
        """This is the API call to set how the views are matched: 'wcs'
        (by sky position) or 'pixel' (by pixel position).
        """
        if match_by not in self.match_by_options:
            raise ValueError("match_by must be one of %s" % (
                str(self.match_by_options)))
        if self.gui_up:
            # change the GUI control to match
            self.w.match_by.set_index(self.match_by_options.index(match_by))
        return self._set_match_by(match_by)

    @property
    def ref_image(self):
        """The image shown in the reference channel (or None)."""
        if self.ref_channel is None:
            return None
        return self.ref_channel.fitsimage.get_image()

    def _is_active(self):
        if not self.gui_up or self.ref_channel is None:
            return False
        # matching by WCS needs a reference image
        return self.match_by == 'pixel' or self.ref_image is not None

    def _get_relative_scale(self, image):
        """Get the scale of `image` relative to the reference image."""
        if self.match_by == 'pixel':
            return (1.0, 1.0)
        ort = wcs.get_relative_orientation(image, self.ref_image)
        return (ort.rscale_x, ort.rscale_y)

    def set_match_cb(self, w, tf, key):
        # remember, in case we are closed and reopened
        self._match.update(dict(pan=self.w.match_pan.get_state(),
                                scale=self.w.match_scale.get_state(),
                                transforms=self.w.match_transforms.get_state(),
                                rotation=self.w.match_rotation.get_state()))

        if key == 'scale' and tf is False:
            self.reset_scale_skew()

        self._update_all()

    def close(self):
        self.fv.stop_global_plugin(str(self))
        return True

    def start(self):
        pass

    def stop(self):
        self.ref_channel = None
        self.fv.show_status("")

    def get_other_channels(self, myname):
        return set(self.fv.get_channel_names()) - set([myname])

    def zoomset_cb(self, setting, value, chviewer, info):
        """This callback is called when a channel window is zoomed.
        """
        return self.zoomset(chviewer, info.chinfo)

    def zoomset(self, chviewer, chinfo):
        # Don't do anything if we are not active
        if not self._is_active():
            return

        if self._cur_opn_viewer is not None:
            return
        if not self._match['scale']:
            return

        self._cur_opn_viewer = chviewer
        try:
            self.scale_all_relative(chviewer, chinfo)

        finally:
            self._cur_opn_viewer = None

    def scale_all_relative(self, chviewer, chinfo):
        if not self._is_active():
            return

        # get native scale relative to reference image
        image = chviewer.get_image()
        if image is None:
            return
        try:
            rscale_x, rscale_y = self._get_relative_scale(image)
        except WCSError as e:
            self.logger.warning("can't match scale of channel '%s': %s" % (
                chinfo.name, str(e)))
            return
        self.logger.debug("scale for channel '%s' relative to ref image "
                          "%f,%f" % (chinfo.name, rscale_x, rscale_y))

        scale_x, scale_y = chviewer.get_scale_xy()

        chg_x, chg_y = scale_x / rscale_x, scale_y / rscale_y
        self.logger.debug("scale changed for channel '%s' by %f,%f" % (
            chinfo.name, chg_x, chg_y))

        # for all other channels except ours
        chnames = self.get_other_channels(chinfo.name)
        for chname in chnames:
            chinfo2 = self.fv.get_channel(chname)

            # calculate scale from orientation to reference image
            image = chinfo2.fitsimage.get_image()
            if image is None:
                continue
            try:
                rscale_x, rscale_y = self._get_relative_scale(image)
            except WCSError as e:
                self.logger.warning("can't match scale for channel '%s': %s" % (
                    chinfo2.name, str(e)))
                continue

            new_scale_x, new_scale_y = rscale_x * chg_x, rscale_y * chg_y
            # apply that scale
            self.logger.debug("changing scale for channel '%s' to %f,%f" % (
                chinfo2.name, new_scale_x, new_scale_y))
            chinfo2.fitsimage.scale_to(new_scale_x, new_scale_y)

    def reset_scale_skew(self):
        """Set the X/Y scaling factors to be equal in each channel.
        """
        chnames = self.fv.get_channel_names()
        for chname in chnames:
            chinfo = self.fv.get_channel(chname)

            scales = chinfo.fitsimage.get_scale_xy()
            fac = min(*scales)
            chinfo.fitsimage.scale_to(fac, fac)

    def rotset_cb(self, setting, value, chviewer, info):
        """This callback is called when a channel window is rotated.
        """
        return self.rotset(chviewer, info.chinfo)

    def rotset(self, chviewer, chinfo):
        # Don't do anything if we are not active
        if not self._is_active():
            return

        if self._cur_opn_viewer is not None:
            return
        if not self._match['rotation']:
            return

        self._cur_opn_viewer = chviewer
        try:
            self.rotate_all_relative(chviewer, chinfo)

        finally:
            self._cur_opn_viewer = None

    def _get_matching_rotation(self, viewer, ref_viewer):
        """Get the rotation for `viewer` that makes its image have the same
        orientation on the screen as that in `ref_viewer`.
        """
        image = viewer.get_image()
        if self.match_by == 'pixel':
            matrix = np.eye(2)
        else:
            matrix = wcs.get_relative_matrix(image, ref_viewer.get_image())

        def get_transform(v):
            # the order in which a viewer does these: scale, flip, swap
            # (and then rotate)
            flip_x, flip_y, swap_xy = v.get_transforms()
            mat = np.diag(v.get_scale_xy()[:2])
            mat = np.dot(np.diag((-1.0 if flip_x else 1.0,
                                  -1.0 if flip_y else 1.0)), mat)
            return mat[::-1] if swap_xy else mat

        # convert offsets in pixels of the image to those on the screen
        # (except for rotation), as in the reference viewer and in this one
        ref_mat = np.dot(get_transform(ref_viewer), matrix)
        mat = get_transform(viewer)

        if np.linalg.det(ref_mat) * np.linalg.det(mat) > 0:
            rot_deg = get_matrix_rotation(np.dot(ref_mat, np.linalg.inv(mat)))
        else:
            # One is the mirror image of the other, so we can't match both
            # axes: match the direction of north (or of the Y axis)
            if self.match_by == 'pixel':
                up = (0.0, 1.0)
            else:
                up = np.linalg.solve(wcs.get_orientation(image).matrix,
                                     (0.0, 1.0))
            ref_x, ref_y = np.dot(ref_mat, up)
            x, y = np.dot(mat, up)
            rot_deg = np.degrees(np.arctan2(ref_y, ref_x) - np.arctan2(y, x))

        return ref_viewer.get_rotation() + float(wrap_angle(rot_deg))

    def rotate_all_relative(self, chviewer, chinfo):
        if not self._is_active() or chviewer.get_image() is None:
            return

        # for all other channels except ours
        chnames = self.get_other_channels(chinfo.name)
        for chname in chnames:
            chinfo2 = self.fv.get_channel(chname)
            if chinfo2.fitsimage.get_image() is None:
                continue

            try:
                new_rot_deg = self._get_matching_rotation(chinfo2.fitsimage,
                                                          chviewer)
            except WCSError as e:
                self.logger.warning("can't match rotation for channel '%s': "
                                    "%s" % (chinfo2.name, str(e)))
                continue

            # Apply that rotation
            self.logger.debug("changing rot for channel '%s' to %f" % (
                chinfo2.name, new_rot_deg))
            chinfo2.fitsimage.rotate(new_rot_deg)

    def panset_cb(self, setting, value, chviewer, info):
        """This callback is called when a channel window is panned.
        """
        return self.panset(chviewer, info.chinfo)

    def panset(self, chviewer, chinfo):
        # Don't do anything if we are not active
        if not self._is_active():
            return

        if self._cur_opn_viewer is not None:
            return
        if not self._match['pan']:
            return

        self._cur_opn_viewer = chviewer
        try:
            self.pan_all_relative(chviewer, chinfo)

        finally:
            self._cur_opn_viewer = None

    def pan_all_relative(self, chviewer, chinfo):
        if not self._is_active():
            return

        image = chviewer.get_image()
        if image is None:
            return

        if self.match_by == 'pixel':
            data_x, data_y = chviewer.get_pan(coord='data')
        else:
            try:
                pan_ra, pan_dec = image.pixtoradec(
                    *chviewer.get_pan(coord='data'))
            except Exception as e:
                self.logger.warning("can't match pan of channel '%s': %s" % (
                    chinfo.name, str(e)))
                return

        # for all other channels except ours
        chnames = self.get_other_channels(chinfo.name)
        for chname in chnames:
            chinfo2 = self.fv.get_channel(chname)

            # set pan position on their viewer
            image = chinfo2.fitsimage.get_image()
            if image is None:
                continue
            if self.match_by != 'pixel':
                try:
                    data_x, data_y = image.radectopix(pan_ra, pan_dec)
                except Exception as e:
                    self.logger.warning("can't match pan for channel '%s': "
                                        "%s" % (chinfo2.name, str(e)))
                    continue
            chinfo2.fitsimage.panset_xy(data_x, data_y)

    def xfmset_cb(self, setting, value, chviewer, info):
        """This callback is called when a channel window is transformed
        (flipped, or swap axes).
        """
        return self.xfmset(chviewer, info.chinfo)

    def xfmset(self, chviewer, chinfo):
        # Don't do anything if we are not active
        if not self._is_active():
            return

        if self._cur_opn_viewer is not None:
            return
        if not self._match['transforms']:
            return

        self._cur_opn_viewer = chviewer
        try:
            self.transform_all_relative(chviewer, chinfo)
            if self._match['rotation']:
                # flipping an axis changes the rotation needed
                self.rotate_all_relative(chviewer, chinfo)

        finally:
            self._cur_opn_viewer = None

    def transform_all_relative(self, chviewer, chinfo):
        if not self._is_active():
            return

        flip_x, flip_y, swap_xy = chviewer.get_transforms()

        # for all other channels except ours
        chnames = self.get_other_channels(chinfo.name)
        for chname in chnames:
            chinfo2 = self.fv.get_channel(chname)

            # set our pan position on their viewer
            image = chinfo2.fitsimage.get_image()
            if image is None:
                continue
            chinfo2.fitsimage.transform(flip_x, flip_y, swap_xy)

    def __str__(self):
        return 'wcsmatch'

# END
