import { useState } from "react";
import { dayIn } from "~/lib/time";
import { Choices } from "~/ui/Choices";
import { FieldError } from "~/ui/Field";
import { cn, inputContainer, inputField } from "~/ui/styles";

const presets = [
  { days: 1, label: "1 day" },
  { days: 7, label: "1 week" },
  { days: 30, label: "1 month" }
];

export const endValid = (until: string | null) => until === null || (until.length === 10 && until >= dayIn(0));

type Props = { until: string | null; onChange: (until: string | null) => void };

export function EndInput({ until, onChange }: Props) {
  const [choice, setChoice] = useState(() =>
    until ? String(presets.find(({ days }) => dayIn(days) === until)?.days ?? "date") : "never"
  );

  return (
    <div className="flex flex-col gap-3">
      <Choices
        label="Turn off again after"
        value={choice}
        options={[
          ...presets.map(({ days, label }) => ({ value: String(days), label })),
          { value: "date", label: "Date" },
          { value: "never", label: "Never" }
        ]}
        onValueChange={(value) => {
          setChoice(value);
          if (value === "never") onChange(null);
          else if (value === "date") onChange(until ?? dayIn(7));
          else onChange(dayIn(Number(value)));
        }}
        className="grid grid-cols-3 whitespace-nowrap sm:flex max-sm:[&>*]:px-1"
      />
      {choice === "date" && (
        <div className={cn(inputContainer({ invalid: !endValid(until) }), "w-48")}>
          <input
            type="date"
            aria-label="Last day"
            min={dayIn(0)}
            value={until ?? ""}
            onChange={(event) => onChange(event.target.value)}
            className={cn(inputField, "h-11")}
          />
        </div>
      )}
      {!endValid(until) && <FieldError>Choose today or a later day</FieldError>}
    </div>
  );
}
