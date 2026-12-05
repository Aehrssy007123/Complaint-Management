import fs from "node:fs";
import path from "node:path";

/**
 * Load ONLY NEXT_PUBLIC_* variables from the single root `.env` file when running locally.
 * Secrets from `.env` are never forwarded to the Next.js browser bundle.
 */
function loadPublicEnvFromRoot() {
  const rootEnvPath = path.resolve(process.cwd(), "../../.env");
  if (!fs.existsSync(rootEnvPath)) {
    return {};
  }

  const publicVars = {};
  const lines = fs.readFileSync(rootEnvPath, "utf8").split(/\r?\n/);
  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    const eqIndex = line.indexOf("=");
    if (eqIndex === -1) continue;
    const key = line.slice(0, eqIndex).trim();
    const value = line.slice(eqIndex + 1).trim();
    if (key.startsWith("NEXT_PUBLIC_") && !process.env[key]) {
      publicVars[key] = value;
    }
  }
  return publicVars;
}

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  env: {
    ...loadPublicEnvFromRoot(),
  },
  async rewrites() {
    const target = process.env.API_PROXY_TARGET?.replace(/\/+$/, "");
    if (!target) {
      return [];
    }
    return [
      {
        source: "/api/v1/:path*",
        destination: `${target}/api/v1/:path*`,
      },
    ];
  },
};

export default nextConfig;
