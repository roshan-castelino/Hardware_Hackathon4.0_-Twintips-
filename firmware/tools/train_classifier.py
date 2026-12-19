"""Train the on-device measurement classifier and write it into the firmware.

  python train_classifier.py touches.csv [more.csv ...]          train on logged touches (host.py --log / collect)
  python train_classifier.py touches.csv --sim sim_touches.csv
                                                                  real touches + simulated ones (sim counts less)
  python train_classifier.py --sim sim_touches.csv --allow-sim-only
                                                                  simulator only: before the machine has logged anything
  python train_classifier.py --synthetic 4000 --out test.h        pipeline test only: fake data from the circuit model

sim_touches.csv holds 8000 touches from the (since removed) MuJoCo simulator. They teach the network the shapes a bad contact
makes (noise, drift, an edge of a pad) that are slow to collect by hand. Real touches always count more
(--sim-weight, default 0.3 each), and the held-out score that matters is the one on REAL touches.

Model: 6 features -> 12 ReLU -> 4 classes (softmax), 136 weights, a few microseconds on the RP2040.
Writes ../src/ml/model_weights.h by default; then rebuild and flash the UF2.
Needs numpy only.
"""
import argparse, csv, os, sys
import numpy as np

FEATURES = ['v_mean', 'v_std', 'v_min', 'v_max', 'v_drift', 'log10_r']     # same order as src/hw.h
CLASSES = ['CONNECTED', 'OPEN', 'RESISTIVE', 'BAD_CONTACT']                 # same order as src/ml/ml.h
HID = 12
import re
R_PULLUP = float(re.search(r'#define\s+R_PULLUP\s+([\d.]+)', open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'config.h')).read()).group(1))   # R1, read from config.h
HERE = os.path.dirname(os.path.abspath(__file__))


def features_from_r(r, noise, drift, rng, n=64):
    """What the firmware would compute for resistance r with contact noise and drift (circuit: R_PULLUP pull-up)."""
    v0 = 3.3 * r / (r + R_PULLUP)
    v = np.clip(v0 + rng.normal(0, noise, n) + np.linspace(0, drift, n), 0, 3.3)
    v = np.round(v / 3.3 * 4095) * 3.3 / 4095                               # 12-bit ADC
    m = v.mean()
    rr = 1e7 if m >= 3.2995 else max(0.1, R_PULLUP * m / (3.3 - m))
    q = n // 4
    return [m, v.std(), v.min(), v.max(), v[-q:].mean() - v[:q].mean(), np.log10(min(rr, 1e7))]


def synthetic(n, seed=1):
    rng = np.random.default_rng(seed)
    X, y = [], []
    for _ in range(n):
        c = rng.integers(4)
        if c == 0: r, noise, drift = 10 ** rng.uniform(-1, 1.2), rng.uniform(0, 0.004), 0
        elif c == 1: r, noise, drift = 10 ** rng.uniform(5.2, 7), rng.uniform(0, 0.004), 0
        elif c == 2: r, noise, drift = 10 ** rng.uniform(1.6, 4.8), rng.uniform(0, 0.004), 0
        else: r, noise, drift = 10 ** rng.uniform(-1, 7), rng.uniform(0.02, 0.4), rng.uniform(-0.3, 0.3)
        X.append(features_from_r(r, noise, drift, rng))
        y.append(c)
    return np.array(X, np.float64), np.array(y)


def load(paths, source=None):
    """Labelled touches -> X, y, is_sim. source='sim' marks every row as simulated; otherwise the CSV's own
    'source' column decides (host.py logs have none: real)."""
    X, y, sim = [], [], []
    for p in paths:
        for row in csv.DictReader(open(p, newline='')):
            if row.get('label') in CLASSES:
                X.append([float(row[f]) for f in FEATURES])
                y.append(CLASSES.index(row['label']))
                sim.append((source or row.get('source') or 'real') == 'sim')
    return np.array(X, np.float64).reshape(-1, len(FEATURES)), np.array(y, int), np.array(sim, bool)


def train(X, y, w=None, epochs=3000, lr=0.01, seed=0, progress=None):
    """Full-batch Adam on softmax cross-entropy. w: weight per touch (real 1, simulated less)."""
    w = np.ones(len(y)) if w is None else np.asarray(w, float)
    rng = np.random.default_rng(seed)
    mu, sd = X.mean(0), X.std(0) + 1e-6
    Z = (X - mu) / sd
    W1 = rng.normal(0, np.sqrt(2 / Z.shape[1]), (HID, Z.shape[1])); b1 = np.zeros(HID)
    W2 = rng.normal(0, np.sqrt(2 / HID), (4, HID)); b2 = np.zeros(4)
    counts = np.bincount(y, weights=w, minlength=4)
    cw = np.where(counts > 0, w.sum() / (4 * np.maximum(counts, 1e-9)), 0)  # balance rare classes
    sw = cw[y] * w / w.sum()
    Y = np.eye(4)[y]
    P = [W1, b1, W2, b2]; M = [np.zeros_like(p) for p in P]; V = [np.zeros_like(p) for p in P]
    for t in range(1, epochs + 1):                                           # full-batch Adam
        H = np.maximum(0, Z @ W1.T + b1)
        L = H @ W2.T + b2
        E = np.exp(L - L.max(1, keepdims=True)); S = E / E.sum(1, keepdims=True)
        G = (S - Y) * sw[:, None]
        gW2 = G.T @ H; gb2 = G.sum(0)
        GH = (G @ W2) * (H > 0)
        gW1 = GH.T @ Z; gb1 = GH.sum(0)
        for i, g in enumerate([gW1, gb1, gW2, gb2]):
            M[i] = 0.9 * M[i] + 0.1 * g; V[i] = 0.999 * V[i] + 0.001 * g * g
            P[i] -= lr * (M[i] / (1 - 0.9 ** t)) / (np.sqrt(V[i] / (1 - 0.999 ** t)) + 1e-8)
        if progress:
            progress(t)
    return mu, sd, P


def softmax(mu, sd, P, X):
    W1, b1, W2, b2 = P
    L = np.maximum(0, ((X - mu) / sd) @ W1.T + b1) @ W2.T + b2
    E = np.exp(L - L.max(1, keepdims=True))
    return E / E.sum(1, keepdims=True)


def predict(mu, sd, P, X):
    W1, b1, W2, b2 = P
    return (np.maximum(0, ((X - mu) / sd) @ W1.T + b1) @ W2.T + b2).argmax(1)


def report(name, y, p):
    cm = np.zeros((4, 4), int)
    for a, b in zip(y, p):
        cm[a, b] += 1
    print(f'{name}: accuracy {100 * (y == p).mean():.1f}% on {len(y)} touches')
    print('   true \\ predicted  ' + ' '.join(f'{c[:9]:>9s}' for c in CLASSES))
    for i, c in enumerate(CLASSES):
        print(f'   {c:17s}  ' + ' '.join(f'{v:9d}' for v in cm[i]))


def export(path, mu, sd, P, note):
    W1, b1, W2, b2 = P
    arr = lambda a: '{' + ', '.join(f'{v:.7g}f' for v in a) + '}'
    with open(path, 'w') as f:
        f.write(f'// Generated by tools/train_classifier.py. {note}\n#pragma once\n#define MLP_TRAINED 1\n')
        f.write(f'#define MLP_IN {len(mu)}\n#define MLP_HID {HID}\n#define MLP_OUT 4\n')
        f.write(f'static const float MLP_MEAN[MLP_IN] = {arr(mu)};\nstatic const float MLP_STD[MLP_IN] = {arr(sd)};\n')
        f.write('static const float MLP_W1[MLP_HID][MLP_IN] = {' + ', '.join(arr(r) for r in W1) + '};\n')
        f.write(f'static const float MLP_B1[MLP_HID] = {arr(b1)};\n')
        f.write('static const float MLP_W2[MLP_OUT][MLP_HID] = {' + ', '.join(arr(r) for r in W2) + '};\n')
        f.write(f'static const float MLP_B2[MLP_OUT] = {arr(b2)};\n')
    print('wrote', path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('csv', nargs='*')
    ap.add_argument('--synthetic', type=int, default=0)
    ap.add_argument('--sim', nargs='*', default=[], help='simulated touches, e.g. sim_touches.csv')
    ap.add_argument('--sim-weight', type=float, default=0.3, help='weight of one simulated touch when real ones are present')
    ap.add_argument('--allow-sim-only', action='store_true', help='write a model trained on simulated touches only into src/')
    ap.add_argument('--out', default=os.path.join(HERE, '..', 'src', 'ml', 'model_weights.h'))
    o = ap.parse_args()
    into_src = os.path.abspath(o.out) == os.path.abspath(os.path.join(HERE, '..', 'src', 'ml', 'model_weights.h'))
    if o.synthetic:
        X, y = synthetic(o.synthetic)
        sim = np.zeros(len(y), bool)
        note = f'SYNTHETIC data ({o.synthetic} touches): pipeline test only, retrain on real touches before use.'
        if into_src:
            sys.exit('refusing to put a synthetic model into the firmware: give --out somewhere else')
    else:
        X, y, sim = load(o.csv)
        if o.sim:
            Xs, ys, ss = load(o.sim, 'sim')
            X, y, sim = np.vstack([X, Xs]), np.concatenate([y, ys]), np.concatenate([sim, ss])
        n_real, n_sim = int((~sim).sum()), int(sim.sum())
        if n_real == 0 and into_src and not o.allow_sim_only:
            sys.exit('only simulated touches: add --allow-sim-only to put this model in the firmware anyway '
                     '(fine to start with; retrain with real touches when you have them)')
        files = ', '.join(os.path.basename(p) for p in o.csv + o.sim)
        note = (f'Trained on {n_real} real + {n_sim} simulated touches (sim weight {o.sim_weight if n_real else 1}) from {files}.'
                + (' SIMULATOR ONLY: retrain with real touches before trusting it.' if n_real == 0 else ''))
    if len(y) < 40 or len(set(y.tolist())) < 2:
        sys.exit(f'only {len(y)} labelled touches in {len(set(y.tolist()))} classes: collect more first')
    w = np.where(sim, o.sim_weight if (~sim).any() else 1.0, 1.0)
    print('touches per class:', {c: int((y == i).sum()) for i, c in enumerate(CLASSES)},
          f'({int((~sim).sum())} real, {int(sim.sum())} simulated)')
    idx = np.random.default_rng(42).permutation(len(y))
    cut = int(0.8 * len(y))
    tr, te = idx[:cut], idx[cut:]
    mu, sd, P = train(X[tr], y[tr], w[tr])
    report('training set', y[tr], predict(mu, sd, P, X[tr]))
    for name, m in (('held-out test set' if o.synthetic else 'held-out REAL touches', ~sim[te]), ('held-out SIMULATED touches', sim[te])):
        if m.sum():
            report(name, y[te][m], predict(mu, sd, P, X[te][m]))
    mu, sd, P = train(X, y, w)                                               # final model uses everything
    export(o.out, mu, sd, P, note)


if __name__ == '__main__':
    main()
