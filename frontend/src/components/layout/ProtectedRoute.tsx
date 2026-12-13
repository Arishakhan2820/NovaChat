import { Outlet } from "react-router-dom";
import { useGuestSession } from "../../context/GuestSessionContext";
import { ErrorState } from "../common/ErrorState";
import { FullPageLoader } from "./FullPageLoader";

/** Chat and document hooks must not mount until the guest credential is ready. */
export function ProtectedRoute() {
  const { status, retry } = useGuestSession();
  if (status === "loading") return <FullPageLoader label="Starting a private guest session…" />;
  if (status === "error") {
    return (
      <div className="grid min-h-dvh place-items-center bg-background">
        <ErrorState
          title="Guest session unavailable"
          message="NovaChat could not start a guest session. Check that the backend is running, then try again."
          onRetry={retry}
        />
      </div>
    );
  }
  return <Outlet />;
}
