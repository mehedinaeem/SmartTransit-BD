/* No coordinates are requested, invented, or persisted before user permission. */
(() => {
  "use strict";
  const root = document.getElementById("nearby-home");
  if (!root) return;
  const byId = (id) => document.getElementById(id);
  let coordinates = null, controller = null, debounce, expiryTimer, locationExpiryTimer, locating = false;
  const button = byId("nearby-location-button");
  function state(title, description) {
    byId("nearby-state").hidden = false;
    byId("nearby-state-title").textContent = title;
    byId("nearby-state-description").textContent = description;
    byId("nearby-bus-list").hidden = true;
    byId("nearby-bus-list").replaceChildren();
    clearTimeout(expiryTimer);
  }
  function cancelRequest() {
    controller?.abort(); controller = null;
    byId("nearby-bus-results").removeAttribute("aria-busy");
  }
  async function search() {
    clearTimeout(debounce);
    cancelRequest();
    if (coordinates && Date.now() - coordinates.acquiredAt > 60000) coordinates = null;
    if (!coordinates) { state("Location required", "Share or refresh your location using the button above to find nearby buses."); return; }
    const query = byId("destination-search").value.trim();
    if (query.length > 100) { state("Check your search", "Use 100 characters or fewer, then search again."); return; }
    const current = new AbortController(); controller = current;
    const timeout = setTimeout(() => current.abort("timeout"), 10000);
    const params = new URLSearchParams({latitude: coordinates.latitude, longitude: coordinates.longitude,
      radius_km: byId("nearby-radius").value, q: query});
    state("Finding buses…", "Checking fresh GPS positions near you.");
    byId("nearby-bus-results").setAttribute("aria-busy", "true");
    try {
      const response = await fetch(`${root.dataset.apiUrl}?${params}`, {credentials: "same-origin", cache: "no-store", signal: current.signal});
      if (controller !== current) return;
      if (response.status === 401 || response.status === 403) { state("Sign in again", "Your session has ended. Sign in to find nearby buses."); return; }
      if (!response.ok) throw new Error("Request failed");
      const data = await response.json();
      if (controller !== current) return;
      if (!Array.isArray(data.results)) throw new Error("Invalid response");
      if (!data.results.length) {
        state(query ? "No buses match your search" : "No nearby buses right now", "Try a larger radius, another destination, or refresh your location. Vehicles without fresh GPS are excluded."); return;
      }
      const list = byId("nearby-bus-list"); list.replaceChildren();
      const expiryTimes = [];
      for (const bus of data.results) {
        const card = byId("nearby-bus-template").content.cloneNode(true);
        const fill = (name, value) => { card.querySelector(`[data-nearby="${name}"]`).textContent = value; };
        fill("vehicle_id", bus.vehicle_id);
        fill("route", bus.route ? `${bus.route.origin} → ${bus.route.destination}` : "No active route assigned");
        fill("distance", `${Number(bus.distance_km).toFixed(2)} km away`);
        fill("speed", `${Math.round(bus.speed)} km/h`);
        fill("seats", bus.available_seats === null ? "Seat availability unavailable" : `${bus.available_seats} seats available`);
        fill("updated", `GPS updated ${new Date(bus.last_update).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit", second: "2-digit"})}`);
        list.append(card);
        expiryTimes.push(Date.parse(bus.last_update));
      }
      byId("nearby-state").hidden = !data.truncated;
      if (data.truncated) {
        byId("nearby-state-title").textContent = "Showing the closest 100 buses";
        byId("nearby-state-description").textContent = "Narrow the radius or search a destination for more specific results.";
      }
      list.hidden = false;
      // Refresh before fresh cards can silently become stale; server time avoids clock skew.
      const age = Date.parse(data.server_time) - Math.min(...expiryTimes);
      const refreshAfter = Math.max(1000, Math.min(30000, data.stale_after_seconds * 1000 - age));
      expiryTimer = setTimeout(search, refreshAfter);
    } catch (error) {
      if (controller === current) state("Nearby buses couldn’t be loaded", "Check your connection and choose Refresh nearby to try again.");
    } finally {
      clearTimeout(timeout);
      if (controller === current) { controller = null; byId("nearby-bus-results").removeAttribute("aria-busy"); }
    }
  }
  button.addEventListener("click", () => {
    if (locating) return;
    cancelRequest(); clearTimeout(locationExpiryTimer); coordinates = null;
    if (!navigator.geolocation) { state("Location unavailable", "This browser does not support location. Use an HTTPS connection and a browser with location access."); return; }
    locating = true; button.disabled = true;
    state("Finding your location…", "Allow location access when your browser asks.");
    navigator.geolocation.getCurrentPosition(({coords}) => {
      locating = false; button.disabled = false; button.textContent = "Refresh nearby";
      coordinates = {latitude: coords.latitude, longitude: coords.longitude, acquiredAt: Date.now()};
      locationExpiryTimer = setTimeout(() => {
        cancelRequest(); coordinates = null;
        state("Location required", "Refresh your location to keep nearby results accurate.");
      }, 60000);
      search();
    }, (error) => {
      locating = false; button.disabled = false; button.textContent = "Use my location";
      coordinates = null;
      state(error.code === 1 ? "Location required" : "Location unavailable", error.code === 1
        ? "Location permission was denied. Allow location in your browser settings, then choose Use my location."
        : "Your location could not be determined. Check your device location settings and try again.");
    }, {enableHighAccuracy: true, timeout: 15000, maximumAge: 0});
  });
  byId("nearby-search").addEventListener("submit", (event) => { event.preventDefault(); search(); });
  byId("destination-search").addEventListener("input", () => { cancelRequest(); clearTimeout(debounce); debounce = setTimeout(search, 350); });
  byId("nearby-radius").addEventListener("change", search);
  window.addEventListener("pagehide", () => { cancelRequest(); clearTimeout(debounce); clearTimeout(expiryTimer); clearTimeout(locationExpiryTimer); coordinates = null; });
})();
