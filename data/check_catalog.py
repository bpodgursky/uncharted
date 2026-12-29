#!/usr/bin/env python3
"""Checks star_catalog.json against the page's needs and well known facts."""
import json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
c = json.load(open(os.path.join(HERE, '../src/main/www/com/bpodgursky/uncharted/www/star_catalog.json'), encoding='utf-8'))
S, P = c['stars'], c['planets']
by = {s['properName']: s for s in S}
bad = []
def check(ok, what):
    if not ok: bad.append(what)
v = lambda o, k: o[k]['value']['quantity']
ids = [o['primaryId'] for o in S + P]
check(len(ids) == len(set(ids)), 'ids repeat')
check(len(by) == len(S), 'star names repeat')
check(S[0]['properName'] == 'Sol' and S[0]['primaryId'] == 1, 'Sol must be first with id 1')
sid = {s['primaryId'] for s in S}
for s in S:
    n = s['properName']; p = s['cartesianCoordsInLys']
    check(abs(math.hypot(p['x'], p['y'], p['z']) - v(s, 'solDistance')) < 1e-3, n + ': position and distance differ')
    check(v(s, 'solDistance') <= 75, n + ': too far')
    check(200 <= v(s, 'temperatureEstimate') <= 60000, n + ': temperature %s' % v(s, 'temperatureEstimate'))
    check(.008 <= v(s, 'radius') / 7.3532e-8 <= 60, n + ': radius %.3f' % (v(s, 'radius') / 7.3532e-8))
    check(set(s['nearbyObjectIDs']) <= sid and s['primaryId'] in s['nearbyObjectIDs'], n + ': neighbours')
for p in P:
    n = p['properName']
    check(p['starId'] in sid, n + ': no star')
    check(v(p, 'semiMajorAxisLys') > 0 and v(p, 'radius') > 0 and v(p, 'massKg') > 0, n + ': size or orbit')
    check(0 <= v(p, 'eccentricity') < 1, n + ': eccentricity')
# name: (light years, tolerance, lowest and highest temperature)
KNOWN = {'Proxima Centauri': (4.25, .02, 2500, 3500), 'Rigil Kentaurus': (4.35, .06, 5300, 6200), 'alpha Centauri B': (4.35, .06, 4500, 5600),
         "Barnard's Star": (5.96, .02, 2700, 3600), 'Luhman 16 AB': (6.5, .05, 1000, 1500), 'Sirius': (8.6, .05, 9000, 11000),
         'Vega': (25.0, .3, 8800, 11000), 'Arcturus': (36.7, .6, 4000, 4800), 'Aldebaran': (67.5, 1.5, 3500, 4300), 'Procyon': (11.46, .1, 6000, 7200),
         'TRAPPIST-1': (40.7, .3, 2300, 2900), 'Fomalhaut': (25.1, .3, 7800, 9500), 'Pollux': (33.8, .5, 4300, 5200), 'Altair': (16.7, .2, 7000, 8500)}
for n, (d, tol, lo, hi) in KNOWN.items():
    if n not in by: check(False, n + ': missing'); continue
    check(abs(v(by[n], 'solDistance') - d) <= tol, '%s: %.2f light years, expected %.2f' % (n, v(by[n], 'solDistance'), d))
    check(lo <= v(by[n], 'temperatureEstimate') <= hi, '%s: %.0f K' % (n, v(by[n], 'temperatureEstimate')))
hosts = {}
for p in P: hosts.setdefault(p['starId'], []).append(p['properName'])
for n, k in {'Sol': 8, 'TRAPPIST-1': 7, 'Proxima Centauri': 2, "Barnard's Star": 4}.items():
    check(len(hosts.get(by.get(n, {}).get('primaryId'), [])) == k, '%s: planets %s, expected %d' % (n, hosts.get(by.get(n, {}).get('primaryId')), k))
cool = [s for s in S if v(s, 'temperatureEstimate') < 2300]
print('%d stars, %d planets around %d stars, %d objects below 2,300 K (brown dwarfs)' % (len(S), len(P), len(hosts), len(cool)))
print('%d problems' % len(bad), *bad[:40], sep='\n  ')
sys.exit(bool(bad))
