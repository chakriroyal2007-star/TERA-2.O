export const vehicles = {
  hatchback: { name: "Hatchback", description: "Responsive steering and balanced braking.", color: "#5298ab", width: 1.72, throttle: 3.1, brake: 6.1, steering: 2.6 },
  motorcycle: { name: "Motorcycle", description: "A narrower vehicle with quicker steering.", color: "#dc885b", width: 0.82, throttle: 3.6, brake: 5.8, steering: 3.2 },
  deliveryVan: { name: "Delivery van", description: "Wider body and a longer simulated stop.", color: "#a0a0bf", width: 2.2, throttle: 2.3, brake: 4.9, steering: 1.9 },
};
export type Vehicle = keyof typeof vehicles;
export type Controls = { gas: boolean; brake: boolean; left: boolean; right: boolean };
type Hazard = "traffic" | "work" | "crossing" | "puddle" | "door" | "finish";

export const route = [
  { kind: "traffic", title: "Slow traffic", tip: "Lift off early to leave a gap. If the other lane is clear, pass without speeding.", start: 0, at: 105, end: 138, limit: 50 },
  { kind: "work", title: "Roadworks ahead", tip: "Brake early. The cones close the left lane. Check that the right lane is clear before moving over.", start: 138, at: 216, end: 246, limit: 40 },
  { kind: "crossing", title: "Pedestrian crossing", tip: "Stop before the crossing and wait for the signal to turn green.", start: 246, at: 320, end: 345, limit: 30 },
  { kind: "puddle", title: "Rain and standing water", tip: "Slow down smoothly before the wet section. Use the clear lane around the puddle.", start: 345, at: 423, end: 453, limit: 30 },
  { kind: "door", title: "Parked vehicles", tip: "Leave room beside parked cars. A door can open into your lane.", start: 453, at: 522, end: 548, limit: 30 },
  { kind: "finish", title: "Arrive safely", tip: "Brake to a complete stop in the marked bay.", start: 548, at: 613, end: 633, limit: 25 },
] as const;

export type RoadObject = { x: number; z: number; width: number; kind: "car" | "van" | "cone" | "puddle" | "door" | "person"; color?: string };
export type Drive = {
  vehicle: Vehicle;
  stage: number;
  distance: number;
  speed: number;
  x: number;
  time: number;
  waiting: number;
  speeding: number;
  following: number;
  incidents: number;
  outcome?: { title: string; tip: string };
  finished: boolean;
};

export const noControls: Controls = { gas: false, brake: false, left: false, right: false };
const leftLane = -1.75;
const rightLane = 1.75;
const clamp = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value));

export function newDrive(vehicle: Vehicle, stage = 0, previous?: Drive): Drive {
  return {
    vehicle, stage, distance: route[stage].start, speed: previous ? 0 : 7,
    x: leftLane, time: 0, waiting: 0, speeding: previous?.speeding ?? 0,
    following: previous?.following ?? 0, incidents: previous?.incidents ?? 0, finished: false,
  };
}

function trafficPosition(drive: Drive) {
  return 46 + Math.min(60, drive.time * 3.5);
}

export function roadObjects(drive: Drive): RoadObject[] {
  const stage = route[drive.stage];
  const objects: RoadObject[] = [];
  if (stage.kind === "traffic") {
    objects.push(
      { x: leftLane, z: trafficPosition(drive), width: 2, kind: "van", color: "#bc985b" },
      { x: rightLane, z: 72 + drive.time * 6.2, width: 1.85, kind: "car", color: "#699ca4" },
    );
  } else if (stage.kind === "work") {
    [0, 3, 6, 9, 12].forEach((offset) => {
      objects.push({ x: leftLane, z: stage.at + offset, width: 2.7, kind: "cone" });
    });
    objects.push({ x: rightLane, z: stage.at - 18 + drive.time * 4, width: 1.8, kind: "car", color: "#638fa6" });
  } else if (stage.kind === "crossing" && drive.waiting < 2.8) {
    objects.push({ x: -3.9 + 7.8 * Math.min(1, drive.waiting / 2.8), z: stage.at + 3, width: 0.48, kind: "person" });
  } else if (stage.kind === "puddle") {
    objects.push({ x: leftLane, z: stage.at, width: 2.4, kind: "puddle" });
  } else if (stage.kind === "door") {
    for (const offset of [-14, 0, 13]) {
      objects.push({ x: -3.72, z: stage.at + offset, width: 1.35, kind: "car", color: "#92747c" });
    }
    objects.push({ x: -2.65, z: stage.at, width: 0.65, kind: "door" });
  }
  return objects;
}

export function stepDrive(drive: Drive, controls: Controls, elapsed: number): Drive {
  if (drive.finished || drive.outcome) return drive;
  const dt = clamp(elapsed, 0, 0.05);
  const stage = route[drive.stage];
  const vehicle = vehicles[drive.vehicle];
  const braking = vehicle.brake * (stage.kind === "puddle" ? 0.7 : 1);
  const acceleration = controls.brake ? -braking : controls.gas ? vehicle.throttle : -0.68;
  const speed = clamp(drive.speed + acceleration * dt, 0, 22);
  const steer = Number(controls.right) - Number(controls.left);
  const edge = 3.45 - vehicle.width / 2;
  const x = clamp(drive.x + steer * vehicle.steering * Math.min(1, speed / 4) * dt, -edge, edge);
  const distance = drive.distance + (drive.speed + speed) * dt / 2;
  const next = { ...drive, x, speed, distance, time: drive.time + dt };
  if (speed * 3.6 > stage.limit + 2) next.speeding += dt;

  const stop = (title: string, tip: string): Drive => ({
    ...next, speed: 0, incidents: next.incidents + 1, outcome: { title, tip },
  });

  if (stage.kind === "crossing") {
    if (drive.waiting < 2.8 && distance >= stage.at) {
      return stop("You passed the stop line on red", "Come to a full stop ahead of the line and wait for the pedestrian to finish crossing.");
    }
    if (distance >= stage.at - 20 && distance < stage.at && speed < 0.12) next.waiting += dt;
  }

  for (const object of roadObjects(drive)) {
    if (object.kind === "person") continue;
    const gap = object.z - distance;
    const samePath = Math.abs(object.x - x) < (object.width + vehicle.width) / 2;
    if (samePath && gap > -1.2 && gap < (object.kind === "puddle" ? 2.5 : 1.6)) {
      if (object.kind === "puddle") {
        return stop("You entered standing water", "Slow early and stay on the clear part of the road. If water blocks the road, turn around safely.");
      } else {
        return stop(
          object.kind === "cone" ? "You entered the closed lane" : object.kind === "door" ? "Too close to a parked car" : "You ran out of stopping space",
          object.kind === "cone" ? "Slow down and move to the clear lane before the cones."
            : object.kind === "door" ? "Leave a buffer beside parked vehicles. Watch for doors and people stepping out."
              : "Ease off sooner, keep a safe gap, and brake before the vehicle fills your view.",
        );
      }
    }
    if (samePath && (object.kind === "car" || object.kind === "van") && gap > 0 && gap < speed * 2 && speed > 2) {
      next.following += dt;
    }
  }

  if (stage.kind === "finish") {
    if (distance > stage.end) return stop("You overshot the stopping bay", "Ease off sooner and brake to a complete stop in the marked area.");
    if (distance >= stage.at && speed < 0.12) return { ...next, finished: true };
  } else if (distance >= stage.end) {
    return { ...next, stage: drive.stage + 1, time: 0, waiting: 0 };
  }
  return next;
}
