import { useEffect, useId, useState, type ReactNode } from "react";
import { useSyncs } from "~/api/syncs";
import { bee, SIZE } from "~/lib/bee";

const petals = [
  {
    fill: "fill-logo-red",
    d: "M375.48,267.63c38.64,34.21,69.78,70.87,89.82,105.42c34.42-61.56,57.42-134.71,57.71-181.3c0-.33,0-.63,0-.91c0-68.94-68.77-95.77-128.01-95.77s-128.01,26.83-128.01,95.77c0,.94,0,2.2,0,3.72C300.01,209.24,339.15,235.47,375.48,267.63z"
  },
  {
    fill: "fill-logo-pink",
    d: "M164.7,455.63c24.15-26.87,61.2-55.99,103.01-80.61c44.48-26.18,88.97-44.47,128.02-52.84c-47.91-51.76-110.37-96.24-154.6-110.91c-.31-.1-.6-.19-.86-.28c-65.57-21.3-112.34,35.81-130.64,92.15c-18.3,56.34-14.04,130.04,51.53,151.34C162.05,454.77,163.25,455.16,164.7,455.63z"
  },
  {
    fill: "fill-logo-yellow",
    d: "M681.07,302.19c-18.3-56.34-65.07-113.45-130.64-92.15c-.9.29-2.1.68-3.54,1.15c-3.75,35.93-16.6,81.27-35.96,125.76c-20.59,47.32-45.84,88.27-72.51,118c69.18,13.72,145.86,12.98,190.26-1.14c.31-.1.6-.2.86-.28C695.11,432.22,699.37,358.52,681.07,302.19z"
  },
  {
    fill: "fill-logo-blue",
    d: "M336.54,510.71c-11.15-50.39-14.8-98.36-10.7-138.08c-64.03,29.57-125.63,75.23-153.26,112.76c-.19.26-.37.51-.53.73c-40.52,55.78-.66,117.91,47.27,152.72c47.92,34.82,119.33,53.54,159.86-2.24c.56-.76,1.3-1.78,2.19-3.01C363.28,602.32,347.02,558.08,336.54,510.71z"
  },
  {
    fill: "fill-logo-green",
    d: "M617.57,482.52c-35.33,7.54-82.42,9.33-130.72,4.66c-51.37-4.96-98.11-16.32-134.63-32.5c8.33,70.03,32.73,142.73,59.88,180.6c.19.26.37.51.53.73c40.52,55.78,111.93,37.06,159.86,2.24c47.92-34.82,87.79-96.95,47.27-152.72C619.2,484.77,618.46,483.75,617.57,482.52z"
  }
];

const LAP = 10_000;
const GAP = 13;
const RING = "M-331 2A331 158 0 1 0 331 2A331 158 0 1 0 -331 2ZM-305 -1A305 133 0 1 0 305 -1A305 133 0 1 0 -305 -1Z";

// finishes its lap
function useLap(moving: boolean) {
  const [lap, setLap] = useState(0);
  const running = moving || lap > 0;

  useEffect(() => {
    if (!running || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let last = performance.now();
    let request = requestAnimationFrame(function step(now) {
      const passed = Math.min(Math.max(now - last, 0), 100) / LAP;
      last = now;
      setLap((lap) => (lap + passed < 1 ? lap + passed : moving ? lap + passed - 1 : 0));
      request = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(request);
  }, [moving, running]);

  return lap;
}

export function Logo({ className }: { className?: string }) {
  const id = useId();
  const { data } = useSyncs();
  const { behind, transform, body, stripes, wings, eyes } = bee(useLap(!!data?.some(({ progress }) => progress)));

  const shape = (
    <g transform={transform} strokeWidth={(2 * GAP) / SIZE}>
      {wings.flat().map((wing, index) => (
        <ellipse key={index} {...wing} />
      ))}
      <ellipse {...body} />
    </g>
  );
  const drawn = (
    <g transform={transform}>
      {wings.map((pair, index) =>
        pair.map((wing, side) => (
          <ellipse key={`${index} ${side}`} {...wing} className={index ? "fill-[#b9d3ff]" : "fill-[#8fb8ff]"} />
        ))
      )}
      <clipPath id={`${id}body`}>
        <ellipse {...body} />
      </clipPath>
      <g clipPath={`url(#${id}body)`}>
        <ellipse {...body} className="fill-logo-yellow" />
        <g transform={body.transform} fillRule="evenodd">
          {stripes.map((d, index) => (
            <path key={index} d={d} className={index % 2 ? "fill-logo-yellow" : "fill-[#4250af]"} />
          ))}
        </g>
        {eyes.map((eye, index) => (
          <circle key={index} {...eye} className="fill-white" />
        ))}
      </g>
    </g>
  );
  const mask = (name: string, cut: ReactNode) => (
    <mask id={id + name} maskUnits="userSpaceOnUse" x="-500" y="-500" width="1000" height="1000">
      <path d="M-500-500H500V500H-500Z" fill="#fff" />
      <g stroke="#000" fill="#000" strokeLinejoin="round">
        {cut}
      </g>
    </mask>
  );
  const flower = (colored: boolean) => (
    <g transform="rotate(24) scale(.68) translate(-395.5 -395.5)" strokeWidth={(2 * GAP) / 0.68}>
      {petals.map(({ fill, d }) => (
        <path key={fill} d={d} className={colored ? fill : undefined} />
      ))}
      {!colored && <circle cx="395.5" cy="395.5" r="80" />}
    </g>
  );
  const ring = (half: string) => (
    <path d={RING} fillRule="evenodd" clipPath={`url(#${id}${half})`} className="fill-logo-ring" />
  );

  return (
    <svg viewBox="-393 -324 709 709" overflow="visible" aria-hidden className={className}>
      <defs>
        <clipPath id={`${id}back`}>
          <path d="M-500-500H500V.5H-500Z" />
        </clipPath>
        <clipPath id={`${id}front`}>
          <path d="M-500 0H500V500H-500Z" />
        </clipPath>
        {mask("bee", shape)}
        {mask("flower", flower(false))}
        {mask(
          "near",
          <>
            <path d={RING} fillRule="evenodd" clipPath={`url(#${id}front)`} strokeWidth={2 * GAP} />
            {!behind && shape}
          </>
        )}
      </defs>
      <g transform="rotate(-24)">
        <g mask={`url(#${id}flower)`}>
          <g mask={`url(#${id}bee)`}>{ring("back")}</g>
          {behind && drawn}
        </g>
        <g mask={`url(#${id}near)`}>{flower(true)}</g>
        <g mask={`url(#${id}bee)`}>{ring("front")}</g>
        {!behind && drawn}
      </g>
    </svg>
  );
}
