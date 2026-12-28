import { afterEach, describe, expect, test, vi } from "vitest";
import { GET, POST } from "../app/api/[...path]/route";

function backend(response: Response | Error) {
  const fetch = vi.fn(async () => {
    if (response instanceof Error) throw response;
    return response;
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

function sent(fetch: ReturnType<typeof backend>) {
  return fetch.mock.calls[0] as unknown as [string, RequestInit];
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("the /api proxy", () => {
  test("forwards path, query and cookies to API_PROXY_TARGET", async () => {
    vi.stubEnv("API_PROXY_TARGET", "http://backend:8000/");
    const fetch = backend(new Response("{}"));
    await GET(
      new Request("http://web.test/api/v1/things?page=2", {
        headers: { Cookie: "sessionid=abc", Host: "web.test" },
      }),
    );
    const [url, init] = sent(fetch);
    expect(url).toBe("http://backend:8000/api/v1/things?page=2");
    const headers = new Headers(init.headers);
    expect(headers.get("Cookie")).toBe("sessionid=abc");
    expect(headers.get("Host")).toBeNull();
    expect(headers.get("X-Forwarded-Host")).toBe("web.test");
    expect(init.body).toBeNull();
    expect(init.redirect).toBe("manual");
  });

  test("passes on no address or forwarding header the browser wrote", async () => {
    const fetch = backend(new Response("{}"));
    await GET(
      new Request("http://web.test/api/v1/things", {
        headers: {
          "X-Forwarded-For": "1.2.3.4",
          "X-Real-IP": "1.2.3.4",
          Forwarded: "for=1.2.3.4",
          "X-Forwarded-Host": "evil.test",
          "X-Forwarded-Proto": "javascript",
        },
      }),
    );
    const headers = new Headers(sent(fetch)[1].headers);
    expect(headers.get("X-Forwarded-For")).toBeNull();
    expect(headers.get("X-Real-IP")).toBeNull();
    expect(headers.get("Forwarded")).toBeNull();
    expect(headers.get("X-Forwarded-Host")).toBe("web.test");
    expect(headers.get("X-Forwarded-Proto")).toBe("http");
  });

  test("passes a load balancer's address and scheme on when told to trust it", async () => {
    vi.stubEnv("API_PROXY_TRUST_FORWARDED", "true");
    const fetch = backend(new Response("{}"));
    await GET(
      new Request("http://web.test/api/v1/things", {
        headers: { "X-Forwarded-For": "1.2.3.4", "X-Forwarded-Proto": "https" },
      }),
    );
    const headers = new Headers(sent(fetch)[1].headers);
    expect(headers.get("X-Forwarded-For")).toBe("1.2.3.4");
    expect(headers.get("X-Forwarded-Proto")).toBe("https");
  });

  test("defaults to the backend on this machine", async () => {
    vi.stubEnv("API_PROXY_TARGET", "");
    const fetch = backend(new Response("{}"));
    await GET(new Request("http://web.test/api/v1/things"));
    expect(sent(fetch)[0]).toBe("http://127.0.0.1:8000/api/v1/things");
  });

  test("streams the body and answers with the backend's status and cookies", async () => {
    const headers = new Headers({ "Content-Encoding": "gzip" });
    headers.append("Set-Cookie", "sessionid=abc; Path=/");
    headers.append("Set-Cookie", "csrftoken=xyz; Path=/");
    const fetch = backend(new Response('{"id":1}', { status: 201, headers }));
    const response = await POST(
      new Request("http://web.test/api/v1/things", {
        method: "POST",
        body: '{"name":"a"}',
      }),
    );
    const [, init] = sent(fetch);
    expect(init.method).toBe("POST");
    expect(await new Response(init.body).text()).toBe('{"name":"a"}');
    expect(response.status).toBe(201);
    expect(response.headers.getSetCookie()).toHaveLength(2);
    expect(response.headers.get("Content-Encoding")).toBeNull();
    expect(await response.json()).toEqual({ id: 1 });
  });

  test("answers 502 when the backend does not answer", async () => {
    backend(new TypeError("fetch failed"));
    const response = await GET(new Request("http://web.test/api/v1/things"));
    expect(response.status).toBe(502);
    expect(response.headers.get("Content-Type")).toBe(
      "application/problem+json",
    );
  });

  test("sends nothing outside /api/ to the backend", async () => {
    const fetch = backend(new Response("{}"));
    const response = await GET(new Request("http://web.test/api/../admin/"));
    expect(response.status).toBe(404);
    expect(fetch).not.toHaveBeenCalled();
  });
});
