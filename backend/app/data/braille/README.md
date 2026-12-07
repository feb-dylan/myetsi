# Burmese Braille tables

`my-g1.utb` (uncontracted) and `my-g2.ctb` (contracted) are copied unchanged from
liblouis 3.40.0 (https://github.com/liblouis/liblouis, `tables/`).

- Copyright (C) 2018 Sao Mai Center for the Blind (www.saomaicenter.org/en); Braille signs
  from the Myanmar Assistive Tech Research & Dev Center and the Myanmar Association of the
  Blind.
- License: GNU Lesser General Public License, version 2.1 or later (see the header of each
  file). They are used as data only: `app/services/braille.py` reads them; no liblouis code
  is included or run.

`tests/test_braille.py` checks the translation against liblouis's own Burmese test cases
(`tests/braille-specs/my-g2.yaml`, liblouis 3.40.0).
