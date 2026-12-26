/** @type {import('next').NextConfig} */
// v3: the browser only talks to this site. /api/... is forwarded to the backend, so the
// session cookie is first-party (SameSite=Lax) and no cross-site CORS is needed.
// Rewrites are fixed at build time, so set API_PROXY_TARGET in the build environment (Vercel
// project settings or the Docker build arg). Fallback on Vercel keeps the existing deployment.
const API_PROXY_TARGET =
  process.env.API_PROXY_TARGET ??
  (process.env.VERCEL ? "https://livequote-api-b3d6.onrender.com" : "http://localhost:8000");
const isProd = process.env.NODE_ENV === "production";

const csp = [
  "default-src 'self'",
  // Next.js 14 injects inline bootstrap scripts; dev mode also needs eval for fast refresh.
  `script-src 'self' 'unsafe-inline'${isProd ? "" : " 'unsafe-eval'"}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "media-src 'self' blob:",
  "font-src 'self' data:",
  "connect-src 'self'",
  "frame-src 'self'",
  "frame-ancestors 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
].join("; ");

const nextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_PROXY_TARGET}/:path*` }];
  },
  async headers() {
    const common = [
      { key: "Content-Security-Policy", value: csp },
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Referrer-Policy", value: "no-referrer" },
      { key: "X-Frame-Options", value: "SAMEORIGIN" },
      { key: "Permissions-Policy", value: "camera=(), geolocation=(), microphone=(self)" },
    ];
    if (isProd) {
      common.push({ key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" });
    }
    return [
      { source: "/:path*", headers: common },
      { source: "/quote/:token*", headers: [{ key: "X-Robots-Tag", value: "noindex, nofollow" }] },
      { source: "/change/:token*", headers: [{ key: "X-Robots-Tag", value: "noindex, nofollow" }] },
    ];
  },
};
export default nextConfig;
