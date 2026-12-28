import { useEffect, useRef, useState, type PointerEvent } from "react";
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp } from "lucide-react";
import { Link } from "react-router-dom";
import { paintRoad } from "./drawSimulator";
import { newDrive, noControls, route, stepDrive, vehicles, type Controls, type Drive, type Vehicle } from "./roadSimulator";

const keys: Record<string, keyof Controls> = {
  ArrowUp: "gas", w: "gas", ArrowDown: "brake", s: "brake", " ": "brake",
  ArrowLeft: "left", a: "left", ArrowRight: "right", d: "right",
};
const inputs = [
  { key: "left", label: "Steer left", Icon: ArrowLeft },
  { key: "right", label: "Steer right", Icon: ArrowRight },
  { key: "brake", label: "Brake", Icon: ArrowDown },
  { key: "gas", label: "Accelerate", Icon: ArrowUp },
] as const;

export function DrivingGame() {
  const [vehicle, setVehicle] = useState<Vehicle>("hatchback");
  const [drive, setDrive] = useState<Drive>(() => newDrive("hatchback"));
  const [mode, setMode] = useState<"ready" | "driving" | "paused">("ready");
  const [pressed, setPressed] = useState<Controls>(noControls);
  const state = useRef(drive);
  const canvas = useRef<HTMLCanvasElement>(null);
  const controls = useRef<Controls>({ ...noControls });
  const board = useRef<HTMLDivElement>(null);
  const stage = route[drive.stage];

  function control(key: keyof Controls, value: boolean) {
    if (controls.current[key] === value) return;
    controls.current = { ...controls.current, [key]: value };
    setPressed(controls.current);
  }

  function resetControls() {
    controls.current = { ...noControls };
    setPressed(noControls);
  }

  function begin(next: Drive) {
    resetControls();
    state.current = next;
    setDrive(next);
    setMode("driving");
    requestAnimationFrame(() => board.current?.focus());
  }

  useEffect(() => {
    const ctx = canvas.current?.getContext("2d");
    if (!ctx) return;
    paintRoad(ctx, state.current);
    if (mode !== "driving") return;
    let frame = 0;
    let last = 0;
    let hud = 0;
    function tick(now: number) {
      const previous = state.current;
      const dt = last ? (now - last) / 1000 : 0;
      last = now;
      const next = stepDrive(previous, controls.current, dt);
      state.current = next;
      paintRoad(ctx!, next);
      if (now - hud > 90 || previous.stage !== next.stage || next.finished || next.outcome) {
        setDrive(next);
        hud = now;
      }
      if (next.finished || next.outcome) {
        resetControls();
        setMode("paused");
        return;
      }
      frame = requestAnimationFrame(tick);
    }
    frame = requestAnimationFrame(tick);
    const pause = () => {
      resetControls();
      setDrive(state.current);
      setMode("paused");
    };
    const visibility = () => { if (document.hidden) pause(); };
    const releaseKey = (event: KeyboardEvent) => {
      const key = keys[event.key];
      if (key) control(key, false);
    };
    window.addEventListener("keyup", releaseKey);
    window.addEventListener("blur", pause);
    document.addEventListener("visibilitychange", visibility);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("keyup", releaseKey);
      window.removeEventListener("blur", pause);
      document.removeEventListener("visibilitychange", visibility);
    };
  }, [mode, vehicle]);

  const active = mode === "driving";
  const brakeAtCrossing = stage.kind === "crossing" && drive.waiting < 2.8;
  const startHold = (event: PointerEvent<HTMLButtonElement>, key: keyof Controls) => {
    if (!active) return;
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    control(key, true);
  };

  return (
    <section className="studio-driving" aria-label="Road simulator">
      <h2>Road Simulator</h2>
      <p>Make it home through traffic, roadworks, a crossing, and rain. Drive for a safe arrival. There’s no time bonus.</p>
      {mode === "ready" && (
        <label className="studio-vehicle-picker">
          Choose your vehicle
          <select value={vehicle} onChange={(event) => {
            const choice = event.target.value as Vehicle;
            const preview = newDrive(choice);
            setVehicle(choice);
            state.current = preview;
            setDrive(preview);
          }}>
            {Object.entries(vehicles).map(([key, value]) => <option key={key} value={key}>{value.name}</option>)}
          </select>
          <small>{vehicles[vehicle].description}</small>
        </label>
      )}
      <div
        className="studio-road"
        ref={board}
        tabIndex={0}
        aria-label="Driving area"
        onKeyDown={(event) => {
          const key = keys[event.key];
          if (!active || !key || event.target !== event.currentTarget) return;
          event.preventDefault();
          control(key, true);
        }}
        onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) resetControls(); }}
      >
        <canvas ref={canvas} width={800} height={440} aria-hidden="true" />
        <div className="studio-road-hud">
          <span>{Math.round(drive.speed * 3.6)} km/h</span>
          <span>Limit {stage.limit}</span>
          <span>{Math.round(drive.distance)} m / {route.at(-1)?.end} m</span>
        </div>
        {mode === "ready" && <button className="primary studio-road-start" onClick={() => begin(newDrive(vehicle))}>Start drive</button>}
      </div>
      <p className="studio-road-tip" role="status">
        <strong>{stage.title}</strong> {stage.tip}
        {stage.kind === "crossing" && <span className={brakeAtCrossing ? "studio-signal-red" : "studio-signal-green"}>
          {brakeAtCrossing ? "Red · stop before the line" : "Green · proceed when clear"}
        </span>}
      </p>
      <p>Use arrow keys or hold the controls below. Release the accelerator to coast.</p>
      <div className="studio-pedals">
        {inputs.map(({ key, label, Icon }) => (
          <button
            type="button"
            className="secondary"
            key={key}
            aria-label={label}
            aria-pressed={pressed[key]}
            disabled={!active}
            onPointerDown={(event) => startHold(event, key)}
            onPointerUp={() => control(key, false)}
            onPointerCancel={() => control(key, false)}
            onLostPointerCapture={() => control(key, false)}
            onKeyDown={(event) => {
              if (event.key === " " || event.key === "Enter") {
                event.preventDefault();
                control(key, true);
              }
            }}
            onKeyUp={(event) => { if (event.key === " " || event.key === "Enter") control(key, false); }}
          ><Icon size={20} /> {label}</button>
        ))}
      </div>
      {drive.outcome && (
        <div className="studio-outcome" role="status">
          <strong>{drive.outcome.title}</strong>
          <p>{drive.outcome.tip}</p>
          <button className="primary" onClick={() => begin(newDrive(vehicle, drive.stage, drive))}>Try this section again</button>
        </div>
      )}
      {drive.finished && (
        <div className="studio-outcome is-safe" role="status">
          <strong>You made it home safely.</strong>
          <p>{drive.incidents} {drive.incidents === 1 ? "retry" : "retries"} · {Math.round(drive.speeding)} seconds above the simulated limit · {Math.round(drive.following)} seconds following too closely.</p>
          <Link to="/awareness">Watch real road safety footage</Link>
        </div>
      )}
      <div className="studio-game-actions">
        {active && <button className="secondary" onClick={() => {
          resetControls();
          setDrive(state.current);
          setMode("paused");
        }}>Pause drive</button>}
        {mode === "paused" && !drive.finished && !drive.outcome && (
          <button className="primary" onClick={() => begin(state.current)}>Resume drive</button>
        )}
        {mode !== "ready" && <button className="secondary" onClick={() => {
          resetControls();
          const next = newDrive(vehicle);
          state.current = next;
          setDrive(next);
          setMode("ready");
        }}>Restart or change vehicle</button>}
      </div>
      <p className="studio-sim-note">This is a simplified driving simulation. On real roads, follow local signs and check traffic and blind spots before changing lanes.</p>
    </section>
  );
}
