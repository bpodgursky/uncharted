#!/usr/bin/env python3
"""Builds star_catalog.json from the source lists in data/sources and the HYG
database in src/main/resources.  Needs only the Python standard library.

    python3 data/build_catalog.py

Objects within 20 parsecs come from the Kirkpatrick et al. 2024 census; those
from there to 75 light years come from the Fifth Catalogue of Nearby Stars.  HYG adds
familiar names, visual magnitudes and colors.  See data/README.md.
"""
import collections, csv, gzip, io, json, math, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'sources')
RES = os.path.join(HERE, '../src/main/resources/com/bpodgursky/uncharted/datasets')
WWW = os.path.join(HERE, '../src/main/www/com/bpodgursky/uncharted/www')

MAX_LYS = 75.0
NEARBY_LYS = .65
LY_PER_PC = 3.26156
LY_PER_AU = 1.58125e-5
RSUN_LY = 7.3532e-8
JUP_RADIUS_LY = 7.3896527e-9
JUP_MASS_KG = 1.898e27
CENSUS_PLX = 50.0  # the 20pc census is complete inside this parallax (mas)

GREEK = dict(zip('Alp Bet Gam Del Eps Zet Eta The Iot Kap Lam Mu Nu Xi Omi Pi Rho Sig Tau Ups Phi Chi Psi Ome'.split(),
                 'alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau upsilon phi chi psi omega'.split()))
# Well known names the source lists don't carry.
NICKNAMES = {'WISE J104915.57-531906.1': 'Luhman 16'}
# Systems whose distance is taken from this member, not the smallest quoted error.
# Sirius B is measured through the glare of Sirius A.
DISTANCE_FROM = {'Sirius'}


def rows(name, folder=SRC):
    with gzip.open(os.path.join(folder, name), 'rt', encoding='utf-8') as f:
        return list(csv.DictReader(io.StringIO(f.read())))


def num(s):
    try:
        v = float(s)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def val(q, unit, source='SUPPLIED'):
    return {'source': source, 'value': {'unit': unit, 'quantity': q}}


def sexagesimal(s):
    m = re.match(r'\s*([+-]?)(\d+)\s+(\d+)\s*([\d.]*)', s)
    if not m:
        return None
    v = int(m[2]) + int(m[3]) / 60 + (float(m[4]) if m[4] else 0) / 3600
    return -v if m[1] == '-' else v


def separation(a, b):
    """Angle between two (ra, dec) positions in degrees."""
    dra = (a[0] - b[0] + 180) % 360 - 180
    return math.hypot(dra * math.cos(math.radians((a[1] + b[1]) / 2)), a[1] - b[1])


# ---- typical dwarf properties by type (Mamajek)

DWARFS = [{k: (v if k == 'SpT' else num(v.rstrip(':'))) for k, v in r.items()} for r in rows('mamajek-dwarfs.csv.gz')]


def interpolate(x, xcol, ycol):
    pts = sorted((r[xcol], r[ycol]) for r in DWARFS if r[xcol] is not None and r[ycol] is not None)
    if x <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x <= x1:
            return y1 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]


def class_code(s):
    m = re.search(r'(?:^|[^A-Za-z])(?:sd|esd|usd|d)?([OBAFGKMLTY])\s?(\d(?:\.\d)?)?', s)
    return ('OBAFGKMLTY'.index(m[1]) * 10 + float(m[2] or 5), m[1]) if m else None


CODES = [(class_code(r['SpT'])[0], r['Teff']) for r in DWARFS if r['Teff']]


def temp_for_class(code):
    return min(CODES, key=lambda c: abs(c[0] - code))[1]


def class_for_temp(t):
    return min((r for r in DWARFS if r['Teff']), key=lambda r: abs(r['Teff'] - t))['SpT']


WD_COLOR = [(-.6, 40000), (-.4, 25000), (-.2, 15500), (0, 10800), (.2, 8800), (.5, 7000), (.8, 5900), (1.1, 5100), (1.4, 4500), (1.7, 4000)]


def white_dwarf_temp(color):
    if color <= WD_COLOR[0][0]:
        return WD_COLOR[0][1]
    for (x0, y0), (x1, y1) in zip(WD_COLOR, WD_COLOR[1:]):
        if color <= x1:
            return y0 + (y1 - y0) * (color - x0) / (x1 - x0)
    return WD_COLOR[-1][1]


# ---- HYG: names, visual magnitudes, colors

GENITIVE = {}
with gzip.open(os.path.join(RES, 'constellations.txt.gz'), 'rt') as f:
    for line in f:
        p = line.rstrip('\n').split('\t')
        if len(p) >= 3:
            GENITIVE[p[0]] = p[2]
with gzip.open(os.path.join(RES, 'hyg_wikipedia_links.txt.gz'), 'rt') as f:
    WIKI = dict(l.rstrip('\n').split('\t')[:2] for l in f if '\t' in l)


def gliese(s):
    """'GJ 244 A', 'Gl 244A' -> ('244', 'A')"""
    m = re.match(r'\s*(?:GJ|Gl|NN|Wo|Gliese)?\s*(\d+(?:\.\d+)?)\s*([A-Z]*)', s or '')
    return (m[1], m[2]) if m else None


HYG_HIP, HYG_GL = {}, {}
for r in rows('hygdata_v3.csv.gz', RES):
    if r['hip'] not in ('', '0'):
        HYG_HIP.setdefault(r['hip'], r)
    if gliese(r['gl']):
        HYG_GL.setdefault(gliese(r['gl']), r)


def bayer_name(h):
    g = GREEK.get((h['bayer'] or '').split('-')[0])
    if h['con'] not in GENITIVE or not (g or h['flam']):
        return None
    return ' '.join(x for x in (h['flam'], g, GENITIVE[h['con']]) if x)


# ---- one simple form for every source

Obj = collections.namedtuple('Obj', 'source key label letter system pos plx plx_err spt teff g bprp grp j k hip gj hd gaia common hyg wd_hint')
objects = []
gaia_of = lambda s: (re.findall(r'\d{15,}', s) or [''])[0]
hip_of = lambda s: (re.findall(r'\d+', s) or [''])[0]


def common_name(s):
    """'Procyon (A)' -> ('Procyon', 'A')"""
    for n in s.split(','):
        n = n.replace('NAME ', '').strip()
        m = re.match(r"^([^()\d]+?)\s*(?:\(([A-Z][a-z]?)\??\))?$", n)
        if m:
            return m[1][0].upper() + m[1][1:], m[2] or ''
    return None


# Rows form trees (1674 -> 1674.1 -> 1674.1.1).  Draw the individual stars.
census = rows('census-20pc.csv.gz')
by_syst = {r['Syst']: r for r in census}
parents = {s.rsplit('.', 1)[0] for s in by_syst if '.' in s}


def ancestors(s):
    while s:
        if s in by_syst:
            yield by_syst[s]
        s = s.rsplit('.', 1)[0] if '.' in s else ''


def census_pos(r, siblings):
    p = (num(r['RAPdeg']), num(r['DEPdeg']))
    if None not in p and not any(o is not r and (num(o['RAPdeg']), num(o['DEPdeg'])) == p for o in siblings):
        return p
    ra, dec = sexagesimal(r['RAJ2000']), sexagesimal(r['DEJ2000'])
    return (ra * 15, dec) if ra is not None and dec is not None else (p if None not in p else None)


leaves = collections.defaultdict(list)
for r in census:
    if r['Syst'] not in parents and r['Name'] != 'Sun':
        leaves[r['Syst'].split('.')[0]].append(r)

census_gaia, census_positions, merged, no_distance = set(), [], 0, []
for r in census:
    if r['RAPdeg'] and r['DEPdeg']:
        census_positions.append((float(r['RAPdeg']), float(r['DEPdeg'])))
    elif sexagesimal(r['RAJ2000']) is not None:
        census_positions.append((sexagesimal(r['RAJ2000']) * 15, sexagesimal(r['DEJ2000'])))
    if gaia_of(r['Gaia']):
        census_gaia.add(gaia_of(r['Gaia']))

for system, stars in leaves.items():
    # Members too close together to have separate positions are drawn as one.
    groups = []
    for r in stars:
        pos = census_pos(r, stars)
        g = next((g for g in groups if g[0] and pos and separation(g[0], pos) < .05 / 3600), None)
        if g:
            g[1].append(r)
        else:
            groups.append((pos, [r]))
    for pos, members in groups:
        r = members[0]
        top = r
        if len(members) > 1:
            merged += len(members) - 1
            shared = set.intersection(*({a['Syst'] for a in ancestors(m['Syst'])} for m in members))
            top = by_syst[max(shared, key=len)]
        line = list(ancestors(top['Syst']))
        plx = next((num(a['Plx']) for a in [r] + line if num(a['Plx'])), None)
        if not pos or not plx or plx <= 0:
            no_distance.append(top['Name'].strip('- '))
            continue
        label = top['Name'].strip('- ')
        m = re.search(r'\s([A-Z][a-z]?)$', label)
        letter = m[1] if m and len(line) > 1 else ''
        first = letter in ('', 'A', 'Aa')
        common = None
        for a in line:
            c = common_name(a['OName'])
            if c and (a is top or not c[1] or c[1] == letter):
                common = c[0] if a is top or first else None
                break
        up = [a for a in line if a is top or first]
        pick = lambda col: next((a[col] for a in [r] + up if a[col]), '')
        gj, hip = pick('GJ'), hip_of(pick('HIP'))
        hyg = None
        if gliese(gj):
            n, l = gliese(gj)
            hyg = HYG_GL.get((n, letter or l)) or (HYG_GL.get((n, '')) if first else None)
        hyg = hyg or HYG_HIP.get(hip)
        spts = [m['SpTOpt'] or m['SpTNIR'] for m in members]
        if members[0]['Teff'] and members[0]['SpTNIR']:
            spts = [m['SpTNIR'] or m['SpTOpt'] for m in members]
        if not any(spts):
            spts = [top['SpTOpt'] or top['SpTNIR']]
        phot = r if r['Gmag'] or r['Jmag'] or r['JMKO'] or r['Ksmag'] else top
        g, bp, rp = num(phot['Gmag']), num(phot['BPmag']), num(phot['RPmag'])
        objects.append(Obj('census', r['Syst'], label, letter, 'c' + system, pos, plx, num(r['e_Plx']) or num(top['e_Plx']) or 0,
                           ' + '.join(s for s in spts if s), num(r['Teff']), g,
                           bp - rp if bp and rp else None, g - rp if g and rp else None,
                           num(phot['Jmag']) or num(phot['JMKO']), num(phot['Ksmag']), hip, gj, pick('HD'), gaia_of(pick('Gaia')),
                           common, hyg, bool(re.match(r'D[ABCOQZX]', spts[0] or ''))))

# ---- Fifth Catalogue of Nearby Stars, from 20 parsecs out

grid = collections.defaultdict(list)
for p in census_positions:
    grid[int(p[1])].append(p)


def in_census(pos, within):
    return any(separation(pos, p) < within for d in (-1, 0, 1) for p in grid[int(pos[1]) + d])


dwarfs = [(num(r['raj2000']), num(r['dej2000']), r) for r in rows('browndwarfs.csv.gz') if num(r['raj2000']) is not None]
left_out = []
for r in rows('cns5-25pc.csv.gz'):
    pos, plx = (float(r['ra']), float(r['dec'])), float(r['parallax'])
    if r['gaia_dr3_id'] in census_gaia or in_census(pos, 60 / 3600):
        continue
    # Well measured stars right at the 20pc edge fell outside the census; keep them.
    # Anything deeper inside that the census omits was rejected by its authors.
    if plx >= CENSUS_PLX and not (plx < 52 and (num(r['parallax_error']) or 9) < .02 * plx):
        left_out.append((r['cns5_id'], plx, num(r['parallax_error'])))
        continue
    letter = r['component_id'].strip('-')
    gj = 'GJ ' + r['gj_id'] + (' ' + letter if letter else '') if r['gj_id'] else ''
    g, bp, rp = num(r['g_mag']), num(r['bp_mag']), num(r['rp_mag'])
    hyg = HYG_HIP.get(r['hip_id']) or (HYG_GL.get((r['gj_id'], letter)) if r['gj_id'] else None)
    bd = min(((separation(pos, (a, b)), d) for a, b, d in dwarfs if abs(b - pos[1]) < .01), key=lambda x: x[0], default=(9, None))
    bd = bd[1] if bd[0] < 20 / 3600 else None
    if bd and r['j_mag'] and float(r['j_mag']) - 5 * math.log10(100 / plx) < 10:
        bd = None  # too bright: the brown dwarf is this star's companion
    label = gj or (bd['designation'] if bd else '') or ('HIP ' + r['hip_id'] if r['hip_id'] else '') or \
        ('Gaia DR3 ' + r['gaia_dr3_id'] if r['gaia_dr3_id'] else 'CNS5 ' + r['cns5_id'])
    spt = ((bd['spectral_ir'] or bd['spectral_opt']) if bd else '') or (hyg['spect'] if hyg else '')
    objects.append(Obj('cns5', r['cns5_id'], label, letter, 'n' + (r['cns6_system_id'] or r['cns5_id']), pos, plx,
                       num(r['parallax_error']) or 0, spt, None, g or num(r['g_mag_resulting']),
                       bp - rp if bp and rp else None, g - rp if g and rp else num(r['g_rp_resulting']),
                       num(r['j_mag']), num(r['k_mag']), r['hip_id'], gj, hyg['hd'] if hyg else '', r['gaia_dr3_id'], None, hyg,
                       bool(re.match(r'D[ABCOQZX]', spt))))

# ---- planet hosts that neither list has

planets = [p for p in rows('nasa-exoplanets.csv.gz') if float(p['sy_dist']) * LY_PER_PC <= MAX_LYS]
disputed = [p['pl_name'] for p in planets if p['pl_controv_flag'] == '1']
planets = [p for p in planets if p['pl_controv_flag'] != '1']
hosts, how = {}, collections.Counter()
squash = lambda s: re.sub(r'[^a-z0-9]', '', s.lower())
for p in planets:
    if p['hostname'] in hosts:
        continue
    pos, gaia, hip = (float(p['ra']), float(p['dec'])), gaia_of(p['gaia_dr3_id']), hip_of(p['hip_name'].split(' ')[1]) if ' ' in p['hip_name'] else ''
    want = re.search(r'\s([A-Z])$', p['hostname'])
    near = sorted((o for o in objects if abs(o.pos[1] - pos[1]) < .02 and separation(o.pos, pos) < 60 / 3600), key=lambda o: separation(o.pos, pos))
    match = next((o for o in objects if gaia and o.gaia == gaia), None)
    way = 'gaia'
    if not match and hip:
        same = [o for o in objects if o.hip == hip]
        match = next((o for o in same if want and o.letter == want[1]), None) or next((o for o in same if o.letter in ('', 'A')), None) or (same or [None])[0]
        way = 'hip'
    if not match and near:
        match = next((o for o in near if want and o.letter == want[1]), near[0])
        way = 'position'
    if not match:
        way = 'added'
        d = float(p['sy_dist'])
        match = Obj('nasa', p['hostname'], p['hostname'], '', 'p' + p['hostname'], pos, 1000 / d, 0, p['st_spectype'], num(p['st_teff']),
                    None, None, None, None, None, hip, '', p['hd_name'], gaia, None, None, False)
        objects.append(match)
    hosts[p['hostname']] = match
    how[way] += 1

# ---- turn everything into the site's format

# Members of a close system share the best measured distance.  Otherwise
# measurement error would pull them light-weeks apart.
systems = collections.defaultdict(list)
for o in objects:
    systems[o.system].append(o)


def distance(o):
    best = next((s for s in systems[o.system] if s.common in DISTANCE_FROM), None) or \
        min(systems[o.system], key=lambda s: s.plx_err or 9)
    au = separation(o.pos, best.pos) * 3600 * 1000 / best.plx
    return LY_PER_PC * 1000 / (best.plx if au < 2000 else o.plx)


def name(o, main):
    """main: the first star of the system, if this is a companion of it."""
    for start, nick in NICKNAMES.items():
        if o.label.startswith(start):
            return nick + o.label[len(start):]
    own = o.hyg if o.hyg and not (main and main.hyg is o.hyg) else None
    if own and own['proper']:
        return own['proper']
    if main and o.letter and main.hyg and main.hyg['proper'] and not (own and bayer_name(own)):
        return '%s %s' % (main.hyg['proper'], o.letter)
    if own and bayer_name(own):
        return bayer_name(own) + (' ' + o.letter if o.letter else '')
    if o.common:
        return o.common
    return o.label


def physical(o, ly):
    """temperature, radius (suns), visual abs. magnitude, class; each with its source"""
    shared = o.hyg and any(s is not o and s.hyg is o.hyg and s.letter < o.letter for s in systems[o.system])
    mu = 5 * math.log10(ly / LY_PER_PC) - 5
    mg = o.g - mu if o.g is not None else None
    mj = o.j - mu if o.j is not None else None
    mk = o.k - mu if o.k is not None else None
    wd = o.wd_hint or (not o.spt and o.bprp is not None and mg is not None and o.bprp < 1.7 and 9.5 + 2.6 * o.bprp < mg < 17
                       and (o.j is None or o.k is None or o.j - o.k < .6))
    code = class_code(o.spt) if o.spt and not wd else None
    cool = o.teff is not None and o.source == 'census' or (code and code[0] >= 70)
    mv = None
    if o.hyg and not shared and num(o.hyg['mag']) is not None:
        mv = num(o.hyg['mag']) - mu
    if wd:
        n = re.match(r'D[A-Z]*\s?(\d+(?:\.\d+)?)', o.spt)
        t = 50400 / float(n[1]) if n and float(n[1]) else white_dwarf_temp(o.bprp) if o.bprp is not None else 10000
        r = .0125
        if mv is None and mg is not None:
            mv = mg
        return val(t, 'K', 'INFERRED'), r, mv, o.spt or 'D (est.)'
    # B-V says little about red dwarfs, which give off most light in the infrared.
    red_dwarf = mv is not None and mv > 7.5 and code and 60 <= code[0] < 70
    if mv is not None and not cool and not red_dwarf and num(o.hyg['ci']) is not None:
        # same formulas the site has always used for HYG stars
        ci = float(o.hyg['ci'])
        t = 4600 * (1 / (.92 * ci + 1.7) + 1 / (.92 * ci + .62))
        lum = 10 ** ((4.85 - mv) / 2.5)
        r = math.sqrt(lum * 3.846e26 / (4 * math.pi * 5.67e-8 * t ** 4)) / 9.461e15 / RSUN_LY
        return val(t, 'K'), r, mv, o.spt or o.hyg['spect'] or class_for_temp(t) + ' (est.)'
    if o.teff:
        t = val(o.teff, 'K')
    elif code:
        t = val(temp_for_class(code[0]), 'K', 'INFERRED')
    elif mg is not None:
        t = val(interpolate(mg, 'M_G', 'Teff'), 'K', 'INFERRED')
    elif mj is not None or mk is not None:
        t = val(interpolate(mj, 'M_J', 'Teff') if mj is not None else interpolate(mk, 'M_Ks', 'Teff'), 'K', 'INFERRED')
    elif mv is not None:
        t = val(interpolate(mv, 'Mv', 'Teff'), 'K', 'INFERRED')
    else:
        t = val(3050 if not cool else 1000, 'K', 'DEFAULT')
    k = t['value']['quantity']
    r = interpolate(k, 'Teff', 'R_Rsun')
    if mv is None and mg is not None and k > 2400:
        mv = mg - interpolate(k, 'Teff', 'G-V')
    known = t['source'] != 'DEFAULT'
    return t, r, mv, o.spt or (class_for_temp(k) + ' (est.)' if known else '?')


def star(o, sid):
    ly = distance(o)
    ra, dec = (math.radians(x) for x in o.pos)
    first = min(systems[o.system], key=lambda s: (s.letter or 'A', s.key))
    main = first if first is not o else None
    t, r, mv, spt = physical(o, ly)
    ids = {}
    own = o.hyg if o.hyg and not (main and main.hyg is o.hyg) else None
    n = name(o, main)
    if o.common or (own and own['proper']) or n.startswith('Luhman'):
        ids['properName'] = own['proper'] if own and own['proper'] else o.common or n
    if o.hip:
        ids['hipparcosId'] = o.hip
    hd = re.search(r'\d+', o.hd or (own['hd'] if own else ''))
    if hd:
        ids['henryDraperId'] = hd[0]
    if own and own['hr']:
        ids['harvardRevisedId'] = own['hr']
    if o.gj or (own and own['gl']):
        ids['glieseId'] = o.gj or own['gl']
    if own and bayer_name(own):
        ids['bayerFlamsteed'] = {'prettyName': bayer_name(own)}
    s = {
        'primaryId': sid, 'type': 'STAR', 'properName': n, 'identifiers': ids, 'links': {},
        'solDistance': val(round(ly, 5), 'LY'),
        'rightAscensionRadians': val(round(ra, 9), 'RADIAN'), 'declinationRadians': val(round(dec, 9), 'RADIAN'),
        'cartesianCoordsInLys': {'x': round(ly * math.cos(ra) * math.cos(dec), 7), 'y': round(ly * math.sin(ra) * math.cos(dec), 7),
                                 'z': round(ly * math.sin(dec), 7)},
        'absoluteMagnitude': val(round(mv, 3), 'MV') if mv is not None else val(0, 'MV', 'DEFAULT'),
        'rawStellarClassification': spt,
        'temperatureEstimate': {**t, 'value': {'unit': 'K', 'quantity': round(t['value']['quantity'], 1)}},
        'radius': val(float('%.5g' % (r * RSUN_LY)), 'LY', 'INFERRED'),
    }
    if own and own['id'] in WIKI:
        s['links']['wikipedia'] = WIKI[own['id']]
    return s


with open(os.path.join(SRC, 'solar-system.json')) as f:
    sol = json.load(f)
objects = sorted((o for o in objects if distance(o) <= MAX_LYS), key=lambda o: (distance(o), o.source, o.key))
ids = {(o.source, o.key): i for i, o in enumerate(objects, 2)}
stars = sol['stars'] + [star(o, ids[o.source, o.key]) for o in objects]

# Names must be unique: the search box looks stars up by name.
seen = collections.Counter(s['properName'] for s in stars)
used = collections.Counter()
for s in stars:
    if seen[s['properName']] > 1:
        used[s['properName']] += 1
        if used[s['properName']] > 1:
            s['properName'] += ' (%d)' % used[s['properName']]

cells = collections.defaultdict(list)
xyz = lambda s: tuple(s['cartesianCoordsInLys'][a] for a in 'xyz')
for s in stars:
    cells[tuple(math.floor(c) for c in xyz(s))].append(s)
for s in stars:
    c = [math.floor(v) for v in xyz(s)]
    s['nearbyObjectIDs'] = sorted(n['primaryId'] for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1)
                                  for n in cells.get((c[0] + dx, c[1] + dy, c[2] + dz), []) if math.dist(xyz(s), xyz(n)) < NEARBY_LYS)


def planet(p, pid, sid):
    def q(col, unit, scale, default, source='SUPPLIED'):
        v = num(p[col])
        return val(v * scale, unit, source) if v is not None else val(default, unit, 'DEFAULT')
    calc = lambda col: 'INFERRED' if 'alculated' in p[col] else 'SUPPLIED'
    ecc = q('pl_orbeccen', 'NONE', 1, 0)
    major = q('pl_orbsmax', 'LY', LY_PER_AU, .387098 * LY_PER_AU)
    if major['source'] == 'DEFAULT' and num(p['pl_orbper']) and num(p['st_mass']):  # Kepler's third law
        major = val((float(p['st_mass']) * (float(p['pl_orbper']) / 365.25) ** 2) ** (1 / 3) * LY_PER_AU, 'LY', 'INFERRED')
    minor = val(major['value']['quantity'] * math.sqrt(1 - ecc['value']['quantity'] ** 2), 'LY', major['source'])
    radius = q('pl_radj', 'LY', JUP_RADIUS_LY, 6.734e-10, calc('pl_radj_reflink'))
    mass = q('pl_bmassj', 'KG', JUP_MASS_KG, JUP_MASS_KG, 'INFERRED' if p['pl_bmassprov'] == 'M-R relationship' else 'SUPPLIED')
    mass['measurementQualifier'] = p['pl_bmassprov']
    return {
        'primaryId': pid, 'type': 'PLANET', 'starId': sid, 'planetId': pid, 'properName': p['pl_name'],
        'name': {'starName': p['hostname'], 'planetLetter': p['pl_letter']},
        'semiMajorAxisLys': major, 'semiMinorAxisLys': minor, 'eccentricity': ecc,
        'orbitalPeriodDays': q('pl_orbper', 'DAY', 1, 88), 'inclination': q('pl_orbincl', 'DEGREE_GEOM', 1, 0),
        'massKg': mass, 'radiusLys': radius, 'radius': radius,
        'densityGcc': q('pl_dens', 'G_PER_CC', 1, 1.326, calc('pl_dens_reflink')),
        'longAscendingNode': val(0, 'DEGREE_GEOM', 'DEFAULT'),
        'argumentPeriapsis': q('pl_orblper', 'DEGREE_GEOM', 1, 0), 'axialTilt': val(0, 'DEGREE_GEOM', 'DEFAULT'),
    }


next_id = max(ids.values()) + 1
out_planets = []
for p in sol['planets']:
    out_planets.append({**p, 'primaryId': next_id + len(out_planets)})
dropped = []
for p in planets:
    o = hosts[p['hostname']]
    if (o.source, o.key) in ids:
        out_planets.append(planet(p, next_id + len(out_planets), ids[o.source, o.key]))
    else:
        dropped.append(p['pl_name'])

with open(os.path.join(WWW, 'star_catalog.json'), 'w', encoding='utf-8') as f:
    json.dump({'stars': stars, 'planets': out_planets}, f, ensure_ascii=False, separators=(',', ':'), allow_nan=False)

print('%d stars, %d planets' % (len(stars), len(out_planets)))
print('by list:', dict(collections.Counter(o.source for o in objects)))
print('planet hosts matched by:', dict(how))
print('close companions merged into one object:', merged)
print('no usable distance:', len(no_distance), '| in CNS5 inside 20pc but not in the census:', len(left_out))
print('disputed planets left out:', len(disputed), '| planets whose star is past the limit:', dropped)
if os.environ.get('VERBOSE'):
    print(no_distance, left_out, [k for k, v in hosts.items() if v.source == 'nasa'], sep='\n')
