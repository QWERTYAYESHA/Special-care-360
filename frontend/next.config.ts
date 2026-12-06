import type { NextConfig } from "next";

const isProduction = process.env.NODE_ENV === "production";

function origin(url: string | undefined): string | null {
  try {
    return url ? new URL(url).origin : null;
  } catch {
    return null;
  }
}

/**
 * Content-Security-Policy for production builds. It limits where scripts load
 * from and where the page may send data: Firebase (auth, Firestore, Storage
 * signed links), this app's API, Google sign-in, and the teletherapy video room.
 *
 * Next.js inlines its bootstrap scripts, so script-src needs 'unsafe-inline'
 * (a nonce would make every page dynamically rendered). The inline style={{}}
 * idiom used throughout needs style-src 'unsafe-inline'.
 *
 * Sent as Content-Security-Policy-Report-Only unless CSP_ENFORCE=true at build
 * time: violations are logged in the browser console without blocking anything.
 * Check the console on login, a video session, a document download and Google
 * sign-in, then rebuild with CSP_ENFORCE=true.
 */
function contentSecurityPolicy(): string {
  const api = origin(process.env.NEXT_PUBLIC_API_URL) ?? "http://localhost:8000";
  const authDomain = process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN
    ? `https://${process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN}`
    : "";
  const jitsi = process.env.NEXT_PUBLIC_JITSI_DOMAIN ? `https://${process.env.NEXT_PUBLIC_JITSI_DOMAIN}` : "";
  const videoRooms = ["https://meet.jit.si", "https://8x8.vc", jitsi].filter(Boolean).join(" ");

  return [
    "default-src 'self'",
    "base-uri 'self'",
    "object-src 'none'",
    "frame-ancestors 'none'",
    "form-action 'self'",
    "script-src 'self' 'unsafe-inline' https://apis.google.com",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data: blob: https:",
    `media-src 'self' blob: https://storage.googleapis.com ${api}`,
    `connect-src 'self' ${api} https://*.googleapis.com https://storage.googleapis.com https://apis.google.com`,
    `frame-src ${authDomain} https://accounts.google.com ${videoRooms}`.replace(/\s+/g, " ").trim(),
    "worker-src 'self'",
    "manifest-src 'self'",
  ].join("; ");
}

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  // Camera and microphone are left to the browser default (this origin plus the
  // video-room iframe's allow attribute), so a self-hosted Jitsi domain keeps working.
  { key: "Permissions-Policy", value: "geolocation=(), payment=(), usb=()" },
  ...(isProduction
    ? [
        { key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" },
        {
          key: process.env.CSP_ENFORCE === "true" ? "Content-Security-Policy" : "Content-Security-Policy-Report-Only",
          value: contentSecurityPolicy(),
        },
      ]
    : []),
];

const nextConfig: NextConfig = {
  // The Docker image (frontend/Dockerfile) sets NEXT_OUTPUT=standalone for a
  // minimal server.js; `next start` and local builds are unchanged.
  ...(process.env.NEXT_OUTPUT === "standalone" ? { output: "standalone" as const } : {}),
  allowedDevOrigins: ["127.0.0.1"],
  async headers() {
    return [
      { source: "/(.*)", headers: securityHeaders },
      {
        // The browser must always fetch the latest worker so updates reach users.
        source: "/sw.js",
        headers: [
          { key: "Content-Type", value: "application/javascript; charset=utf-8" },
          { key: "Cache-Control", value: "no-cache, no-store, must-revalidate" },
        ],
      },
    ];
  },
};

export default nextConfig;
