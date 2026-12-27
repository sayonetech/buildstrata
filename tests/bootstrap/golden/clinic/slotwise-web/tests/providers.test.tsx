// @vitest-environment jsdom
import { useQueryClient } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { Providers } from "../app/providers";
import { getQueryClient } from "../lib/query-client";

function StaleTime() {
  const client = useQueryClient();
  return <p>{String(client.getDefaultOptions().queries?.staleTime)}</p>;
}

test("pages get the query client", () => {
  render(
    <Providers>
      <StaleTime />
    </Providers>,
  );
  expect(screen.getByText("60000")).toBeDefined();
});

test("the browser keeps one query client", () => {
  expect(getQueryClient()).toBe(getQueryClient());
});
