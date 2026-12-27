import { RadioGroup } from "radix-ui";
import { Icon } from "./Icon";
import { cn } from "./styles";

type Props<T extends string> = {
  label: string;
  value: T;
  options: { value: T; label: string; icon?: string }[];
  onValueChange: (value: T) => void;
  className?: string;
};

export function Choices<T extends string>({ label, options, onValueChange, className, ...props }: Props<T>) {
  return (
    <RadioGroup.Root
      aria-label={label}
      {...props}
      onValueChange={(value) => onValueChange(value as T)}
      className={cn("flex flex-wrap gap-2", className)}
    >
      {options.map((option) => (
        <RadioGroup.Item
          key={option.value}
          value={option.value}
          className="flex h-11 items-center justify-center gap-2 rounded-xl border px-4 font-medium outline-offset-2 outline-primary transition-colors not-data-[state=checked]:hover:bg-light-100 focus-visible:outline-2 data-[state=checked]:border-primary data-[state=checked]:bg-primary/10 data-[state=checked]:text-primary"
        >
          {option.icon && <Icon icon={option.icon} />}
          {option.label}
        </RadioGroup.Item>
      ))}
    </RadioGroup.Root>
  );
}
