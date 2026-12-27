import { useId, type ComponentProps, type ReactNode } from "react";
import { pose, type Pose } from "~/lib/bee";
import { cn } from "~/ui/styles";

export function BeeShape({ pose, flutter, face }: { pose: Pose; flutter?: boolean; face?: ReactNode }) {
  const id = useId();
  const { folded, wings, body, stripes, eyes } = pose;
  const drawn = (
    <g className={cn("origin-[0_-59px] group-hover/bee:animate-flutter", flutter && "animate-flutter")}>
      {wings.map((pair, index) =>
        pair.map((wing, side) => (
          <ellipse key={`${index} ${side}`} {...wing} className={index ? "fill-[#b9d3ff]" : "fill-[#8fb8ff]"} />
        ))
      )}
    </g>
  );
  return (
    <>
      {!folded && drawn}
      <clipPath id={id}>
        <ellipse {...body} />
      </clipPath>
      <g clipPath={`url(#${id})`}>
        <ellipse {...body} className="fill-logo-yellow" />
        <g transform={body.transform} fillRule="evenodd">
          {stripes.map((d, index) => (
            <path key={index} d={d} className={index % 2 ? "fill-logo-yellow" : "fill-[#4250af]"} />
          ))}
        </g>
        {face ?? eyes.map((eye, index) => <circle key={index} {...eye} className="fill-white" />)}
      </g>
      {folded && drawn}
    </>
  );
}

export type Mood = "sitting" | "flying" | "sleeping" | "worried";

const poses = { sitting: pose(118), flying: pose(108), sleeping: pose(106, true), worried: pose(158) };

const [, near] = poses.sleeping.eyes;
const faces: Partial<Record<Mood, ReactNode>> = {
  sleeping: (
    <path
      d={`M${near.cx - 26} ${near.cy}q26 26 52 0`}
      className="fill-none stroke-white stroke-[12]"
      strokeLinecap="round"
    />
  ),
  worried: poses.worried.eyes.map(({ cx, cy, r }, index) => (
    <g key={index}>
      <circle cx={cx} cy={cy} r={2 * r} className="fill-white" />
      <circle cx={cx} cy={cy + 4} r={0.8 * r} className="fill-[#2b3575]" />
    </g>
  ))
};

const DROP = "M0-24C10-8 15 0 15 8A15 15 0 0 1-15 8C-15 0-10-8 0-24Z";

export function Bee({ mood, className, ...props }: { mood: Mood } & ComponentProps<"svg">) {
  return (
    <svg
      viewBox="-140 -160 280 244"
      overflow="visible"
      aria-hidden
      {...props}
      className={cn("pointer-events-none w-11", className)}
    >
      <g
        className={cn(
          "origin-[0_84px]",
          mood === "flying" && "animate-hover",
          mood === "sleeping" && "animate-breathe",
          mood === "worried" && "animate-shiver"
        )}
      >
        <BeeShape pose={poses[mood]} flutter={mood === "flying"} face={faces[mood]} />
      </g>
      {mood === "sleeping" &&
        [0, 1, 2].map((index) => (
          <path
            key={index}
            d="M-16-18H16L-16 18H16"
            transform={`translate(${125 + 58 * index} ${-72 - 32 * index}) scale(${0.7 + 0.3 * index})`}
            className="animate-doze fill-none stroke-primary stroke-[14]"
            style={{ animationDelay: `${index * -1.4}s` }}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        ))}
      {mood === "worried" &&
        [
          [-96, -100, -40],
          [104, -108, 40],
          [128, -40, 65]
        ].map(([x, y, turn]) => (
          <g key={x} transform={`translate(${x} ${y}) rotate(${turn})`}>
            <path d={DROP} className="animate-sweat fill-[#59a5ff]" />
          </g>
        ))}
    </svg>
  );
}
