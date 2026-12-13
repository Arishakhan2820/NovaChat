import { useNavigate } from "react-router-dom";
import { Button } from "../components/common/Button";
import { ErrorState } from "../components/common/ErrorState";

export default function NotFoundPage() {
  const navigate = useNavigate();
  return (
    <div className="grid min-h-dvh place-items-center bg-background">
      <ErrorState title="Page not found" message="That page does not exist. Let's get you back to your chats.">
        <Button onClick={() => navigate("/")}>Go home</Button>
      </ErrorState>
    </div>
  );
}
