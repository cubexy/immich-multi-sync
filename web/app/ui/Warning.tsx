import { mdiAlertCircle } from "@mdi/js";
import { Popover } from "radix-ui";
import { useState, type PointerEvent } from "react";
import { Icon } from "./Icon";

export function Warning({ message }: { message: string }) {
  const [open, setOpen] = useState(false);
  const hover = (open: boolean) => (event: PointerEvent) => event.pointerType === "mouse" && setOpen(open);
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger
        aria-label={message}
        onPointerEnter={hover(true)}
        onPointerLeave={hover(false)}
        onClick={(event) => {
          event.preventDefault();
          setOpen(true);
        }}
        className="relative grid size-12 shrink-0 place-items-center rounded-xl bg-danger/10 text-danger-600 outline-offset-2 focus-visible:outline-2 focus-visible:outline-danger"
      >
        <Icon icon={mdiAlertCircle} size="1.75rem" />
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="end"
          sideOffset={8}
          collisionPadding={16}
          onOpenAutoFocus={(event) => event.preventDefault()}
          className="z-60 max-w-72 animate-rise rounded-lg bg-light-800 px-3.5 py-2 text-sm wrap-anywhere text-light shadow-lg outline-none"
        >
          {message}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
