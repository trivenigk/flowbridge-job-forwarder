/**
 * wa-service — lightweight WhatsApp sender for job-forwarder.
 *
 * Talks WhatsApp's protocol directly via Baileys (WebSocket, no browser).
 * Exposes a tiny HTTP API the Python agent calls:
 *   GET  /health        -> { ready, loggedIn, groups, qrPending }
 *   POST /send {to,message} -> { ok, jid } | { ok:false, error }
 *
 * Login modes:
 *   - WA_PHONE_NUMBER set  -> pairing code (8 digits, type on phone)
 *   - WA_PHONE_NUMBER unset -> ASCII QR printed to logs (scan once)
 *
 * Auth state persists to AUTH_DIR so logins survive restarts.
 */

const express = require("express");
const pino = require("pino");
const { Boom } = require("@hapi/boom");
const qrcode = require("qrcode-terminal");
const makeWASocket = require("@whiskeysockets/baileys").default;
const {
  useMultiFileAuthState,
  DisconnectReason,
  fetchLatestBaileysVersion,
  Browsers,
} = require("@whiskeysockets/baileys");

const PORT = parseInt(process.env.PORT || "3000", 10);
const AUTH_DIR = process.env.AUTH_DIR || "./auth";
const PHONE = (process.env.WA_PHONE_NUMBER || "").replace(/[^0-9]/g, ""); // pairing if set
const logger = pino({ level: process.env.LOG_LEVEL || "info" });

let sock = null;
let ready = false;
let lastQR = null;
let groupCache = {}; // subject (lowercased) -> jid
let pairingRequested = false;

async function refreshGroups() {
  try {
    const groups = await sock.groupFetchAllParticipating();
    const map = {};
    for (const jid in groups) {
      const subj = (groups[jid].subject || "").trim().toLowerCase();
      if (subj) map[subj] = jid;
    }
    groupCache = map;
    logger.info({ count: Object.keys(map).length }, "group cache refreshed");
  } catch (e) {
    logger.warn({ err: e.message }, "group refresh failed");
  }
}

async function start() {
  const { state, saveCreds } = await useMultiFileAuthState(AUTH_DIR);
  const { version } = await fetchLatestBaileysVersion();

  sock = makeWASocket({
    version,
    auth: state,
    logger,
    printQRInTerminal: false,
    // Standard fingerprint — custom names cause "couldn't link new device".
    browser: Browsers.macOS("Safari"),
  });

  sock.ev.on("creds.update", saveCreds);

  // Delivery acks — the ground truth. status: 1=pending 2=server 3=delivered 4=read.
  sock.ev.on("messages.update", (updates) => {
    for (const u of updates) {
      if (u.update && typeof u.update.status !== "undefined") {
        logger.info(
          { id: u.key && u.key.id, to: u.key && u.key.remoteJid, status: u.update.status },
          "msg delivery status"
        );
      }
    }
  });

  sock.ev.on("connection.update", async (u) => {
    const { connection, lastDisconnect, qr } = u;

    if (qr) {
      if (PHONE && !sock.authState.creds.registered && !pairingRequested) {
        // Pairing-code login: the qr event is the correct moment to request it.
        pairingRequested = true;
        try {
          const code = await sock.requestPairingCode(PHONE);
          logger.info(
            "==================== PAIRING CODE: %s ====================",
            code
          );
          logger.info(
            "On phone: WhatsApp > Settings > Linked Devices > Link a Device > Link with phone number, then enter the code."
          );
        } catch (e) {
          pairingRequested = false; // allow retry on the next qr event
          logger.error({ err: e.message }, "pairing code request failed");
        }
      } else if (!PHONE) {
        lastQR = qr;
        logger.info("Scan this QR (WhatsApp > Linked Devices > Link a Device):");
        qrcode.generate(qr, { small: true });
      }
    }

    if (connection === "open") {
      ready = true;
      lastQR = null;
      logger.info("WhatsApp connection OPEN — ready to send");
      await refreshGroups();
    }

    if (connection === "close") {
      ready = false;
      const code =
        lastDisconnect && lastDisconnect.error instanceof Boom
          ? lastDisconnect.error.output.statusCode
          : 0;
      const registered = !!(sock && sock.authState && sock.authState.creds && sock.authState.creds.registered);
      const loggedOut = code === DisconnectReason.loggedOut;
      logger.warn({ code, loggedOut, registered }, "connection closed");
      // Only give up when a *registered* device is logged out (genuine unlink).
      // Pre-registration closes happen during pairing — keep reconnecting so the
      // user has time to enter the code.
      if (loggedOut && registered) {
        logger.error(
          "LOGGED OUT — delete the auth volume and re-pair (QR or pairing code)."
        );
      } else {
        setTimeout(() => start().catch((e) => logger.error({ err: e.message }, "reconnect failed")), 3000);
      }
    }
  });
}

async function resolveJid(to) {
  const t = (to || "").trim();
  if (/@(g\.us|s\.whatsapp\.net)$/.test(t)) return t; // already a JID
  if (/^\+?[0-9\s\-().]+$/.test(t)) {
    const digits = t.replace(/[^0-9]/g, "");
    try {
      const res = await sock.onWhatsApp(digits); // verify + get canonical JID
      if (res && res[0] && res[0].exists) {
        logger.info({ number: digits, jid: res[0].jid }, "number verified on WhatsApp");
        return res[0].jid;
      }
      logger.warn({ number: digits, res }, "number NOT on WhatsApp");
      return null;
    } catch (e) {
      logger.warn({ err: e.message, number: digits }, "onWhatsApp lookup failed");
      return digits + "@s.whatsapp.net"; // best-effort fallback
    }
  }
  let jid = groupCache[t.toLowerCase()];
  if (jid) return jid;
  await refreshGroups(); // cache miss -> refresh once, then retry
  return groupCache[t.toLowerCase()] || null;
}

const app = express();
app.use(express.json({ limit: "1mb" }));

app.get("/health", (req, res) => {
  res.json({
    ready,
    loggedIn: !!(sock && sock.authState && sock.authState.creds && sock.authState.creds.registered),
    groups: Object.keys(groupCache).length,
    qrPending: !!lastQR,
  });
});

app.post("/send", async (req, res) => {
  const { to, message } = req.body || {};
  if (!to || !message) {
    return res.status(400).json({ ok: false, error: "missing to/message" });
  }
  if (!ready) {
    return res.status(503).json({ ok: false, error: "not ready (not logged in)" });
  }
  try {
    const jid = await resolveJid(to);
    if (!jid) {
      return res.status(404).json({ ok: false, error: `recipient not found: ${to}` });
    }
    const sent = await sock.sendMessage(jid, { text: message });
    const id = sent && sent.key && sent.key.id;
    logger.info({ to, jid, id }, "message sent (watch for delivery status)");
    return res.json({ ok: true, jid, id });
  } catch (e) {
    logger.error({ err: e.message, to }, "send failed");
    return res.status(500).json({ ok: false, error: e.message });
  }
});

// List resolvable group names — handy for debugging name mismatches.
app.get("/groups", (req, res) => res.json({ groups: Object.keys(groupCache) }));

app.listen(PORT, () => logger.info("wa-service listening on :%d", PORT));
start().catch((e) => {
  logger.error({ err: e.message }, "fatal start error");
  process.exit(1);
});
