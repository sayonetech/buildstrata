// Liveness: the server answers. It reads nothing else, so it never fails while the process runs.
export const loader = () => Response.json({ status: "ok" });
