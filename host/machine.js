'use strict';
// USB link to the tester through Web Serial (Edge or Chrome). Same protocol as firmware/tools/host.py:
// one command line out, one JSON line back. Touch logs ({"log":true}) and the boot line answer no command.
const Machine = (() => {
  let port = null, reader = null, writer = null, waiting = [];
  const listeners = { line: () => {}, change: () => {} };

  async function connect() {
    port = await navigator.serial.requestPort();
    await port.open({ baudRate: 115200 });
    await port.setSignals({ dataTerminalReady: true, requestToSend: true }).catch(() => {});  // the Pico only talks once DTR is set
    writer = port.writable.getWriter();
    reader = port.readable.getReader();
    listeners.change(true);
    readLoop();
  }

  async function readLoop() {
    const td = new TextDecoder();
    let buf = '';
    try {
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += td.decode(value, { stream: true });
        for (let i; (i = buf.indexOf('\n')) >= 0;) {
          const line = buf.slice(0, i).trim();
          buf = buf.slice(i + 1);
          if (line) got(line);
        }
      }
    } catch { /* unplugged */ }
    closed();
  }

  function got(line) {
    let j = null;
    try { j = JSON.parse(line); } catch { /* not JSON: show it, answer nothing */ }
    listeners.line(line, j);
    if (!j || j.log || j.boot !== undefined) return;
    const w = waiting.shift();
    if (w) { clearTimeout(w.timer); w.resolve(j); }
  }

  function send(cmd, timeout = 180000) {
    return new Promise((resolve, reject) => {
      if (!writer) return reject(Error('Not connected'));
      const w = { resolve, reject };
      w.timer = setTimeout(() => { waiting = waiting.filter(o => o !== w); reject(Error(`${cmd.split(' ')[0]}: no reply`)); }, timeout);
      waiting.push(w);
      listeners.line('> ' + cmd, null);
      writer.write(new TextEncoder().encode(cmd.trim() + '\n')).catch(e => reject(e));
    });
  }

  function closed() {
    if (!port) return;
    waiting.forEach(w => { clearTimeout(w.timer); w.reject(Error('Disconnected')); });
    waiting = [];
    try { reader.releaseLock(); writer.releaseLock(); } catch { /* already released */ }
    port.close().catch(() => {});
    port = reader = writer = null;
    listeners.change(false);
  }

  return {
    supported: 'serial' in navigator,
    connect, send,
    disconnect: () => (reader ? reader.cancel() : Promise.resolve()),
    get connected() { return !!writer; },
    on: (name, fn) => (listeners[name] = fn),
  };
})();
