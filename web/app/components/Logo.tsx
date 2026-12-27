import { useEffect, useId, useState, type ReactNode } from "react";
import { useSyncs } from "~/api/syncs";
import { bee, SIZE } from "~/lib/bee";

const LAP = 10_000;
const GAP = 13;
const RING = "M-331 2A331 158 0 1 0 331 2A331 158 0 1 0 -331 2ZM-305 -1A305 133 0 1 0 305 -1A305 133 0 1 0 -305 -1Z";
const FLOWER =
  "M59 123A65 65 0 1 1 -59 123A65 65 0 1 1 -133 30A65 65 0 1 1 -106 -85A65 65 0 1 1 -0 -136A65 65 0 1 1 106 -85A65 65 0 1 1 133 30A65 65 0 1 1 59 123ZM-50 0A50 50 0 1 0 50 0A50 50 0 1 0 -50 0Z";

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
  const flower = <path d={FLOWER} fillRule="evenodd" strokeWidth={2 * GAP} />;
  const ring = (half: string) => (
    <path d={RING} fillRule="evenodd" clipPath={`url(#${id}${half})`} className="fill-logo-ring" />
  );

  return (
    <svg viewBox="-393 -329 709 709" overflow="visible" aria-hidden className={className}>
      <defs>
        <clipPath id={`${id}back`}>
          <path d="M-500-500H500V.5H-500Z" />
        </clipPath>
        <clipPath id={`${id}front`}>
          <path d="M-500 0H500V500H-500Z" />
        </clipPath>
        {mask("bee", shape)}
        {mask("flower", flower)}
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
        <g mask={`url(#${id}near)`} className="fill-logo-flower">
          {flower}
        </g>
        <g mask={`url(#${id}bee)`}>{ring("front")}</g>
        {!behind && drawn}
      </g>
    </svg>
  );
}
