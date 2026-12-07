import { CircleAlert, RotateCcw } from "lucide-react";
import { Button } from "./ui/button";

interface ErrorMessageProps {
  title: string;
  error: Error;
  onRetry: () => void;
  retryLabel?: string;
}

export function ErrorMessage({
  title,
  error,
  onRetry,
  retryLabel = "Try again",
}: ErrorMessageProps) {
  return (
    <div className="error-message" role="alert">
      <CircleAlert size={19} aria-hidden="true" />
      <div>
        <h3>{title}</h3>
        <p>{error.message}</p>
        <Button
          variant="link"
          size="sm"
          onClick={onRetry}
          leftIcon={<RotateCcw size={14} aria-hidden="true" />}
        >
          {retryLabel}
        </Button>
      </div>
    </div>
  );
}
