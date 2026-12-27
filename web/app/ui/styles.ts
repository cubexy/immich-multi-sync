import { twMerge } from "tailwind-merge";
import { tv } from "tailwind-variants";

export const cn = (...classNames: (string | false | null | undefined)[]) =>
  twMerge(classNames.filter(Boolean).join(" "));

export type Color = "primary" | "secondary" | "success" | "warning" | "danger";

export const textColor: Record<Color, string> = {
  primary: "text-primary",
  secondary: "text-dark",
  success: "text-success-600",
  warning: "text-warning-700",
  danger: "text-danger-600"
};

export const inputContainer = tv({
  base: "flex w-full items-center rounded-lg bg-gray-100 ring-1 ring-gray-200 transition outline-none focus-within:ring-2 focus-within:ring-primary dark:bg-gray-800 dark:ring-neutral-700 dark:focus-within:ring-primary",
  variants: {
    invalid: {
      true: "ring-danger-400 focus-within:ring-danger-600 dark:ring-danger-400 dark:focus-within:ring-danger-600"
    }
  }
});

export const inputField =
  "h-11 w-full min-w-0 flex-1 bg-transparent px-4 text-base outline-none placeholder:text-gray-600 disabled:cursor-not-allowed dark:placeholder:text-gray-400";
