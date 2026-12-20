import test from "node:test";
import assert from "node:assert/strict";
import { project, defaults } from "../app/harvest.ts";
import { irrigationGuide } from "../app/irrigation.ts";
test("T27 offline estimates keep the tank reserve and include forecast losses", () => {
  const measures = {
    ...defaults,
    shape: "measured",
    reserve: 500,
    demand: 1500,
    daily_loss: 25,
  };
  const answer = project(measures, [25, 0, 0]);
  assert.equal(answer.gross, 2500);
  assert.equal(answer.collectable, 2000);
  assert.equal(answer.stored, 1500);
  assert.equal(answer.overflow, 500);
  assert.deepEqual(
    answer.daily.map((d) => [d.closing, d.shortfall]),
    [
      [1475, 0],
      [500, 550],
      [475, 1500],
    ],
  );
  assert.equal(project({ ...measures, fill: 3001 }), null);
  assert.equal(project({ ...measures, demand: 0 }).days, null);
});
test("T27 unsupported or expired scheme queries return no claims", () => {
  for (const q of ["PMKSY", "सूक्ष्म सिंचाई", "सूक्ष्म सिंचन"]) {
    assert.equal(
      irrigationGuide(q, Date.parse("2026-12-25")).name,
      "PMKSY · Per Drop More Crop",
    );
    for (const time of [
      NaN,
      Date.parse("2026-10-01"),
      Date.parse("2027-03-21"),
    ])
      assert.equal(irrigationGuide(q, time), null);
  }
  assert.equal(
    irrigationGuide("free tank subsidy", Date.parse("2026-12-25")),
    null,
  );
});
