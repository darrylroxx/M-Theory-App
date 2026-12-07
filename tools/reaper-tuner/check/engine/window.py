# The tuner's window, drawn by the real engine (ysfx draws with LICE, REAPER's own drawing code), with clicks,
# menus and the mouse wheel. Pictures go to check/shots/engine/.
import os, sys, math, subprocess
from PIL import Image
from common import HOST, JSFX, HERE
OUT = os.path.join(HERE, '..', 'shots', 'engine')
os.makedirs(OUT, exist_ok=True)
def hz(m, c=0.0, a4=440.0): return a4 * 2 ** ((m - 69 + c / 100) / 12)
def run(cmds):
    res = subprocess.run([HOST], input='\n'.join([f'load {JSFX}', 'srate 48000'] + cmds + ['quit']) + '\n',
                         capture_output=True, text=True, timeout=300)
    lines = res.stdout.splitlines()
    for l in lines:
        if l.startswith('LOG'): print('   ', l)
    return lines
def shot(name, cmds, w=720, h=430, scale=1, frames=4):
    p = os.path.join(OUT, name + '.ppm')
    lines = run(cmds + [f'gfx {w} {h} {scale} {frames} {p}'])
    png = p[:-4] + '.png'; Image.open(p).save(png); os.remove(p)
    return png, lines
def var(lines, name):
    for l in lines:
        if l.startswith(f'VAR {name} '): return float(l.split()[2])
shots = []
shots.append(shot('01-no-sound', ['feed off'])[0])
shots.append(shot('02-quiet', ['feed -80 0'])[0])
shots.append(shot('03-listening', ['feed -30 0'])[0])
shots.append(shot('04-chromatic-A2-sharp', [f'feed -30 {hz(45, 3.4)}'])[0])
shots.append(shot('05-guitar-E2-flat', ['slider 1 1', f'feed -30 {hz(40, -12)}'])[0])
shots.append(shot('06-guitar-E2-in-tune', ['slider 1 1', f'feed -30 {hz(40, 0.8)}'])[0])
shots.append(shot('07-bass5-B0-flat', ['slider 1 12', f'feed -30 {hz(23, -31)}'])[0])
shots.append(shot('08-guitar7-retina', ['slider 1 9', f'feed -30 {hz(59, 22)}'], 1440, 860, 2)[0])
shots.append(shot('09-small-window', ['slider 1 1', f'feed -30 {hz(45, -4)}'], 480, 290)[0])
shots.append(shot('10-wide-window', ['slider 1 1', 'slider 3 1', f'feed -30 {hz(64, -2.5)}'], 900, 430)[0])
# the tuning menu: click the button, answer item 13 (Bass > 5-string)
png, lines = shot('11-after-tuning-menu', ['slider 1 1', 'feed -30 0', 'mouse 100 28 1 0', 'menu 13', 'gfx 720 430 1 3 /dev/null', f'feed -30 {hz(28, 2)}', 'getvar slider1'])
print('tuning menu :', [l for l in lines if l.startswith('MENU')]); print('  slider1 after item 13:', var(lines, 'slider1'))
shots.append(png)
lines = run(['feed -30 0', 'mouse 390 28 1 0', 'menu 3', 'gfx 720 430 1 3 /dev/null', 'getvar slider2'])
print('A4 menu     :', [l for l in lines if l.startswith('MENU')]); print('  slider2 after item 3:', var(lines, 'slider2'))
lines = run(['feed -30 0', 'mouse 650 28 1 0', 'menu 10', 'gfx 720 430 1 3 /dev/null', 'getvar slider5'])
print('options menu:', [l for l in lines if l.startswith('MENU')]); print('  slider5 after item 10 (4 cents):', var(lines, 'slider5'))
lines = run(['slider 5 4', 'slider 6 2', 'feed -30 0', 'mouse 650 28 1 0', 'menu 4', 'gfx 720 430 1 3 /dev/null', 'getvar slider6',
             'mouse 650 28 1 0', 'menu 0', 'gfx 720 430 1 3 /dev/null'])
print('  with 4 cents and flats set, the menu:', [l for l in lines if l.startswith('MENU')][0])
print('  slider6 after item 4 (automatic):', var(lines, 'slider6'), '; then the menu:', [l for l in lines if l.startswith('MENU')][1])
# note names: automatic shows flats for the half-step-down tuning only, sharps elsewhere; sharps or flats when chosen
for tun, nm in ((3, 0), (1, 0), (3, 1), (1, 2)):
    lines = run([f'slider 1 {tun}', f'slider 6 {nm}', f'feed -30 {hz(39)}', 'gfx 720 430 1 2 /dev/null', 'getvar g_flats'])
    print(f'  tuning {tun}, note names {["automatic", "sharps", "flats"][nm]}: flats', var(lines, 'g_flats'))
lines = run(['feed -30 0', 'mouse 530 28 1 0', 'gfx 720 430 1 3 /dev/null', 'getvar slider3', 'getvar mute'])
print('output click: slider3', var(lines, 'slider3'), 'mute', var(lines, 'mute'))
# the wheel: one notch is 120 in REAPER; ysfx multiplies what it is given by 512
notch = 120 / 512
lines = run(['feed -30 0', f'mouse 390 28 0 {notch}', 'gfx 720 430 1 2 /dev/null', 'getvar slider2',
             f'mouse 390 28 0 {-3 * notch}', 'gfx 720 430 1 2 /dev/null', 'getvar slider2',
             f'mouse 390 28 0 {notch / 4}', 'gfx 720 430 1 2 /dev/null', 'getvar slider2',
             f'mouse 390 28 0 {notch / 4}', 'gfx 720 430 1 2 /dev/null', f'mouse 390 28 0 {notch / 2}', 'gfx 720 430 1 2 /dev/null', 'getvar slider2',
             f'mouse 100 28 0 {notch}', 'gfx 720 430 1 2 /dev/null', 'getvar slider2'])
print('wheel over A4: +1 notch, -3 notches, a quarter notch, then the rest of a notch, then a notch elsewhere:',
      [float(l.split()[2]) for l in lines if l.startswith('VAR slider2')])
# lock onto the A string (Standard: Auto, E2, A2, ... buttons along the bottom), then play D2 on it
png, lines = shot('12-locked-A-playing-D2', ['slider 1 1', f'feed -30 {hz(45, -3)}', 'gfx 720 430 1 2 /dev/null',
                  'mouse 268 388 1 0', 'gfx 720 430 1 2 /dev/null', 'getvar g_pin', 'mouse -100 -100 0 0', f'feed -30 {hz(38)}'], frames=20)
print('locked string:', var(lines, 'g_pin'))
shots.append(png)
# a locked string far out: below it is shown as it is (a slack string must say tune up), an octave or more above
# counts as the string (a harmonic at the 12th fret)
for c in (-1000, -1200, -300, 300, 1200, 1210):
    lines = run(['slider 1 1', f'feed -30 {hz(40)}', 'gfx 720 430 1 2 /dev/null', 'mouse 172 388 1 0', 'gfx 720 430 1 2 /dev/null',
                 'mouse -100 -100 0 0', f'feed -30 {hz(40, c)}', 'gfx 720 430 1 3 /dev/null', 'getvar g_pin', 'getvar g_c'])
    print(f'  locked on E2, playing {c:+d} cents: pin', var(lines, 'g_pin'), 'shows', round(var(lines, 'g_c'), 1), 'cents')
# the level bar: red, with a warning, when the input comes near full scale
shots.append(shot('14-too-loud', ['slider 1 1', f'feed -12 {hz(40, -3)} 0.97'])[0])
shots.append(shot('13-retina-small', ['slider 1 14', f'feed -30 {hz(48, 6)}'], 960, 580, 2)[0])
print('\n'.join(shots))
