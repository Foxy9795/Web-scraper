/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  images: {
    unoptimized: true,
  },
  eslint: {
    ignoreDuringBuilds: true,
  },
  typescript: {
    // Type checking is done in a dedicated tsc --noEmit step
    ignoreBuildErrors: true,
  },
};

export default nextConfig;

