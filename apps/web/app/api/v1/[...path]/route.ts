import type { NextRequest } from "next/server";
export const dynamic = "force-dynamic";
async function proxy(req: NextRequest) {
  const url = req.nextUrl;
  const api = process.env.RESQ_API || "http://127.0.0.1:8181";
  if (!url.pathname.startsWith("/api/v1/"))
    return new Response(null, { status: 404 });
  if (
    req.method !== "GET" &&
    req.headers.has("origin") &&
    req.headers.get("origin") !==
      (process.env.RESQ_ORIGIN || url.protocol + "//" + req.headers.get("host"))
  )
    return Response.json({ detail: "Invalid request origin" }, { status: 403 });
  if (
    req.method !== "GET" &&
    req.headers.get("sec-fetch-site") === "cross-site"
  )
    return new Response(null, { status: 403 });
  const headers = new Headers();
  const name =
    process.env.RESQ_HOSTED === "1" ? "__Host-resq-drill" : "resq_session";
  const cookie = req.cookies.get(name)?.value;
  if (process.env.RESQ_HOSTED === "1" && url.pathname.endsWith("/demo/reset")) {
    return Response.json(
      { reset: true },
      {
        headers: {
          "Set-Cookie":
            "__Host-resq-drill=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Lax",
          "Cache-Control": "no-store",
        },
      },
    );
  }
  if (cookie && /^[A-Za-z0-9_-]+$/.test(cookie))
    headers.set("cookie", name + "=" + cookie);
  for (const key of [
    "content-type",
    "idempotency-key",
    "x-request-id",
    "x-resq-user",
    "authorization",
    "x-firebase-appcheck",
    "x-resq-account",
    "x-resq-region",
  ]) {
    const v = req.headers.get(key);
    if (v) headers.set(key, v);
  }
  try {
    const res = await fetch(api + url.pathname + url.search, {
      method: req.method,
      headers,
      body: req.body,
      duplex: "half",
      redirect: "manual",
      cache: "no-store",
      signal: AbortSignal.timeout(35000),
    } as RequestInit);
    const out = new Headers({ "cache-control": "private, no-store" });
    for (const key of [
      "x-request-id",
      "content-type",
      "content-disposition",
      "retry-after",
      "set-cookie",
    ]) {
      const v = res.headers.get(key);
      if (v) out.set(key, v);
    }

    return new Response(res.body, { status: res.status, headers: out });
  } catch {
    return Response.json(
      { detail: "Service unavailable. Retry when connected." },
      { status: 503 },
    );
  }
}
export { proxy as GET, proxy as POST, proxy as PATCH, proxy as DELETE };
