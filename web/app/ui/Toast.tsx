import { mdiAlertCircleOutline, mdiCheck, mdiClose } from "@mdi/js";
import { Toast as Primitive } from "radix-ui";
import { useSyncExternalStore } from "react";
import { IconButton } from "./Button";
import { Icon } from "./Icon";
import { cn } from "./styles";

type Item = { id: number; color: "success" | "danger"; text: string };

let items: Item[] = [];
let nextId = 0;
const listeners = new Set<() => void>();

const set = (next: Item[]) => {
  items = next;
  listeners.forEach((listener) => listener());
};

const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

const show = (color: Item["color"], text: string) => set([...items, { id: nextId++, color, text }]);

export const toast = {
  success: (text: string) => show("success", text),
  error: (text: string) => show("danger", text)
};

const styles = {
  success: "border-success-100 bg-success-50 dark:border-success-200 dark:bg-success-100",
  danger: "border-danger-100 bg-danger-50 dark:border-danger-200 dark:bg-danger-100"
};

const iconStyles = {
  success: "bg-success-600 dark:bg-success-200 dark:text-white",
  danger: "bg-danger-600 dark:bg-danger-200 dark:text-white"
};

export function Toaster() {
  const current = useSyncExternalStore(subscribe, () => items);
  return (
    <Primitive.Provider swipeDirection="right" duration={5000}>
      {current.map(({ id, color, text }) => (
        <Primitive.Root
          key={id}
          duration={color === "danger" ? 10000 : undefined}
          onOpenChange={(open) => !open && set(items.filter((item) => item.id !== id))}
          className={cn(
            "flex animate-rise items-center gap-3 rounded-xl border py-2 ps-3 pe-1 text-dark shadow-sm",
            styles[color]
          )}
        >
          <span className={cn("grid size-8 shrink-0 place-items-center rounded-xl text-light", iconStyles[color])}>
            <Icon icon={color === "danger" ? mdiAlertCircleOutline : mdiCheck} size="1.25rem" />
          </span>
          <Primitive.Title className="min-w-0 grow font-medium wrap-anywhere">{text}</Primitive.Title>
          <Primitive.Close asChild>
            <IconButton icon={mdiClose} label="Close" />
          </Primitive.Close>
        </Primitive.Root>
      ))}
      <Primitive.Viewport className="fixed inset-x-3 bottom-22 z-60 flex flex-col gap-2 outline-none sidebar:bottom-6 sm:start-auto sm:end-4 sm:w-sm" />
    </Primitive.Provider>
  );
}
