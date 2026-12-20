# Sticky Reader

A desktop book reader for people who want to read but never get around to it.

When you open Sticky Reader, it puts your book on the screen and keeps it there for a set session length. The window is always on top. You can resize it and move it, but you can't push it out of the way. It doesn't take over your whole screen, so you can still see what you're doing around it. Show up, read, and finish the session.

Runs on Windows 11 today. macOS is planned.

## Features

- **Always-on-top reading window** you can resize, not full-screen
- **PDF and EPUB support**, with real chapters, a contents list and go-to-page
- **Library with cover thumbnails**, and it remembers where you left off in every book
- **Session timer:** new users start at 45 minutes. Pick your own length in Settings (15 to 180 minutes)
- **Streaks:** read a full session each day to build a streak. Every 5 days of streak adds 5 minutes to your session, up to 180. Miss a day and it resets
- **Call mode:** need to take a call? Hide the book behind a small pill and pause the timer. Limited to 2 uses per session, 60 minutes each
- **Emergency exit:** "I need to leave" asks you to type a long sentence by hand. Pasting is blocked, so leaving takes real effort
- **Page turning your way:** book-flip or slide animation, with keyboard, click and mouse-wheel options in Settings
- **Light and dark themes**, automatic text sizing and A−/A+ controls for EPUBs

A session starts when you open the app, never at login. Sticky Reader does not launch itself.

## Install (Windows)

1. Go to the [Releases](../../releases) page.
2. Download `StickyReader-Setup-1.0.0.exe` and run it.
3. Windows may show a SmartScreen warning because the installer isn't code-signed yet. Click **More info**, then **Run anyway**.

It installs for your user only, so no admin rights are needed. It adds a Start-menu shortcut and an uninstaller. Uninstalling keeps your library and streak, so reinstalling picks up where you left off.

## Run from source

You need Python 3.11 or newer.

```
pip install PySide6 ebooklib sentry-sdk
python main.py
```

For quick testing, set `DEV_SECONDS = 30` in `main.py` to shorten a session to 30 seconds. Set it back to `None` for real use.

## Build the installer

```
pip install pyinstaller
python icon_convert.py
pyinstaller --noconfirm --clean --windowed --name "Sticky Reader" --icon app.ico --add-data "app.ico;." main.py
```

Then open `installer.iss` in [Inno Setup](https://jrsoftware.org/isdl.php) and press F9. The installer appears in `installer\`.

`icon_convert.py` turns `icon_source.png` into `app.ico` and `app.png`.

## Your data

Everything stays on your computer, in the app's data folder (Settings → Open data folder): your settings, current session, history, library and cover thumbnails. Nothing is uploaded.

## Privacy and crash reports

Sticky Reader asks , on first launch and there's also an option to opt in or out in the settings later, whether you'd like to send anonymous crash reports. The default answer is **No**. If you say yes, a crash sends only the error details, the app version and your Windows version, through [Sentry](https://sentry.io). It never sends your books, your library, your reading history or your username. You can turn it off later in Settings.

## Project layout

| File | What it does |
| --- | --- |
| `main.py` | App entry point, session window, timer, call mode |
| `book_reader.py` | Switches between the library and the readers |
| `pdf_reader.py`, `epub_reader.py` | The PDF and EPUB readers |
| `library_view.py`, `library_data.py`, `covers.py` | The cover library |
| `settings_dialog.py`, `turn_options.py` | Settings and page-turn options |
| `history.py` | Streaks and session-length rules |
| `telemetry.py` | Opt-in crash reports |

## Status

Version 1.0. Free to use. Windows first, macOS next.

## License

Not yet chosen. Until a license is added, all rights are reserved.
