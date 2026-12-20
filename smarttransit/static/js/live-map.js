/* Passenger Live Tracking Map (Leaflet + OpenStreetMap + Floating Bus Panel). */
"use strict";

(() => {
  const root = document.getElementById("live-tracking");
  if (!root) return;

  const byId = (id) => document.getElementById(id);
  const setText = (id, value) => {
    const el = byId(id);
    if (el) el.textContent = value;
  };

  if (!window.L) {
    setText("connection-status", "Map library unavailable");
    return;
  }

  const dataScript = byId("tracking-data");
  if (!dataScript) return;
  const initial = JSON.parse(dataScript.textContent);
  const isDemo = Boolean(initial.is_demo_data);
  const staleAfter = initial.stale_after_seconds || 120;
  let clockOffset = Date.parse(initial.server_time) - Date.now();

  const defaultCenter = Array.isArray(initial.center) ? initial.center : [24.7471, 90.4203];
  const defaultZoom = Number.isFinite(Number(initial.zoom)) ? Number(initial.zoom) : 13;
  const fallbackTileUrl = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}";
  const fallbackAttribution = 'Tiles &copy; <a href="https://www.esri.com/">Esri</a> &mdash; OpenStreetMap contributors';

  const map = L.map("vehicle-map", { zoomControl: false }).setView(defaultCenter, defaultZoom);
  L.control.zoom({ position: "topright" }).addTo(map);
  const primaryTileUrl = initial.tile_url || fallbackTileUrl;
  let switchedToFallback = primaryTileUrl === fallbackTileUrl;
  const tileLayer = L.tileLayer(primaryTileUrl, {
    maxZoom: 19,
    attribution: initial.tile_attribution || fallbackAttribution,
  }).addTo(map);
  tileLayer.on("tileerror", () => {
    if (switchedToFallback) return;
    switchedToFallback = true;
    tileLayer.setUrl(fallbackTileUrl);
  });

  const routeLayer = L.layerGroup().addTo(map);
  const buses = new Map();
  let selectedCode = null;
  let following = false;
  let panelOpen = window.matchMedia("(min-width: 768px)").matches;
  let passengerMarker = null;
  let accuracyCircle = null;
  let watchId = null;

  const busIconHtml = `<div class="bus-marker-badge"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><rect x="4" y="3" width="16" height="16" rx="2"/><path d="M4 11h16M8 3v8m8-8v8M7 19v2m10-2v2"/><circle cx="8" cy="15" r="1"/><circle cx="16" cy="15" r="1"/></svg></div>`;

  const nowMs = () => Date.now() + clockOffset;
  const ageSeconds = (pos) => (pos ? Math.max(0, Math.floor((nowMs() - Date.parse(pos.timestamp)) / 1000)) : null);
  const isStale = (pos) => !pos || !pos.gps_fix || ageSeconds(pos) >= staleAfter;
  const validCoord = (p) => p && Number.isFinite(Number(p.latitude)) && Number.isFinite(Number(p.longitude));

  function formatAge(seconds) {
    if (seconds === null) return "No GPS";
    if (seconds < 60) return `${seconds} sec ago`;
    if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
    return `${Math.floor(seconds / 3600)} hr ago`;
  }

  function setStreamBadge(state, label) {
    const el = byId("connection-status");
    if (!el) return;
    el.dataset.state = state;
    el.textContent = label;
  }

  function setFollowing(value) {
    following = Boolean(value);
    const btn = byId("follow-bus");
    if (!btn) return;
    btn.setAttribute("aria-pressed", String(following));
    btn.textContent = following ? "Following Bus" : "Follow Bus";
    btn.classList.toggle("btn-primary", following);
    btn.classList.toggle("btn-outline-secondary", !following);
  }

  function setPanelOpen(open) {
    panelOpen = Boolean(open);
    const panel = byId("selected-bus-panel");
    const mini = byId("bus-mini-pill");
    const hasBus = Boolean(buses.get(selectedCode));
    if (panel) panel.hidden = !hasBus || !panelOpen;
    if (mini) {
      mini.hidden = !hasBus || panelOpen;
      mini.setAttribute("aria-expanded", String(panelOpen));
    }
  }

  map.on("dragstart", () => setFollowing(false));
  map.on("click", () => {
    if (window.matchMedia("(max-width: 767px)").matches && panelOpen) {
      setPanelOpen(false);
    }
  });

  function updatePanel() {
    const bus = buses.get(selectedCode);
    const panel = byId("selected-bus-panel");
    const mini = byId("bus-mini-pill");
    if (!panel) return;
    if (!bus) {
      panel.hidden = true;
      if (mini) mini.hidden = true;
      return;
    }
    panel.hidden = !panelOpen;
    if (mini) {
      mini.hidden = panelOpen;
      mini.setAttribute("aria-expanded", String(panelOpen));
    }

    const pos = bus.position;
    const stale = isStale(pos);
    const speedLabel = pos && !stale ? `${Math.round(pos.speed)} km/h` : "0 km/h";
    const statusText = stale ? "GPS Stale" : (bus.status_label || "Live");

    setText("mini-code", bus.vehicle_id);
    setText("mini-meta", `${statusText} · ${speedLabel} · ${formatAge(ageSeconds(pos))}`);
    const miniDot = byId("mini-dot");
    if (miniDot) {
      miniDot.style.background = stale ? "var(--st-warning)" : "var(--st-success)";
    }

    setText("bus-code", bus.vehicle_id);
    setText("bus-route", bus.route ? `${bus.route.origin} → ${bus.route.destination}` : "Live GPS Tracker");
    setText("bus-eta", bus.eta_minutes !== null && bus.eta_minutes !== undefined ? `${bus.eta_minutes} min` : "—");
    setText("bus-speed", speedLabel);
    setText("bus-seats", Number.isInteger(bus.available_seats) ? `${bus.available_seats} available` : "Unavailable");
    setText("bus-next-stop", bus.next_stop || "—");
    setText("bus-updated", `Last updated ${formatAge(ageSeconds(pos))}`);

    const statusBadge = byId("bus-live-badge");
    if (statusBadge) {
      statusBadge.className = `st-badge ${stale ? "st-badge--warning" : "st-badge--success"}`;
      statusBadge.innerHTML = `<span class="st-badge-dot"></span>${statusText}`;
    }

    const viewLink = byId("view-bus-link");
    if (viewLink) {
      viewLink.href = bus.bus_url || `/app/bus/${encodeURIComponent(bus.vehicle_id)}/`;
    }
    const followBtn = byId("follow-bus");
    if (followBtn) followBtn.disabled = !bus.marker;
  }

  function renderMarkersState() {
    for (const [code, bus] of buses) {
      const el = bus.marker?.getElement();
      if (!el) continue;
      el.classList.toggle("is-selected", code === selectedCode);
      el.classList.toggle("is-stale", isStale(bus.position));
      el.classList.toggle("is-delayed", bus.status === "DELAYED");
      el.classList.toggle("is-offline", bus.status === "OFFLINE");
    }
  }

  function selectBus(code, panToBus = true) {
    selectedCode = buses.has(code) ? code : null;
    const switcher = byId("bus-select");
    if (switcher && switcher.value !== (selectedCode || "")) {
      switcher.value = selectedCode || "";
    }
    routeLayer.clearLayers();
    setFollowing(false);

    const bus = buses.get(selectedCode);
    if (bus && bus.route && Array.isArray(bus.route.stops)) {
      const stopCoords = [];
      for (const stop of bus.route.stops) {
        if (!validCoord(stop)) continue;
        const pt = [Number(stop.latitude), Number(stop.longitude)];
        stopCoords.push(pt);
        L.circleMarker(pt, {
          radius: 5,
          color: "#1473E6",
          weight: 2,
          fillColor: "#FFFFFF",
          fillOpacity: 1,
        })
          .bindTooltip(stop.name, { direction: "top", offset: [0, -6] })
          .addTo(routeLayer);
      }
      if (stopCoords.length > 1) {
        L.polyline(stopCoords, {
          color: "#1473E6",
          weight: 3.5,
          opacity: 0.78,
          dashArray: "7 6",
        }).addTo(routeLayer);
      }
    }

    if (panToBus && bus?.marker) {
      map.setView(bus.marker.getLatLng(), Math.max(map.getZoom(), 13), { animate: true });
    }
    renderMarkersState();
    updatePanel();
  }

  function upsertBus(incoming) {
    let bus = buses.get(incoming.vehicle_id);
    if (!bus) {
      bus = { ...incoming, marker: null };
      buses.set(incoming.vehicle_id, bus);
    } else {
      Object.assign(bus, incoming);
    }
    const pos = bus.position;
    if (pos && validCoord(pos)) {
      const pt = [Number(pos.latitude), Number(pos.longitude)];
      const tooltipText = `${bus.vehicle_id} · ${bus.status_label || "Live"} · ${Math.round(pos.speed)} km/h`;
      if (!bus.marker) {
        const icon = L.divIcon({
          className: "bus-map-icon",
          iconSize: [34, 34],
          iconAnchor: [17, 17],
          html: busIconHtml,
        });
        bus.marker = L.marker(pt, { icon, title: bus.vehicle_id }).addTo(map);
        bus.marker.bindTooltip(tooltipText, { direction: "top", offset: [0, -18] });
        bus.marker.on("click", (ev) => {
          L.DomEvent.stopPropagation(ev);
          selectBus(bus.vehicle_id, true);
          setPanelOpen(true);
        });
      } else {
        bus.marker.setLatLng(pt);
        bus.marker.setTooltipContent(tooltipText);
      }
      if (following && bus.vehicle_id === selectedCode) {
        map.panTo(pt, { animate: true });
      }
    }
  }

  function applySnapshot(snapshot) {
    if (!Array.isArray(snapshot.buses)) return;
    clockOffset = Date.parse(snapshot.server_time) - Date.now();

    const incomingCodes = new Set(snapshot.buses.map((b) => b.vehicle_id));
    for (const [code, bus] of buses) {
      if (!incomingCodes.has(code)) {
        if (bus.marker) map.removeLayer(bus.marker);
        buses.delete(code);
      }
    }

    const switcher = byId("bus-select");
    const options = [];
    for (const incoming of snapshot.buses) {
      upsertBus(incoming);
      const label = incoming.route
        ? `${incoming.vehicle_id} · ${incoming.route.origin} → ${incoming.route.destination}`
        : `${incoming.vehicle_id} · Live GPS`;
      options.push(new Option(label, incoming.vehicle_id));
    }
    if (switcher) {
      switcher.replaceChildren(...options);
      if (selectedCode && incomingCodes.has(selectedCode)) switcher.value = selectedCode;
    }

    const requested = new URLSearchParams(window.location.search).get("bus") || root.dataset.defaultBus;
    if (!selectedCode || !buses.has(selectedCode)) {
      if (requested && buses.has(requested)) {
        selectBus(requested, true);
      } else if (snapshot.buses.length) {
        selectBus(snapshot.buses[0].vehicle_id, true);
      }
    } else {
      renderMarkersState();
      updatePanel();
    }

    if (snapshot.is_demo_data) {
      setStreamBadge("demo", "Demo Telemetry");
    } else {
      const anyLive = [...buses.values()].some((b) => !isStale(b.position));
      setStreamBadge(anyLive ? "connected" : "connecting", anyLive ? "Live GPS" : "Waiting for GPS");
    }
  }

  function fitAllBuses() {
    const pts = [...buses.values()].filter((b) => b.marker).map((b) => b.marker.getLatLng());
    if (pts.length) {
      map.fitBounds(L.latLngBounds(pts), { padding: [55, 65], maxZoom: 13 });
    }
  }

  byId("bus-select")?.addEventListener("change", (e) => {
    selectBus(e.target.value, true);
    setPanelOpen(true);
  });
  byId("bus-mini-pill")?.addEventListener("click", () => setPanelOpen(true));
  byId("close-bus-panel")?.addEventListener("click", () => setPanelOpen(false));
  byId("fit-buses")?.addEventListener("click", () => {
    setFollowing(false);
    fitAllBuses();
  });
  byId("follow-bus")?.addEventListener("click", () => {
    const next = !following;
    setFollowing(next);
    const bus = buses.get(selectedCode);
    if (next && bus?.marker) {
      map.setView(bus.marker.getLatLng(), Math.max(map.getZoom(), 14), { animate: true });
    }
  });

  const recenterBtn = byId("recenter-map");
  function startGeolocation(highAccuracy) {
    if (watchId !== null) {
      navigator.geolocation.clearWatch(watchId);
      watchId = null;
    }
    if (recenterBtn) recenterBtn.disabled = true;
    watchId = navigator.geolocation.watchPosition(
      ({ coords }) => {
        if (recenterBtn) recenterBtn.disabled = false;
        const pt = [coords.latitude, coords.longitude];
        if (!passengerMarker) {
          accuracyCircle = L.circle(pt, {
            radius: Math.min(coords.accuracy, 250),
            color: "#1473E6",
            weight: 1,
            fillOpacity: 0.12,
          }).addTo(map);
          passengerMarker = L.circleMarker(pt, {
            radius: 7,
            color: "#FFFFFF",
            weight: 3,
            fillColor: "#1473E6",
            fillOpacity: 1,
          })
            .bindTooltip("Your location")
            .addTo(map);
          setFollowing(false);
          map.setView(pt, 15, { animate: true });
        } else {
          passengerMarker.setLatLng(pt);
          accuracyCircle.setLatLng(pt).setRadius(Math.min(coords.accuracy, 250));
        }
      },
      (err) => {
        if (watchId !== null) {
          navigator.geolocation.clearWatch(watchId);
          watchId = null;
        }
        // On desktop browsers without GPS hardware, retry with network/Wi-Fi accuracy.
        if (highAccuracy && err.code !== 1) {
          startGeolocation(false);
          return;
        }
        if (recenterBtn) recenterBtn.disabled = false;
        const msg =
          err.code === 1
            ? "Location permission denied. Allow location access in your browser."
            : "Could not determine your location right now. Try again.";
        window.SmartTransit?.toast(msg, { level: "warning" });
      },
      { enableHighAccuracy: highAccuracy, timeout: highAccuracy ? 8000 : 15000, maximumAge: 30000 }
    );
  }

  recenterBtn?.addEventListener("click", () => {
    if (!navigator.geolocation) {
      window.SmartTransit?.toast("Geolocation is not supported by this browser.", { level: "warning" });
      return;
    }
    if (passengerMarker) {
      setFollowing(false);
      map.setView(passengerMarker.getLatLng(), 15, { animate: true });
      return;
    }
    if (watchId !== null) return;
    startGeolocation(true);
  });

  applySnapshot(initial);
  fitAllBuses();

  // Keep relative timestamps ticking every second
  const tickTimer = setInterval(updatePanel, 1000);

  // Poll /app/live/snapshot/ every 5s so live ESP32 GPS packets update the map for all viewers
  let pollBusy = false;
  async function pollSnapshot() {
    if (pollBusy || !root.dataset.snapshotUrl) return;
    pollBusy = true;
    try {
      const resp = await fetch(root.dataset.snapshotUrl, {
        credentials: "same-origin",
        cache: "no-store",
        signal: AbortSignal.timeout(10000),
      });
      if (resp.ok && resp.headers.get("Content-Type")?.includes("application/json")) {
        const fresh = await resp.json();
        applySnapshot(fresh);
      }
    } catch {
      // Transient poll failure; next interval retries automatically.
    } finally {
      pollBusy = false;
    }
  }
  const pollTimer = setInterval(pollSnapshot, 5000);

  // Also connect WebSocket for instant push updates when available
  let ws = null;
  if (!isDemo && window.TransitSocket) {
    ws = new window.TransitSocket("/ws/vehicles/", {
      onStateChange: (state) => {
        if (state === "connected") setStreamBadge("connected", "Live GPS");
      },
      onMessage: (event) => {
        if (event?.type === "vehicle.location") {
          if (buses.has(event.vehicle_id)) {
            const bus = buses.get(event.vehicle_id);
            bus.position = event;
            if (event.satellites !== undefined) bus.satellites = event.satellites;
            if (event.hdop !== undefined && event.hdop !== null) bus.hdop = Number(event.hdop).toFixed(2);
            upsertBus(bus);
            renderMarkersState();
            updatePanel();
          } else {
            pollSnapshot();
          }
        }
      },
    });
    ws.connect();
  }

  window.addEventListener("pagehide", () => {
    clearInterval(tickTimer);
    clearInterval(pollTimer);
    if (watchId !== null) navigator.geolocation.clearWatch(watchId);
    ws?.stop();
  });
})();
