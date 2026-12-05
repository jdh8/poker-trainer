"""Adjacent-rung preflop strategy distance per stack ladder.
D(a,b) = reach-weighted mean total-variation distance between the two charts'
action mixes (Fold / Call-Check / Raise / All-in) over path-matched nodes."""
import json, math, os
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'preflop', '')
COMBOS = [6 if i // 13 == i % 13 else 4 if i // 13 < i % 13 else 12 for i in range(169)]

def cat(label):
    return {'Fold': 0, 'Call': 1, 'Check': 1, 'All-in': 3}.get(label, 2)

def tok(label):
    return {'Fold': 'f', 'Call': 'c', 'Check': 'x', 'All-in': 'ai'}.get(
        label, 'r' + label.removeprefix('Raise to ').removesuffix('bb'))

def load(rs):
    nodes = {}
    for line in open(f'{ROOT}{rs}/starter.jsonl'):
        n = json.loads(line)
        nodes[n['path']] = n
    out = {}
    for path, n in nodes.items():
        # acting seat's own per-class reach along the path
        own, prefix, ok = [1.0] * 169, '', True
        for t in filter(None, path.split('-')):
            anc = nodes.get(prefix)
            if anc is None: ok = False; break
            if anc['seat'] == n['seat']:
                ai = [tok(l) for l in anc['actions']].index(t)
                own = [o * f for o, f in zip(own, anc['freqs'][ai])]
            prefix = t if not prefix else prefix + '-' + t
        if not ok: continue
        z = sum(c * o for c, o in zip(COMBOS, own)) or 1.0
        w = [n['reach'] * c * o / z for c, o in zip(COMBOS, own)]   # P(node, class)
        mix = [[0.0] * 4 for _ in range(169)]
        for label, fr in zip(n['actions'], n['freqs']):
            k = cat(label)
            for i, f in enumerate(fr): mix[i][k] += f
        out[path] = (w, mix)
    return out

def dist(A, B, two=False):
    num = den = 0.0
    for p in A.keys() & B.keys():
        (wa, ma), (wb, mb) = A[p], B[p]
        for i in range(169):
            w = (wa[i] + wb[i]) / 2
            if two: tv = abs(ma[i][0] - mb[i][0])               # fold vs continue only
            else:   tv = sum(abs(x - y) for x, y in zip(ma[i], mb[i])) / 2
            num += w * tv; den += w
    cov = lambda X: sum(sum(X[p][0]) for p in X.keys() & (A.keys() & B.keys())) / sum(sum(v[0]) for v in X.values())
    return num / den, min(cov(A), cov(B))

LADDERS = {'mtt': [5, 8, 13, 21, 34, 55, 89, 144], 'cash': [5, 8, 13, 21, 34, 55, 89, 144],
           'mtt-hu': [3, 5, 8, 13, 21, 34, 55], 'cash-hu': [3, 5, 8, 13, 21, 34, 55, 89, 144]}
for fam, rungs in LADDERS.items():
    C = {s: load(f'{fam}{s}') for s in rungs}
    print(f'\n== {fam}  (D = mean TV over matched decisions; cov = matched share of decision mass)')
    print(' step        D4     D2    cov   D4/ln-step  D4/bb     skip D4(a,c)  additivity')
    ds = []
    for i in range(len(rungs) - 1):
        a, b = rungs[i], rungs[i + 1]
        d4, cov = dist(C[a], C[b]); d2, _ = dist(C[a], C[b], True)
        ds.append(d4)
        extra = ''
        if i + 2 < len(rungs):
            c = rungs[i + 2]
            dac, _ = dist(C[a], C[c]); dbc, _ = dist(C[b], C[c])
            extra = f'   {a}->{c}: {dac:.3f}     {dac / (d4 + dbc):.2f}'
        print(f' {a:>3}->{b:<4} {d4:.3f}  {d2:.3f}  {cov:.2f}   {d4 / math.log(b / a):.3f}      {d4 / (b - a):.4f}{extra}')
    # least-squares slope of ln D against step index -> power p (D_i ~ phi^(p*i))
    n = len(ds); xs = range(n); ys = [math.log(d) for d in ds]
    mx, my = sum(xs) / n, sum(ys) / n
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    print(f' fitted power p = {slope / math.log(1.618):+.2f}   (0 = log scale, -1 = 1/stack, +1 = linear in bb)')
