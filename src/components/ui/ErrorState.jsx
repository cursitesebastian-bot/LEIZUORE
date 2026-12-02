import Button from "./Button";
import EmptyState from "./EmptyState";
import { WarnIcon } from "./icons";

/**
 * A failed load, with a retry. Pass the ApiError (or any Error) as `error`; offline errors (status 0) get
 * their own wording. Props: error, onRetry (shows "Try again"), title (overrides the heading), className.
 * Announced as an alert. Example: <ErrorState error={error} onRetry={reload} />
 */
export default function ErrorState({ error, onRetry, title, className }) {
  const offline = error?.status === 0;
  const heading =
    title ?? (offline ? "You seem to be offline" : error?.status === 404 ? "We couldn't find that" : "Something went wrong");
  return (
    <div role="alert" className={className}>
      <EmptyState
        icon={<WarnIcon size={22} />}
        title={heading}
        text={error?.message ?? "Please try again."}
        action={
          onRetry && (
            <Button variant="secondary" onClick={onRetry}>
              Try again
            </Button>
          )
        }
      />
    </div>
  );
}
