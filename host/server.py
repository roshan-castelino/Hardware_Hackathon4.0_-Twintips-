"""Serve the web app and train the MLP for each board you open in it.

  python host/server.py            then open http://localhost:8000

Opening Gerbers in the page sends the board (size and pads) here. firmware/sim/sim.py then builds the MuJoCo
machine from the CAD with that board on it, simulates touches, trains and tests the MLP, and writes the new model
into the firmware source. The page shows the progress and keeps Connect off until the model is ready; on Connect
it sends the model to the board over USB. Standard library only (plus what the simulator needs).
"""
import json, os, subprocess, sys, threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.normpath(os.path.join(HERE, '..', 'firmware', 'sim'))
OUT = os.path.join(SIM, 'out')
state = dict(phase='idle', progress=0, text='', log=[], job=0)
lock = threading.Lock()
proc = [None]


def train(board, job):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, 'board.json')
    json.dump(board, open(path, 'w'))
    p = subprocess.Popen([sys.executable, '-u', 'sim.py', '--board', path, '--progress'], cwd=SIM,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    proc[0] = p
    for line in p.stdout:
        try:
            msg = json.loads(line)
        except ValueError:
            msg = None
        with lock:
            if state['job'] != job:                  # a newer board took over
                break
            if msg:
                state.update(msg)
                if msg['phase'] != 'simulate' and msg['phase'] != 'train' or msg['progress'] >= 1:
                    state['log'].append(msg['text'])
            elif line.strip():
                state['tail'] = line.strip()[-300:]
    p.wait()
    with lock:
        if state['job'] == job and state['phase'] != 'done':
            state.update(phase='error', text=state.get('tail') or f'training stopped (exit {p.returncode})')


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=HERE, **k)

    def log_message(self, *a):
        pass

    def end_headers(self):                    # never cache: the page always loads its current files
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def send(self, code, body, kind='application/json'):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith('/api/train'):
            with lock:
                return self.send(200, state)
        if self.path.startswith('/api/model'):
            f = os.path.join(OUT, 'model.json')
            return self.send(200, open(f, 'rb').read()) if os.path.exists(f) else self.send(404, {'error': 'no model yet'})
        if self.path.startswith('/api/preview'):
            f = os.path.join(OUT, 'preview.png')
            return self.send(200, open(f, 'rb').read(), 'image/png') if os.path.exists(f) else self.send(404, {})
        return super().do_GET()

    def do_POST(self):
        if not self.path.startswith('/api/train'):
            return self.send(404, {})
        board = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))))
        if not (board.get('w', 0) > 0 and board.get('h', 0) > 0 and len(board.get('pads', [])) >= 2):
            return self.send(400, {'error': 'need the board size and at least two pads'})
        with lock:
            if proc[0] and proc[0].poll() is None:
                proc[0].kill()
            state.update(phase='cad', progress=0, text='Starting', log=[], job=state['job'] + 1, result=None, model_id=None, tail='')
            job = state['job']
        threading.Thread(target=train, args=(board, job), daemon=True).start()
        self.send(202, {'job': job})


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    print(f'PS10 host on http://localhost:{port}  (Ctrl+C to stop)')
    ThreadingHTTPServer(('127.0.0.1', port), Handler).serve_forever()
