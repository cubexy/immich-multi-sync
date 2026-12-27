import type { ReactNode } from "react";
import { Button, LinkButton } from "~/ui/Button";
import { FieldError } from "~/ui/Field";
import { Logo } from "./Logo";

export function Empty({
  title,
  action,
  to,
  children
}: {
  title: string;
  action: string;
  to: string;
  children: ReactNode;
}) {
  return (
    <div className="mx-auto flex max-w-md flex-col items-center gap-5 pt-[8dvh] text-center">
      <Logo className="size-28" />
      <h2 className="text-2xl font-semibold text-balance">{title}</h2>
      <p className="text-balance">{children}</p>
      <LinkButton to={to}>{action}</LinkButton>
    </div>
  );
}

export function LoadError({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div className="flex flex-col items-start gap-4">
      <FieldError>{message}</FieldError>
      {retry && (
        <Button variant="tonal" onClick={retry}>
          Try again
        </Button>
      )}
    </div>
  );
}
