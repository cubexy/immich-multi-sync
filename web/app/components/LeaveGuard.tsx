import { useBeforeUnload, useBlocker, type Location } from "react-router";
import { ConfirmModal } from "~/ui/Modal";

type Props = {
  when: () => boolean;
  allow?: (next: Location) => boolean;
  onLeave?: () => void;
};

export function LeaveGuard({ when, allow, onLeave }: Props) {
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      when() &&
      nextLocation.pathname !== currentLocation.pathname &&
      nextLocation.pathname !== "/login" &&
      !allow?.(nextLocation)
  );
  useBeforeUnload((event) => when() && event.preventDefault());

  return (
    <ConfirmModal
      open={blocker.state === "blocked"}
      onOpenChange={() => blocker.reset?.()}
      title="Leave without saving?"
      cancelText="Keep editing"
      confirmText="Leave"
      onConfirm={() => {
        onLeave?.();
        blocker.proceed?.();
      }}
    >
      <p>Your changes will be lost.</p>
    </ConfirmModal>
  );
}
