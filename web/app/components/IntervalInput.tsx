import { useState } from "react";
import { interval as intervalText } from "~/lib/time";
import { Choices } from "~/ui/Choices";
import { FieldError } from "~/ui/Field";
import { cn, inputContainer, inputField } from "~/ui/styles";

const presets = [5, 15, 60, 360, 1440];
const units = [
  { value: "1", label: "Minutes" },
  { value: "60", label: "Hours" },
  { value: "1440", label: "Days" }
];

export const intervalValid = (minutes: number) => Number.isInteger(minutes) && minutes >= 1 && minutes <= 10080;

const largestUnit = (minutes: number) => units.findLast(({ value }) => minutes % Number(value) === 0)?.value ?? "1";

type Props = { minutes: number; onChange: (minutes: number) => void };

export function IntervalInput({ minutes, onChange }: Props) {
  const [custom, setCustom] = useState(!presets.includes(minutes));
  const [unit, setUnit] = useState(() => largestUnit(minutes));
  const [amount, setAmount] = useState(() => String(minutes / Number(unit)));

  const update = (amount: string, unit: string) => {
    setAmount(amount);
    setUnit(unit);
    onChange(Number(amount) * Number(unit));
  };

  return (
    <div className="flex flex-col gap-3">
      <Choices
        label="How often"
        value={custom ? "custom" : String(minutes)}
        options={[
          ...presets.map((value) => ({ value: String(value), label: label(value) })),
          { value: "custom", label: "Custom" }
        ]}
        onValueChange={(value) => {
          setCustom(value === "custom");
          if (value !== "custom") return onChange(Number(value));
          const unit = largestUnit(minutes);
          update(String(minutes / Number(unit)), unit);
        }}
        className="grid grid-cols-3 whitespace-nowrap sm:flex max-sm:[&>*]:px-1"
      />
      {custom && (
        <div className="flex flex-wrap gap-2">
          <div className={cn(inputContainer({ invalid: !intervalValid(minutes) }), "w-20 sm:w-24")}>
            <input
              type="number"
              inputMode="numeric"
              min={1}
              aria-label="Amount"
              value={amount}
              onChange={(event) => update(event.target.value, unit)}
              className={cn(inputField, "h-11")}
            />
          </div>
          <Choices
            label="Unit"
            value={unit}
            options={units}
            onValueChange={(value) => update(amount, value)}
            className="flex-nowrap max-sm:[&>*]:px-2.5"
          />
        </div>
      )}
      {!intervalValid(minutes) && <FieldError>Choose between 1 minute and 7 days</FieldError>}
    </div>
  );
}

const label = (minutes: number) => {
  const text = intervalText(minutes);
  return /^\d/.test(text) ? text : `1 ${text}`;
};
