import fontUrl from "@fontsource-variable/google-sans/files/google-sans-latin-wght-normal.woff2?url";
import { useLayoutEffect } from "react";
import { Links, Meta, Outlet, Scripts, ScrollRestoration } from "react-router";
import type { Route } from "./+types/root";
import { errorText } from "./api/client";
import "./app.css";
import { themeScript } from "./lib/theme";
import { Button } from "./ui/Button";
import { Toaster } from "./ui/Toast";
import { TooltipProvider } from "./ui/Tooltip";

export const links: Route.LinksFunction = () => [
  { rel: "preload", href: fontUrl, as: "font", type: "font/woff2", crossOrigin: "anonymous" },
  { rel: "icon", href: "/favicon.svg", type: "image/svg+xml" },
  { rel: "icon", href: "/favicon-32.png", type: "image/png", sizes: "32x32" },
  { rel: "apple-touch-icon", href: "/apple-touch-icon.png" },
  { rel: "manifest", href: "/site.webmanifest" }
];

export function Layout({ children }: { children: React.ReactNode }) {
  // an error page replaces the html element
  useLayoutEffect(() => window.applyTheme(), []);
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <meta charSet="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
        <meta name="theme-color" content="#ffffff" suppressHydrationWarning />
        <meta name="robots" content="noindex" />
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
        <Meta />
        <Links />
      </head>
      <body className="bg-light text-dark">
        {children}
        <ScrollRestoration />
        <Scripts />
      </body>
    </html>
  );
}

export const HydrateFallback = () => <title>Immich Multi Sync</title>;

export default function App() {
  return (
    <TooltipProvider delayDuration={400}>
      <Outlet />
      <Toaster />
    </TooltipProvider>
  );
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  const title = errorText(error);
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col items-start justify-center gap-5 p-6">
      <title>{`${title} | Immich Multi Sync`}</title>
      <h1 className="text-2xl font-semibold text-balance">{title}</h1>
      <Button onClick={() => window.location.reload()}>Try again</Button>
    </main>
  );
}
