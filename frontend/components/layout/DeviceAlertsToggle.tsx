"use client";

import { useEffect, useState } from "react";
import toast from "react-hot-toast";
import { BellRing, BellOff } from "lucide-react";
import { currentSubscription, disablePush, enablePush, pushConfig, pushSupported } from "@/lib/push";

type State = "hidden" | "off" | "on" | "busy";

/**
 * "Device alerts" switch in the notifications menu. Renders nothing unless the
 * server has push enabled and this browser can receive it.
 */
export default function DeviceAlertsToggle() {
  const [state, setState] = useState<State>("hidden");
  const [publicKey, setPublicKey] = useState<string | null>(null);

  useEffect(() => {
    if (!pushSupported()) return;
    let cancelled = false;
    Promise.all([pushConfig(), currentSubscription()])
      .then(([config, subscription]) => {
        if (cancelled || !config.enabled || !config.publicKey) return;
        setPublicKey(config.publicKey);
        setState(subscription ? "on" : "off");
      })
      .catch(() => { /* the API being unreachable just hides the option */ });
    return () => { cancelled = true; };
  }, []);

  if (state === "hidden" || !publicKey) return null;

  const toggle = async () => {
    const wasOn = state === "on";
    setState("busy");
    try {
      if (wasOn) {
        await disablePush();
        setState("off");
        toast.success("Device alerts turned off on this device.");
      } else {
        await enablePush(publicKey);
        setState("on");
        toast.success("Device alerts turned on for emergencies and missed doses.");
      }
    } catch (err) {
      setState(wasOn ? "on" : "off");
      toast.error(err instanceof Error ? err.message : "Could not change device alerts.");
    }
  };

  const on = state === "on";
  return (
    <button
      type="button"
      onClick={toggle}
      disabled={state === "busy"}
      aria-pressed={on}
      style={{
        marginTop: "12px", width: "100%", display: "flex", alignItems: "center", gap: "8px",
        padding: "10px 12px", borderRadius: "10px", cursor: "pointer", fontSize: "0.8rem", fontWeight: 600,
        border: "1px solid rgba(123,196,196,0.35)", background: on ? "rgba(123,196,196,0.12)" : "transparent",
        color: "var(--primary-dark)", textAlign: "left",
      }}
    >
      {on ? <BellRing size={16} style={{ color: "var(--accent-teal)" }} /> : <BellOff size={16} />}
      <span style={{ flex: 1 }}>
        {state === "busy" ? "Updating…" : on ? "Device alerts are on" : "Turn on device alerts"}
        <span style={{ display: "block", fontWeight: 400, fontSize: "0.72rem", color: "var(--text-secondary)" }}>
          Emergencies and missed doses, even when the app is closed.
        </span>
      </span>
    </button>
  );
}
