// WebSocket and REST client for ProcCity backend

export class ProcCityAPI {
  constructor(onSnapshot, onStatus) {
    this.onSnapshot = onSnapshot;
    this.onStatus = onStatus;
    this.ws = null;
    this.reconnectTimer = null;
  }

  connect() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${proto}//${location.host}/ws`;
    this.onStatus("connecting");

    this.ws = new WebSocket(url);

    this.ws.onopen = () => {
      this.onStatus("connected");
    };

    this.ws.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data);
        if (data.type === "snapshot") {
          this.onSnapshot(data);
        }
      } catch (err) {
        console.error("Failed to parse snapshot:", err);
      }
    };

    this.ws.onclose = () => {
      this.onStatus("disconnected");
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = setTimeout(() => this.connect(), 2000);
    };

    this.ws.onerror = () => {
      this.ws.close();
    };
  }

  async sendAction(pid, action, value = null) {
    const res = await fetch("/api/action", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pid, action, value }),
    });
    return await res.json();
  }

  async fetchHistory(limit = 100) {
    const res = await fetch(`/api/history?limit=${limit}`);
    return await res.json();
  }
}
