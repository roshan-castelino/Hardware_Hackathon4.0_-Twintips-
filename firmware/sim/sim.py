"""Train the MLP for YOUR board in the MuJoCo simulator, test it, and put it into the firmware.

  python sim.py --board out/board.json      the board from the web app (its size and every pad)
  python sim.py                             a made-up 70 x 60 mm board, to try it out

Steps:
  1. CAD      build the machine from hardware/cad with this board on the turntable, save a picture (out/preview.png)
  2. simulate MuJoCo test of random reachable pad pairs on this board: each touch logged with its TRUE class
  3. train    MLP 6-12-4 on 80 % of the pairs, plus the general simulated touches in tools/sim_touches.csv
  4. test     on the other 20 % of the pairs, which it never saw
  5. export   src/ml/model_weights.h (built into the next UF2) and out/model.json (sent over USB by the web app)
With --progress every step prints one JSON line, which host/server.py passes to the web page.
About 15 s on a laptop.
"""
import argparse, csv, json, math, os, sys, time
import numpy as np
import fw, contact, machine

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
TOOLS = os.path.normpath(os.path.join(HERE, '..', 'tools'))
sys.path.insert(0, TOOLS)
import train_classifier as tc                             # noqa: E402  the same training code as for real touches
sys.path.pop(0)

PAIRS_PER_BOARD = 40         # then the board is "clamped again": new placement, bow and homing errors
PROGRESS = [False]


def say(phase, progress, text, **extra):
    if PROGRESS[0]:
        print(json.dumps(dict(phase=phase, progress=round(progress, 3), text=text, **extra)), flush=True)
    else:
        print(f'[{phase}] {text}', flush=True)


def demo_board(rng):
    """A made-up 70 x 60 mm board with 120 pads, for trying the simulator without the web app."""
    pads = [[float(rng.uniform(-33, 33)), float(rng.uniform(-28, 28)), *[float(rng.choice([0.9, 1.3, 1.7]))] * 2] for _ in range(120)]
    return dict(name='demo board', w=70.0, h=60.0, pads=pads)


def pairs(board, rng, n):
    """n random pad pairs the machine can reach: mostly neighbours (8.6 to 30 mm apart), as the test plan picks them."""
    P = [contact.Pad((p[0], p[1]), (p[2] / 2, p[3] / 2), round=abs(p[2] - p[3]) < 0.05) for p in board['pads']]
    out, tries = [], 0
    while len(out) < n and tries < n * 200:
        tries += 1
        a, b = rng.choice(len(P), 2, replace=False)
        d = math.dist(P[a].xy, P[b].xy)
        if d <= 30 or tries > n * 50:
            if fw.kin_solve(P[a].xy, P[b].xy):
                out.append((P[a], P[b]))
    if not out:
        raise SystemExit('no reachable pad pairs on this board')
    return out


def simulate(mc, pair_list, rng, on_pair=None):
    """Run the pairs the way tester.c does, with a random mix of PRESS and RETOUCH after the first touch, so the data
    covers what the retry rule does. Returns rows: 6 features, true class, pair index."""
    rows = []
    s = fw.SET
    for i, (pa, pb) in enumerate(pair_list):
        if i % PAIRS_PER_BOARD == 0:
            mc.new_board(rng)
        a, b = contact.finish(rng, contact.Pad(pa.xy, pa.half, pa.round)), contact.finish(rng, contact.Pad(pb.xy, pb.half, pb.round))
        r_net = contact.net_resistance(rng)
        mc.set_pair(a, b)
        mc.goto(fw.kin_solve(a.xy, b.xy))
        press, lands = 0.0, None
        for k in range(1 + int(rng.integers(0, 3))):
            if k and rng.random() < 0.5:
                press = min(press + 0.5, 2.0)                                   # PRESS: harder, same landing
            elif k:
                mc.lift(s['lift_touch_mm'] + 1.5); lands = None                 # RETOUCH: lift off, land again
            mc.lift(s['lift_touch_mm'] - s['lift_press_mm'] - press)
            force, pts = mc.window()
            if lands is None:
                lands = [contact.new_landing(rng), contact.new_landing(rng)]
            t_ms = np.arange(fw.MEAS_SAMPLES) * (fw.C['MEAS_SAMPLE_US'] + 2) / 1000
            r_tot, on = np.full(fw.MEAS_SAMPLES, r_net), []
            for t in range(2):
                pad = min((a, b), key=lambda p: math.dist(p.xy, pts[t])) if pts[t] else a
                r, ok = contact.tip_resistance(rng, lands[t], pad, force[t], pts[t], t_ms)
                r_tot = r_tot + r; on.append(ok)
            rows.append([*fw.features(contact.adc(rng, r_tot)), contact.label(r_net, r_tot, on), i])
        mc.lift(s['lift_clear_mm'])
        if on_pair:
            on_pair(i)
    return rows


def flat(mu, sd, P):
    """The 148 numbers in the order the firmware's MLP command expects: mean, std, W1, b1, W2, b2."""
    W1, b1, W2, b2 = P
    return [float(v) for v in np.concatenate([mu, sd, W1.ravel(), b1, W2.ravel(), b2])]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--board', help='board.json from the web app: {"name", "w", "h", "pads": [[x, y, w, h], ...]}')
    ap.add_argument('--pairs', type=int, default=900, help='simulated pad pairs (about 2 touches each)')
    ap.add_argument('--epochs', type=int, default=4000, help='training passes over the data (98 %% by 4000; more takes longer for nothing)')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--progress', action='store_true', help='one JSON line per step (for host/server.py)')
    ap.add_argument('--no-firmware', action='store_true', help='leave src/ml/model_weights.h alone')
    o = ap.parse_args()
    PROGRESS[0] = o.progress
    os.makedirs(OUT, exist_ok=True)
    rng = np.random.default_rng(o.seed)
    t0 = time.time()
    board = json.load(open(o.board)) if o.board else demo_board(rng)
    w, h = float(board['w']), float(board['h'])

    # 1. the machine from the CAD, carrying this board
    say('cad', 0.0, f'Building the machine from the CAD with the {w:.2f} x {h:.2f} mm board')
    pads_xy = [(p[0], p[1], p[2] / 2, p[3] / 2) for p in board['pads']]
    mc = machine.Machine(w, h, pads_xy)
    pl = pairs(board, rng, o.pairs)
    try:                                                  # a picture of it touching the first pair
        a, b = pl[0]
        mc.set_pair(a, b); mc.goto(fw.kin_solve(a.xy, b.xy)); mc.lift(fw.SET['lift_touch_mm'] - fw.SET['lift_press_mm'])
        mc.snapshot(os.path.join(OUT, 'preview.png'))
        pic = True
    except Exception as e:                                # no OpenGL: train anyway
        pic = False
        say('cad', 1.0, f'(no picture: {e})')
    say('cad', 1.0, f'CAD updated: {w:.2f} x {h:.2f} mm board, {len(board["pads"])} pads, {len(pl)} reachable pairs', picture=pic)

    # 2. simulated touches on this board
    n = len(pl)
    step = max(1, n // 40)
    rows = simulate(mc, pl, rng, lambda i: (i + 1) % step == 0 and say('simulate', (i + 1) / n, f'Simulating touches: pair {i + 1} of {n}'))
    rows = np.array(rows, float)
    X, y, pair = rows[:, :6], rows[:, 6].astype(int), rows[:, 7].astype(int)
    with open(os.path.join(OUT, 'board_touches.csv'), 'w', newline='') as f:
        wr = csv.writer(f); wr.writerow(fw.FEATURES + ['label', 'pair_id'])
        wr.writerows([*r[:6], fw.CLASSES[int(r[6])], int(r[7])] for r in rows)
    counts = {c: int((y == i).sum()) for i, c in enumerate(fw.CLASSES)}
    say('simulate', 1.0, f'{len(y)} touches simulated: ' + ', '.join(f'{v} {k.lower().replace("_", " ")}' for k, v in counts.items()))

    # 3. train on 80 % of the pairs (+ the general simulated touches), 4. test on the other 20 %
    test_pairs = set(np.random.default_rng(o.seed + 7).permutation(n)[: n // 5].tolist())
    te = np.isin(pair, list(test_pairs))
    Xg, yg, _ = tc.load([os.path.join(TOOLS, 'sim_touches.csv')], 'sim')
    Xtr, ytr = np.vstack([X[~te], Xg]), np.concatenate([y[~te], yg])
    wtr = np.concatenate([np.ones((~te).sum()), np.full(len(yg), 0.5)])          # this board counts double
    estep = max(1, o.epochs // 25)
    mu, sd, P = tc.train(Xtr, ytr, wtr, epochs=o.epochs,
                         progress=lambda e: e % estep == 0 and say('train', e / o.epochs, f'Training the MLP: epoch {e} of {o.epochs}'))
    say('train', 1.0, f'Trained on {len(ytr)} touches ({(~te).sum()} from this board)')
    p = tc.predict(mu, sd, P, X[te])
    yt = y[te]
    S = tc.softmax(mu, sd, P, X[te])
    conf = S.max(1)
    sure = (conf >= 0.8) & (p != fw.BAD_CONTACT)
    cm = np.zeros((4, 4), int)
    for t_, p_ in zip(yt, p):
        cm[t_, p_] += 1
    missed = int(((yt == fw.CONNECTED) | (yt == fw.RESISTIVE))[p == fw.OPEN].sum())
    result = dict(accuracy=float((p == yt).mean()), touches=int(len(yt)), pairs=len(test_pairs), missed_shorts=missed,
                  sure_share=float(sure.mean()), sure_accuracy=float((p[sure] == yt[sure]).mean()) if sure.any() else 0.0,
                  confusion=cm.tolist(), classes=fw.CLASSES)
    say('test', 1.0, f'Test on {len(yt)} touches it never saw: {100 * result["accuracy"]:.1f} % right, '
                     f'{100 * result["sure_accuracy"]:.1f} % of the confident ones, {missed} shorts called open', result=result)

    # 5. export
    note = (f'Simulated for {board.get("name", "board")} ({w:.2f} x {h:.2f} mm, {len(board["pads"])} pads): '
            f'{(~te).sum()} board + {len(yg)} general touches; test {100 * result["accuracy"]:.1f} %.')
    model = dict(id=f'{int(time.time()) % 100000:05d}', note=note, board=dict(name=board.get('name'), w=w, h=h),
                 result=result, params=flat(mu, sd, P), seconds=round(time.time() - t0, 1))
    json.dump(model, open(os.path.join(OUT, 'model.json'), 'w'))
    if not o.no_firmware:
        tc.export(os.path.join(fw.SRC, 'ml', 'model_weights.h'), mu, sd, P, note)
    say('done', 1.0, f'Model updated in {time.time() - t0:.0f} s', model_id=model['id'], result=result)


if __name__ == '__main__':
    main()
