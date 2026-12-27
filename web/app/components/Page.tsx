import { mdiArrowLeft } from "@mdi/js";
import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { IconButton } from "~/ui/Button";
import { cn } from "~/ui/styles";
import { Logo } from "./Logo";

type Props = {
  title: string;
  back?: string;
  actions?: ReactNode;
  width?: string;
  children: ReactNode;
};

export function useBack(parent: string) {
  const navigate = useNavigate();
  return () => (window.history.state?.idx > 0 ? navigate(-1) : navigate(parent, { replace: true }));
}

export function Page({ title, back, actions, width = "max-w-6xl", children }: Props) {
  const goBack = useBack(back ?? "/");
  return (
    <>
      <title>{`${title} | Immich Multi Sync`}</title>
      <header className="sticky top-0 z-20 flex h-16 items-center gap-1 border-b bg-light px-2 pe-3 sidebar:h-18 sidebar:px-6">
        {back ? (
          <IconButton icon={mdiArrowLeft} label="Back" onClick={goBack} className="sidebar:-ms-3" />
        ) : (
          <Link
            to="/"
            aria-label="Immich Multi Sync"
            className="rounded-lg p-1.5 outline-primary focus-visible:outline-2 sidebar:hidden"
          >
            <Logo className="size-9" />
          </Link>
        )}
        <h1 className="min-w-0 grow truncate px-1 text-xl font-semibold">{title}</h1>
        {actions}
      </header>
      <main
        id="main"
        tabIndex={-1}
        className={cn("mx-auto w-full px-4 pt-5 pb-28 outline-none sidebar:px-8 sidebar:pt-8 sidebar:pb-16", width)}
      >
        {children}
      </main>
    </>
  );
}
