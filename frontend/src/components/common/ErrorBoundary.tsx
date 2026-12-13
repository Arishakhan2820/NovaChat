import { Component, type ErrorInfo, type ReactNode } from "react";
import { ErrorState } from "./ErrorState";

interface State {
  failed: boolean;
}

/** Last line of defence: an unexpected crash shows a clear recovery action. */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Unexpected UI error:", error, info.componentStack);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="grid min-h-dvh place-items-center bg-background">
        <ErrorState
          title="Oh no, something broke"
          message="The page ran into an unexpected problem. Reloading usually fixes it."
          retryLabel="Reload the page"
          onRetry={() => window.location.reload()}
        />
      </div>
    );
  }
}
