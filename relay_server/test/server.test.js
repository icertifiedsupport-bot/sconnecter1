import test from 'node:test';
import assert from 'node:assert/strict';
import WebSocket from 'ws';
import { createRelayServer } from '../server.js';

function connectWs(url) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(url);
    ws._msgQueue = [];
    ws.on('message', (data, isBinary) => {
      ws._msgQueue.push(isBinary ? data : JSON.parse(data.toString('utf8')));
    });
    ws.once('open', () => resolve(ws));
    ws.once('error', reject);
  });
}

function waitForMessage(ws, predicate = () => true) {
  const idx = ws._msgQueue.findIndex((m) => predicate(m));
  if (idx !== -1) {
    const [found] = ws._msgQueue.splice(idx, 1);
    return Promise.resolve(found);
  }
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('Timed out waiting for message')), 3000);
    const handler = (data, isBinary) => {
      const parsed = isBinary ? data : JSON.parse(data.toString('utf8'));
      if (predicate(parsed, isBinary)) {
        clearTimeout(timer);
        ws.off('message', handler);
        // Remove from queue if pushed
        const qIdx = ws._msgQueue.indexOf(parsed);
        if (qIdx !== -1) ws._msgQueue.splice(qIdx, 1);
        resolve(parsed);
      }
    };
    ws.on('message', handler);
  });
}

test('rejects invalid room token', async () => {
  const relay = createRelayServer({
    port: 0,
    secretToken: '',
    logger: { log: () => {}, warn: () => {}, error: () => {} },
  });
  const port = await relay.start();

  try {
    // Host creates room r1 with token '482916'
    const host = await connectWs(`ws://127.0.0.1:${port}?token=482916&room=r1&role=host`);
    await waitForMessage(host, (m) => m.type === 'auth_ok');

    // Client attempts to join r1 with wrong token
    const ws = new WebSocket(`ws://127.0.0.1:${port}?token=999999&room=r1&role=client`);
    const closeCode = await new Promise((resolve) => {
      ws.on('close', (code) => resolve(code));
    });
    assert.equal(closeCode, 4003);
    host.close();
  } finally {
    await relay.stop();
  }
});

test('routes commands, status, and large payloads between host and client', async () => {
  const relay = createRelayServer({
    port: 0,
    secretToken: 'super-secret',
    logger: { log: () => {}, warn: () => {}, error: () => {} },
  });
  const port = await relay.start();

  try {
    const client = await connectWs(`ws://127.0.0.1:${port}`);
    client.send(
      JSON.stringify({ type: 'auth', token: 'super-secret', room: 'my-room', role: 'client' })
    );
    const clientAuth = await waitForMessage(client, (m) => m.type === 'auth_ok');
    assert.equal(clientAuth.hostOnline, false);

    const host = await connectWs(
      `ws://127.0.0.1:${port}?token=super-secret&room=my-room&role=host`
    );
    await waitForMessage(host, (m) => m.type === 'auth_ok');

    // Client should receive host_status online=true
    const onlineEvt = await waitForMessage(client, (m) => m.type === 'host_status' && m.online === true);
    assert.equal(onlineEvt.online, true);

    // Client sends mouse_move to host
    const cmdPromise = waitForMessage(host, (m) => m.type === 'mouse_move');
    client.send(JSON.stringify({ type: 'mouse_move', dx: 12, dy: -8 }));
    const cmd = await cmdPromise;
    assert.equal(cmd.dx, 12);
    assert.equal(cmd.dy, -8);

    // Host sends a >2MB payload (simulating voice note / screen frame) to client
    const bigData = 'A'.repeat(2 * 1024 * 1024);
    const bigPromise = waitForMessage(client, (m) => m.type === 'voice_note');
    host.send(JSON.stringify({ type: 'voice_note', audio_b64: bigData, format: 'wav' }));
    const bigReceived = await bigPromise;
    assert.equal(bigReceived.audio_b64.length, bigData.length);

    // Host disconnects -> client receives host_status online=false
    const offlinePromise = waitForMessage(
      client,
      (m) => m.type === 'host_status' && m.online === false
    );
    host.close();
    const offlineEvt = await offlinePromise;
    assert.equal(offlineEvt.online, false);

    client.close();
  } finally {
    await relay.stop();
  }
});
