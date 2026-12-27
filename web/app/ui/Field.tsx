import { mdiAlertCircleOutline, mdiEyeOffOutline, mdiEyeOutline } from "@mdi/js";
import { useId, useState, type ComponentProps, type ReactNode } from "react";
import { IconButton } from "./Button";
import { Icon } from "./Icon";
import { cn, inputContainer, inputField } from "./styles";

type FieldProps = {
  label: string;
  description?: ReactNode;
  error?: string | null;
};

type InputProps = FieldProps &
  ComponentProps<"input"> & {
    leading?: ReactNode;
    trailing?: ReactNode;
  };

export function Input({ label, description, error, leading, trailing, className, ...props }: InputProps) {
  const id = useId();
  return (
    <div className="flex w-full flex-col gap-1.5">
      <label htmlFor={id} className="font-medium">
        {label}
      </label>
      <div className={inputContainer({ invalid: !!error })}>
        {leading}
        <input
          id={id}
          aria-invalid={!!error || undefined}
          aria-describedby={error || description ? `${id}-help` : undefined}
          {...props}
          className={cn(inputField, className)}
        />
        {trailing}
      </div>
      <div id={`${id}-help`} className="empty:hidden">
        {error ? <FieldError>{error}</FieldError> : description && <p>{description}</p>}
      </div>
    </div>
  );
}

export function FieldError({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="flex gap-2 text-danger-600">
      <Icon icon={mdiAlertCircleOutline} className="mt-0.5" />
      <span className="min-w-0 wrap-anywhere">{children}</span>
    </p>
  );
}

export function PasswordInput(props: Omit<InputProps, "type" | "trailing">) {
  const [visible, setVisible] = useState(false);
  return (
    <Input
      {...props}
      type={visible ? "text" : "password"}
      spellCheck={false}
      autoCapitalize="off"
      trailing={
        <IconButton
          icon={visible ? mdiEyeOffOutline : mdiEyeOutline}
          label={visible ? "Hide" : "Show"}
          onClick={() => setVisible(!visible)}
        />
      }
    />
  );
}

type CodeInputProps = Omit<InputProps, "value" | "onChange"> & {
  value: string;
  onValueChange: (value: string) => void;
  onComplete?: (value: string) => void;
};

export function CodeInput({ onValueChange, onComplete, ...props }: CodeInputProps) {
  return (
    <Input
      {...props}
      type="text"
      name="code"
      autoComplete="one-time-code"
      inputMode="numeric"
      pattern="[0-9]{6}"
      placeholder="000000"
      required
      className="text-xl tracking-[0.35em] tabular-nums placeholder:opacity-40"
      onChange={(event) => {
        const code = event.target.value.replace(/\D/g, "").slice(0, 6);
        onValueChange(code);
        if (code.length === 6 && code !== props.value) onComplete?.(code);
      }}
    />
  );
}
