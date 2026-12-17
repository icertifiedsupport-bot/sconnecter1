import http from 'node:http';
import crypto from 'node:crypto';
import { pathToFileURL } from 'node:url';
import { WebSocketServer, WebSocket } from 'ws';

const MAX_PAYLOAD_BYTES = 15 * 1024 * 1024; // 15 MB
const HEARTBEAT_INTERVAL_MS = 25_000;
const AUTH_TIMEOUT_MS = 8_000;

/**
 * Constant-time token comparison to prevent timing attacks.
 */
function verifyToken(provided, expected) {
  if (typeof provided !== 'string' || typeof expected !== 'string' || !expected) {
    return false;
  }
  const a = Buffer.from(provided, 'utf8');
  const b = Buffer.from(expected, 'utf8');
  if (a.length !== b.length) {
    return false;
  }
  return crypto.timingSafeEqual(a, b);
}

/**
 * Create and start an S.Connector relay server instance.
 * Exported for testing as well as CLI startup.
 */
export function createRelayServer({
  port = Number(process.env.PORT || 8080),
  secretToken = process.env.SECRET_TOKEN || '',
  logger = console,
} = {}) {
  if (!secretToken) {
    logger.warn(
      '[relay] WARNING: SECRET_TOKEN is empty. Set SECRET_TOKEN in environment before deploying!'
    );
  }

  /** @type {Map<string, { token: string, host: WebSocket | null, clients: Set<WebSocket> }>} */
  const rooms = new Map();

  function getOrCreateRoom(roomId, token) {
    let room = rooms.get(roomId);
    if (!room) {
      room = { token, host: null, clients: new Set() };
      rooms.set(roomId, room);
    }
    return room;
  }

  function cleanupRoomIfEmpty(roomId) {
    const room = rooms.get(roomId);
    if (!room) return;
    if (!room.host && room.clients.size === 0) {
      rooms.delete(roomId);
    }
  }

  function sendJson(ws, payload) {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(payload));
    }
  }

  function broadcastToClients(room, data, isBinary = false) {
    for (const client of room.clients) {
      if (client.readyState === WebSocket.OPEN) {
        client.send(data, { binary: isBinary });
      }
    }
  }

  const httpServer = http.createServer((req, res) => {
    if (req.url === '/health' || req.url === '/') {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(
        JSON.stringify({
          status: 'ok',
          service: 's-connector-relay',
          activeRooms: rooms.size,
        })
      );
      return;
    }
    res.writeHead(404, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ error: 'Not found' }));
  });

  const wss = new WebSocketServer({
    server: httpServer,
    maxPayload: MAX_PAYLOAD_BYTES,
  });

  function authorizeRoomAccess(roomId, providedToken) {
    const cleanToken = String(providedToken || '').trim();
    if (cleanToken.length < 4) {
      return { ok: false, reason: 'Token must be at least 4 characters' };
    }
    // If global token is explicitly enforced, require it; otherwise use per-room token
    if (process.env.ENFORCE_GLOBAL_TOKEN === 'true' && secretToken) {
      if (!verifyToken(cleanToken, secretToken)) {
        return { ok: false, reason: 'Unauthorized: invalid token' };
      }
      return { ok: true, token: cleanToken };
    }
    const existing = rooms.get(roomId);
    if (existing && !verifyToken(cleanToken, existing.token)) {
      return { ok: false, reason: 'Unauthorized: invalid room token' };
    }
    return { ok: true, token: cleanToken };
  }

  function attachAuthenticatedSocket(ws, roomId, role, token) {
    const room = getOrCreateRoom(roomId, token);
    ws.roomId = roomId;
    ws.role = role;
    ws.isAuthenticated = true;

    if (role === 'host') {
      if (room.host && room.host !== ws && room.host.readyState === WebSocket.OPEN) {
        room.host.close(4001, 'Replaced by new host connection');
      }
      room.host = ws;
      sendJson(ws, {
        type: 'auth_ok',
        role: 'host',
        room: roomId,
        clientsOnline: room.clients.size,
      });
      broadcastToClients(room, JSON.stringify({ type: 'host_status', online: true }));
      logger.log(`[relay] Host connected to room "${roomId}"`);
    } else {
      room.clients.add(ws);
      const hostOnline = Boolean(room.host && room.host.readyState === WebSocket.OPEN);
      sendJson(ws, {
        type: 'auth_ok',
        role: 'client',
        room: roomId,
        hostOnline,
      });
      sendJson(ws, { type: 'host_status', online: hostOnline });
      if (hostOnline) {
        sendJson(room.host, { type: 'client_status', count: room.clients.size });
      }
      logger.log(`[relay] Client connected to room "${roomId}" (total: ${room.clients.size})`);
    }
  }

  wss.on('connection', (ws, req) => {
    ws.isAlive = true;
    ws.isAuthenticated = false;

    ws.on('pong', () => {
      ws.isAlive = true;
    });

    // Check if credentials were passed in query string: ?token=...&room=...&role=host|client
    const url = new URL(req.url || '/', `http://${req.headers.host || 'localhost'}`);
    const qToken = url.searchParams.get('token') || req.headers['x-secret-token'];
    const qRoom = url.searchParams.get('room');
    const qRole = url.searchParams.get('role');

    let authTimer = null;

    if (qToken && qRoom && (qRole === 'host' || qRole === 'client')) {
      const auth = authorizeRoomAccess(String(qRoom).trim(), qToken);
      if (!auth.ok) {
        sendJson(ws, { type: 'error', message: auth.reason });
        ws.close(4003, 'Unauthorized');
        return;
      }
      attachAuthenticatedSocket(ws, String(qRoom).trim(), qRole, auth.token);
    } else {
      // Wait for an explicit auth message
      authTimer = setTimeout(() => {
        if (!ws.isAuthenticated && ws.readyState === WebSocket.OPEN) {
          sendJson(ws, { type: 'error', message: 'Authentication timeout' });
          ws.close(4008, 'Authentication timeout');
        }
      }, AUTH_TIMEOUT_MS);
    }

    ws.on('message', (data, isBinary) => {
      if (!ws.isAuthenticated) {
        if (isBinary) {
          ws.close(4003, 'First message must be JSON auth');
          return;
        }
        try {
          const msg = JSON.parse(data.toString('utf8'));
          if (msg?.type !== 'auth') {
            sendJson(ws, { type: 'error', message: 'Must authenticate first' });
            ws.close(4003, 'Must authenticate first');
            return;
          }
          const roomId = String(msg.room || '').trim();
          const role = msg.role;
          if (!roomId || (role !== 'host' && role !== 'client')) {
            sendJson(ws, { type: 'error', message: 'Invalid room or role' });
            ws.close(4000, 'Invalid room or role');
            return;
          }
          const auth = authorizeRoomAccess(roomId, msg.token);
          if (!auth.ok) {
            sendJson(ws, { type: 'error', message: auth.reason });
            ws.close(4003, 'Unauthorized');
            return;
          }
          if (authTimer) {
            clearTimeout(authTimer);
            authTimer = null;
          }
          attachAuthenticatedSocket(ws, roomId, role, auth.token);
        } catch {
          ws.close(4000, 'Malformed auth payload');
        }
        return;
      }

      const room = rooms.get(ws.roomId);
      if (!room) return;

      // Handle application-level heartbeat ping
      if (!isBinary) {
        try {
          const preview = data.toString('utf8', 0, Math.min(data.length, 64));
          if (preview.includes('"ping"')) {
            const parsed = JSON.parse(data.toString('utf8'));
            if (parsed?.type === 'ping') {
              sendJson(ws, { type: 'pong', ts: parsed.ts ?? Date.now() });
              return;
            }
          }
        } catch {
          // Not JSON or not a ping; forward normally
        }
      }

      if (ws.role === 'host') {
        broadcastToClients(room, data, isBinary);
      } else if (ws.role === 'client') {
        if (room.host && room.host.readyState === WebSocket.OPEN) {
          room.host.send(data, { binary: isBinary });
        } else if (!isBinary) {
          // Let client know host is offline if it tries to send a command
          sendJson(ws, { type: 'host_status', online: false });
        }
      }
    });

    ws.on('close', () => {
      if (authTimer) {
        clearTimeout(authTimer);
        authTimer = null;
      }
      if (!ws.isAuthenticated) return;
      const room = rooms.get(ws.roomId);
      if (!room) return;

      if (ws.role === 'host') {
        if (room.host === ws) {
          room.host = null;
          broadcastToClients(room, JSON.stringify({ type: 'host_status', online: false }));
          logger.log(`[relay] Host disconnected from room "${ws.roomId}"`);
        }
      } else if (ws.role === 'client') {
        room.clients.delete(ws);
        if (room.host && room.host.readyState === WebSocket.OPEN) {
          sendJson(room.host, { type: 'client_status', count: room.clients.size });
        }
        logger.log(`[relay] Client disconnected from room "${ws.roomId}"`);
      }

      cleanupRoomIfEmpty(ws.roomId);
    });

    ws.on('error', (err) => {
      logger.error('[relay] WebSocket error:', err.message);
    });
  });

  const heartbeat = setInterval(() => {
    for (const ws of wss.clients) {
      if (ws.isAlive === false) {
        ws.terminate();
        continue;
      }
      ws.isAlive = false;
      ws.ping();
    }
  }, HEARTBEAT_INTERVAL_MS);

  wss.on('close', () => {
    clearInterval(heartbeat);
  });

  return {
    httpServer,
    wss,
    start: () =>
      new Promise((resolve) => {
        httpServer.listen(port, '0.0.0.0', () => {
          const addr = httpServer.address();
          const actualPort = typeof addr === 'object' && addr ? addr.port : port;
          logger.log(`[relay] S.Connector Relay listening on port ${actualPort}`);
          resolve(actualPort);
        });
      }),
    stop: () =>
      new Promise((resolve) => {
        clearInterval(heartbeat);
        for (const ws of wss.clients) {
          ws.terminate();
        }
        wss.close(() => {
          httpServer.close(() => resolve());
        });
      }),
  };
}

// Start automatically when run directly
const isMainModule =
  Boolean(process.argv[1]) && import.meta.url === pathToFileURL(process.argv[1]).href;

if (isMainModule) {
  const server = createRelayServer();
  server.start();
}
