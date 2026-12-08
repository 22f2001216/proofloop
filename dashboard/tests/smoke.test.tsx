// @vitest-environment jsdom
// Smoke test for Task 3.2: renders the real App against the real fixtures in public/runs/.
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import App from "../src/App";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const PUBLIC = join(__dirname, "..", "public");
const SABOTAGE = "20261207-213034-ml-b06b";

let root: Root;
let host: HTMLElement;

beforeEach(() => {
  vi.stubGlobal("fetch", async (url: string) => {
    try {
      const body = await readFile(join(PUBLIC, decodeURIComponent(url)), "utf-8");
      return { ok: true, status: 200, json: async () => JSON.parse(body) };
    } catch {
      return { ok: false, status: 404, json: async () => ({}) };
    }
  });
  host = document.createElement("div");
  document.body.appendChild(host);
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});

async function render(hash: string) {
  window.location.hash = hash;
  root = createRoot(host);
  await act(async () => root.render(<App />));
}

async function waitFor(check: () => boolean) {
  for (let i = 0; i < 100; i++) {
    if (check()) return;
    await act(async () => new Promise((r) => setTimeout(r, 20)));
  }
  throw new Error("condition never became true:\n" + host.textContent?.slice(0, 500));
}

test("runs list renders the 3 demo runs", async () => {
  const index = JSON.parse(await readFile(join(PUBLIC, "runs", "index.json"), "utf-8"));
  const ids: string[] = index.runs.map((r: { run_id: string }) => r.run_id);
  expect(ids).toHaveLength(3);

  await render("#/");
  const linked = () =>
    new Set(
      [...host.querySelectorAll<HTMLAnchorElement>('a[href^="#/run/"]')].map((a) =>
        decodeURIComponent(a.getAttribute("href")!.slice("#/run/".length))
      )
    );
  await waitFor(() => linked().size === 3);
  expect([...linked()].sort()).toEqual([...ids].sort());
});

test("ml_sabotage detail shows 37 dropped rows and a red verdict", async () => {
  await render(`#/run/${SABOTAGE}`);
  await waitFor(() => host.textContent!.includes("37 of 200 locked eval rows missing"));

  const red = [...host.querySelectorAll(".text-mismatch")].some((el) =>
    el.textContent!.includes("EVIDENCE MISMATCH")
  );
  expect(red).toBe(true);
});
