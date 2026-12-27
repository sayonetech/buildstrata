// ADR 0030, H10: the API's p95 on staging, run by the performance job in .github/workflows/deploy-main.yml after each
// deploy (k6). Add the routes that matter to `routes`; keep them safe to call (GET, no side effects).
// Run it yourself: APP_URL=https://staging.example k6 run perf/api-p95.js
import http from "k6/http";
import { check } from "k6";

export const options = {
  vus: 5,
  duration: "30s",
  thresholds: {
    http_req_duration: ["p(95)<500"],
    http_req_failed: ["rate<0.01"],
  },
};

const base = (__ENV.APP_URL || "").replace(/\/$/, "");
const routes = ["/healthz"];

export default function () {
  for (const route of routes) {
    const res = http.get(base + route);
    check(res, { "status is 2xx": (r) => r.status >= 200 && r.status < 300 });
  }
}
