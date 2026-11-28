// POST /admin/session — log in (form field "token") or log out (form field "logout=1").
// On success it stores a SIGNED session (contract C3, see lib/admin-auth.ts) in
// an httpOnly cookie, so the token itself never appears in a cookie, a URL,
// the browser history or server logs.
import { NextResponse } from "next/server";
import {
  ADMIN_COOKIE,
  ADMIN_SESSION_S,
  LoginThrottle,
  isValidAdminToken,
  signAdminSession,
} from "@/lib/admin-auth";
import { clientIp } from "@/lib/forwarded";
import { faAdmin } from "@/lib/fa/admin";

// one per server process: 5 failed logins per IP per minute -> 429
const throttle = new LoginThrottle();

// Relative "Location" on purpose: inside Docker, req.url contains the server's
// own host name (e.g. localhost:3000), not the domain the user typed.
function redirectTo(path: string): NextResponse {
  return new NextResponse(null, { status: 303, headers: { Location: path } });
}

export async function POST(req: Request) {
  const form = await req.formData();

  if (form.get("logout") === "1") {
    const res = redirectTo("/admin");
    res.cookies.delete(ADMIN_COOKIE);
    return res;
  }

  const ip = clientIp((name) => req.headers.get(name));
  if (throttle.isBlocked(ip)) {
    return new NextResponse(faAdmin.tooManyAttempts, {
      status: 429,
      headers: { "Retry-After": "60", "Content-Type": "text/plain; charset=utf-8" },
    });
  }

  const token = String(form.get("token") ?? "");
  const session = isValidAdminToken(token) ? signAdminSession() : null;
  if (!session) {
    throttle.recordFailure(ip);
    return redirectTo("/admin?error=1");
  }
  throttle.reset(ip);

  const res = redirectTo("/admin");
  res.cookies.set(ADMIN_COOKIE, session, {
    httpOnly: true, // JavaScript in the page cannot read it
    sameSite: "strict", // other websites cannot make the browser send it (CSRF protection)
    secure: process.env.NODE_ENV === "production" || req.headers.get("x-forwarded-proto") === "https",
    path: "/",
    maxAge: ADMIN_SESSION_S, // 8 hours, same as the signed expiry
  });
  return res;
}
