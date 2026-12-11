"""
Try dragging tabs between TabWidgets in the different wrapped toolkits.

Two windows are made.  The upper tab widgets in both windows are in group 1,
so tabs can be dragged between them; the lower tab widget in the first
window is in group 2, so tabs can't be dragged between it and the others.
Dropping a tab anywhere it is not accepted cancels the drag.

Dropping a tab outside of the application's windows detaches it, but only
if the application handles 'page-detach'.

Usage:
  $ python tab_dnd.py [-t <toolkit-name>] [--window-detach] [logging options]

  --window-detach  handle 'page-detach' by putting a detached tab in a new
                   window of its own

Without --window-detach, dropping a tab outside of the application cancels
the drag.

With the pg toolkit (in a browser), "outside of the application's windows"
is the page background.  With gtk under Wayland, tabs can't be detached.
"""
import sys

from ginga.misc import log


def make_page(Widgets, Viewers, logger, kind, name):
    if kind == 'viewer':
        fi = Viewers.CanvasView(logger=logger)
        fi.set_bg(0.2, 0.2, 0.2)
        fi.enable_autozoom('on')
        fi.set_desired_size(300, 300)
        fi.onscreen_message(name)
        canvas = fi.get_canvas()
        circ = canvas.get_draw_class('circle')(150, 150, 80, color='yellow')
        canvas.add(circ)
        return Viewers.GingaViewerWidget(fi)
    if kind == 'text':
        w = Widgets.TextArea(wrap=True, editable=True)
        w.set_text(f"This is page {name}.\nEdit me, then move me.")
        return w
    return Widgets.Label(f"This is page {name}")


def main(options, args):
    logger = log.get_logger('tab_dnd', options=options)

    import ginga.toolkit as ginga_toolkit
    ginga_toolkit.use(options.toolkit)
    from ginga.gw import Widgets, Viewers

    kwargs = {}
    if ginga_toolkit.get_family() == 'pg':
        # serve the page, so the application can be viewed at its URL
        kwargs['http_server'] = True
    app = Widgets.Application(logger=logger, **kwargs)
    app.add_callback('shutdown', lambda *args: sys.exit())

    def report(name):
        def _cb(tw, *args):
            print(f"{name}: tw={tw} args={args}")
        return _cb

    def make_tabs(group, prefix, kinds):
        tw = Widgets.TabWidget(reorderable=True, movable=True,
                               detachable=True, group=group)
        for i, kind in enumerate(kinds):
            name = f"{prefix}{i}"
            tw.add_widget(make_page(Widgets, Viewers, logger, kind, name),
                          title=name)
        tw.add_callback('page-move', report('page-move'))
        return tw

    def window_detach(tw, child):
        print(f"page-detach: new window for {child}")
        tw.make_detached_window(child)

    windows = []
    for n, specs in enumerate([[(1, 'A', ['viewer', 'text', 'label']),
                                (2, 'X', ['label', 'label'])],
                               [(1, 'B', ['viewer', 'label'])]]):
        top = app.make_window(f"Tab DnD window {n + 1}")
        top.add_callback('close', lambda *args: app.quit())
        vbox = Widgets.VBox()
        vbox.set_border_width(4)
        vbox.set_spacing(4)
        for group, prefix, kinds in specs:
            vbox.add_widget(Widgets.Label(f"group {group}"), stretch=0)
            tw = make_tabs(group, prefix, kinds)
            if options.window_detach:
                tw.add_callback('page-detach', window_detach)
            vbox.add_widget(tw, stretch=1)
        top.set_widget(vbox)
        top.resize(500, 600)
        if ginga_toolkit.get_family() == 'pg':
            # windows in a browser page all start at the same place;
            # leave some of the page (the "desktop") free to detach to
            top.move(20 + n * 540, 20)
        top.show()
        windows.append(top)

    if hasattr(app, 'get_url'):
        base_url = app.get_url()
        if base_url is not None:
            logger.info("view application at: %s", base_url)
            print(f"visit {base_url} to view the application")

    try:
        app.mainloop()

    except KeyboardInterrupt:
        print("Terminating...")


if __name__ == "__main__":
    from argparse import ArgumentParser

    argprs = ArgumentParser()
    argprs.add_argument("-t", "--toolkit", dest="toolkit", metavar="NAME",
                        default='qt',
                        help="Choose GUI toolkit (gtk|qt|pg)")
    argprs.add_argument("--window-detach", dest="window_detach",
                        action="store_true", default=False,
                        help="Put a detached tab in a new window")
    log.addlogopts(argprs)

    (options, args) = argprs.parse_known_args(sys.argv[1:])

    main(options, args)
