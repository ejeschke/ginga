# Ginga agents instructions

See the README.md for a description of the Ginga package.


## Code style

- Prefer snake-case to camel-case. If there is a question about matching some
  existing camel-case style or renaming an existing variable, ask me first.

- Code needs to pass both flake8 and ruff tests, with the exceptions that
  are defined.


## Working with Git

- Before merging a branch or making a commit, run all code formatting
  checks (e.g. ruff and/or flake8) and unit tests that can be run in
  the development environment

- When committing bug fixes or new features, or significant changes to
  existing bahavior that a user may notice, add a bullet to the doc/WhatsNew.rst
  file.  Follow the conventions you see there; the update to the WhatsNew
  should be part of the overall commit and not separate.  Use concise
  explanations there, with references to code or Sphinx documentation for
  more information.  For minor items that a user may not really notice,
  ask me before adding a bullet point.
  

## Testing

- Put all tests in the `ginga/tests` folder unless I ask you to do otherwise.

- Add guards for tests that use optional (not required) packages.

- Tests should avoid the use of large data files.

- When appropriate environments (e.g. conda, venv) are available, test all
  available backends and renderers

- Ginga implements viewers, so you need a graphical environment to test
  from a user perspective.  Try using offscreen Qt, Gtk3, Gtk4 or web browser,
  as appropriate for the renderer or backend.  

- Don't forget about alternative renderers like OpenGL, Vulkan, agg, OpenCv,
  Pillow, especially when making a sweeping change that affects all viewers


## Documentation

- Use American English when writing comments and documentation

- Avoid using words that have an association with war or violence.
  Examples:
  Use "impact radius" instead of "blast radius"
  Use "hidden hazard" instead of "land mine"
  Use "self-inflicted hazard" instead of "footgun"
  etc.

- When adding or changing documentation that has translations in the repo,
  don't forget to add the translation strings and appropriate translations
  for *all* the supported languages (the folders in `ginga/locale`, other
  than `en`), unless you need to break up the work, in which case, ask me.
  This includes:
  - UI strings (`_tr(...)`, `N_(...)` and `build_info()` captions): the
    `.po` files in `ginga/locale/<lang>/LC_MESSAGES/`
  - plugin and mode docstrings, which are shown in the Help and the manual:
    each has a translated copy in
    `ginga/locale/<lang>/docs/plugins/<PluginName>.rst` or
    `ginga/locale/<lang>/docs/modes/<ModeName>.rst`; when you change one of
    these docstrings, update the copy in every language too
  - inline help blurbs (`localize.get_message()`):
    `ginga/locale/<lang>/docs/messages/<key>.rst`
  See doc/dev_manual/internationalization.rst for details.

- All functions and classes (except for some unit tests) should include
  docstrings that explain their purpose, input parameters, and outputs.

- If the Sphinx documentation has been updated, be sure to run a
  Sphinx build before committing or merging

- The docstring style is currently not consistent within the repository, but
  Astropy/Numpy style docstrings are preferred; see examples locally in
  ginga/ImageView.py.  Other numpy-type examples can be found here:
  https://www.sphinx-doc.org/en/master/usage/extensions/example_numpy.html

- Package documentation for users is held in the `doc` directory, which is built
  using Sphinx and hosted on ReadTheDocs at https://ginga.readthedocs.io/.
  The 

- A complete rebuild of the documentation is performed by executing the bash
  command `cd doc; make clean ; make html`.


## External Resources

- The "pg" widgets backend is supported by two other repos:
  https://github.com/naojsoft/pgwidgets-js and 
  https://github.com/naojsoft/pgwidgets-python
