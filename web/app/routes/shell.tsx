import { mdiCog, mdiCogOutline, mdiServer, mdiServerOutline, mdiSync, mdiWifiOff } from "@mdi/js";
import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, redirect, useLocation, useNavigate } from "react-router";
import { api } from "~/api/client";
import { clearServers } from "~/api/servers";
import { clearSyncs, useLiveSyncs, useOffline, useSyncs } from "~/api/syncs";
import { Logo } from "~/components/Logo";
import { Version } from "~/components/Version";
import { syncState } from "~/lib/syncState";
import { Icon } from "~/ui/Icon";
import { cn } from "~/ui/styles";
import type { Route } from "./+types/shell";

export async function clientLoader({ request }: Route.ClientLoaderArgs) {
  const { setup_required, authenticated } = await api.authState();
  if (setup_required) throw redirect("/setup");
  const { pathname, search } = new URL(request.url);
  if (!authenticated) throw redirect(`/login?next=${encodeURIComponent(pathname + search)}`);
}

export const shouldRevalidate = () => false;

const pages = [
  { to: "/", title: "Syncs", icon: mdiSync, activeIcon: mdiSync, matches: /^\/($|syncs)/ },
  { to: "/servers", title: "Servers", icon: mdiServerOutline, activeIcon: mdiServer, matches: /^\/servers/ },
  { to: "/settings", title: "Settings", icon: mdiCogOutline, activeIcon: mdiCog, matches: /^\/settings/ }
];

export default function Shell() {
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  const offline = useOffline();
  useLiveSyncs();
  useFocusOnNavigation(pathname);

  useEffect(() => {
    const leave = () => navigate(`/login?next=${encodeURIComponent(pathname + search)}`, { replace: true });
    window.addEventListener("signed-out", leave);
    return () => window.removeEventListener("signed-out", leave);
  }, [navigate, pathname, search]);

  useEffect(
    () => () => {
      clearSyncs();
      clearServers();
    },
    []
  );

  return (
    <div className="flex min-h-dvh">
      <a href="#main" className="fixed start-3 -top-20 z-60 rounded-xl bg-primary px-5 py-2.5 text-light focus:top-3">
        Skip to content
      </a>
      <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 flex-col gap-1 pe-4 sidebar:flex">
        <Link
          to="/"
          className="mb-4 flex h-18 items-center gap-3 rounded-xl ps-4 text-lg font-semibold -outline-offset-4 outline-primary focus-visible:outline-2"
        >
          <Logo className="size-10" />
          Immich Multi Sync
        </Link>
        <nav aria-label="Main">
          {pages.map((page) => (
            <NavItem
              key={page.to}
              {...page}
              active={page.matches.test(pathname)}
              className="gap-4 rounded-e-full py-3 ps-5"
            />
          ))}
        </nav>
        <Version className="ms-5 mt-auto mb-5" />
      </aside>
      <div className="min-w-0 grow">
        <Outlet />
      </div>
      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-3 border-t bg-light pb-[env(safe-area-inset-bottom)] sidebar:hidden"
      >
        {pages.map((page) => (
          <NavItem key={page.to} {...page} active={page.matches.test(pathname)} tab />
        ))}
      </nav>
      {offline && (
        <p
          role="status"
          className="fixed inset-x-3 bottom-22 z-30 mx-auto flex w-fit items-center gap-3 rounded-xl bg-dark px-4 py-2.5 font-medium text-light shadow-lg sidebar:bottom-6"
        >
          <Icon icon={mdiWifiOff} />
          No connection, trying again
        </p>
      )}
      <Announcer />
    </div>
  );
}

type NavItemProps = (typeof pages)[number] & { active: boolean; tab?: boolean; className?: string };

function NavItem({ to, title, icon, activeIcon, active, tab, className }: NavItemProps) {
  const current = { icon: active ? activeIcon : icon };
  return tab ? (
    <NavLink
      to={to}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex h-18 flex-col items-center justify-center gap-1 text-sm font-medium -outline-offset-2 outline-primary focus-visible:outline-2",
        active && "text-primary"
      )}
    >
      <span
        className={cn("grid h-8 w-16 place-items-center rounded-full transition-colors", active && "bg-primary/10")}
      >
        <Icon {...current} size="1.5rem" />
      </span>
      {title}
    </NavLink>
  ) : (
    <NavLink
      to={to}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex items-center font-medium -outline-offset-2 outline-primary hover:bg-subtle hover:text-primary focus-visible:outline-2",
        active && "bg-primary/10 text-primary hover:bg-primary/10",
        className
      )}
    >
      <Icon {...current} />
      {title}
    </NavLink>
  );
}

function useFocusOnNavigation(pathname: string) {
  const last = useRef(pathname);
  useEffect(() => {
    if (last.current === pathname) return;
    last.current = pathname;
    document.getElementById("main")?.focus({ preventScroll: true });
  }, [pathname]);
}

// speaks changes of state, not every photo
function Announcer() {
  const { data } = useSyncs();
  const known = useRef(new Map<number, string>());
  const [message, setMessage] = useState("");

  useEffect(() => {
    for (const sync of data ?? []) {
      const { kind, text } = syncState(sync, Date.now());
      const before = known.current.get(sync.id);
      known.current.set(sync.id, kind);
      if (before && before !== kind) setMessage(`${sync.name}: ${text}`);
    }
  }, [data]);

  return (
    <p aria-live="polite" className="sr-only">
      {message}
    </p>
  );
}
