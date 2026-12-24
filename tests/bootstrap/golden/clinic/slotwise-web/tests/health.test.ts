import { expect, test } from "vitest";
// The folder is the URL: this route answers on /api/health.
import { GET } from "../app/api/health/route";

test("health returns ok", async () => {
  const response = GET();
  expect(response.status).toBe(200);
  expect(await response.json()).toEqual({ status: "ok" });
});
