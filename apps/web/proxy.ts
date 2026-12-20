import { NextResponse, type NextRequest } from "next/server";

// A browser gets one temporary exercise for all tabs. No login or shared roster data.
export function proxy(request: NextRequest) {
  const response = NextResponse.next();
  if (process.env.RESQ_HOSTED === "1") {
    response.headers.set("Cache-Control", "private, no-store");
    if (!request.cookies.has("__Host-resq-drill")) {
      response.cookies.set("__Host-resq-drill", crypto.randomUUID(), {
        httpOnly: true,
        secure: true,
        sameSite: "lax",
        path: "/",
      });
    }
  }
  return response;
}
export const config = { matcher: ["/"] };
