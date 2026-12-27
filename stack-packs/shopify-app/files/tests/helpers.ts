import { createHmac } from "node:crypto";

/** A webhook request as Shopify sends it, signed with the test secret (vitest.config.ts). */
export function webhook(
  topic: string,
  payload: unknown,
  { shop = "test-shop.myshopify.com", secret = "test-api-secret" } = {},
): Request {
  const body = JSON.stringify(payload);
  const hmac = createHmac("sha256", secret).update(body).digest("base64");
  return new Request(`https://app.example.com/webhooks/${topic}`, {
    method: "POST",
    body,
    headers: {
      "Content-Type": "application/json",
      "X-Shopify-Hmac-Sha256": hmac,
      "X-Shopify-Topic": topic,
      "X-Shopify-Shop-Domain": shop,
      "X-Shopify-API-Version": "2026-10",
      "X-Shopify-Webhook-Id": `test-${topic.replace("/", "-")}`,
      "X-Shopify-Event-Id": "test-event",
      "X-Shopify-Triggered-At": "2026-12-27T00:00:00Z",
    },
  });
}

/** The route function's arguments; the handlers read only the request. */
export function args(request: Request) {
  return { request, params: {}, context: {} } as never;
}
