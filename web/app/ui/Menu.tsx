import { mdiDotsVertical } from "@mdi/js";
import { DropdownMenu } from "radix-ui";
import { IconButton } from "./Button";
import { Icon } from "./Icon";
import { cn, textColor, type Color } from "./styles";

export type MenuItem = { title: string; icon: string; color?: Color; onSelect: () => void };

export function Menu({ items, label = "More", className }: { items: MenuItem[]; label?: string; className?: string }) {
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <IconButton icon={mdiDotsVertical} label={label} className={className} />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={4} className={menuContent}>
          {items.map(({ title, icon, color = "secondary", onSelect }) => (
            <DropdownMenu.Item key={title} onSelect={onSelect} className={cn(menuItem, textColor[color])}>
              <Icon icon={icon} />
              {title}
            </DropdownMenu.Item>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

export const menuContent =
  "bg-light-100 dark:border-light-300 animate-fade-in z-50 flex min-w-48 flex-col gap-1 rounded-xl border p-1 shadow-sm outline-none";

export const menuItem =
  "data-highlighted:bg-light-200 flex min-h-11 cursor-pointer items-center gap-3 rounded-lg px-3 py-2 font-medium outline-none select-none";
