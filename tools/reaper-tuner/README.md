# M-Theory Tuner for REAPER (guitar and bass)

A tuner you add to a track in REAPER like any other effect. It reads from 25 Hz to 1500 Hz. That covers the
low B of a 5- or 6-string bass (31 Hz) up to the 24th fret of a guitar's high E (1319 Hz).

It is one file, `M-Theory Tuner.jsfx`, written in REAPER's own effect language (JSFX). There is nothing to
install or compile: REAPER reads the file directly.

## Install (once)

1. Save `M-Theory Tuner.jsfx` somewhere you can find it.
2. In REAPER, choose **Options > Show REAPER resource path in explorer/finder**.
3. In the folder that opens, open the **Effects** folder and copy `M-Theory Tuner.jsfx` into it.
4. Back in REAPER, open any track's FX window (the **FX** button on the track). If an FX window was already
   open, press **F5** in it, or close it and open it again, so REAPER sees the new file.
5. Type **tuner** in the search box. Pick **JS: M-Theory Tuner (guitar and bass)** and double-click it.

## Set up the track (once per project)

1. Plug the guitar or bass into an input on your audio interface. Set that input to instrument level (INST)
   if it has a switch. Set the gain so a hard pluck lights the input's level ring but never turns it red.
2. In REAPER, click the track's **record arm** button (the red circle).
3. Click the track's input selector (next to the arm button) and choose **Input: Mono > Input 1** (or
   whichever input your instrument is plugged into).
4. Turn on **record monitoring** (the speaker icon next to the input selector). The tuner only hears the
   instrument while the track is armed and monitoring is on.
5. Add the tuner to that track's FX as above. If it is not the first effect, drag it to the top of the list,
   so it hears the instrument before any amp or effects.

## Tune

1. Pick your tuning with the button at the top left. **Chromatic** shows the nearest note. The guitar and
   bass tunings each show a button for every string.
2. Play one string and let it ring.
3. Follow the words on the right. **Tune up** means the string is flat: tighten it. **Tune down** means it is
   sharp: loosen it. Keep going until the needle sits in the green band, the note turns green, and the
   stripes under the meter stand still.

Things that help:

- **Auto** picks the string nearest to what you play. If a string is far out (a new string, or a big change
  of tuning), click that string's button so the tuner stays on it. It then shows how far you are, for
  example `-700 cents` with "sounds like D2". Click **Auto** to go back.
- **Output: on / muted.** Muted silences the track while you tune. The tuner still hears everything.
- **A4 = 440.0 Hz.** Click for common reference pitches (415 to 446 Hz). Scroll the mouse wheel over the
  button to change it 1 Hz at a time, or 0.1 Hz with Ctrl held.
- **Options**:
  - which input channel to listen to (both, left only, right only)
  - sharps or flats in note names
  - how close counts as in tune (1, 2, 3 or 5 cents; 2 by default)
- The **Input** bar under the buttons shows the level coming in. If it stays still while you play, sound is
  not reaching the track: check the arm button, the input selector and monitoring.
- For intonation, play the open string, then the same string at the 12th fret. Both should read the same
  number of cents.

## How it hears the note

- The input is cleaned up: no DC offset, nothing above 4 kHz. Then every second sample is kept (or every
  fourth at 88.2/96 kHz), which leaves 20 to 32 thousand samples a second.
- Every 1024 of those samples, the tuner compares the last 4096 with themselves shifted in time. The shift
  where they match best is the period. This is the McLeod pitch method, computed with an FFT. A later repeat
  of the period then makes the reading more precise.
- It then reads the first partial's own frequency, from how far its phase moves in half a window. A stiff
  string's upper partials run sharp. That pulls a period-based reading sharp, most on a bass, by up to a few
  cents. The first partial is the pitch you tune to. When the first partial is weak (a bass through a small
  speaker), the tuner measures the partials it can hear and works back to the first one.
- A new pluck starts the reading afresh, so moving from string to string is quick. A note that is still
  sounding can't jump an octave on the display.

## What was tested, and how

These tests were run without REAPER. A small stand-in ran the plugin's own script (the code in the file,
unchanged) on test sound, and drew its window to check the layout and the menus. Results:

- **Steady tones** from 31 Hz to 1319 Hz, at 44.1, 48 and 96 kHz: within 0.34 cents.
- **Plucked guitar and bass strings, made to behave like real ones.** The tests included stiff strings, a weak
  first partial, background noise and 60 Hz mains hum. After the first second, every reading was within
  0.24 cents, with no octave mistakes. Readings settle within 1 cent in 0.4 to 0.75 seconds.
- **String-to-string changes**: the right note shows within 0.04 to 0.21 s of the pluck.
- **Recordings of a real electric bass, electric guitar and acoustic guitar**: steady readings, no octave
  mistakes.

It has not yet been run inside REAPER itself. If anything looks wrong there (a message in the FX window, the
window not drawing, a reading that is off), please report what you see.

## Re-running the checks

The stand-in and the tests are in `check/`. They need Python 3 with numpy and Pillow, and the Liberation Sans
font for the drawings.

- `python3 check/run_jsfx.py all`: steady tones and plucked strings.
- `python3 check/seq_jsfx.py`: string-to-string changes.
- `TUNER_SAMPLES=<folder of 48 kHz mono float32 .f32 files named like bass-electric_E1.f32> python3 check/seq_jsfx.py rec`:
  real recordings.
- `python3 check/render.py`: draws the window in 15 states into `check/shots/` and prints the menus.
