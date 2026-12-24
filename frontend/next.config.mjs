/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  devIndicators: false, // the round "N" badge of `next dev`
  skipTrailingSlashRedirect: true,
  experimental: {
    agentUpgrade: "security",
  },
  images: {
    unoptimized: true,
  },
  typescript: {
    ignoreBuildErrors: false,
  },
  async rewrites() {
    const backendUrl = process.env.BACKEND_URL || "http://127.0.0.1:8010";
    return [
      {
        source: "/api/v1/:path*",
        destination: `${backendUrl}/api/v1/:path*`,
      },
    ];
  },
  async redirects() {
    // the self-audit and the raw archive browser are developer dashboards: they are not part of the app people use
    return [
      { source: "/audit", destination: "/settings", permanent: false },
      { source: "/archive", destination: "/settings", permanent: false },
      { source: "/wishlist", destination: "/", permanent: false },
      { source: "/drops", destination: "/new-arrivals", permanent: false },
    ];
  },
};

export default nextConfig;
