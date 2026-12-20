/* Operator Fleet Map (used by /operator/ Overview and /operator/fleet/ Live Fleet). */
"use strict";

(() => {
  const mapEl = document.getElementById("operator-fleet-map") || document.getElementById("operator-overview-map");
  const dataEl = document.getElementById("operator-tracking-data");
  if (!mapEl || !dataEl || !window.L) return;

  const byId = (id) => document.getElementById(id);
  const setText = (id, value) => {
    const el = byId(id);
    if (el) el.textContent = value;
  };

  const snapshot = JSON.parse(dataEl.textContent);
  let buses = Array.isArray(snapshot.buses) ? snapshot.buses : [];
  let activeFilter = "ALL";
  let selectedCode = mapEl.dataset.defaultBus || (buses[0]?.vehicle_id ?? null);
  let hasFittedOnce = false;

  const defaultCenter = Array.isArray(snapshot.center) ? snapshot.center : [24.7471, 90.4203];
  const defaultZoom = Number.isFinite(Number(snapshot.zoom)) ? Number(snapshot.zoom) : 13;
  const fallbackTileUrl = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}";
  const fallbackAttribution = 'Tiles &copy; <a href="https://www.esri.com/">Esri</a> &mdash; OpenStreetMap contributors';

  const map = L.map(mapEl, { zoomControl: false }).setView(defaultCenter, defaultZoom);
  L.control.zoom({ position: "topright" }).addTo(map);
  const primaryTileUrl = snapshot.tile_url || fallbackTileUrl;
  let switchedToFallback = primaryTileUrl === fallbackTileUrl;
  const tileLayer = L.tileLayer(primaryTileUrl, {
    maxZoom: 19,
    attribution: snapshot.tile_attribution || fallbackAttribution,
  }).addTo(map);
  tileLayer.on("tileerror", () => {
    if (switchedToFallback) return;
    switchedToFallback = true;
    tileLayer.setUrl(fallbackTileUrl);
  });

  const markersLayer = L.layerGroup().addTo(map);
  const routeLayer = L.layerGroup().addTo(map);
  const markerByCode = new Map();

  const busIconHtml = `<div class="bus-marker-badge"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><rect x="4" y="3" width="16" height="16" rx="2"/><path d="M4 11h16M8 3v8m8-8v8M7 19v2m10-2v2"/><circle cx="8" cy="15" r="1"/><circle cx="16" cy="15" r="1"/></svg></div>`;

  function formatRelative(iso) {
    if (!iso) return "No GPS";
    const sec = Math.max(0, Math.floor((Date.now() - Date.parse(iso)) / 1000));
    if (sec < 60) return `${sec} sec ago`;
    if (sec < 3600) return `${Math.floor(sec / 60)} min ago`;
    return `${Math.floor(sec / 3600)} hr ago`;
  }

  function updateDrawer(bus) {
    if (!byId("drawer-vehicle-code") || !bus) return;
    setText("drawer-vehicle-code", bus.vehicle_id);
    setText("drawer-registration", bus.registration || "—");
    setText("drawer-route", bus.route ? `${bus.route.origin} → ${bus.route.destination}` : "Unassigned");
    const pos = bus.position;
    setText("drawer-speed", pos ? `${Math.round(pos.speed)} km/h` : "0 km/h");
    setText("drawer-heading", pos ? `${Math.round(pos.heading)}°` : "—");
    setText(
      "drawer-location",
      pos ? `${Number(pos.latitude).toFixed(4)}, ${Number(pos.longitude).toFixed(4)}` : "—"
    );
    setText("drawer-last-gps", pos ? formatRelative(pos.timestamp) : "No GPS");
    setText("drawer-gnss", bus.gnss || "3D Fix");
    setText("drawer-satellites", bus.satellites !== undefined ? String(bus.satellites) : "—");
    setText("drawer-hdop", bus.hdop || "—");
    const occ = bus.occupied_seats ?? "—";
    const cap = bus.capacity ?? 40;
    setText("drawer-occupancy", `${occ} / ${cap}`);
    setText(
      "drawer-available",
      bus.available_seats !== undefined && bus.available_seats !== null ? `${bus.available_seats} seats` : "—"
    );

    const badge = byId("drawer-status-badge");
    if (badge) {
      const tone =
        bus.status === "ON_ROUTE"
          ? "success"
          : bus.status === "DELAYED"
          ? "warning"
          : bus.status === "OFFLINE"
          ? "danger"
          : "info";
      badge.className = `st-badge st-badge--${tone}`;
      badge.innerHTML = `<span class="st-badge-dot"></span>${bus.status_label || bus.status || "Active"}`;
    }

    const occLink = byId("drawer-occupancy-link");
    if (occLink) {
      occLink.href = `/operator/occupancy/?vehicle=${encodeURIComponent(bus.vehicle_id)}`;
    }

    document.querySelectorAll("[data-drawer-bus]").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.drawerBus === bus.vehicle_id);
    });
  }

  function drawRoute(bus) {
    routeLayer.clearLayers();
    if (!bus?.route?.stops?.length) return;
    const coords = [];
    for (const stop of bus.route.stops) {
      if (!Number.isFinite(Number(stop.latitude)) || !Number.isFinite(Number(stop.longitude))) continue;
      const pt = [Number(stop.latitude), Number(stop.longitude)];
      coords.push(pt);
      L.circleMarker(pt, {
        radius: 4.5,
        color: "#1473E6",
        weight: 2,
        fillColor: "#FFFFFF",
        fillOpacity: 1,
      })
        .bindTooltip(stop.name)
        .addTo(routeLayer);
    }
    if (coords.length > 1) {
      L.polyline(coords, { color: "#1473E6", weight: 3, opacity: 0.72, dashArray: "6 6" }).addTo(routeLayer);
    }
  }

  function selectVehicle(code, pan = false) {
    selectedCode = code;
    const bus = buses.find((b) => b.vehicle_id === code);
    if (!bus) return;
    drawRoute(bus);
    updateDrawer(bus);
    for (const [key, marker] of markerByCode) {
      marker.getElement()?.classList.toggle("is-selected", key === code);
    }
    if (pan && markerByCode.has(code)) {
      map.setView(markerByCode.get(code).getLatLng(), Math.max(map.getZoom(), 13), { animate: true });
    }
  }

  function renderMarkers() {
    markersLayer.clearLayers();
    markerByCode.clear();
    const pts = [];

    for (const bus of buses) {
      if (activeFilter !== "ALL" && (bus.status || "ON_ROUTE") !== activeFilter) continue;
      const pos = bus.position;
      if (!pos || !Number.isFinite(Number(pos.latitude)) || !Number.isFinite(Number(pos.longitude))) continue;
      const pt = [Number(pos.latitude), Number(pos.longitude)];
      pts.push(pt);

      const statusClass =
        bus.status === "DELAYED" ? "is-delayed" : bus.status === "OFFLINE" ? "is-offline" : "";
      const selectedClass = bus.vehicle_id === selectedCode ? "is-selected" : "";
      const icon = L.divIcon({
        className: `bus-map-icon ${statusClass} ${selectedClass}`.trim(),
        iconSize: [34, 34],
        iconAnchor: [17, 17],
        html: busIconHtml,
      });

      const marker = L.marker(pt, { icon, title: bus.vehicle_id }).addTo(markersLayer);
      const routeText = bus.route ? `${bus.route.origin} → ${bus.route.destination}` : "Unassigned";
      marker.bindTooltip(`${bus.vehicle_id} · ${routeText}`, { direction: "top", offset: [0, -18] });
      marker.on("click", () => selectVehicle(bus.vehicle_id, true));
      markerByCode.set(bus.vehicle_id, marker);
    }

    if (pts.length && !hasFittedOnce) {
      hasFittedOnce = true;
      map.fitBounds(L.latLngBounds(pts), { padding: [45, 45], maxZoom: 14 });
    }
  }

  document.querySelectorAll("[data-fleet-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeFilter = btn.dataset.fleetFilter || "ALL";
      hasFittedOnce = false;
      document.querySelectorAll("[data-fleet-filter]").forEach((el) => {
        el.classList.toggle("is-active", el === btn);
      });
      renderMarkers();
    });
  });

  document.querySelectorAll("[data-drawer-bus]").forEach((btn) => {
    btn.addEventListener("click", () => selectVehicle(btn.dataset.drawerBus, true));
  });

  renderMarkers();
  if (selectedCode) {
    selectVehicle(selectedCode, false);
  }

  // Poll /app/live/snapshot/ every 5s so live ESP32 telemetry updates markers & drawer automatically
  const snapshotUrl = mapEl.dataset.snapshotUrl || "/app/live/snapshot/";
  let pollBusy = false;
  async function refreshFleet() {
    if (pollBusy) return;
    pollBusy = true;
    try {
      const resp = await fetch(snapshotUrl, {
        credentials: "same-origin",
        cache: "no-store",
        signal: AbortSignal.timeout(10000),
      });
      if (!resp.ok || !resp.headers.get("Content-Type")?.includes("application/json")) return;
      const fresh = await resp.json();
      if (!Array.isArray(fresh.buses)) return;
      buses = fresh.buses;
      if (!selectedCode || !buses.some((b) => b.vehicle_id === selectedCode)) {
        selectedCode = buses[0]?.vehicle_id ?? null;
      }
      renderMarkers();
      if (selectedCode) updateDrawer(buses.find((b) => b.vehicle_id === selectedCode));
    } catch {
      // Retry on next 5s tick
    } finally {
      pollBusy = false;
    }
  }
  const pollTimer = setInterval(refreshFleet, 5000);
  const tickTimer = setInterval(() => {
    if (selectedCode) updateDrawer(buses.find((b) => b.vehicle_id === selectedCode));
  }, 1000);

  window.addEventListener("pagehide", () => {
    clearInterval(pollTimer);
    clearInterval(tickTimer);
  });
})();
