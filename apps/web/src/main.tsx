import "@fontsource-variable/fraunces";
import "@fontsource-variable/inter";
import "./styles.css";
import "./i18n";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { registerSW } from "virtual:pwa-register";
import App from "./App";
import { MotionProvider } from "./motion/MotionProvider";

// 'offlineFirst': queries still try fetch when the phone says offline, so the service worker can
// answer from its cache (build.md section 8, "Offline")
const queryClient = new QueryClient({
  defaultOptions: { queries: { networkMode: "offlineFirst", retry: 1, staleTime: 15_000 } },
});

registerSW({ immediate: true });

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <MotionProvider>
          <App />
        </MotionProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
