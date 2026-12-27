import { Switch as Primitive } from "radix-ui";
import { useId, type ReactNode } from "react";

type Props = {
  label: string;
  description: ReactNode;
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
};

export function Switch({ label, description, ...props }: Props) {
  const id = useId();
  return (
    <div className="flex items-start gap-4">
      <div className="min-w-0 flex-1">
        <label htmlFor={id} className="block cursor-pointer font-medium">
          {label}
        </label>
        <p id={`${id}-text`}>{description}</p>
      </div>
      <Primitive.Root
        id={id}
        aria-describedby={`${id}-text`}
        {...props}
        className="relative h-8 w-13 shrink-0 rounded-full border-2 border-transparent outline-offset-2 outline-primary transition-colors before:absolute before:-inset-2 focus-visible:outline-2 data-[state=checked]:bg-primary-100 data-[state=unchecked]:border-light-500 data-[state=unchecked]:bg-light-200 dark:data-[state=checked]:bg-primary-200"
      >
        <Primitive.Thumb className="block size-4 rounded-full bg-gray-600 transition-transform duration-100 data-[state=checked]:translate-x-6.5 data-[state=checked]:scale-150 data-[state=checked]:bg-primary data-[state=unchecked]:translate-x-1.5 dark:data-[state=unchecked]:bg-gray-400" />
      </Primitive.Root>
    </div>
  );
}
