/* Reusable WebSocket helper with heartbeat and exponential backoff. */
"use strict";

(() => {
  class TransitSocket {
    constructor(path, { onMessage, onStateChange, heartbeatMs = 30000 } = {}) {
      this.path = path;
      this.onMessage = onMessage || (() => {});
      this.onStateChange = onStateChange || (() => {});
      this.heartbeatMs = heartbeatMs;
      this.socket = null;
      this.attempts = 0;
      this.stopped = false;
      this.retryTimer = null;
      this.heartbeatTimer = null;
      this.lastPong = 0;
    }

    buildUrl() {
      const url = new URL(this.path, window.location.origin);
      url.protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
      return url.toString();
    }

    connect() {
      if (this.stopped || !window.WebSocket) return;
      this.onStateChange(this.attempts ? "reconnecting" : "connecting");
      try {
        this.socket = new WebSocket(this.buildUrl());
      } catch {
        this.scheduleRetry();
        return;
      }

      const active = this.socket;
      const timeout = setTimeout(() => {
        if (active.readyState === WebSocket.CONNECTING) active.close();
      }, 8000);

      active.onopen = () => {
        clearTimeout(timeout);
        this.attempts = 0;
        this.lastPong = Date.now();
        this.onStateChange("connected");
        clearInterval(this.heartbeatTimer);
        this.heartbeatTimer = setInterval(() => {
          if (Date.now() - this.lastPong > this.heartbeatMs * 2.2) {
            active.close();
            return;
          }
          if (active.readyState === WebSocket.OPEN) {
            active.send(JSON.stringify({ type: "ping" }));
          }
        }, this.heartbeatMs);
      };

      active.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data);
          if (payload && payload.type === "pong") {
            this.lastPong = Date.now();
            return;
          }
          this.onMessage(payload);
        } catch {
          // Ignore malformed frames
        }
      };

      active.onerror = () => {
        if (active.readyState === WebSocket.OPEN) active.close();
      };

      active.onclose = (event) => {
        clearTimeout(timeout);
        clearInterval(this.heartbeatTimer);
        if (this.stopped) return;
        if ([4401, 4403, 4404].includes(event.code)) {
          this.onStateChange("closed", event.code);
          return;
        }
        this.onStateChange("disconnected", event.code);
        this.scheduleRetry();
      };
    }

    scheduleRetry() {
      if (this.stopped || this.retryTimer) return;
      const delay = Math.min(30000, 1500 * 2 ** Math.min(this.attempts++, 4));
      this.retryTimer = setTimeout(() => {
        this.retryTimer = null;
        this.connect();
      }, delay);
    }

    stop() {
      this.stopped = true;
      clearTimeout(this.retryTimer);
      clearInterval(this.heartbeatTimer);
      if (this.socket && this.socket.readyState < WebSocket.CLOSING) {
        this.socket.close();
      }
    }
  }

  window.TransitSocket = TransitSocket;
})();
