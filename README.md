# Presenter

An automated fullscreen slideshow. Each slide is shown for 10 seconds, then
slides on to the next one, looping forever. Needs only Python 3 and a browser.

## Run

    python3 server.py          # or: python3 server.py 8080

Open <http://localhost:8000/> and click (or press `f`) for fullscreen.
To start directly in fullscreen:

    chromium --kiosk http://localhost:8000/

## Slides

Put one markdown file per slide into `slides/`. They are shown in file name
order (`01-…`, `02-…`, `10-…`). Changes are picked up while the show is running.

A slide contains exactly one line, either

- a fullscreen image: `![description](images/photo.jpg)`
- a fullscreen web page: `[description](https://example.com/)`

Relative paths start from the `slides/` folder. Files containing anything else
are skipped, with a warning in the browser console.

Some websites forbid being embedded in an iframe (`X-Frame-Options` or
`frame-ancestors`); those show an error or blank page instead.

## Settings

- Time per slide: `SLIDE_DURATION` in `slideshow.js`
- Animation length: `--transition` in `style.css` (keep it below 2s)
- Images are shown whole, with black bars if needed. To fill the screen and
  crop instead, set `object-fit: cover` in `style.css`.
