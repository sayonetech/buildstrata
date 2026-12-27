import { describe, expect, it, vi } from "vitest";

const db = vi.hoisted(() => ({ $queryRaw: vi.fn() }));
vi.mock("../app/db.server", () => ({ default: db }));

import { loader as healthz } from "../app/routes/healthz";
import { loader as readyz } from "../app/routes/readyz";

describe("health routes", () => {
  it("/healthz says the app is alive", async () => {
    const response = healthz();
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ status: "ok" });
  });

  it("/readyz is 200 when the database answers", async () => {
    db.$queryRaw.mockResolvedValueOnce([{ 1: 1 }]);
    const response = await readyz();
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({
      status: "ok",
      checks: { database: "ok" },
    });
  });

  it("/readyz is 503 with the failing check when the database does not answer", async () => {
    db.$queryRaw.mockRejectedValueOnce(new Error("no database"));
    const response = await readyz();
    expect(response.status).toBe(503);
    expect(await response.json()).toEqual({
      status: "unavailable",
      checks: { database: "error" },
    });
  });
});
