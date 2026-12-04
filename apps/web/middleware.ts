import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";

const AUTH_COOKIE_NAME = "shoption_access_token";

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const hasToken = Boolean(request.cookies.get(AUTH_COOKIE_NAME)?.value);

  const isAdminRoute =
    pathname.startsWith("/complaints") || pathname.startsWith("/analytics");

  if (isAdminRoute && !hasToken) {
    const loginUrl = new URL("/login", request.url);
    loginUrl.searchParams.set("next", pathname);
    return NextResponse.redirect(loginUrl);
  }

  if (pathname === "/login" && hasToken) {
    return NextResponse.redirect(new URL("/complaints", request.url));
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/complaints/:path*", "/analytics/:path*", "/login"],
};
