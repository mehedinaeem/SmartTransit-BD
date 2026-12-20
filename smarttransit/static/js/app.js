"use strict";

(() => {
  const tones = new Set(["info", "success", "warning", "danger"]);
  const requests = new Map();
  const busyTargets = new WeakMap();

  function retireToast(element) {
    const instance = window.bootstrap?.Toast.getInstance(element);
    element.remove();
    if (!instance) return;
    // Let Bootstrap finish any in-flight fade before releasing its DOM reference.
    if (element.classList.contains("showing")) {
      element.addEventListener("shown.bs.toast", () => {
        queueMicrotask(() => window.bootstrap?.Toast.getInstance(element)?.hide());
      }, { once: true });
    } else if (element.classList.contains("show")) {
      instance.hide();
    } else {
      instance.dispose();
    }
  }

  function toast(message, options = {}) {
    const container = document.getElementById("app-toasts");
    const template = document.getElementById("app-toast-template");
    if (!container || !template || !message) return;
    const level = tones.has(options.level) ? options.level : "info";
    const fragment = template.content.cloneNode(true);
    const element = fragment.querySelector(".toast");
    element.dataset.level = level;
    element.querySelector("[data-toast-message]").textContent = String(message);
    element.setAttribute("role", level === "danger" ? "alert" : "status");
    element.setAttribute("aria-live", level === "danger" ? "assertive" : "polite");
    container.append(fragment);
    while (container.children.length > 3) {
      retireToast(container.firstElementChild);
    }
    element.addEventListener("hidden.bs.toast", () => {
      element.remove();
      queueMicrotask(() => window.bootstrap?.Toast.getInstance(element)?.dispose());
    }, { once: true });
    if (window.bootstrap) {
      bootstrap.Toast.getOrCreateInstance(element, { autohide: level !== "danger", delay: 6000 }).show();
    } else {
      element.classList.add("show");
      element.querySelector(".btn-close").addEventListener("click", () => element.remove());
    }
  }

  function openModal({ title = "Details", message = "" } = {}) {
    const element = document.getElementById("app-modal");
    if (!element || !window.bootstrap) return;
    const trigger = document.activeElement;
    element.querySelector("[data-modal-title]").textContent = String(title);
    element.querySelector("[data-modal-body]").textContent = String(message);
    element.addEventListener("hidden.bs.modal", () => {
      if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus({ preventScroll: true });
    }, { once: true });
    bootstrap.Modal.getOrCreateInstance(element).show();
  }

  function showRequestState() {
    const indicator = document.getElementById("app-request-indicator");
    if (indicator) indicator.hidden = requests.size === 0;
  }

  document.addEventListener("htmx:configRequest", (event) => {
    const detail = event.detail;
    if (!detail || ["GET", "HEAD", "OPTIONS"].includes(String(detail.verb).toUpperCase())) return;
    let destination;
    try { destination = new URL(detail.path, window.location.href); } catch { return; }
    if (destination.origin !== window.location.origin) return;
    const token = document.querySelector('meta[name="csrf-token"]')?.content;
    if (token && token !== "NOTPROVIDED") detail.headers["X-CSRFToken"] = token;
  });

  document.addEventListener("htmx:beforeSend", (event) => {
    const { xhr, target } = event.detail;
    if (requests.has(xhr)) return;
    requests.set(xhr, target);
    if (target instanceof Element) {
      const state = busyTargets.get(target) || { count: 0, previous: target.getAttribute("aria-busy") };
      state.count += 1;
      busyTargets.set(target, state);
      target.setAttribute("aria-busy", "true");
    }
    showRequestState();
  });

  document.addEventListener("htmx:afterRequest", (event) => {
    const { xhr } = event.detail;
    if (!requests.has(xhr)) return;
    const target = requests.get(xhr);
    requests.delete(xhr);
    if (target instanceof Element) {
      const state = busyTargets.get(target);
      if (state && --state.count === 0) {
        if (state.previous === null) target.removeAttribute("aria-busy");
        else target.setAttribute("aria-busy", state.previous);
        busyTargets.delete(target);
      }
    }
    showRequestState();
  });

  document.addEventListener("htmx:responseError", (event) => {
    if (!event.defaultPrevented) toast("We couldn’t complete that request.", { level: "danger" });
  });
  document.addEventListener("htmx:sendError", (event) => {
    if (!event.defaultPrevented) toast("Connection interrupted. Check your connection.", { level: "danger" });
  });
  document.addEventListener("htmx:timeout", (event) => {
    if (!event.defaultPrevented) toast("The request timed out.", { level: "warning" });
  });
  document.addEventListener("app:toast", (event) => toast(event.detail?.message, { level: event.detail?.level }));
  document.addEventListener("app:modal", (event) => openModal(event.detail || {}));

  document.addEventListener("click", (event) => {
    const trigger = event.target.closest?.("[data-feature-notice]");
    if (trigger) openModal({ title: trigger.dataset.noticeTitle, message: trigger.dataset.noticeMessage });
  });

  for (const name of ["show.bs.offcanvas", "hidden.bs.offcanvas"]) {
    document.addEventListener(name, (event) => {
      const expanded = name === "show.bs.offcanvas";
      document.querySelectorAll('[data-bs-toggle="offcanvas"]').forEach((button) => {
        if (button.getAttribute("aria-controls") === event.target.id) button.setAttribute("aria-expanded", String(expanded));
      });
    });
  }

  document.addEventListener("alpine:init", () => {
    Alpine.data("navigationGroup", () => ({
      expanded: true,
      toggle() { this.expanded = !this.expanded; },
    }));
    Alpine.data("dismissibleAlert", () => ({
      visible: true,
      dismiss() {
        this.visible = false;
        this.$nextTick(() => document.getElementById("main-content")?.focus({ preventScroll: true }));
      },
    }));
  });

  window.SmartTransit = Object.freeze({ toast, openModal });
})();
