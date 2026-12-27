import { beforeEach, describe, expect, it, vi } from "vitest";

import { args, webhook } from "./helpers";

// The database: sessions only (prisma/schema.prisma). The webhook check itself is the real one.
const db = vi.hoisted(() => ({
  session: {
    count: vi.fn(async () => 0),
    findUnique: vi.fn(async () => null),
    deleteMany: vi.fn(async () => ({ count: 1 })),
    update: vi.fn(async () => ({})),
  },
}));
vi.mock("../app/db.server", () => ({ default: db }));

const routes = {
  "customers/data_request": () =>
    import("../app/routes/webhooks.customers.data_request"),
  "customers/redact": () => import("../app/routes/webhooks.customers.redact"),
  "shop/redact": () => import("../app/routes/webhooks.shop.redact"),
  "app/uninstalled": () => import("../app/routes/webhooks.app.uninstalled"),
  "app/scopes_update": () => import("../app/routes/webhooks.app.scopes_update"),
  "products/update": () => import("../app/routes/webhooks.products.update"),
};

// The shop's offline session, as the Prisma session storage reads it.
const session = {
  id: "offline_test-shop.myshopify.com",
  shop: "test-shop.myshopify.com",
  state: "",
  isOnline: false,
  scope: "write_products",
  expires: null,
  accessToken: "test-access-token",
  userId: null,
};

beforeEach(() => {
  vi.clearAllMocks();
});

describe("webhooks", () => {
  for (const [topic, load] of Object.entries(routes)) {
    it(`${topic}: rejects a request with a wrong signature`, async () => {
      const { action } = await load();
      const forged = webhook(
        topic,
        { shop_domain: "test-shop.myshopify.com" },
        { secret: "not-the-secret" },
      );
      const outcome = await action(args(forged)).catch(
        (thrown: unknown) => thrown,
      );
      expect(outcome).toBeInstanceOf(Response);
      expect((outcome as Response).status).toBe(401);
      expect(db.session.deleteMany).not.toHaveBeenCalled();
    });
  }

  it("customers/data_request: acknowledges (the app keeps no customer data)", async () => {
    const { action } = await routes["customers/data_request"]();
    const payload = {
      shop_domain: "test-shop.myshopify.com",
      customer: { id: 1 },
      data_request: { id: 9 },
    };
    const response = await action(
      args(webhook("customers/data_request", payload)),
    );
    expect(response.status).toBe(200);
  });

  it("customers/redact: acknowledges (the app keeps no customer data)", async () => {
    const { action } = await routes["customers/redact"]();
    const payload = {
      shop_domain: "test-shop.myshopify.com",
      customer: { id: 1 },
      orders_to_redact: [],
    };
    const response = await action(args(webhook("customers/redact", payload)));
    expect(response.status).toBe(200);
    expect(db.session.deleteMany).not.toHaveBeenCalled();
  });

  it("shop/redact: deletes everything the app keeps for the shop", async () => {
    const { action } = await routes["shop/redact"]();
    const response = await action(
      args(webhook("shop/redact", { shop_domain: "test-shop.myshopify.com" })),
    );
    expect(response.status).toBe(200);
    expect(db.session.deleteMany).toHaveBeenCalledWith({
      where: { shop: "test-shop.myshopify.com" },
    });
  });

  it("app/uninstalled: answers 200 when the shop's sessions are already gone", async () => {
    const { action } = await routes["app/uninstalled"]();
    const response = await action(args(webhook("app/uninstalled", { id: 1 })));
    expect(response.status).toBe(200);
  });

  it("app/scopes_update: stores the scopes the merchant granted", async () => {
    db.session.findUnique.mockResolvedValueOnce(session as never);
    const { action } = await routes["app/scopes_update"]();
    const payload = { current: ["read_products", "write_products"] };
    const response = await action(args(webhook("app/scopes_update", payload)));
    expect(response.status).toBe(200);
    expect(db.session.update).toHaveBeenCalledWith({
      where: { id: session.id },
      data: { scope: "read_products,write_products" },
    });
  });

  it("products/update: acknowledges the event", async () => {
    const { action } = await routes["products/update"]();
    const response = await action(
      args(webhook("products/update", { id: 1, title: "A product" })),
    );
    expect(response.status).toBe(200);
  });
});
