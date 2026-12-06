"use client";

import { useEffect } from "react";

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

function topOverlay(): HTMLElement | null {
  const overlays = document.querySelectorAll<HTMLElement>(".modal-overlay");
  return overlays.length ? overlays[overlays.length - 1] : null;
}

function focusables(box: HTMLElement): HTMLElement[] {
  return Array.from(box.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(el => el.offsetParent !== null || el === document.activeElement);
}

/**
 * Keyboard and screen-reader support for every `.modal-overlay > .modal-box`
 * in the app, without touching each modal:
 *  - the box is announced as a modal dialog (named by its first heading);
 *  - focus moves into it on open, stays inside it on Tab, and returns to the
 *    control that opened it on close;
 *  - Escape closes it the same way a click on the backdrop does, which every
 *    modal here already handles.
 */
export default function ModalKeyboardSupport() {
  useEffect(() => {
    const opener = new WeakMap<HTMLElement, Element | null>();
    const known = new Set<HTMLElement>();

    const enhance = () => {
      document.querySelectorAll<HTMLElement>(".modal-overlay .modal-box").forEach(box => {
        if (known.has(box)) return;
        known.add(box);
        opener.set(box, document.activeElement);
        box.setAttribute("role", "dialog");
        box.setAttribute("aria-modal", "true");
        const heading = box.querySelector<HTMLElement>("h1, h2, h3");
        if (heading && !box.hasAttribute("aria-label") && !box.hasAttribute("aria-labelledby")) {
          if (!heading.id) heading.id = `modal-title-${Math.random().toString(36).slice(2, 9)}`;
          box.setAttribute("aria-labelledby", heading.id);
        }
        if (!box.contains(document.activeElement)) {
          const first = focusables(box).find(el => !el.matches("button[aria-label*='lose' i]")) ?? box;
          if (first === box) box.tabIndex = -1;
          first.focus({ preventScroll: true });
        }
      });
      known.forEach(box => {
        if (box.isConnected) return;
        known.delete(box);
        const previous = opener.get(box);
        if (previous instanceof HTMLElement && previous.isConnected) previous.focus({ preventScroll: true });
      });
    };

    const onKey = (event: KeyboardEvent) => {
      const overlay = topOverlay();
      if (!overlay || event.defaultPrevented) return;
      if (event.key === "Escape") {
        event.preventDefault();
        overlay.dispatchEvent(new MouseEvent("click", { bubbles: true }));
        return;
      }
      if (event.key !== "Tab") return;
      const box = overlay.querySelector<HTMLElement>(".modal-box");
      if (!box) return;
      const items = focusables(box);
      if (!items.length) { event.preventDefault(); return; }
      const first = items[0];
      const last = items[items.length - 1];
      const active = document.activeElement;
      if (!box.contains(active)) { event.preventDefault(); first.focus(); }
      else if (event.shiftKey && active === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && active === last) { event.preventDefault(); first.focus(); }
    };

    const observer = new MutationObserver(enhance);
    observer.observe(document.body, { childList: true, subtree: true });
    document.addEventListener("keydown", onKey);
    enhance();
    return () => { observer.disconnect(); document.removeEventListener("keydown", onKey); };
  }, []);

  return null;
}
