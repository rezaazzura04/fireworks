import "@fontsource-variable/inter";
import "maplibre-gl/dist/maplibre-gl.css";
import React from "react";
import { createRoot } from "react-dom/client";
import { AppShell } from "./components/AppShell";
import { FilterProvider } from "./filters/FilterContext";
import { ThemeProvider } from "./theme/ThemeProvider";
import "./styles/tokens.css";
import "./styles/app.css";
import { setWorkerUrl } from "maplibre-gl";
import maplibreWorkerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";

setWorkerUrl(maplibreWorkerUrl);

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ThemeProvider>
      <FilterProvider>
        <AppShell />
      </FilterProvider>
    </ThemeProvider>
  </React.StrictMode>,
);
