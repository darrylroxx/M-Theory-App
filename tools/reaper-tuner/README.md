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
  example `-700 cents` with "sounds like D2". However far below the string you are, it says tune up. An
  octave above counts as the string itself (the harmonic at the 12th fret). Click **Auto** to go back.
- You don't have to stop the last string before you play the next one: the tuner takes out the one that is
  still ringing. The exception is a string an octave, a twelfth or two octaves above one that still rings
  (low E then the E an octave up, low E then B, A then high E, or Drop D's two D strings): stop the lower
  string first, or the lower note stays on the display.
- **Output: on / muted.** Muted silences the track while you tune. The tuner still hears everything.
- **A4 = 440.0 Hz.** Click for common reference pitches (415 to 446 Hz). Scroll the mouse wheel over the
  button to change it 1 Hz at a time, or 0.1 Hz with Ctrl or Shift held.
- **Options**:
  - which input channel to listen to (both, left only, right only)
  - note names: automatic (flats for the half-step-down tunings, sharps for the rest), sharps, or flats
  - how close counts as in tune (1 to 5 cents; 2 by default)
- The **Input** bar under the buttons shows the peak level coming in. If it stays still while you play,
  sound is not reaching the track: check the arm button, the input selector and monitoring. If it turns red
  and says "too loud", the input is near full scale: turn the gain down on your interface.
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
- It notices a new pluck when the sound gets much louder, or when the high partials come back (plucking a
  string that is still ringing hardly makes it louder, but the pick brings back the highs that had died away).
  Two strings ringing together beat, so their sound swells and dips. A swell that is no louder than the
  sound just before the dip doesn't count as a pluck.
  A different note shows at once. The same note plucked again keeps the reading it had until the new pluck
  gives a precise one, about a quarter of a second later, so the needle doesn't jump while you tune.
- When the next string is plucked while the last one still rings, the tuner takes the last note out with a
  comb filter: each sample minus the one a period of that note earlier. That removes every partial of the
  old note and leaves the new one. If what is left is a clear note, and a different one, that is what shows.
- The work for each reading is done in short steps spread over a few milliseconds, so no single audio
  block takes long, even at small buffer sizes.
- A note that is still sounding can't jump an octave on the display, even as it fades. A note above the range
  (over 1500 Hz) shows nothing, rather than the note an octave below it.

## What was tested, and how

These tests ran without REAPER, in two ways. The plugin's own script (the file, unchanged) ran in ysfx, an
open-source JSFX host that compiles the script with the same EEL2 compiler REAPER uses and draws with REAPER's
drawing code. It also ran in a small stand-in written for these tests. Both gave the same readings. Results:

- **Steady tones** from 31 Hz to 1319 Hz, at 44.1, 48 and 96 kHz: within 0.01 cents.
- **Plucked guitar and bass strings, made to behave like real ones.** The tests included stiff strings, a weak
  first partial, background noise and 60 Hz mains hum. After the first second, every reading was within
  0.24 cents, with no octave mistakes. A note shows about 0.2 s after the pluck. For the next 0.2 s it can
  be off by up to about 2 cents on a guitar, and up to 12 cents on a bass's low B. From then on (about 0.4 s after
  the pluck) it was within 0.12 cents.
- **String-to-string changes**: the right note shows 0.02 to 0.09 s after the pluck (0.22 s for the first
  note after silence).
- **Tuning a string**: stopping the string, turning the peg and plucking again, over and over. From 0.3 s
  after each pluck the reading was within 0.02 cents of the new pitch.
- **Plucking a string again while it still rings**: no octave mistakes. After a pluck at least as loud as the
  ringing, the reading stays within about 1.2 cents. A softer one can move it by up to 6 cents for about half
  a second.
- **Plucking the next string while the last one still rings** (not stopped), 20 changes across guitar and
  bass. With the new pluck as loud as the old string, or a bit softer, 17 of 20 showed the new note, 0.03 to
  0.16 s after the pluck. The 3 that didn't were the octave, twelfth and two-octave cases (see below). With
  the new pluck half as loud as the ringing string, 14 of 20 did. The other 3 that didn't were soft bass
  plucks under a louder ringing string. Playing every string in turn, none stopped, every string showed
  right and within 1 cent, except Drop D's high D over the low D.
- **Recordings of a real electric bass, electric guitar and acoustic guitar**: no octave mistakes, right to
  the end of each note. Late in the two bass recordings (7 s or more after the pluck, 30 dB down), the
  reading moves by up to 38 cents. The recordings' own partials move just as much there, so the tuner is
  following the string.
- **Odd input**: silence, noise, clipping, a DC offset, a sample-rate change in the middle, audio blocks of 32
  to 4096 samples, and a broken (NaN or infinite) sample. None of it showed a wrong note or stopped the tuner.
- **The window**, drawn by the engine at normal and double resolution, small and wide: every menu, button and
  the mouse wheel were checked, as well as the "too loud" warning.
- **Processor time**, in the engine on the test machine, at 64-sample audio blocks (1.33 ms of audio at
  48 kHz): 999 blocks in 1000 took under 0.3 ms, 0.024 ms on average.

Things it doesn't do:

- A string an octave, a twelfth or two octaves above one that still rings shows as the lower string. Every
  partial of the higher note is also a partial of the lower one, so the tuner can't tell it is there. Stop
  the lower string first.
- A soft pluck under a much louder string that still rings can stay on the louder one.
- Mains hum on its own reads as a note (60 Hz shows as B1, 49 cents flat).
- A chord shows nonsense. Play one string at a time.

It has not been run inside REAPER itself. If anything looks wrong there (a message in the FX window, the
window not drawing, a reading that is off), please report what you see.

## Re-running the checks

The tests are in `check/`. They need Python 3 with numpy and Pillow.

With the stand-in (no build needed; the drawings also need the Liberation Sans font):

- `python3 check/run_jsfx.py all`: steady tones and plucked strings.
- `python3 check/seq_jsfx.py`: string-to-string changes.
- `TUNER_SAMPLES=<folder of 48 kHz mono float32 .f32 files named like bass-electric_E1.f32> python3 check/seq_jsfx.py rec`:
  real recordings.
- `python3 check/render.py`: draws the window in 15 states into `check/shots/` and prints the menus.

In the real engine: build `check/engine/tunerhost.cpp` against ysfx (the steps are at the top of that file)
and set `TUNER_HOST` to the program. `run_jsfx.py` and `seq_jsfx.py` then use the engine too. After each
signal, the program also prints a `TIME` line: the processor time per audio block, in microseconds. Also:

- `python3 check/engine/edge.py`: odd input (silence, noise, clipping, a sample-rate change, block sizes, NaN).
- `python3 check/engine/plucks.py`: the first moments after a pluck, a tuning session, plucking a ringing
  string again, octave changes on one string, the next string plucked while the last one still rings, and a
  pass over every string with none stopped.
- `python3 check/engine/window.py`: draws the window into `check/shots/engine/` and checks the menus, buttons
  and wheel.
