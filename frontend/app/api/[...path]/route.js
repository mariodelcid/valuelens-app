export const dynamic = "force-dynamic";
export const runtime = "nodejs";

async function proxy(request, context) {
  const params = await context.params;
  const parts = params.path || [];
  const incoming = new URL(request.url);
  const base = (process.env.API_INTERNAL_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
  const target = `${base}/api/${parts.map((part) => encodeURIComponent(part)).join("/")}${incoming.search}`;
  const headers = new Headers(request.headers);
  headers.delete("host");
  const init = { method: request.method, headers, redirect: "manual" };
  if (request.method !== "GET" && request.method !== "HEAD") {
    init.body = await request.arrayBuffer();
  }
  const response = await fetch(target, init);
  const outgoing = new Headers(response.headers);
  outgoing.delete("transfer-encoding");
  outgoing.delete("content-encoding");
  return new Response(response.body, { status: response.status, headers: outgoing });
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
