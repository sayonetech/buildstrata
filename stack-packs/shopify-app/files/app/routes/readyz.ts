import db from "../db.server";

// Readiness: the database that holds the sessions answers. 503 with each check's status when one fails.
export const loader = async () => {
  const checks: Record<string, "ok" | "error"> = {};
  try {
    await db.$queryRaw`SELECT 1`;
    checks.database = "ok";
  } catch {
    checks.database = "error";
  }
  const ok = Object.values(checks).every((status) => status === "ok");
  return Response.json(
    { status: ok ? "ok" : "unavailable", checks },
    { status: ok ? 200 : 503 },
  );
};
