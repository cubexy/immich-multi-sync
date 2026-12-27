import { useEffect, useState } from "react";

const relative = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
const day = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long" });
const dayWithYear = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric" });
export const fullTime = new Intl.DateTimeFormat("en-GB", { dateStyle: "long", timeStyle: "short" });

// the clocks of server, browser and useNow differ a little
export const ago = (date: Date, now: number) => relativeTime(new Date(Math.min(date.getTime(), now)), now);
export const until = (date: Date, now: number) => relativeTime(new Date(Math.max(date.getTime(), now + 1000)), now);

function relativeTime(date: Date, now: number) {
  const seconds = Math.round((date.getTime() - now) / 1000);
  const size = Math.abs(seconds);
  if (size < 45) return seconds > 0 ? "in a moment" : "just now";
  if (size < 45 * 60) return relative.format(Math.round(seconds / 60) || Math.sign(seconds), "minute");
  if (size < 22 * 3600) return relative.format(Math.round(seconds / 3600) || Math.sign(seconds), "hour");
  if (size < 7 * 86400) return relative.format(Math.round(seconds / 86400) || Math.sign(seconds), "day");
  return dayText(date, now);
}

export const dayText = (date: Date, now: number) =>
  (date.getFullYear() === new Date(now).getFullYear() ? day : dayWithYear).format(date);

// 2027-01-31 in local time
export const isoDay = (date: Date) => date.toLocaleDateString("sv");
export const endOfDay = (day: string) => new Date(`${day}T23:59:59`);
export const dayIn = (days: number) => {
  const date = new Date();
  date.setDate(date.getDate() + days);
  return isoDay(date);
};

export function useNow() {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 10_000);
    return () => clearInterval(timer);
  }, []);
  return now;
}

const units = [
  ["day", 1440],
  ["hour", 60],
  ["minute", 1]
] as const;

export function interval(minutes: number) {
  const [unit, size] = units.find(([, size]) => minutes % size === 0)!;
  const count = minutes / size;
  return count === 1 ? unit : `${count} ${unit}s`;
}
