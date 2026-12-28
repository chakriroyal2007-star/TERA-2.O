import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { PageHead } from "./components";
import { PublicNav } from "./Public";
import { awarenessScenarios } from "./awarenessVideos";

const mediaOrigin = "https://mmx.prnewswire.com/media";
const sourceOrigin = "https://mediaroom.iihs.org";

export function Awareness() {
  const [params, setParams] = useSearchParams();
  const [failed, setFailed] = useState<string[]>([]);
  const scenario = awarenessScenarios.find(({ id }) => id === params.get("topic")) ?? awarenessScenarios[0];
  const source = `${sourceOrigin}/${scenario.source}`;

  return (
    <>
      <PublicNav />
      <main className="public-content awareness">
        <PageHead eyebrow="Road safety" title="TERA Awareness">
          Watch real road footage and controlled crash tests, then see what you can do to reduce the risk.
        </PageHead>
        <label className="awareness-picker">Choose a scenario
          <select value={scenario.id} onChange={(event) => {
            setParams({ topic: event.target.value }, { replace: true });
            setFailed([]);
          }}>
            {awarenessScenarios.map(({ id, title }) => <option key={id} value={id}>{title}</option>)}
          </select>
        </label>
        <p>Some videos show vehicle impacts and crash-test dummies.</p>
        <div className="awareness-pair" key={scenario.title}>
          {scenario.clips.map(({ file, title, description }, index) => (
            <figure key={file}>
              <h2 id={`awareness-clip-${index}`}>{title}</h2>
              <video
                aria-labelledby={`awareness-clip-${index}`}
                controls
                playsInline
                preload="none"
                src={`${mediaOrigin}/${file}`}
                onPlay={(event) => {
                  const player = event.currentTarget;
                  player.closest(".awareness-pair")?.querySelectorAll("video").forEach((other) => {
                    if (other !== player) other.pause();
                  });
                }}
                onError={() => setFailed((previous) => previous.includes(file) ? previous : [...previous, file])}
              />
              <figcaption>
                {description}
                {failed.includes(file) && <p role="status">The video could not load here. <a href={source}>Open the publisher’s player</a>.</p>}
              </figcaption>
            </figure>
          ))}
        </div>
        <p className="awareness-takeaway"><strong>What to do on the road</strong> {scenario.takeaway}</p>
        <p><Link to="/game-studio">Practise in TERA Game Studio</Link></p>
        <p><Link to="/hazards">Report a road hazard</Link></p>
        <p>Video source <a href={source}>Insurance Institute for Highway Safety</a></p>
      </main>
    </>
  );
}
