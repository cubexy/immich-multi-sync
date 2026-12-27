type Props = {
  icon: string;
  size?: string;
  className?: string;
  label?: string;
};

export function Icon({ icon, size = "1.375em", className, label }: Props) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      className={`shrink-0 ${className ?? ""}`}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
    >
      <path d={icon} fill="currentColor" />
    </svg>
  );
}
