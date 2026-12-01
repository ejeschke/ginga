#! /usr/bin/env python
#
# example2.py -- Simple, configurable FITS viewer.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#

import sys

import ginga.toolkit as ginga_toolkit
from ginga import colors
from ginga.canvas.CanvasObject import get_canvas_types
from ginga.canvas import render
from ginga.misc import log
from ginga.util.loader import load_data, handle_drop_event
from ginga.locale.localize import _tr


class FitsViewer:

    def __init__(self, logger, render='widget'):
        self.logger = logger
        self.drawcolors = colors.get_colors()
        self.dc = get_canvas_types()

        from ginga.gw import Widgets, Viewers

        kwargs = {}
        if ginga_toolkit.get_family() == 'pg':
            # serve the page, so the application can be viewed at its URL
            kwargs['http_server'] = True
        self.app = Widgets.Application(logger=logger, **kwargs)
        self.app.add_callback('shutdown', self.quit)
        base_url = self.app.get_url()
        if base_url is not None:
            self.logger.info(f"view application at: {base_url}")
            print(f"visit {base_url} to view the application")
        self.top = Widgets.TopLevel(title=_tr("Ginga example2"))
        self.app.add_window(self.top)
        self.top.add_callback('close', self.closed)

        vbox = Widgets.VBox()
        vbox.set_border_width(2)
        vbox.set_spacing(1)

        fi = Viewers.CanvasView(logger=logger, render=render)
        fi.enable_autocuts('on')
        fi.set_autocut_params('zscale')
        fi.enable_autozoom('on')
        fi.set_zoom_algorithm('rate')
        fi.set_zoomrate(1.4)
        fi.show_pan_mark(True)
        fi.show_focus_indicator(True)
        fi.set_enter_focus(True)
        fi.set_callback('drag-drop', self.drop_file_cb)
        fi.set_callback('cursor-changed', self.cursor_cb)
        fi.set_bg(0.2, 0.2, 0.2)
        fi.ui_set_active(True)
        self.fitsimage = fi

        bd = fi.get_bindings()
        bd.enable_all(True)

        # add a color bar
        #fi.private_canvas.add(self.dc.ColorBar(side='bottom', offset=10))

        # add little mode indicator that shows modal states in
        # lower left hand corner
        fi.private_canvas.add(self.dc.ModeIndicator(corner='ur', fontsize=14))
        # little hack necessary to get correct operation of the mode indicator
        # in all circumstances
        bm = fi.get_bindmap()
        bm.add_callback('mode-set', lambda *args: fi.redraw(whence=3))

        # canvas that we will draw on
        canvas = self.dc.DrawingCanvas()
        canvas.enable_draw(True)
        canvas.enable_edit(True)
        canvas.set_drawtype('rectangle', color='lightblue', coord='data')
        canvas.set_surface(fi)
        self.canvas = canvas
        # add canvas to view
        fi.get_canvas().add(canvas)
        canvas.ui_set_active(True)
        canvas.register_for_cursor_drawing(fi)
        canvas.add_callback('draw-event', self.draw_cb)

        self.drawtypes = canvas.get_drawtypes()
        self.drawtypes.sort()

        fi.set_desired_size(512, 512)
        iw = Viewers.GingaScrolledViewerWidget(viewer=fi)
        vbox.add_widget(iw, stretch=1)

        self.readout = Widgets.Label("")
        vbox.add_widget(self.readout, stretch=0)

        wdrawtype = Widgets.ComboBox()
        for name in self.drawtypes:
            wdrawtype.append_text(name)
        index = self.drawtypes.index('rectangle')
        wdrawtype.set_index(index)
        wdrawtype.set_tooltip("choose shape to draw")
        wdrawtype.add_callback('activated', lambda w, idx: self.set_drawparams())
        self.wdrawtype = wdrawtype

        wdrawcolor = Widgets.ComboBox()
        for name in self.drawcolors:
            wdrawcolor.append_text(name)
        index = self.drawcolors.index('lightblue')
        wdrawcolor.set_index(index)
        wdrawcolor.set_tooltip("choose line color")
        wdrawcolor.add_callback('activated', lambda w, idx: self.set_drawparams())
        self.wdrawcolor = wdrawcolor

        wfillcolor = Widgets.ComboBox()
        for name in self.drawcolors:
            wfillcolor.append_text(name)
        index = self.drawcolors.index('seagreen')
        wfillcolor.set_index(index)
        wfillcolor.set_tooltip("choose fill color")
        wfillcolor.add_callback('activated', lambda w, idx: self.set_drawparams())
        self.wfillcolor = wfillcolor

        wwidth = Widgets.ComboBox()
        for val in [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]:
            wwidth.append_text(str(val))
        wwidth.set_index(1)
        wwidth.set_tooltip("set line width")
        wwidth.add_callback('activated', lambda w, idx: self.set_drawparams())
        self.wwidth = wwidth

        walpha = Widgets.SpinBox(dtype=float)
        walpha.set_limits(0.0, 1.0, incr_value=0.1)
        walpha.set_value(1.0)
        walpha.set_decimals(2)
        walpha.set_tooltip("set alpha value for line")
        walpha.add_callback('value-changed', lambda w, val: self.set_drawparams())
        self.walpha = walpha

        wfillalpha = Widgets.SpinBox(dtype=float)
        wfillalpha.set_limits(0.0, 1.0, incr_value=0.1)
        wfillalpha.set_value(0.0)
        wfillalpha.set_decimals(2)
        wfillalpha.set_tooltip("set alpha value for fill")
        wfillalpha.add_callback('value-changed', lambda w, val: self.set_drawparams())
        self.wfillalpha = wfillalpha

        renderers = ['cairo', 'pil', 'agg', 'opencv']
        if ginga_toolkit.family.startswith('qt'):
            renderers.extend(['qt', 'vqt'])
        try:
            from ginga.vulkan.vkcore import have_vulkan
            if have_vulkan:
                renderers.append('vulkan')
        except ImportError:
            pass
        wrender = Widgets.ComboBox()
        for name in renderers:
            wrender.append_text(name)
        wrender.set_index(0)
        wrender.set_tooltip("choose renderer backend")
        wrender.add_callback('activated', lambda w, idx: self.set_renderer())
        self.wrender = wrender

        wclear = Widgets.Button(_tr("Clear Canvas"))
        wclear.add_callback('activated', lambda w: self.clear_canvas())
        wopen = Widgets.Button(_tr("Open File"))
        wopen.add_callback('activated', lambda w: self.open_file())
        wquit = Widgets.Button(_tr("Quit"))
        wquit.add_callback('activated', lambda w: self.quit())

        hbox = Widgets.HBox()
        hbox.set_border_width(2)
        hbox.set_spacing(4)

        for w in (wopen, wdrawtype, wdrawcolor, wwidth,
                  Widgets.Label(_tr('Alpha') + ':'), walpha):
            hbox.add_widget(w, stretch=0)
        hbox.add_widget(Widgets.Label(''), stretch=1)

        vbox.add_widget(hbox, stretch=0)

        hbox = Widgets.HBox()
        hbox.set_border_width(2)
        hbox.set_spacing(4)

        hbox.add_widget(Widgets.Label(''), stretch=1)
        for w in (wrender, wfillcolor, wfillalpha, wclear, wquit):
            hbox.add_widget(w, stretch=0)

        vbox.add_widget(hbox, stretch=0)
        mode = self.canvas.get_draw_mode()
        hbox = Widgets.HBox()
        hbox.set_spacing(4)
        btn1 = Widgets.RadioButton(_tr("Draw"))
        btn1.set_state(mode == 'draw')
        btn1.add_callback('activated', lambda w, val: self.set_mode_cb('draw', val))
        btn1.set_tooltip(_tr("Choose this to draw on the canvas"))
        hbox.add_widget(btn1)

        btn2 = Widgets.RadioButton(_tr("Edit"), group=btn1)
        btn2.set_state(mode == 'edit')
        btn2.add_callback('activated', lambda w, val: self.set_mode_cb('edit', val))
        btn2.set_tooltip(_tr("Choose this to edit things on the canvas"))
        hbox.add_widget(btn2)

        btn3 = Widgets.RadioButton(_tr("Pick"), group=btn1)
        btn3.set_state(mode == 'pick')
        btn3.add_callback('activated', lambda w, val: self.set_mode_cb('pick', val))
        btn3.set_tooltip(_tr("Choose this to pick things on the canvas"))
        hbox.add_widget(btn3)

        hbox.add_widget(Widgets.Label(''), stretch=1)
        vbox.add_widget(hbox, stretch=0)

        self.top.set_widget(vbox)

        self.fs = None
        if hasattr(Widgets, 'FileDialog'):
            self.fs = Widgets.FileDialog(title=_tr("Open FITS File"))
            self.fs.set_mode('file')
            self.fs.add_callback('activated', self.open_file_cb)

    def set_drawparams(self):
        index = self.wdrawtype.get_index()
        kind = self.drawtypes[index]
        index = self.wdrawcolor.get_index()
        linewidth = int(self.wwidth.get_text())
        alpha = self.walpha.get_value()
        fillalpha = self.wfillalpha.get_value()

        params = {'color': self.drawcolors[index],
                  'linewidth': linewidth,
                  'alpha': alpha,
                  }
        if kind in ('circle', 'rectangle', 'polygon', 'triangle',
                    'righttriangle', 'ellipse', 'square', 'box',
                    'squarebox', 'text'):
            params['fill'] = True
            index = self.wfillcolor.get_index()
            params['fillcolor'] = self.drawcolors[index]
            params['fillalpha'] = fillalpha

        self.canvas.set_drawtype(kind, **params)

    def clear_canvas(self):
        self.canvas.delete_all_objects()

    def set_renderer(self):
        name = self.wrender.get_text()
        klass = render.get_render_class(name)
        renderer = klass(self.fitsimage)
        self.fitsimage.set_renderer(renderer)
        self.fitsimage.redraw(whence=0)

    def load_file(self, filepath):
        image = load_data(filepath, logger=self.logger)
        self.fitsimage.set_image(image)
        self.top.set_title(filepath)

    def open_file(self):
        self.fs.show()

    def open_file_cb(self, w, paths):
        if len(paths) > 0:
            self.load_file(paths[0])

    def drop_file_cb(self, fitsimage, drop_event):
        handle_drop_event(fitsimage, drop_event)

    def cursor_cb(self, viewer, button, data_x, data_y):
        """This gets called when the data position relative to the cursor
        changes.
        """
        # Get the value under the data coordinates
        try:
            # We report the value across the pixel, even though the coords
            # change halfway across the pixel
            value = viewer.get_data(int(data_x + viewer.data_off),
                                    int(data_y + viewer.data_off))

        except Exception:
            value = None

        fits_x, fits_y = data_x + 1, data_y + 1

        # Calculate WCS RA
        try:
            # NOTE: image function operates on DATA space coords
            image = viewer.get_image()
            if image is None:
                # No image loaded
                return
            ra_txt, dec_txt = image.pixtoradec(fits_x, fits_y,
                                               format='str', coords='fits')
        except Exception as e:
            self.logger.warning(_tr("Bad coordinate conversion") + ": %s" % (
                str(e)))
            ra_txt = _tr('BAD WCS')
            dec_txt = _tr('BAD WCS')

        text = "RA: %s  DEC: %s  X: %.2f  Y: %.2f  Value: %s" % (
            ra_txt, dec_txt, fits_x, fits_y, value)
        self.readout.set_text(text)

    def set_mode_cb(self, mode, tf):
        self.logger.info("canvas mode changed (%s) %s" % (mode, tf))
        if tf is not False:
            self.canvas.set_draw_mode(mode)
        return True

    def draw_cb(self, canvas, tag):
        obj = canvas.get_object_by_tag(tag)
        obj.add_callback('pick-down', self.pick_cb, 'down')
        obj.add_callback('pick-up', self.pick_cb, 'up')
        obj.add_callback('pick-move', self.pick_cb, 'move')
        obj.add_callback('pick-hover', self.pick_cb, 'hover')
        obj.add_callback('pick-enter', self.pick_cb, 'enter')
        obj.add_callback('pick-leave', self.pick_cb, 'leave')
        obj.add_callback('pick-key', self.pick_cb, 'key')
        obj.pickable = True
        obj.add_callback('edited', self.edit_cb)

    def pick_cb(self, obj, canvas, event, pt, ptype):
        self.logger.info("pick event '%s' with obj %s at (%.2f, %.2f)" % (
            ptype, obj.kind, pt[0], pt[1]))
        return True

    def edit_cb(self, obj):
        self.logger.info("object %s has been edited" % (obj.kind))
        return True

    def closed(self, w):
        self.logger.info("Top window closed.")
        self.top = None
        sys.exit()

    def quit(self, *args):
        self.logger.info("Attempting to shut down the application...")
        if self.top is not None:
            self.top.close()
        sys.exit()


def main(options, args):

    logger = log.get_logger("example2", options=options)

    if options.toolkit is None:
        logger.error("Please choose a GUI toolkit with -t option")

    # decide our toolkit, then import
    ginga_toolkit.use(options.toolkit)

    rw = 'opengl' if options.renderer == 'opengl' else 'widget'
    viewer = FitsViewer(logger, render=rw)

    if options.renderer is not None and options.renderer != 'opengl':
        render_class = render.get_render_class(options.renderer)
        viewer.fitsimage.set_renderer(render_class(viewer.fitsimage))

    viewer.top.resize(700, 540)

    if len(args) > 0:
        viewer.load_file(args[0])

    viewer.top.show()
    viewer.top.raise_()

    try:
        app = viewer.top.get_app()
        app.mainloop()

    except KeyboardInterrupt:
        print("Terminating viewer...")
        if viewer.top is not None:
            viewer.top.close()


if __name__ == "__main__":

    # Parse command line options
    from argparse import ArgumentParser

    argprs = ArgumentParser()

    argprs.add_argument("-t", "--toolkit", dest="toolkit", metavar="NAME",
                        default='qt',
                        help="Choose GUI toolkit (gtk|qt|pg)")
    argprs.add_argument("-r", "--renderer", dest="renderer", metavar="NAME",
                        default=None,
                        help="Choose renderer (pil|agg|opencv|cairo|qt)")
    log.addlogopts(argprs)

    (options, args) = argprs.parse_known_args(sys.argv[1:])

    main(options, args)
