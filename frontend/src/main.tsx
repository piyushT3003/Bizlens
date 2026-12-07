import React from "react";
import ReactDOM from "react-dom/client";
import { RouterProvider } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { router } from "@/router";
import { HolographicShockwaveOverlay } from "@/components/ui/HolographicShockwave";
import "@fontsource-variable/geist";
import "@fontsource-variable/bricolage-grotesque/opsz.css";
import "@/index.css";
import "@/styles/premium.css";
import { startPointerLight } from "@/lib/pointerLight";

startPointerLight();

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 1000 * 60 * 5, // 5 minutes
      retry: 1,
    },
  },
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <HolographicShockwaveOverlay />
      <RouterProvider router={router} />
    </QueryClientProvider>
  </React.StrictMode>
);
