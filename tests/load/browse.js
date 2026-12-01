// Short browse-heavy load test. Thresholds fail the CI run if latency or errors regress.
import http from "k6/http";
import { check, sleep } from "k6";

const BASE_URL = __ENV.BASE_URL || "http://localhost:8080";

export const options = {
  vus: 10,
  duration: "30s",
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<500"],
  },
};

export default function () {
  const list = http.get(`${BASE_URL}/api/products`);
  check(list, { "list 200": (r) => r.status === 200 });
  const detail = http.get(`${BASE_URL}/api/products/NW-1001`);
  check(detail, { "detail 200": (r) => r.status === 200 });
  const stock = http.get(`${BASE_URL}/api/stock/NW-1001`);
  check(stock, { "stock 200": (r) => r.status === 200 });
  sleep(0.2);
}
