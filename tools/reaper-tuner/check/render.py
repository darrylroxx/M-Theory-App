# Draws the tuner's window in different states (from the effect's own @gfx code) and checks its menus.
import sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import eel2py

JSFX = os.path.join(HERE, '..', 'M-Theory Tuner.jsfx')
OUT = os.environ.get('TUNER_SHOTS', os.path.join(HERE, 'shots'))
os.makedirs(OUT, exist_ok=True)


def make(sliders=None):
    fx = eel2py.Effect(JSFX, srate=48000)
    for k, v in (sliders or {}).items():
        fx[k] = v
    fx.run('init')
    fx.run('slider')
    fx['mouse_x'] = -100
    fx['mouse_y'] = -100
    fx['mouse_cap'] = 0
    fx['mouse_wheel'] = 0
    return fx


def frame(fx, w=720, h=430, sound=True, hop_db=-30.0, disp=0.0, mouse=None, steps=3):
    """Draw a few frames as if audio were arriving (or not), and return the last image."""
    R = fx.R
    for i in range(steps):
        R.clock += 1 / 30
        if sound:
            fx['ana_count'] = fx['ana_count'] + 1
            fx['hop_db'] = hop_db
            fx['hop_pk'] = 10 ** ((hop_db + 10) / 20)
            fx['disp'] = disp
        R.begin_frame(w, h)
        R.clipped, R.texts = [], []
        if mouse and i == steps - 1:
            fx['mouse_x'], fx['mouse_y'] = mouse
            fx['mouse_cap'] = 1
        fx.run('gfx')
        fx['mouse_cap'] = 0
    return R.img


def hz(m, cents=0.0, a4=440.0):
    return a4 * 2 ** ((m - 69 + cents / 100) / 12)


def save(img, name):
    p = os.path.join(OUT, name + '.png')
    img.save(p)
    return p


def main():
    shots = []
    fx = make()
    R = fx.R
    shots.append(save(frame(fx, sound=False), '01-no-sound'))
    report(fx, '01')
    fx = make()
    shots.append(save(frame(fx, hop_db=-80), '02-quiet'))
    fx = make()
    shots.append(save(frame(fx, hop_db=-30, disp=0), '03-listening'))
    fx = make()
    shots.append(save(frame(fx, disp=hz(45, 3.4)), '04-chromatic-A2-sharp'))
    report(fx, '04')
    fx = make({'slider1': 1})
    shots.append(save(frame(fx, disp=hz(40, -12.0)), '05-guitar-E2-flat'))
    report(fx, '05')
    fx = make({'slider1': 1})
    shots.append(save(frame(fx, disp=hz(40, 0.8)), '06-guitar-E2-in-tune'))
    fx = make({'slider1': 12})
    shots.append(save(frame(fx, disp=hz(23, -31.0)), '07-bass5-B0-flat'))
    fx = make({'slider1': 1})
    shots.append(save(frame(fx, disp=hz(38, 0)), '08-guitar-string-at-D2'))
    report(fx, '08')
    fx = make({'slider1': 9})
    shots.append(save(frame(fx, disp=hz(59, 22)), '09-guitar7-B3-sharp'))
    fx = make({'slider1': 3, 'slider3': 1})
    shots.append(save(frame(fx, disp=hz(39, 1.5)), '10-halfstep-Eb2-muted'))
    fx = make({'slider1': 1})
    shots.append(save(frame(fx, w=480, h=290, disp=hz(45, -4)), '11-small-window'))
    fx = make({'slider1': 14})
    shots.append(save(frame(fx, w=1440, h=860, disp=hz(48, 6)), '12-large-window'))
    fx = make({'slider1': 1})
    shots.append(save(frame(fx, w=900, h=430, disp=hz(64, -2.5)), '13-wide-window'))

    # menus: click the tuning button and pick "Bass > 5-string"
    fx = make({'slider1': 1})
    R = fx.R
    R.menu_answers = [13]
    frame(fx, disp=0, mouse=(100, 28))
    text, items = R.menus[-1]
    print('tuning menu:')
    for it in items:
        print('   ' * it[4], it[0], it[1], '(checked)' if it[2] else '', '(grayed)' if it[3] else '')
    print('slider1 after picking item 13:', fx['slider1'], 'automated', R.automated)
    img = frame(fx, disp=hz(28, 2.0))
    shots.append(save(img, '14-after-menu-bass5'))

    # A4 menu: pick 432
    fx = make()
    R = fx.R
    R.menu_answers = [3]
    frame(fx, disp=0, mouse=(390, 28))
    text, items = R.menus[-1]
    print('A4 menu:', [(i[0], i[1], i[2], i[3]) for i in items])
    print('A4 after picking item 3:', fx['slider2'])
    # options menu: in tune within 3 cents
    fx = make()
    R = fx.R
    R.menu_answers = [10]
    frame(fx, disp=0, mouse=(650, 28))
    text, items = R.menus[-1]
    print('options menu:', [(i[0], i[1], i[2], i[4]) for i in items])
    print('in-tune window after item 10:', fx['slider5'])
    # output button toggles mute
    fx = make()
    frame(fx, disp=0, mouse=(530, 28))
    print('output after click:', fx['slider3'], 'mute', fx['mute'])
    # wheel over A4
    fx = make()
    fx['mouse_x'], fx['mouse_y'] = 390, 28
    fx['mouse_wheel'] = 120
    fx.R.clock += 1
    fx.R.begin_frame(720, 430)
    fx.run('gfx')
    print('A4 after one wheel notch up:', fx['slider2'])
    # string buttons: lock onto the A string, then play D2 on it
    fx = make({'slider1': 1})
    img = frame(fx, disp=hz(45, -3))
    # find the A2 button from the drawn text
    pos = [(t, x, y, w, h) for (t, x, y, w, h) in fx.R.texts if t == 'A2']
    bx, by = pos[0][1] + pos[0][3] / 2, pos[0][2] + pos[0][4] / 2
    frame(fx, disp=hz(45, -3), mouse=(bx, by))
    print('locked string:', fx['g_pin'])
    img = frame(fx, disp=hz(38, 0), steps=30)
    shots.append(save(img, '15-locked-A-string-playing-D2'))
    report(fx, '15')
    print('\n'.join(shots))


def report(fx, tag):
    for c in fx.R.clipped:
        print(f'{tag}: text does not fit its box: {c}')


if __name__ == '__main__':
    main()
