import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import App from "./App";

// `proofloop export` embeds one run's JSON; answer the app's fetches from it so the file works offline.
const inline = document.getElementById("proofloop-export");
if (inline?.textContent) {
  const data = JSON.parse(inline.textContent);
  const id = encodeURIComponent(data.run_id);
  const files: Record<string, unknown> = {
    "runs/index.json": { runs: [] },
    [`runs/${id}/report.json`]: data.report,
    [`runs/${id}/claim.json`]: data.claim,
    [`runs/${id}/lock.json`]: data.lock,
  };
  window.fetch = async (input) => {
    const body = files[String(input)];
    return body === undefined
      ? new Response(null, { status: 404 })
      : new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } });
  };
  history.replaceState(null, "", `#/export/${id}`);
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
