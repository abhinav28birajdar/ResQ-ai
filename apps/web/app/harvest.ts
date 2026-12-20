// Offline counterpart to services/api/hub.py. Never persist private drafts.
export const defaults = {
  area: 100,
  rain: 25,
  efficiency: 0.8,
  loss: 0,
  capacity: 3000,
  fill: 1500,
  reserve: 0,
  demand: 0,
  daily_loss: 0,
  length: 2,
  width: 1,
  depth: 1,
};
export type Measures = typeof defaults & { shape: string };
export function project(b: Measures, forecast: number[] = []) {
  const numbers = [
    ...Object.keys(defaults).map((k) => b[k as keyof typeof defaults]),
    ...forecast,
  ];
  const capacity =
    b.shape === "measured"
      ? b.capacity
      : (b.shape === "cylinder" ? Math.PI * b.width ** 2 : b.width * b.length) *
        b.depth *
        1000;
  if (
    !["rectangle", "cylinder", "measured"].includes(b.shape) ||
    numbers.some((n) => !Number.isFinite(n) || n < 0 || n > 1e10) ||
    b.area <= 0 ||
    b.efficiency > 1 ||
    capacity <= 0 ||
    capacity > 1e10 ||
    Math.max(b.fill, b.reserve) > capacity ||
    forecast.length > 7
  )
    return null;
  function estimate(rain: number, fill: number) {
    const gross = b.area * rain,
      collectable = Math.max(0, gross * b.efficiency - b.loss),
      spare = capacity - fill,
      stored = Math.min(collectable, spare),
      total = fill + stored;
    return {
      rain,
      gross,
      collectable,
      spare,
      stored,
      total,
      overflow: collectable - stored,
      days: b.demand
        ? Math.max(0, total - b.reserve) / (b.demand + b.daily_loss)
        : null,
    };
  }
  let level = b.fill;
  const daily = forecast.map((mm) => {
    const day = estimate(mm, level),
      remaining = Math.max(0, day.total - b.daily_loss),
      used = Math.min(b.demand, Math.max(0, remaining - b.reserve));
    level = remaining - used;
    return { ...day, used, shortfall: b.demand - used, closing: level };
  });
  return {
    ...estimate(b.rain, b.fill),
    capacity,
    daily,
    scenarios: [0.5, 1, 1.5].map((x) => estimate(b.rain * x, b.fill)),
  };
}
