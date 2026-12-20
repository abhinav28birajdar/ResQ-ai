export default {
  poweredByHeader: false,
  devIndicators: false,
  experimental: { cpus: 2 },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          {
            key: "Permissions-Policy",
            value: "camera=(), geolocation=(self), microphone=(self)",
          },
          {
            key: "Content-Security-Policy",
            value:
              "default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'" +
              (process.env.NODE_ENV === "development" ? " 'unsafe-eval'" : "") +
              (process.env.NEXT_PUBLIC_FIREBASE_PROJECT
                ? " https://apis.google.com https://www.google.com https://www.gstatic.com; frame-src https://*.firebaseapp.com https://www.google.com; connect-src https://fcmregistrations.googleapis.com https://*.googleapis.com https://*.firebaseapp.com https://www.google.com"
                : "; connect-src") +
              " 'self' ws://127.0.0.1:* https://tile.openstreetmap.org; worker-src 'self' blob:; img-src 'self' blob: data: https://tile.openstreetmap.org; media-src 'self' blob:",
          },
        ],
      },
    ];
  },
};
