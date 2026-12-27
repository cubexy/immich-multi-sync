import type { ReactNode } from "react";
import { Logo } from "./Logo";

export function AuthPage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="relative isolate flex min-h-dvh items-center justify-center overflow-hidden sm:p-4">
      <title>{title}</title>
      <div aria-hidden className="absolute inset-0 -z-10 hidden sm:block">
        <div className="absolute top-1/2 left-1/2 size-[38rem] -translate-x-3/4 -translate-y-3/4 rounded-full bg-logo-yellow/35 blur-[130px] dark:bg-logo-yellow/20" />
        <div className="absolute top-1/2 left-1/2 size-[26rem] -translate-1/2 rounded-full bg-logo-flower/35 blur-[130px] dark:bg-logo-flower/20" />
        <div className="absolute top-1/2 left-1/2 size-[38rem] -translate-x-1/4 -translate-y-1/4 rounded-full bg-logo-ring/35 blur-[130px] dark:bg-logo-ring/20" />
      </div>
      <main className="flex min-h-dvh w-full max-w-lg flex-col gap-8 bg-light p-6 pt-12 sm:min-h-0 sm:rounded-2xl sm:border sm:bg-light-50 sm:p-10 sm:shadow-sm dark:sm:bg-light-100">
        <div className="flex flex-col items-center gap-4 text-center">
          <Logo className="size-20" />
          <h1 className="text-3xl font-semibold text-balance text-primary">{title}</h1>
        </div>
        {children}
      </main>
    </div>
  );
}

// tells password managers which login this is
export const Username = () => (
  <input type="text" name="username" autoComplete="username" value="admin" readOnly hidden />
);
