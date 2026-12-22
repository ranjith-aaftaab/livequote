/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  async rewrites() {
    // The browser only talks to Vercel; Vercel forwards /api/... to the Render backend.
    return [
      {
        source: "/api/:path*",
        destination: "https://livequote-api-b3d6.onrender.com/:path*",
      },
    ];
  },
};
export default nextConfig;
