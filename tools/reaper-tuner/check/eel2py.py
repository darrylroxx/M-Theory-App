# Runs a JSFX effect's own script in Python, to test it without REAPER: the script language (EEL2) is parsed
# with REAPER's grammar rules (operator levels from WDL's eel2.y) and turned into Python functions, one per
# section. The window is drawn with Pillow (Liberation Sans has Arial's measurements).
import math, re, sys
import numpy as np

CLOSE = 0.00001

# ---------------------------------------------------------------------------------------------------- lexer

TOK = re.compile(r'''
   (?P<ws>\s+|//[^\n]*|/\*.*?\*/)
 | (?P<num>0x[0-9a-fA-F]+|(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?|\$pi|\$e|\$phi)
 | (?P<chr>'(?:[^'\\]|\\.){1,4}')
 | (?P<str>"(?:[^"\\]|\\.)*")
 | (?P<sid>\#[A-Za-z_][A-Za-z0-9_.]*)
 | (?P<id>[A-Za-z_][A-Za-z0-9_.]*)
 | (?P<op>===|!==|==|!=|<=|>=|<<|>>|&&|\|\||\+=|-=|\*=|/=|%=|\^=|\|=|&=|~=|[-+*/%^&|~!<>=?:;,()\[\]])
''', re.S | re.X)


def lex(src):
    out, i = [], 0
    while i < len(src):
        m = TOK.match(src, i)
        if not m:
            raise SyntaxError(f'cannot read {src[i:i+30]!r} (line {src.count(chr(10), 0, i) + 1})')
        i = m.end()
        k = m.lastgroup
        if k == 'ws':
            continue
        out.append((k, m.group(k), src.count('\n', 0, m.start()) + 1))
    out.append(('eof', '', -1))
    return out


# --------------------------------------------------------------------------------------------------- parser
# nodes are tuples: ('num', v) ('str', text) ('sid', name) ('var', name) ('mem', base, idx) ('un', op, a)
# ('bin', op, a, b) ('if', c, a, b) ('seq', [..]) ('asg', op, target, value) ('call', name, [args], extra)
# ('fdef', name, params, locals)

class Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    def peek(self, k=0):
        return self.t[self.i + k]

    def take(self, val=None):
        tok = self.t[self.i]
        if val is not None and tok[1] != val:
            raise SyntaxError(f'expected {val!r}, found {tok[1]!r} on line {tok[2]}')
        self.i += 1
        return tok

    def at(self, val):
        return self.t[self.i][1] == val and self.t[self.i][0] in ('op',)

    def program(self):
        e = self.expression()
        if self.peek()[0] != 'eof':
            tok = self.peek()
            raise SyntaxError(f'unexpected {tok[1]!r} on line {tok[2]}')
        return e

    def expression(self):
        items = [self.if_else()]
        while self.at(';'):
            self.take()
            if self.peek()[0] == 'eof' or self.at(')') or self.at(','):
                break
            items.append(self.if_else())
        return items[0] if len(items) == 1 else ('seq', items)

    def if_else(self):
        c = self.land()
        if self.at('?'):
            self.take()
            a = None
            if not self.at(':'):
                a = self.if_else()
            b = None
            if self.at(':'):
                self.take()
                b = self.if_else()
            return ('if', c, a, b)
        return c

    def chain(self, sub, ops):
        a = sub()
        while self.peek()[0] == 'op' and self.peek()[1] in ops:
            op = self.take()[1]
            a = ('bin', op, a, sub())
        return a

    def land(self): return self.chain(self.cmp, ('&&', '||'))
    def cmp(self): return self.chain(self.andor, ('<', '>', '<=', '>=', '==', '===', '!=', '!=='))
    def andor(self): return self.chain(self.add, ('&', '|', '~'))
    def add(self): return self.chain(self.sub, ('+',))
    def sub(self): return self.chain(self.mul, ('-',))
    def mul(self): return self.chain(self.div, ('*',))
    def div(self): return self.chain(self.mod, ('/',))
    def mod(self): return self.chain(self.pow, ('%', '<<', '>>'))
    def pow(self): return self.chain(self.unary, ('^',))

    def unary(self):
        if self.peek()[0] == 'op' and self.peek()[1] in ('+', '-', '!'):
            op = self.take()[1]
            return ('un', op, self.unary())
        return self.assignment()

    def assignment(self):
        a = self.rvalue()
        if self.peek()[0] == 'op' and self.peek()[1] in ('=', '+=', '-=', '*=', '/=', '%=', '^=', '|=', '&=', '~='):
            if a[0] not in ('var', 'mem', 'sid'):
                raise SyntaxError(f'cannot assign to {a[0]} on line {self.peek()[2]}')
            op = self.take()[1]
            return ('asg', op, a, self.if_else())
        return a

    def rvalue(self):
        a = self.primary()
        while self.at('['):
            self.take()
            idx = None if self.at(']') else self.expression()
            self.take(']')
            a = ('mem', a, idx)
        return a

    def primary(self):
        k, v, line = self.peek()
        if k == 'num':
            self.take()
            if v == '$pi': return ('num', math.pi)
            if v == '$e': return ('num', math.e)
            if v == '$phi': return ('num', 1.618033988749894)
            return ('num', float(int(v, 16)) if v.startswith('0x') else float(v))
        if k == 'chr':
            self.take()
            n = 0
            for ch in bytes(v[1:-1], 'utf-8').decode('unicode_escape'):
                n = n * 256 + ord(ch)
            return ('num', float(n))
        if k == 'str':
            parts = []
            while self.peek()[0] == 'str':
                parts.append(bytes(self.take()[1][1:-1], 'utf-8').decode('unicode_escape'))
            return ('str', ''.join(parts))
        if k == 'sid':
            self.take()
            return ('sid', v[1:].lower())
        if k == 'id':
            self.take()
            name = v.lower()
            if name == 'function':
                return self.funcdef()
            if self.at('('):
                self.take()
                args = []
                if not self.at(')'):
                    args.append(self.expression())
                    while self.at(','):
                        self.take()
                        args.append(self.expression())
                self.take(')')
                extra = None
                if self.at('(') and name == 'while':
                    self.take()
                    extra = self.expression()
                    self.take(')')
                return ('call', name, args, extra)
            return ('var', name)
        if k == 'op' and v == '(':
            self.take()
            e = self.expression()
            self.take(')')
            return e
        raise SyntaxError(f'unexpected {v!r} on line {line}')

    def funcdef(self):
        name = self.take()[1].lower()
        self.take('(')
        params = []
        while not self.at(')'):
            params.append(self.take()[1].lower())
            if self.at(','):
                self.take()
        self.take(')')
        locs = []
        while self.peek()[0] == 'id' and self.peek()[1].lower() in ('local', 'global', 'instance'):
            kind = self.take()[1].lower()
            self.take('(')
            names = []
            while not self.at(')'):
                names.append(self.take()[1].lower())
                if self.at(','):
                    self.take()
            self.take(')')
            if kind == 'local':
                locs += names
            elif kind == 'instance':
                raise SyntaxError('instance() is not supported here')
        self.take('(')
        body = self.expression() if not self.at(')') else ('num', 0.0)
        self.take(')')
        return ('fdef', name, params, locs, body)


# ------------------------------------------------------------------------------------------- code generator

PURE_MATH = {
    'sin': 'math.sin', 'cos': 'math.cos', 'tan': 'math.tan', 'asin': 'math.asin', 'acos': 'math.acos',
    'atan': 'math.atan', 'atan2': 'math.atan2', 'sqrt': '_sqrt', 'exp': 'math.exp', 'log': '_log',
    'log10': '_log10', 'floor': '_floor', 'ceil': '_ceil', 'abs': 'abs', 'min': 'min', 'max': 'max',
    'sign': '_sign', 'pow': '_pow', 'sqr': '_sqr',
}
IMPURE = {
    'memset', 'memcpy', 'fft', 'ifft', 'strcpy', 'strcat', 'sprintf', 'strlen', 'gfx_set', 'gfx_rect',
    'gfx_line', 'gfx_triangle', 'gfx_circle', 'gfx_roundrect', 'gfx_drawstr', 'gfx_setfont', 'gfx_showmenu',
    'time_precise', 'sliderchange', 'slider_automate', 'gfx_measurestr', 'loop', 'while',
}


class Gen:
    def __init__(self, funcs, strings, local_names=()):
        self.funcs, self.strings = funcs, strings
        self.locals = set(local_names)
        self.lines, self.ind, self.ntmp = [], 1, 0
        self.assigned = set()

    def name(self, v):
        return 'L_' + v.replace('.', '__') if v in self.locals else 'v_' + v.replace('.', '__')

    def emit(self, s):
        self.lines.append('    ' * self.ind + s)

    def tmp(self):
        self.ntmp += 1
        return f'_t{self.ntmp}'

    def sid(self, node):
        if node[0] == 'str':
            return self.strings.literal(node[1])
        return self.strings.named(node[1])

    def pure(self, n):
        k = n[0]
        if k in ('num', 'str', 'sid', 'var'):
            return True
        if k == 'mem':
            return self.pure(n[1]) and (n[2] is None or self.pure(n[2]))
        if k == 'un':
            return self.pure(n[2])
        if k == 'bin':
            return self.pure(n[2]) and self.pure(n[3])
        if k == 'if':
            return all(x is None or self.pure(x) for x in n[1:])
        if k == 'call':
            return n[1] in PURE_MATH and all(self.pure(a) for a in n[2])
        return False

    def mat(self, e):
        t = self.tmp()
        self.emit(f'{t} = {e}')
        return t

    # a value, as a Python expression (emitting what has to happen first)
    def expr(self, n):
        k = n[0]
        if k == 'num':
            return repr(n[1])
        if k in ('str', 'sid'):
            return repr(float(self.sid(n)))
        if k == 'var':
            return self.name(n[1])
        if k == 'mem':
            return f'M[{self.index(n)}]'
        if k == 'un':
            if n[1] == '-':
                return f'(-{self.expr(n[2])})'
            if n[1] == '+':
                return self.expr(n[2])
            return f'(1.0 if not {self.cond(n[2])} else 0.0)'
        if k == 'bin':
            op = n[1]
            if op in ('<', '>', '<=', '>=', '==', '===', '!=', '!==', '&&', '||'):
                return f'(1.0 if {self.cond(n)} else 0.0)'
            a = self.expr(n[2])
            if not self.pure(n[3]) and not re.fullmatch(r'[-0-9.e]+', a):
                a = self.mat(a)
            b = self.expr(n[3])
            if op in '+-*':
                return f'({a} {op} {b})'
            if op == '/':
                return f'_div({a}, {b})'
            if op == '^':
                return f'_pow({a}, {b})'
            if op == '%':
                return f'_mod({a}, {b})'
            if op == '&':
                return f'float(int({a}) & int({b}))'
            if op == '|':
                return f'float(int({a}) | int({b}))'
            if op == '~':
                return f'float(int({a}) ^ int({b}))'
            if op == '<<':
                return f'float((int({a}) << int({b})) & 0xffffffff)'
            if op == '>>':
                return f'float(int({a}) >> int({b}))'
        if k == 'if':
            c, a, b = n[1], n[2], n[3]
            if (a is None or self.pure(a)) and (b is None or self.pure(b)) and self.pure(c):
                return f'({self.expr(a) if a else "0.0"} if {self.cond(c)} else {self.expr(b) if b else "0.0"})'
            t = self.tmp()
            self.emit(f'if {self.cond(c)}:')
            self.ind += 1
            self.emit(f'{t} = {self.expr(a) if a else "0.0"}')
            self.ind -= 1
            self.emit('else:')
            self.ind += 1
            self.emit(f'{t} = {self.expr(b) if b else "0.0"}')
            self.ind -= 1
            return t
        if k == 'seq':
            for x in n[1][:-1]:
                self.stmt(x)
            return self.expr(n[1][-1])
        if k == 'asg':
            return self.assign(n)
        if k == 'call':
            return self.call(n, want=True)
        if k == 'fdef':
            self.funcs.define(n)
            return '0.0'
        raise ValueError(n)

    def index(self, n):
        base = self.expr(n[1])
        if n[2] is None:
            return f'_i({base})'
        if not self.pure(n[2]) and not re.fullmatch(r'[-0-9.e]+', base):
            base = self.mat(base)
        return f'_i({base} + {self.expr(n[2])})'

    def target(self, t):
        if t[0] == 'var':
            nm = self.name(t[1])
            if not nm.startswith('L_'):
                self.assigned.add(nm)
            return nm
        if t[0] == 'mem':
            k = self.tmp()
            self.emit(f'{k} = {self.index(t)}')
            return f'M[{k}]'
        raise ValueError(t)

    def assign(self, n):
        op, t, v = n[1], n[2], n[3]
        if t[0] == 'sid':   # #str = "x"  is strcpy
            src = self.expr(v)
            self.emit(f'R.strcpy({float(self.sid(t))!r}, {src})')
            return repr(float(self.sid(t)))
        val = self.expr(v)
        dst = self.target(t)
        if op == '=':
            self.emit(f'{dst} = {val}')
        elif op in ('+=', '-=', '*='):
            self.emit(f'{dst} {op} {val}')
        elif op == '/=':
            self.emit(f'{dst} = _div({dst}, {val})')
        elif op == '^=':
            self.emit(f'{dst} = _pow({dst}, {val})')
        elif op == '%=':
            self.emit(f'{dst} = _mod({dst}, {val})')
        elif op == '|=':
            self.emit(f'{dst} = float(int({dst}) | int({val}))')
        elif op == '&=':
            self.emit(f'{dst} = float(int({dst}) & int({val}))')
        else:
            raise ValueError(op)
        return dst

    def call(self, n, want):
        name, args, extra = n[1], n[2], n[3]
        if name in PURE_MATH:
            vals = [self.expr(a) for a in args]
            return f'{PURE_MATH[name]}({", ".join(vals)})'
        if name == 'loop':
            cnt = self.expr(args[0])
            self.emit(f'for _ in range(max(0, int({cnt}))):')
            self.ind += 1
            self.emit('pass')
            self.stmt(args[1])
            self.ind -= 1
            return '0.0'
        if name == 'while':
            self.emit('while True:')
            self.ind += 1
            if extra is not None:
                self.emit(f'if not {self.cond(args[0])}: break')
                self.stmt(extra)
            else:
                self.emit(f'if not {self.cond(args[0])}: break')
            self.ind -= 1
            return '0.0'
        if name == 'gfx_measurestr':
            s = self.expr(args[0])
            w, h = self.tmp(), self.tmp()
            self.emit(f'{w}, {h} = R.measurestr({s})')
            self.emit(f'{self.target(args[1])} = {w}')
            self.emit(f'{self.target(args[2])} = {h}')
            return '1.0'
        if name in ('sliderchange', 'slider_automate'):
            self.emit(f'R.{name}()')
            return '0.0'
        if name in IMPURE:
            vals = [self.expr(a) for a in args]
            call = f'R.{name}({", ".join(vals)})'
        elif self.funcs.has(name):
            vals = []
            for a in args:
                e = self.expr(a)
                if not self.pure(a):
                    e = self.mat(e)
                vals.append(e)
            call = f'f_{name}({", ".join(vals)})'
        else:
            raise NameError(f'unknown function {name}()')
        if want:
            return self.mat(call)
        self.emit(call)
        return '0.0'

    # a condition, as a Python boolean
    def cond(self, n):
        if n[0] == 'bin':
            op = n[1]
            if op in ('&&', '||'):
                a = self.cond(n[2])
                if self.pure(n[3]):
                    return f'({a} {"and" if op == "&&" else "or"} {self.cond(n[3])})'
                t = self.tmp()
                self.emit(f'{t} = {a}')
                self.emit(f'if {"" if op == "&&" else "not "}{t}:')
                self.ind += 1
                self.emit(f'{t} = {self.cond(n[3])}')
                self.ind -= 1
                return t
            if op in ('<', '>', '<=', '>=', '==', '===', '!=', '!=='):
                a = self.expr(n[2])
                if not self.pure(n[3]) and not re.fullmatch(r'[-0-9.e]+', a):
                    a = self.mat(a)
                b = self.expr(n[3])
                if op == '==':
                    return f'(abs({a} - {b}) < 1e-05)'
                if op == '!=':
                    return f'(abs({a} - {b}) >= 1e-05)'
                if op == '===':
                    return f'({a} == {b})'
                if op == '!==':
                    return f'({a} != {b})'
                return f'({a} {op} {b})'
        if n[0] == 'un' and n[1] == '!':
            return f'(not {self.cond(n[2])})'
        return f'(abs({self.expr(n)}) > 1e-05)'

    def stmt(self, n):
        k = n[0]
        if k == 'seq':
            for x in n[1]:
                self.stmt(x)
        elif k == 'asg':
            self.assign(n)
        elif k == 'if':
            c, a, b = n[1], n[2], n[3]
            self.emit(f'if {self.cond(c)}:')
            self.ind += 1
            self.emit('pass')
            if a is not None:
                self.stmt(a)
            self.ind -= 1
            if b is not None:
                self.emit('else:')
                self.ind += 1
                self.emit('pass')
                self.stmt(b)
                self.ind -= 1
        elif k == 'call':
            if self.pure(n):
                return
            self.call(n, want=False)
        elif k == 'fdef':
            self.funcs.define(n)
        elif self.pure(n):
            return
        else:
            self.expr(n)


class Funcs:
    def __init__(self, strings):
        self.strings = strings
        self.defs = {}
        self.code = []

    def has(self, name):
        return name in self.defs

    def define(self, n):
        _, name, params, locs, body = n
        self.defs[name] = n
        g = Gen(self, self.strings, list(params) + list(locs))
        for l in locs:
            if l not in params:
                g.emit(f'L_{l} = 0.0')
        val = g.expr(body)
        g.emit(f'return {val}')
        head = f'def f_{name}({", ".join("L_" + p for p in params)}):'
        glob = f'    global {", ".join(sorted(g.assigned))}' if g.assigned else None
        self.code.append('\n'.join([head] + ([glob] if glob else []) + g.lines))


class Strings:
    def __init__(self):
        self.lits, self.names, self.vals = {}, {}, {}

    def literal(self, s):
        if s not in self.lits:
            i = 10000 + len(self.lits)
            self.lits[s] = i
            self.vals[i] = s
        return self.lits[s]

    def named(self, s):
        if s not in self.names:
            i = 90000 + len(self.names)
            self.names[s] = i
            self.vals[i] = ''
        return self.names[s]


# ------------------------------------------------------------------------------------------------ the effect

def split_jsfx(path):
    text = open(path, encoding='utf-8').read()
    head, secs, cur, gfx_size = [], {}, None, (400, 300)
    for line in text.split('\n'):
        m = re.match(r'@(\w+)(.*)', line)
        if m and not line.startswith('@ '):
            cur = m.group(1)
            secs[cur] = []
            if cur == 'gfx' and m.group(2).split():
                w, h = m.group(2).split()[:2]
                gfx_size = (int(w), int(h))
            continue
        (secs[cur] if cur else head).append(line)
    sliders = {}
    for line in head:
        m = re.match(r'slider(\d+):([-0-9.]+)<([^>]*)>(.*)', line)
        if m:
            sliders[int(m.group(1))] = (float(m.group(2)), m.group(3), m.group(4))
    return head, {k: '\n'.join(v) for k, v in secs.items()}, sliders, gfx_size


class Effect:
    def __init__(self, path, srate=48000.0, verbose=False):
        self.head, self.secs, self.sliders, self.gfx_size = split_jsfx(path)
        self.strings = Strings()
        self.funcs = Funcs(self.strings)
        code = []
        sec_code = {}
        for sec in ('init', 'slider', 'block', 'sample', 'gfx'):
            if sec not in self.secs:
                continue
            tree = Parser(lex(self.secs[sec])).program()
            g = Gen(self.funcs, self.strings)
            g.stmt(tree)
            body = g.lines or ['    pass']
            glob = [f'    global {", ".join(sorted(g.assigned))}'] if g.assigned else []
            sec_code[sec] = '\n'.join([f'def sec_{sec}():'] + glob + body)
        code = self.funcs.code + list(sec_code.values())
        self.source = '\n\n'.join(code)
        if verbose:
            print(self.source)
        self.R = Runtime(self)
        self.G = self.R.G
        self.G['v_srate'] = float(srate)
        for i, (v, _, _) in self.sliders.items():
            self.G[f'v_slider{i}'] = v
        for nm in set(re.findall(r'\bv_[a-z0-9_]+', self.source)):
            self.G.setdefault(nm, 0.0)   # the script's variables start at 0
        exec(compile(self.source, path, 'exec'), self.G)
        self.sections = {s: self.G.get(f'sec_{s}') for s in ('init', 'slider', 'block', 'sample', 'gfx')}

    def run(self, sec):
        f = self.sections.get(sec)
        if f:
            f()

    def __getitem__(self, name):
        return self.G['v_' + name.lower()]

    def __setitem__(self, name, v):
        self.G['v_' + name.lower()] = float(v)

    def process(self, left, right=None, block=512):
        """Feed samples through @block/@sample. Calls self.on_sample(i) hooks if set."""
        G = self.G
        right = left if right is None else right
        sample = self.sections['sample']
        blk = self.sections['block']
        n = len(left)
        outl = np.empty(n)
        outr = np.empty(n)
        for s in range(0, n, block):
            G['v_samplesblock'] = float(min(block, n - s))
            if blk:
                blk()
            for i in range(s, min(n, s + block)):
                G['v_spl0'] = float(left[i])
                G['v_spl1'] = float(right[i])
                sample()
                outl[i] = G['v_spl0']
                outr[i] = G['v_spl1']
            if self.after_block:
                self.after_block(min(n, s + block))
        return outl, outr

    after_block = None


# -------------------------------------------------------------------------------------------------- runtime

def _floor(x): return float(math.floor(x))
def _ceil(x): return float(math.ceil(x))
def _sign(x): return 1.0 if x > 0 else -1.0 if x < 0 else 0.0
def _sqr(x): return x * x
def _sqrt(x):
    if x < 0:
        raise ValueError('sqrt of a negative number')
    return math.sqrt(x)
def _log(x):
    if x <= 0:
        raise ValueError(f'log of {x}')
    return math.log(x)
def _log10(x):
    if x <= 0:
        raise ValueError(f'log10 of {x}')
    return math.log10(x)
def _pow(a, b): return float(a ** b) if not (a < 0 and b != int(b)) else float('nan')
def _div(a, b):
    if b == 0:
        raise ZeroDivisionError('division by zero in the script')
    return a / b
def _mod(a, b):
    b = int(abs(b))
    return float(int(abs(a)) % b) if b else 0.0
def _i(x):
    i = int(x + CLOSE)
    if i < 0:
        raise IndexError(f'memory index {x}')
    return i


FONT_R = '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf'
FONT_B = '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf'
ARIAL_CELL = (1854 + 434) / 2048   # Arial's cell height per em (what Windows' CreateFont sizes by)


class Runtime:
    def __init__(self, fx):
        self.fx = fx
        self.S = fx.strings.vals
        self.M = [0.0] * 200000
        self.G = {'math': math, 'M': self.M, 'R': self, '_i': _i, '_floor': _floor, '_ceil': _ceil,
                  '_sign': _sign, '_sqr': _sqr, '_pow': _pow, '_div': _div, '_mod': _mod, '_sqrt': _sqrt,
                  '_log': _log, '_log10': _log10, '__builtins__': __builtins__}
        self.clock = 0.0
        self.menu_answers = []
        self.menus = []
        self.automated = 0
        self.img = None
        self.fonts = {}
        self.cur_font = 0
        self.font_cache = {}

    # -- strings
    def s(self, h):
        h = int(h + CLOSE)
        if h not in self.S:
            raise KeyError(f'not a string: {h}')
        return self.S[h]

    def strcpy(self, d, s):
        self.S[int(d)] = self.s(s)
        return d

    def strcat(self, d, s):
        self.S[int(d)] = self.s(d) + self.s(s)
        return d

    def strlen(self, s):
        return float(len(self.s(s)))

    def sprintf(self, d, fmt, *args):
        f = self.s(fmt)
        out, ai = [], 0
        for m in re.finditer(r'%%|%[-+ #0]*\d*(?:\.\d+)?[dfsxXcegiu]|[^%]+', f):
            t = m.group(0)
            if t == '%%':
                out.append('%')
            elif t.startswith('%'):
                v = args[ai]
                ai += 1
                if t[-1] == 's':
                    out.append(self.s(v))
                elif t[-1] in 'dxXiuc':
                    out.append((t[:-1] + ('d' if t[-1] in 'iu' else t[-1])) % int(v))
                else:
                    out.append(t % v)
            else:
                out.append(t)
        self.S[int(d)] = ''.join(out)
        return d

    # -- memory
    def memset(self, d, v, n):
        d, n = _i(d), int(n)
        if n > 0:
            self.M[d:d + n] = [float(v)] * n
        return 0.0

    def memcpy(self, d, s, n):
        d, s, n = _i(d), _i(s), int(n)
        self.M[d:d + n] = self.M[s:s + n]
        return 0.0

    def fft(self, b, n):
        b, n = _i(b), int(n)
        assert n in (16, 32, 64, 128, 256, 512, 1024, 2048, 4096, 8192, 16384, 32768), n
        assert b // 65536 == (b + 2 * n - 1) // 65536, 'an FFT buffer crosses a 65536 boundary'
        a = np.array(self.M[b:b + 2 * n])
        X = np.fft.fft(a[0::2] + 1j * a[1::2])
        out = np.empty(2 * n)
        out[0::2], out[1::2] = X.real, X.imag
        self.M[b:b + 2 * n] = out.tolist()
        return 0.0

    def ifft(self, b, n):
        # (the script's own FFT leaves its output in a shuffled order that its inverse undoes; here both are
        # in plain order, which gives the same result for anything done to each bin on its own)
        b, n = _i(b), int(n)
        assert b // 65536 == (b + 2 * n - 1) // 65536, 'an FFT buffer crosses a 65536 boundary'
        a = np.array(self.M[b:b + 2 * n])
        x = np.fft.ifft(a[0::2] + 1j * a[1::2]) * n
        out = np.empty(2 * n)
        out[0::2], out[1::2] = x.real, x.imag
        self.M[b:b + 2 * n] = out.tolist()
        return 0.0

    # -- host
    def time_precise(self):
        return self.clock

    def sliderchange(self):
        self.automated += 1

    def slider_automate(self):
        self.automated += 1

    # -- graphics
    def begin_frame(self, w, h, retina=1.0):
        from PIL import Image
        self.img = Image.new('RGB', (w, h), (0, 0, 0))
        G = self.G
        G['v_gfx_w'], G['v_gfx_h'] = float(w), float(h)
        G['v_gfx_ext_retina'] = retina
        for k in ('gfx_x', 'gfx_y'):
            G['v_' + k] = 0.0
        G.setdefault('v_gfx_a', 1.0)
        for k in ('gfx_r', 'gfx_g', 'gfx_b'):
            G.setdefault('v_' + k, 1.0)

    def color(self):
        G = self.G
        c = tuple(max(0, min(255, int(G.get('v_gfx_' + k, 1.0) * 255 + 0.5))) for k in 'rgb')
        return c, max(0.0, min(1.0, G.get('v_gfx_a', 1.0)))

    def paint(self, draw_fn):
        from PIL import Image, ImageDraw
        c, a = self.color()
        if a >= 0.999:
            draw_fn(ImageDraw.Draw(self.img), c)
        else:
            over = Image.new('RGBA', self.img.size, (0, 0, 0, 0))
            draw_fn(ImageDraw.Draw(over), c + (int(a * 255 + 0.5),))
            base = self.img.convert('RGBA')
            base.alpha_composite(over)
            self.img = base.convert('RGB')

    def gfx_set(self, r, g=None, b=None, a=1.0, *rest):
        G = self.G
        G['v_gfx_r'] = r
        G['v_gfx_g'] = r if g is None else g
        G['v_gfx_b'] = r if b is None else b
        G['v_gfx_a'] = a
        return 0.0

    def gfx_rect(self, x, y, w, h, filled=1.0):
        x, y, w, h = int(x), int(y), int(w), int(h)
        if w <= 0 or h <= 0:
            return 0.0
        if abs(filled) > CLOSE:
            self.paint(lambda d, c: d.rectangle([x, y, x + w - 1, y + h - 1], fill=c))
        else:
            self.paint(lambda d, c: d.rectangle([x, y, x + w - 1, y + h - 1], outline=c))
        return 0.0

    def gfx_line(self, x1, y1, x2, y2, aa=1.0):
        self.paint(lambda d, c: d.line([int(x1), int(y1), int(x2), int(y2)], fill=c))
        return 0.0

    def gfx_triangle(self, *p):
        pts = [(int(p[i]), int(p[i + 1])) for i in range(0, len(p) - 1, 2)]
        self.paint(lambda d, c: d.polygon(pts, fill=c))
        return 0.0

    def gfx_circle(self, x, y, r, fill=0.0, aa=1.0):
        box = [x - r, y - r, x + r, y + r]
        if fill:
            self.paint(lambda d, c: d.ellipse(box, fill=c))
        else:
            self.paint(lambda d, c: d.ellipse(box, outline=c))
        return 0.0

    def gfx_setfont(self, idx, face=None, sz=None, flags=0.0):
        idx = int(idx)
        self.cur_font = idx
        if face is not None:
            fc = self.s(face)
            if fc.lower() != 'arial':
                raise ValueError(f'font {fc} is not set up here')
            self.fonts[idx] = (int(sz), int(flags) == ord('b'))
        if idx in self.fonts:
            self.G['v_gfx_texth'] = float(self.fonts[idx][0])
        return float(idx)

    def pil_font(self):
        from PIL import ImageFont
        sz, bold = self.fonts.get(self.cur_font, (13, False))
        key = (sz, bold)
        if key not in self.font_cache:
            self.font_cache[key] = ImageFont.truetype(FONT_B if bold else FONT_R, max(1, round(sz / ARIAL_CELL)))
        return self.font_cache[key], sz

    def measurestr(self, s):
        f, sz = self.pil_font()
        return float(f.getlength(self.s(s))), float(sz)

    def gfx_drawstr(self, s, flags=None, right=None, bottom=None):
        from PIL import Image, ImageDraw
        G = self.G
        text = self.s(s)
        f, sz = self.pil_font()
        w = f.getlength(text)
        x0, y0 = int(math.floor(G['v_gfx_x'])), int(math.floor(G['v_gfx_y']))
        x, y = x0, y0
        clip = None
        if flags is not None:
            fl = int(flags)
            r, b = int(right), int(bottom)
            if fl & 2:
                x += (r - x0) - int(math.floor(w))
            elif fl & 1:
                x += (r - x0) // 2 - int(math.floor(w * .5))
            if fl & 8:
                y += (b - y0) - sz
            elif fl & 4:
                y += (b - y0) // 2 - int(math.floor(sz * .5))
            if not fl & 256:
                clip = (x0, y0, r, b)
                if x < x0 or x + w > r + 1 or y < y0 - 1 or y + sz > b + 2:
                    self.clipped.append((text, (x0, y0, r, b), (x, y, round(w), sz)))
        c, a = self.color()
        layer = Image.new('RGBA', self.img.size, (0, 0, 0, 0))
        ImageDraw.Draw(layer).text((x, y), text, font=f, fill=c + (int(a * 255 + .5),), anchor='la')
        if clip:
            mask = Image.new('L', self.img.size, 0)
            ImageDraw.Draw(mask).rectangle([clip[0], clip[1], clip[2] - 1, clip[3] - 1], fill=255)
            alpha = layer.getchannel('A')
            from PIL import ImageChops
            layer.putalpha(ImageChops.multiply(alpha, mask))
        base = self.img.convert('RGBA')
        base.alpha_composite(layer)
        self.img = base.convert('RGB')
        self.texts.append((text, x, y, round(w), sz))
        G['v_gfx_x'] = x + w
        return 0.0

    clipped = []
    texts = []

    def gfx_showmenu(self, s):
        text = self.s(s)
        self.menus.append((text, menu_items(text)))
        return float(self.menu_answers.pop(0)) if self.menu_answers else 0.0

    def gfx_roundrect(self, *a):
        return 0.0


def menu_items(s):
    """The menu as REAPER builds it (WDL PopulateMenuFromStr): [(id, label, checked, grayed, depth)]."""
    items, ident = [], [1]

    def populate(p, depth):
        while True:
            if p is None:
                return None
            sep = p.find('|')
            if sep < 0 and not p:
                return p
            seg, p = (p[:sep], p[sep + 1:]) if sep >= 0 else (p, None)
            q, sub, done, checked, grayed = seg, False, False, False, False
            while q and q[0] in '>#!<':
                if q[0] == '>' and not sub:
                    sub = True
                    label_q = None
                if q[0] == '#':
                    grayed = True
                if q[0] == '!':
                    checked = True
                if q[0] == '<':
                    done = True
                q = q[1:]
            if sub:
                items.append((None, q, False, False, depth))
                p = populate(p or '', depth + 1)
            elif q:
                items.append((ident[0], q, checked, grayed, depth))
                ident[0] += 1
            elif not done:
                items.append((None, '----', False, False, depth))
            if done:
                return p
            if p is None:
                return None
    populate(s, 0)
    return items
