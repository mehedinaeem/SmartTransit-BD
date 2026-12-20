/* Passenger live map. Coordinates stay authoritative; interpolation is visual only. */
(() => {
  "use strict";
  const root = document.getElementById("live-tracking");
  if (!root) return;
  const byId = (id) => document.getElementById(id);
  const text = (id, value) => { byId(id).textContent = value; };
  const notice = (value) => text("map-notice", value);
  if (!window.L) {
    text("connection-status", "Map unavailable");
    notice("The map could not load. Refresh to try again.");
    return;
  }
  const initial = JSON.parse(byId("tracking-data").textContent);
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const map = L.map("vehicle-map", {zoomControl: false}).setView([23.8103, 90.4125], 11);
  L.control.zoom({position: "topright"}).addTo(map);
  const tiles = L.tileLayer(initial.tile_url, {
    maxZoom: 19, attribution: initial.tile_attribution,
  }).addTo(map);
  tiles.on("tileerror", () => notice("Map tiles are unavailable. Bus positions will continue updating; check your connection."));
  const routeLayer = L.layerGroup().addTo(map);
  const buses = new Map();
  let selected = null, following = false, staleAfter = initial.stale_after_seconds;
  let clockOffset = Date.parse(initial.server_time) - Date.now();
  let socket, reconnectTimer, heartbeatTimer, lastPong = 0, attempts = 0;
  let stopped = false, snapshotBusy = false, snapshotTimer, watchId = null, passengerMarker, accuracyCircle;
  let frame = null;
  const busIcon = L.divIcon({className: "bus-map-icon", iconSize: [34, 34], iconAnchor: [17, 17],
    html: '<div class="bus-bearing"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><rect x="5" y="3" width="14" height="17" rx="3"/><path d="M5 11h14M8 6h8M8 20v2m8-2v2"/><circle cx="8.5" cy="16" r="1"/><circle cx="15.5" cy="16" r="1"/></svg></div>'});
  const now = () => Date.now() + clockOffset;
  const age = (position) => position ? Math.max(0, (now() - Date.parse(position.timestamp)) / 1000) : Infinity;
  const stale = (position) => !position || !position.gps_fix || age(position) >= staleAfter;
  const coordinatesValid = (p) => Number.isFinite(p.latitude) && Math.abs(p.latitude) <= 90 && Number.isFinite(p.longitude) && Math.abs(p.longitude) <= 180;
  const positionValid = (p) => p && p.type === "vehicle.location" && typeof p.vehicle_id === "string" && coordinatesValid(p)
    && p.gps_fix === true && Number.isFinite(p.speed) && p.speed >= 0 && Number.isFinite(p.heading) && p.heading >= 0 && p.heading < 360
    && Number.isFinite(Date.parse(p.timestamp)) && Number.isFinite(Date.parse(p.received_at));
  const newer = (a, b) => !b || Date.parse(a.timestamp) > Date.parse(b.timestamp)
    || (Date.parse(a.timestamp) === Date.parse(b.timestamp) && Date.parse(a.received_at) > Date.parse(b.received_at));
  function streamState(state, label) {
    byId("connection-status").dataset.state = state;
    text("connection-status", label);
  }
  function setFollowing(value) {
    following = Boolean(value);
    byId("follow-bus").setAttribute("aria-pressed", String(following));
    byId("follow-bus").textContent = following ? "Following bus" : "Follow bus";
  }
  map.on("dragstart", () => setFollowing(false));
  function selectBus(code, center = true) {
    selected = buses.has(code) ? code : null;
    byId("bus-select").value = selected || "";
    routeLayer.clearLayers();
    const bus = buses.get(selected);
    byId("selected-bus").hidden = !bus;
    byId("bus-empty").hidden = Boolean(bus);
    setFollowing(false);
    if (bus) {
      text("bus-code", code);
      text("bus-route", bus.route ? `${bus.route.origin} → ${bus.route.destination}` : "No active route assigned");
      text("bus-destination", bus.route?.destination || "Not assigned");
      text("bus-seats", Number.isInteger(bus.available_seats) ? String(bus.available_seats) : "Unavailable");
      text("bus-next-stop", bus.next_stop || "Unavailable");
      const stops = bus.route?.stops || [];
      byId("route-stops").replaceChildren();
      for (const stop of stops) {
        const item = document.createElement("li"); item.textContent = stop.name;
        byId("route-stops").append(item);
        if (coordinatesValid(stop)) {
          const label = document.createElement("span"); label.textContent = stop.name;
          L.circleMarker([stop.latitude, stop.longitude], {radius: 5, color: "#1473e6", weight: 2, fillColor: "#fff", fillOpacity: 1})
            .bindTooltip(label).addTo(routeLayer);
        }
      }
      const points = stops.filter(coordinatesValid).map((s) => [s.latitude, s.longitude]);
      if (points.length > 1) L.polyline(points, {color: "#1473e6", weight: 3, dashArray: "7 7", opacity: .7}).addTo(routeLayer);
      if (!stops.length) {
        const item = document.createElement("li"); item.textContent = "No stops configured"; byId("route-stops").append(item);
      }
      if (center && bus.marker) map.setView(bus.marker.getLatLng(), Math.max(map.getZoom(), 14));
      else if (center && points.length) map.fitBounds(points, {padding: [40, 60], maxZoom: 14});
    }
    refreshStatus();
  }
  function refreshStatus() {
    for (const [code, bus] of buses) {
      const element = bus.marker?.getElement();
      element?.classList.toggle("is-stale", stale(bus.position));
      element?.classList.toggle("is-selected", selected === code);
    }
    const bus = buses.get(selected);
    byId("follow-bus").disabled = !bus?.marker || stale(bus.position);
    if (!bus) return;
    const isStale = stale(bus.position);
    if (isStale && following) setFollowing(false);
    text("gps-status", !bus.position ? "No GPS" : isStale ? "GPS stale" : "Live");
    byId("gps-status").dataset.state = isStale ? "stale" : "live";
    text("bus-speed", bus.position && !isStale ? `${Math.round(bus.position.speed)} km/h` : "—");
    const seconds = Math.floor(age(bus.position));
    text("bus-updated", !bus.position ? "No position yet" : seconds < 60 ? `${seconds} sec ago` : seconds < 3600 ? `${Math.floor(seconds / 60)} min ago` : `${Math.floor(seconds / 3600)} hr ago`);
    byId("bus-updated").title = bus.position ? `GNSS: ${bus.position.timestamp}; received: ${bus.position.received_at}` : "";
  }
  function renderFrame(time) {
    frame = null;
    let active = false;
    for (const bus of buses.values()) {
      if (!bus.animation) continue;
      const a = bus.animation;
      const t = Math.min(1, Math.max(0, (time - a.start) / a.duration));
      const eased = t * (2 - t);
      bus.marker.setLatLng([a.from.lat + (a.to[0] - a.from.lat) * eased, a.from.lng + (a.to[1] - a.from.lng) * eased]);
      bus.visualHeading = a.headingFrom + a.headingDelta * eased;
      const bearing = bus.marker.getElement()?.querySelector(".bus-bearing");
      if (bearing) bearing.style.transform = `rotate(${bus.visualHeading}deg)`;
      if (following && bus.code === selected) map.panTo(bus.marker.getLatLng(), {animate: false});
      if (t === 1) bus.animation = null; else active = true;
    }
    if (active) frame = requestAnimationFrame(renderFrame);
  }
  function acceptPosition(position, animate = true) {
    if (!positionValid(position)) return;
    let bus = buses.get(position.vehicle_id);
    if (!bus) {
      // Metadata and eligibility come from the authenticated snapshot, not arbitrary events.
      refreshSnapshot();
      return;
    }
    if (!newer(position, bus.position)) return;
    const oldPosition = bus.position;
    bus.position = position;
    const point = [position.latitude, position.longitude];
    if (!bus.marker) {
      bus.marker = L.marker(point, {icon: busIcon, title: bus.code, keyboard: true}).addTo(map);
      const label = document.createElement("span"); label.textContent = bus.code;
      bus.marker.bindTooltip(label, {direction: "top", offset: [0, -19]});
      bus.marker.on("click", () => selectBus(bus.code));
      bus.visualHeading = position.heading;
    }
    // Interpolate the shortest heading arc; do not change Leaflet's positioning transform.
    const delta = ((position.heading - (bus.visualHeading % 360) + 540) % 360) - 180;
    const duration = animate && oldPosition && !stale(oldPosition) && !reducedMotion.matches ? 1000 : 0;
    bus.animation = {from: bus.marker.getLatLng(), to: point, start: performance.now(), duration: duration || 1,
      headingFrom: bus.visualHeading, headingDelta: delta};
    if (!frame) frame = requestAnimationFrame(renderFrame);
    refreshStatus();
  }
  function applySnapshot(data) {
    if (!Array.isArray(data.buses)) throw new Error("Invalid snapshot");
    staleAfter = data.stale_after_seconds;
    clockOffset = Date.parse(data.server_time) - Date.now();
    const present = new Set(data.buses.map((bus) => bus.vehicle_id));
    for (const [code, bus] of buses) if (!present.has(code)) {
      if (bus.marker) map.removeLayer(bus.marker);
      buses.delete(code);
    }
    const options = [new Option("Select a bus", "")];
    for (const incoming of data.buses) {
      let bus = buses.get(incoming.vehicle_id);
      if (!bus) { bus = {code: incoming.vehicle_id, position: null, marker: null}; buses.set(bus.code, bus); }
      bus.route = incoming.route; bus.available_seats = incoming.available_seats; bus.next_stop = incoming.next_stop;
      options.push(new Option(bus.code, bus.code));
      if (incoming.position) acceptPosition(incoming.position, false);
    }
    byId("bus-select").replaceChildren(...options);
    const wasFollowing = following;
    selectBus(selected, false);
    if (wasFollowing && !byId("follow-bus").disabled) setFollowing(true);
    if (!buses.size) notice("No active buses yet. Vehicles will appear when the fleet is configured.");
    else if (![...buses.values()].some((bus) => bus.position)) notice("Waiting for GPS. Select a bus to view its route.");
    else notice("Select a bus to see its journey. Dimmed buses have stale GPS.");
  }
  async function refreshSnapshot() {
    if (stopped || snapshotBusy) return;
    snapshotBusy = true;
    try {
      const response = await fetch(root.dataset.snapshotUrl, {credentials: "same-origin", cache: "no-store", signal: AbortSignal.timeout(10000)});
      if (response.redirected || response.status === 401 || response.status === 403) {
        stop(); streamState("disconnected", "Sign in again"); notice("Your session has ended. Sign in again to continue tracking."); return;
      }
      if (!response.ok || !response.headers.get("Content-Type")?.includes("application/json")) throw new Error("Snapshot unavailable");
      applySnapshot(await response.json());
    } catch (error) {
      if (!stopped) notice("Latest positions could not be refreshed. Reconnecting updates will be retried.");
    } finally { snapshotBusy = false; }
  }
  function connect() {
    if (stopped) return;
    streamState(attempts ? "reconnecting" : "connecting", attempts ? "Reconnecting" : "Connecting");
    try { socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/vehicles/`); }
    catch (error) { scheduleReconnect(); return; }
    const current = socket;
    const handshakeTimeout = setTimeout(() => { if (current.readyState === WebSocket.CONNECTING) current.close(); }, 10000);
    current.onopen = () => {
      clearTimeout(handshakeTimeout); attempts = 0; lastPong = Date.now(); streamState("connected", "Connected");
      refreshSnapshot();
      heartbeatTimer = setInterval(() => {
        if (Date.now() - lastPong > 65000) { current.close(); return; }
        if (current.readyState === WebSocket.OPEN) current.send(JSON.stringify({type: "ping"}));
      }, 30000);
    };
    current.onmessage = ({data}) => {
      try { const event = JSON.parse(data); if (event.type === "pong") lastPong = Date.now(); else if (event.type === "vehicle.location") acceptPosition(event); }
      catch (error) { /* Ignore malformed stream frames; the next good sample can recover. */ }
    };
    current.onerror = () => { if (current.readyState === WebSocket.OPEN) current.close(); };
    current.onclose = (event) => {
      clearTimeout(handshakeTimeout); clearInterval(heartbeatTimer);
      if (stopped) return;
      streamState("disconnected", "Disconnected");
      if (event.code === 4401 || event.code === 4403) { stop(); streamState("disconnected", "Sign in again"); return; }
      scheduleReconnect();
    };
  }
  function scheduleReconnect() {
    if (stopped || reconnectTimer) return;
    const delay = Math.min(30000, 1000 * 2 ** Math.min(attempts++, 5)) + Math.random() * 500;
    reconnectTimer = setTimeout(() => { reconnectTimer = null; connect(); }, delay);
  }
  byId("bus-select").addEventListener("change", (event) => selectBus(event.target.value));
  byId("follow-bus").addEventListener("click", () => {
    setFollowing(!following);
    const bus = buses.get(selected);
    if (following && bus?.marker) map.setView(bus.marker.getLatLng(), Math.max(map.getZoom(), 15));
  });
  function fitBuses() {
    const points = [...buses.values()].filter((bus) => bus.marker).map((bus) => bus.marker.getLatLng());
    setFollowing(false);
    if (points.length) map.fitBounds(L.latLngBounds(points), {padding: [60, 70], maxZoom: 14});
    else notice("Waiting for the first GPS position. You can still select a route from the list.");
  }
  byId("fit-buses").addEventListener("click", fitBuses);
  byId("recenter-map").addEventListener("click", () => {
    if (!navigator.geolocation) { text("location-status", "Your browser does not support location access."); return; }
    if (passengerMarker) { setFollowing(false); map.setView(passengerMarker.getLatLng(), 15); return; }
    text("location-status", "Waiting for location permission…");
    if (watchId !== null) return;
    watchId = navigator.geolocation.watchPosition(({coords}) => {
      const point = [coords.latitude, coords.longitude];
      const first = !passengerMarker;
      if (!passengerMarker) {
        accuracyCircle = L.circle(point, {radius: coords.accuracy, color: "#1473e6", weight: 1, fillOpacity: .08}).addTo(map);
        passengerMarker = L.circleMarker(point, {radius: 7, color: "#fff", weight: 3, fillColor: "#1473e6", fillOpacity: 1}).bindTooltip("Your location").addTo(map);
      } else { passengerMarker.setLatLng(point); accuracyCircle.setLatLng(point).setRadius(coords.accuracy); }
      if (first) { setFollowing(false); map.setView(point, 15); }
      text("location-status", `Your location · accuracy about ${Math.round(coords.accuracy)} m. Not sent to SmartTransit.`);
    }, (error) => {
      text("location-status", error.code === 1 ? "Location permission denied. Enable it in your browser to recenter on yourself." : "Your location is unavailable. Check GPS and try again.");
      navigator.geolocation.clearWatch(watchId); watchId = null;
    }, {enableHighAccuracy: true, timeout: 15000, maximumAge: 30000});
  });
  function stop() {
    stopped = true; clearTimeout(reconnectTimer); reconnectTimer = null;
    clearInterval(heartbeatTimer); clearInterval(snapshotTimer); clearInterval(statusTimer);
    if (frame) cancelAnimationFrame(frame);
    if (watchId !== null) navigator.geolocation.clearWatch(watchId);
    if (socket && socket.readyState < WebSocket.CLOSING) socket.close();
  }
  applySnapshot(initial);
  fitBuses();
  const requestedBus = new URLSearchParams(window.location.search).get('bus');
  if (requestedBus && buses.has(requestedBus)) selectBus(requestedBus);
  const statusTimer = setInterval(refreshStatus, 1000);
  snapshotTimer = setInterval(refreshSnapshot, 60000);
  connect();
  window.addEventListener("pagehide", stop);
  window.addEventListener("pageshow", (event) => { if (event.persisted) location.reload(); });
  window.addEventListener("online", () => { if (!stopped && socket?.readyState === WebSocket.CLOSED) { clearTimeout(reconnectTimer); reconnectTimer = null; connect(); } });
})();
