import { mdiArrowLeft, mdiArrowRight, mdiCheck, mdiChevronDown, mdiSwapHorizontal } from "@mdi/js";
import { Select } from "radix-ui";
import type { Mode } from "~/api/types";
import { Icon } from "~/ui/Icon";
import { menuContent } from "~/ui/Menu";
import { cn, inputContainer } from "~/ui/styles";

const modes: Record<Mode, { icon: string; label: string; text: string }> = {
  both: {
    icon: mdiSwapHorizontal,
    label: "Sends and receives",
    text: "New photos go to the others, theirs come here"
  },
  send: { icon: mdiArrowRight, label: "Only sends", text: "Photos go to the others, this album never changes" },
  receive: { icon: mdiArrowLeft, label: "Only receives", text: "Gets the others' photos and keeps its own to itself" }
};

type Props = { value: Mode; label: string; canReceive: boolean; onValueChange: (mode: Mode) => void };

export function ModeSelect({ value, label, canReceive, onValueChange }: Props) {
  return (
    <Select.Root value={value} onValueChange={(mode) => onValueChange(mode as Mode)}>
      <Select.Trigger
        aria-label={label}
        className={cn(inputContainer(), "h-11 gap-3 px-3 font-medium focus-visible:ring-2 focus-visible:ring-primary")}
      >
        <Icon icon={modes[value].icon} className="text-primary" />
        <Select.Value>{modes[value].label}</Select.Value>
        <Icon icon={mdiChevronDown} className="ms-auto" />
      </Select.Trigger>
      <Select.Portal>
        <Select.Content
          position="popper"
          align="end"
          sideOffset={4}
          className={cn(menuContent, "w-(--radix-select-trigger-width) min-w-72 sm:min-w-96")}
        >
          <Select.Viewport className="flex flex-col gap-1">
            {(Object.keys(modes) as Mode[]).map((mode) => (
              <Select.Item
                key={mode}
                value={mode}
                disabled={!canReceive && mode !== "send"}
                className="flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 outline-none select-none data-disabled:cursor-not-allowed data-disabled:opacity-50 data-highlighted:bg-light-200"
              >
                <Icon icon={modes[mode].icon} className="text-primary" />
                <span className="min-w-0 grow">
                  <span className="block font-medium">
                    <Select.ItemText>{modes[mode].label}</Select.ItemText>
                  </span>
                  {modes[mode].text}
                </span>
                <span className="w-6 shrink-0">
                  <Select.ItemIndicator>
                    <Icon icon={mdiCheck} size="1.5rem" />
                  </Select.ItemIndicator>
                </span>
              </Select.Item>
            ))}
          </Select.Viewport>
        </Select.Content>
      </Select.Portal>
    </Select.Root>
  );
}
