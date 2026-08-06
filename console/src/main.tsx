import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

// Self-hosted fonts via Fontsource. NOT the `geist` npm package — that one is
// built for Next.js's font system and its `geist/font/sans` export does not
// work under Vite (vercel/geist-font#107, #172).
//
// NOT Google Fonts either: the demo runs offline. See docs/FRONTEND.md §7.
import "@fontsource-variable/geist";
import "@fontsource/geist-mono";

import App from "./App";
import "./index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
