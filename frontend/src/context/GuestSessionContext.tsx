import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { setGuestSessionExpiredHandler } from "../services/http";
import { initializeGuestSession, renewGuestSession } from "../services/guest";

type GuestSessionStatus = "loading" | "ready" | "error";

interface GuestSessionContextValue {
  status: GuestSessionStatus;
  retry: () => void;
}

const GuestSessionContext = createContext<GuestSessionContextValue | null>(null);

export function GuestSessionProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<GuestSessionStatus>("loading");

  const renew = useCallback(async () => {
    setStatus("loading");
    try {
      await renewGuestSession();
      setStatus("ready");
    } catch {
      setStatus("error");
      throw new Error("Could not start a guest session.");
    }
  }, []);

  useEffect(() => {
    let active = true;
    setGuestSessionExpiredHandler(renew);
    initializeGuestSession()
      .then(() => {
        if (active) setStatus("ready");
      })
      .catch(() => {
        if (active) setStatus("error");
      });

    return () => {
      active = false;
      setGuestSessionExpiredHandler(null);
    };
  }, [renew]);

  const retry = useCallback(() => {
    setStatus("loading");
    initializeGuestSession()
      .then(() => setStatus("ready"))
      .catch(() => setStatus("error"));
  }, []);

  const value = useMemo(() => ({ status, retry }), [status, retry]);

  return <GuestSessionContext.Provider value={value}>{children}</GuestSessionContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useGuestSession(): GuestSessionContextValue {
  const context = useContext(GuestSessionContext);
  if (!context) throw new Error("useGuestSession must be used inside <GuestSessionProvider>");
  return context;
}
