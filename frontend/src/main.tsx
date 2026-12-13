import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import "./styles/index.css";
import App from "./App";
import { ErrorBoundary } from "./components/common/ErrorBoundary";
import { GuestSessionProvider } from "./context/GuestSessionContext";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ErrorBoundary>
      <BrowserRouter>
        <GuestSessionProvider>
          <App />
        </GuestSessionProvider>
      </BrowserRouter>
    </ErrorBoundary>
  </StrictMode>,
);
