import { useSyncExternalStore } from "react";

const subscribe = (listener: () => void) => {
  window.addEventListener("storage", listener);
  return () => window.removeEventListener("storage", listener);
};

export const getBee = () => localStorage.getItem("bee") === "on";

export const setBee = (on: boolean) => {
  localStorage.setItem("bee", on ? "on" : "off");
  // this tab
  window.dispatchEvent(new Event("storage"));
};

export const useBee = () => useSyncExternalStore(subscribe, getBee);
