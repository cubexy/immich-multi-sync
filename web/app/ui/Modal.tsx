import { mdiClose } from "@mdi/js";
import { Dialog } from "radix-ui";
import type { ReactNode } from "react";
import { Button, IconButton } from "./Button";
import { FieldError } from "./Field";
import { cn } from "./styles";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  size?: "small" | "large";
  bare?: boolean;
  footer?: ReactNode;
  children: ReactNode;
};

// no keyboard popping up on phones
function focusContent(event: Event) {
  event.preventDefault();
  const content = event.currentTarget as HTMLElement;
  const input = matchMedia("(pointer: fine)").matches && content.querySelector<HTMLElement>("input:not([hidden])");
  (input || content).focus();
}

// full screen on phones when large
export function Modal({ open, onOpenChange, title, size = "small", bare, footer, children }: Props) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 animate-fade-in bg-black/30 dark:bg-black/70" />
        <Dialog.Content
          aria-describedby={undefined}
          onOpenAutoFocus={focusContent}
          className={cn(
            "fixed z-50 flex animate-rise flex-col border bg-light shadow-sm shadow-primary/20 outline-none dark:border-white/10 dark:bg-subtle",
            size === "large"
              ? "inset-0 sm:inset-x-6 sm:inset-y-[6dvh] sm:mx-auto sm:max-w-4xl sm:rounded-2xl"
              : "inset-x-3 bottom-[max(0.75rem,env(safe-area-inset-bottom))] mx-auto max-h-[calc(100dvh-1.5rem)] max-w-md rounded-2xl sm:top-1/2 sm:bottom-auto sm:-translate-y-1/2"
          )}
        >
          <div className="flex items-center gap-2 border-b border-gray-200 py-2 ps-5 pe-3 dark:border-white/10">
            <Dialog.Title className="grow text-lg font-semibold">{title}</Dialog.Title>
            <Dialog.Close asChild>
              <IconButton icon={mdiClose} label="Close" />
            </Dialog.Close>
          </div>
          {bare ? children : <div className="grow overflow-y-auto overscroll-contain p-5">{children}</div>}
          {footer && (
            <div className="flex gap-3 border-t border-gray-200 p-4 dark:border-white/10 [&>*]:flex-1">{footer}</div>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

type ConfirmProps = Pick<Props, "open" | "onOpenChange" | "title" | "children"> & {
  confirmText: string;
  cancelText?: string;
  color?: "primary" | "danger";
  loading?: boolean;
  error?: string | null;
  onConfirm: () => void;
};

export function ConfirmModal({
  confirmText,
  cancelText = "Cancel",
  color = "danger",
  loading,
  error,
  onConfirm,
  children,
  ...props
}: ConfirmProps) {
  return (
    <Modal
      {...props}
      footer={
        <>
          <Button variant="tonal" color="secondary" onClick={() => props.onOpenChange(false)}>
            {cancelText}
          </Button>
          <Button color={color} loading={loading} onClick={onConfirm}>
            {confirmText}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        {children}
        {error && <FieldError>{error}</FieldError>}
      </div>
    </Modal>
  );
}
