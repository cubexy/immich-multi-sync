import { index, layout, route, type RouteConfig } from "@react-router/dev/routes";

export default [
  route("setup", "routes/setup.tsx"),
  route("login", "routes/login.tsx"),
  layout("routes/shell.tsx", [
    index("routes/syncs.tsx"),
    route("syncs/new", "routes/sync-new.tsx"),
    route("syncs/:id", "routes/sync.tsx"),
    route("syncs/:id/edit", "routes/sync-edit.tsx"),
    route("servers", "routes/servers.tsx"),
    route("servers/new", "routes/server-new.tsx"),
    route("servers/:id", "routes/server.tsx"),
    route("settings", "routes/settings.tsx"),
    route("*", "routes/not-found.tsx")
  ])
] satisfies RouteConfig;
