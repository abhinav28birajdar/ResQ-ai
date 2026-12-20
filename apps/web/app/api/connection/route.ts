export const dynamic = "force-dynamic";
export function GET() {
  const location = new URL(process.env.RESQ_API || "http://127.0.0.1:8181");
  const wsBase =
    process.env.RESQ_HOSTED !== "1" &&
    location.hostname === "127.0.0.1" &&
    location.protocol === "http:"
      ? "ws://" + location.host
      : null;
  return Response.json(
    { wsBase },
    { headers: { "Cache-Control": "no-store" } },
  );
}
