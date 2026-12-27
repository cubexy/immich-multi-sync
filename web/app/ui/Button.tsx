import type { ComponentProps, ReactNode } from "react";
import { Link } from "react-router";
import { tv } from "tailwind-variants";
import { Icon } from "./Icon";
import { Spinner } from "./Spinner";
import { cn, type Color } from "./styles";
import { Tooltip } from "./Tooltip";

const button = tv({
  base: "relative flex min-h-11 shrink-0 cursor-pointer items-center justify-center gap-2 text-base font-medium outline-offset-2 transition-colors focus-visible:outline-2 disabled:cursor-not-allowed disabled:opacity-50",
  variants: {
    icon: {
      true: "size-11 rounded-full",
      false: "rounded-xl px-5 py-2"
    },
    outline: {
      primary: "outline-primary",
      secondary: "outline-dark",
      success: "outline-success",
      warning: "outline-warning",
      danger: "outline-danger-600"
    },
    filled: {
      primary: "bg-primary text-light not-disabled:hover:bg-primary/80",
      secondary: "bg-dark text-light not-disabled:hover:bg-dark/80",
      success: "bg-success text-light not-disabled:hover:bg-success/80",
      warning: "bg-warning text-light not-disabled:hover:bg-warning/80",
      danger: "bg-danger-600 text-light not-disabled:hover:bg-danger-600/80"
    },
    tonal: {
      primary: "bg-primary/10 text-primary not-disabled:hover:bg-primary/20",
      secondary: "bg-dark/10 text-dark not-disabled:hover:bg-dark/15",
      success: "bg-success/10 text-success-700 not-disabled:hover:bg-success/20",
      warning: "bg-warning/10 text-warning-700 not-disabled:hover:bg-warning/20",
      danger: "bg-danger/10 text-danger-600 not-disabled:hover:bg-danger/20"
    },
    ghost: {
      primary: "text-primary not-disabled:hover:bg-primary/15",
      secondary: "text-dark not-disabled:hover:bg-dark/10",
      success: "text-success-700 not-disabled:hover:bg-success/15",
      warning: "text-warning-700 not-disabled:hover:bg-warning/15",
      danger: "text-danger-600 not-disabled:hover:bg-danger/15"
    }
  }
});

type Look = {
  variant?: "filled" | "tonal" | "ghost";
  color?: Color;
  loading?: boolean;
  leadingIcon?: string;
  trailingIcon?: string;
};

type ButtonProps = Look & Omit<ComponentProps<"button">, "color">;
type LinkButtonProps = Look & ComponentProps<typeof Link>;

const classes = ({ variant = "filled", color = "primary" }: Look, icon: boolean, className?: string) =>
  cn(button({ icon, outline: color, [variant]: color }), className);

function Content({ loading, leadingIcon, trailingIcon, children }: Look & { children: ReactNode }) {
  return (
    <>
      {loading ? <Spinner /> : leadingIcon && <Icon icon={leadingIcon} />}
      {children}
      {trailingIcon && <Icon icon={trailingIcon} />}
    </>
  );
}

export function Button({
  variant,
  color,
  loading,
  leadingIcon,
  trailingIcon,
  className,
  children,
  ...props
}: ButtonProps) {
  return (
    <button
      type="button"
      {...props}
      disabled={props.disabled || loading}
      className={classes({ variant, color }, false, className)}
    >
      <Content {...{ loading, leadingIcon, trailingIcon, children }} />
    </button>
  );
}

export function LinkButton({
  variant,
  color,
  leadingIcon,
  trailingIcon,
  className,
  children,
  ...props
}: LinkButtonProps) {
  return (
    <Link prefetch="intent" {...props} className={classes({ variant, color }, false, className)}>
      <Content {...{ leadingIcon, trailingIcon, children: children as ReactNode }} />
    </Link>
  );
}

type IconButtonProps = Omit<ButtonProps, "children" | "leadingIcon" | "trailingIcon"> & { icon: string; label: string };

export function IconButton({
  icon,
  label,
  variant = "ghost",
  color = "secondary",
  loading,
  className,
  ...props
}: IconButtonProps) {
  return (
    <Tooltip text={label}>
      <button
        type="button"
        aria-label={label}
        {...props}
        disabled={props.disabled || loading}
        className={classes({ variant, color }, true, className)}
      >
        {loading ? <Spinner /> : <Icon icon={icon} size="1.5rem" />}
      </button>
    </Tooltip>
  );
}

export function ExternalLink({ className, children, ...props }: ComponentProps<"a">) {
  return (
    <a
      target="_blank"
      rel="noopener noreferrer"
      {...props}
      className={cn("rounded-xs outline-offset-2 outline-primary focus-visible:outline-2", className)}
    >
      {children}
    </a>
  );
}

export const externalButton = (look: Look, className?: string) => classes(look, false, className);
