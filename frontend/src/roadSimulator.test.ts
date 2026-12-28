import { describe, expect, it } from "vitest";
import { newDrive, noControls, route, stepDrive, vehicles, type Vehicle } from "./roadSimulator";

describe("Road Simulator", () => {
  it("requires stopping before the red crossing and then allows passage", () => {
    const red = { ...newDrive("hatchback", 2), distance: route[2].at - 0.1, speed: 8 };
    expect(stepDrive(red, noControls, 0.04).outcome?.title).toMatch(/on red/);
    let waiting = { ...red, speed: 0, distance: route[2].at - 4 };
    for (let frame = 0; frame < 75; frame++) waiting = stepDrive(waiting, { ...noControls, brake: true }, 0.04);
    expect(waiting.waiting).toBeGreaterThan(2.8);
    expect(stepDrive({ ...waiting, distance: red.distance, speed: 5 }, noControls, 0.04).outcome).toBeUndefined();
  });

  it.each(Object.keys(vehicles) as Vehicle[])("allows a complete safe route in the %s", (vehicle) => {
    let drive = newDrive(vehicle);
    const visited = new Set<number>();
    for (let frame = 0; frame < 6000 && !drive.finished && !drive.outcome; frame++) {
      visited.add(drive.stage);
      const stage = route[drive.stage];
      const approach = stage.at - drive.distance;
      let target = drive.stage === 0 ? 10 : 8;
      if (stage.kind === "crossing" && drive.waiting < 2.8 && approach < 18) target = 0;
      if (stage.kind === "finish") {
        target = drive.distance >= stage.at + 2 ? 0 : approach < 8 ? 3 : 6;
      }
      drive = stepDrive(drive, {
        ...noControls,
        right: drive.x < 1.7,
        gas: drive.speed < target - 0.35,
        brake: drive.speed > target + 0.35 || (target === 0 && drive.speed > 0),
      }, 0.035);
    }
    expect(drive.outcome).toBeUndefined();
    expect(drive.finished).toBe(true);
    expect(visited.size).toBe(route.length);
  });

  it("handles the same braking input differently for a van and hatchback", () => {
    const brake = { ...noControls, brake: true };
    const car = stepDrive(newDrive("hatchback"), brake, 0.05);
    const van = stepDrive(newDrive("deliveryVan"), brake, 0.05);
    expect(car.speed).toBeLessThan(van.speed);
  });
});
