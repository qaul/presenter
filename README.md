# Presenter

An automated fullscreen slideshow. Each slide is shown for 10 seconds, then
slides on to the next one, looping forever. Needs only Python 3 and a browser.

## Run

    python3 server.py          # or: python3 server.py 8080

Open <http://localhost:8000/> and click (or press `f`) for fullscreen.
To start directly in fullscreen:

    chromium --kiosk http://localhost:8000/

## Start automatically on a Raspberry Pi

Use Raspberry Pi OS **with desktop**. Copy this folder to the Pi, then run there,
as the normal user:

    ./raspberry/install.sh
    sudo reboot

This turns on automatic login and turns off screen blanking, and starts
`raspberry/kiosk.sh` at login. That script runs the server and Chromium, and
restarts them if they stop. Run `install.sh` again if you move the folder.

- Stop the show, e.g. via SSH: `pkill -f kiosk.sh`
- See the log: `journalctl -t presenter`
- Don't start it any more: `rm ~/.config/autostart/presenter.desktop`

## Slides

Put one markdown file per slide into `slides/`. They are shown in file name
order (`01-…`, `02-…`, `10-…`). Changes are picked up while the show is running.

A slide contains exactly one line, either

- a fullscreen image: `![description](images/photo.jpg)`
- a fullscreen web page: `[description](https://example.com/)`

Relative paths start from the `slides/` folder. Files containing anything else
are skipped, with a warning in the browser console.

### Pages that forbid embedding

Some websites forbid being embedded in an iframe (`X-Frame-Options` or
`frame-ancestors`). `server.py` detects this and loads them through a built-in
proxy, e.g. `http://example.com.https.localhost:8000/`. Nothing to configure.

Proxied pages are loaded when the show starts and keep running invisibly between
their turns, so slow pages are ready when shown. They are stopped when their
slide file is removed. Reload the slideshow to load them afresh.

The proxy is only accessible from this computer, and only fetches sites that are
used in `slides/`. It does not support WebSockets, and sites that need a login
or check their own address in JavaScript may not work. It relies on the browser
resolving `*.localhost`, as Chromium and Firefox do.

## Settings

- Time per slide: `SLIDE_DURATION` in `slideshow.js`
- Animation length: `--transition` in `style.css` (keep it below 2s)
- Images are shown whole, with black bars if needed. To fill the screen and
  crop instead, set `object-fit: cover` in `style.css`.
