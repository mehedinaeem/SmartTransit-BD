/* Interactive Bus Seat Selection + Sticky Bottom Summary + Live WebSocket Sync. */
"use strict";

(() => {
  const labels = {
    AVAILABLE: "Available",
    RESERVED: "Reserved",
    OCCUPIED: "Occupied",
    BLOCKED: "Blocked",
  };
  const unavailableMessage = "This seat is no longer available. Please choose another seat.";

  function init(root) {
    if (root.dataset.seatPickerReady) return;
    root.dataset.seatPickerReady = "true";

    const map = root.querySelector("[data-seat-map]");
    const selectedSeatEls = root.querySelectorAll("[data-selected-seat]");
    const selectedFareEls = root.querySelectorAll("[data-selected-fare]");
    const proceedBtns = root.querySelectorAll("[data-continue-booking]");
    const notice = root.querySelector("[data-selection-notice]");
    const streamStatus = root.querySelector("[data-seat-stream-status]");
    if (!map) return;

    const buttons = new Map();
    const authoritative = new Map();
    for (const button of map.querySelectorAll("button[data-seat-id]")) {
      buttons.set(button.dataset.seatCode, button);
      authoritative.set(button.dataset.seatCode, {
        final_state: button.dataset.seatState,
        revision: 0,
      });
    }

    let selected = null;
    let selectionEnabled = root.dataset.selectionEnabled !== "false";
    const isDemo = root.dataset.demoMode === "true";

    const setStatus = (text) => {
      if (streamStatus) streamStatus.textContent = text;
    };

    function formatFare(raw) {
      if (!raw) return "—";
      const num = Number(raw);
      if (!Number.isFinite(num)) return "—";
      return Number.isInteger(num) ? `৳${num}` : `৳${num.toFixed(2)}`;
    }

    function renderButton(button) {
      const state = authoritative.get(button.dataset.seatCode);
      if (!state || !labels[state.final_state]) return;
      button.disabled = !selectionEnabled || state.final_state !== "AVAILABLE";
      const isSelected = button === selected;
      const label = isSelected ? "Selected" : labels[state.final_state];
      button.dataset.seatState = isSelected ? "SELECTED" : state.final_state;
      button.setAttribute("aria-pressed", String(isSelected));
      button.setAttribute("aria-label", `Seat ${button.dataset.seatCode}, ${label}`);
      const span = button.querySelector("[data-seat-label]");
      if (span) span.textContent = label;
    }

    function updateSummary(message) {
      const seatLabel = selected ? selected.dataset.seatCode : "None";
      const fareRaw = selected ? selected.dataset.fare : "";
      const hasFare = /^\d+(\.\d{1,2})?$/.test(fareRaw);
      selectedSeatEls.forEach((el) => {
        el.textContent = seatLabel;
      });
      selectedFareEls.forEach((el) => {
        el.textContent = selected ? (hasFare ? formatFare(fareRaw) : "Not configured") : "—";
      });
      proceedBtns.forEach((btn) => {
        btn.disabled = !selected || !hasFare;
      });
      if (notice) {
        notice.textContent =
          message ||
          (selected
            ? `Seat ${selected.dataset.seatCode} selected. Continue to enter passenger details.`
            : "Tap an available seat to continue.");
      }
    }

    function clearSelection(message) {
      const prev = selected;
      selected = null;
      if (prev) renderButton(prev);
      updateSummary(message);
    }

    function selectButton(button) {
      if (!button || button.disabled) return;
      if (button === selected) {
        clearSelection();
        return;
      }
      const prev = selected;
      selected = button;
      if (prev) renderButton(prev);
      renderButton(button);
      updateSummary();
    }

    map.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-seat-id]");
      if (!button || !map.contains(button) || button.disabled) return;
      selectButton(button);
    });

    proceedBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        if (!selected || btn.disabled || !root.dataset.bookingUrl) return;
        const url = new URL(root.dataset.bookingUrl, window.location.origin);
        url.searchParams.set("trip_id", root.dataset.tripId);
        url.searchParams.set("seat_id", selected.dataset.seatId);
        url.searchParams.set("seat", selected.dataset.seatCode);
        window.location.assign(url);
      });
    });

    // Preselect seat if requested (e.g. B3 in demo mode or via query string)
    const preselect = root.dataset.preselectedSeat;
    if (preselect && buttons.has(preselect)) {
      const btn = buttons.get(preselect);
      if (!btn.disabled) selectButton(btn);
    } else {
      updateSummary();
    }

    function applySeatState(state) {
      if (
        !state ||
        state.type !== "seat.state" ||
        !Object.hasOwn(labels, state.final_state) ||
        String(state.trip_id) !== root.dataset.tripId ||
        state.vehicle_id !== root.dataset.vehicleCode
      ) {
        return;
      }
      const button = buttons.get(state.seat_id);
      if (!button) return;
      const revision = state.revision === undefined ? 0 : state.revision;
      if (!Number.isSafeInteger(revision) || revision < 0) return;
      if (revision < authoritative.get(state.seat_id).revision) return;
      authoritative.set(state.seat_id, { final_state: state.final_state, revision });
      if (Object.hasOwn(state, "fare")) button.dataset.fare = state.fare ?? "";
      if (button === selected && (!selectionEnabled || state.final_state !== "AVAILABLE")) {
        clearSelection(unavailableMessage);
      }
      renderButton(button);
      if (button === selected) updateSummary();
    }

    if (isDemo) {
      setStatus("Interactive seat map (Demo preview)");
      return;
    }

    if (root.dataset.occupancyUrl && window.TransitSocket) {
      const wsPath = `${root.dataset.occupancyUrl}?trip_id=${encodeURIComponent(root.dataset.tripId)}`;
      const ws = new window.TransitSocket(wsPath, {
        heartbeatMs: 15000,
        onStateChange: (state, code) => {
          if (state === "connected") setStatus("Live seat updates connected");
          else if (state === "connecting" || state === "reconnecting") setStatus("Connecting to live seat updates…");
          else if (state === "closed" && [4401, 4403, 4404].includes(code)) {
            selectionEnabled = false;
            if (selected) clearSelection(unavailableMessage);
            buttons.forEach(renderButton);
            setStatus(code === 4404 ? "This trip is no longer available." : "Sign in again for live seat updates.");
          } else {
            setStatus("Live updates interrupted. Reconnecting…");
          }
        },
        onMessage: (data) => {
          if (!data || typeof data !== "object") return;
          if (data.type === "seat.state") {
            applySeatState(data);
          } else if (
            data.type === "seat.snapshot" &&
            String(data.trip_id) === root.dataset.tripId &&
            data.vehicle_id === root.dataset.vehicleCode &&
            Array.isArray(data.seats)
          ) {
            selectionEnabled = Boolean(data.selection_enabled);
            data.seats.forEach(applySeatState);
            if (!selectionEnabled && selected) clearSelection(unavailableMessage);
            buttons.forEach(renderButton);
            setStatus(selectionEnabled ? "Live seat updates connected" : "Seat selection is closed for this trip.");
          }
        },
      });
      ws.connect();
      window.addEventListener("pagehide", () => ws.stop(), { once: true });
    }
  }

  function scan() {
    document.querySelectorAll("[data-seat-picker]").forEach(init);
  }
  scan();
  document.addEventListener("htmx:afterSwap", scan);
})();
