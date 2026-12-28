import { useRef, useState } from "react";
import { ArrowRight, BadgeCheck, Brain, CarFront, ClipboardList, Gamepad2, RotateCcw } from "lucide-react";
import { Link } from "react-router-dom";
import { PublicNav } from "./Public";
import { DrivingGame } from "./DrivingGame";
import { MemoryGame } from "./MemoryGame";
import { gameScenarios, type Scenario } from "./gameScenarios";

type Answer = { question: Scenario; choice: number };
type Run = { title: string; questions: Scenario[]; answers: Answer[]; choice?: number };
type Best = Record<string, number>;

const progressKey = "tera-game-studio-best-v1";

function mixQuestions() {
  const questions = [...gameScenarios];
  for (let index = questions.length - 1; index > 0; index--) {
    const swap = Math.floor(Math.random() * (index + 1));
    [questions[index], questions[swap]] = [questions[swap], questions[index]];
  }
  return questions;
}

function readBest(): Best {
  try {
    const parsed = JSON.parse(localStorage.getItem(progressKey) ?? "{}");
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      const scores: Best = {};
      for (const [track, value] of Object.entries(parsed)) {
        if (typeof value === "number" && Number.isInteger(value) && value >= 0) {
          scores[track] = value;
        }
      }
      return scores;
    }
  } catch {
    // Private browsing and quota restrictions can prevent storage access.
  }
  return {};
}

export function GameStudio() {
  const [game, setGame] = useState<"quiz" | "memory" | "drive">();
  const [run, setRun] = useState<Run>();
  const [best, setBest] = useState(readBest);
  const [mode, setMode] = useState<string>();
  const title = useRef<HTMLHeadingElement>(null);
  const feedback = useRef<HTMLDivElement>(null);
  const back = useRef<HTMLButtonElement>(null);
  const question = run?.questions[run.answers.length];
  const picked = question && run?.choice !== undefined ? question.options[run.choice] : undefined;
  const correct = run?.answers.filter(({ question, choice }) => question.options[choice].safe).length ?? 0;
  const missed = run?.answers.filter(({ question, choice }) => !question.options[choice].safe).map(({ question }) => question) ?? [];

  function focusTitle() {
    requestAnimationFrame(() => title.current?.focus());
  }

  function start(name: string, questions: Scenario[], track?: string) {
    setMode(track);
    setRun({ title: name, questions, answers: [] });
    focusTitle();
  }

  function advance() {
    if (!question || !run || run.choice === undefined) return;
    const answers = [...run.answers, { question, choice: run.choice }];
    if (mode && answers.length === run.questions.length) {
      const score = answers.filter(({ question, choice }) => question.options[choice].safe).length;
      const updated = { ...best, [mode]: Math.max(best[mode] ?? 0, score) };
      setBest(updated);
      try { localStorage.setItem(progressKey, JSON.stringify(updated)); } catch { /* The current session still has its score. */ }
    }
    setRun({ ...run, answers, choice: undefined });
    focusTitle();
  }

  return (
    <>
      <PublicNav />
      <main className="public-content game-studio">
        <header className="studio-intro">
          <div className="studio-tag"><Gamepad2 size={17} /> TERA Game Studio</div>
          <h1>Learn by playing.</h1>
          <p>Try a drive through everyday hazards, match situations to safe actions, or test what you’d do in an emergency.</p>
          <a className="secondary" href="#campaign">Watch the campaign</a>
        </header>
        <section className="studio-game" aria-label="Safety games">
          {!game ? (
            <>
              <h2 ref={title} tabIndex={-1}>Choose a game</h2>
              <div className="studio-tracks">
                <button className="studio-track" onClick={() => {
                  setGame("quiz");
                  start("Safety Challenge", mixQuestions(), "mixed");
                }}>
                  <ClipboardList size={24} />
                  <strong>Safety Challenge</strong>
                  <span>One quiz covering the road, home hazards, and getting help.</span>
                  <small>{best.mixed === undefined ? `${gameScenarios.length} decisions` : `Personal best ${best.mixed} / ${gameScenarios.length}`}</small>
                </button>
                <button className="studio-track" onClick={() => { setGame("memory"); requestAnimationFrame(() => back.current?.focus()); }}>
                  <Brain size={24} />
                  <strong>Safety Memory Match</strong>
                  <span>Flip cards and pair everyday situations with safe actions.</span>
                  <small>6 pairs</small>
                </button>
                <button className="studio-track" onClick={() => { setGame("drive"); requestAnimationFrame(() => back.current?.focus()); }}>
                  <CarFront size={24} />
                  <strong>Road Simulator</strong>
                  <span>Choose a vehicle, read the road, and get home safely.</span>
                  <small>6 road situations</small>
                </button>
              </div>
            </>
          ) : (
            <>
              <button ref={back} className="secondary studio-back" onClick={() => {
                setGame(undefined);
                setRun(undefined);
                focusTitle();
              }}>Back to games</button>
              {game === "memory" && <MemoryGame />}
              {game === "drive" && <DrivingGame />}
            </>
          )}
          {game === "quiz" && run && (
            <div className="studio-play">
              {question ? (
                <>
                  <div className="studio-progress">
                    <label htmlFor="studio-progress">{run.title} · Decision {run.answers.length + 1} of {run.questions.length}</label>
                    <progress id="studio-progress" max={run.questions.length} value={run.answers.length + (picked ? 1 : 0)} />
                  </div>
                  <h2 ref={title} tabIndex={-1}>{question.title}</h2>
                  <p>{question.scene}</p>
                  <div className="studio-choices">
                    {question.options.map((option, index) => (
                      <button
                        key={option.text}
                        type="button"
                        aria-pressed={run.choice === index}
                        disabled={!!picked}
                        onClick={() => {
                          setRun({ ...run, choice: index });
                          requestAnimationFrame(() => feedback.current?.focus());
                        }}
                      >
                        {option.text}
                      </button>
                    ))}
                  </div>
                  {picked && (
                    <div className={`studio-outcome${picked.safe ? " is-safe" : ""}`}>
                      <div role="status" ref={feedback} tabIndex={-1}>
                        <strong>{picked.safe ? "Safer choice" : "What could happen"}</strong>
                        <p>{picked.outcome}</p>
                        <p>{question.lesson}</p>
                      </div>
                      <a href={question.source[1]}>{question.source[0]}</a>
                    </div>
                  )}
                  {picked && <button className="primary" onClick={advance}>{run.answers.length + 1 === run.questions.length ? "See results" : "Next decision"} <ArrowRight size={18} /></button>}
                </>
              ) : (
                <>
                  <h2 ref={title} tabIndex={-1}><BadgeCheck size={24} /> Challenge complete</h2>
                  <p className="studio-score">{correct} / {run.questions.length} safer choices</p>
                  {missed.length ? (
                    <>
                      <ul>{missed.map(({ id, title: name, lesson }) => <li key={id}><strong>{name}</strong> {lesson}</li>)}</ul>
                      <button className="primary" onClick={() => start("Practise missed decisions", missed)}><RotateCcw size={17} /> Retry missed decisions</button>
                    </>
                  ) : <p>You chose the safer option in each scenario.</p>}
                  <button className="secondary" onClick={() => start(run.title, run.questions, mode)}><RotateCcw size={17} /> Play again</button>
                </>
              )}
            </div>
          )}
        </section>
        <section id="campaign" className="studio-film" aria-labelledby="campaign-title">
          <h2 id="campaign-title">Someone is waiting for you. Make it home safely.</h2>
          <video controls playsInline preload="metadata" poster="/game-studio/make-it-home.jpg" aria-label="Make it home safely campaign film">
            <source src="/game-studio/make-it-home.mp4" type="video/mp4" />
          </video>
          <details>
            <summary>Film transcript</summary>
            <p>On a road at dusk, a message from home lights up. The driver keeps their eyes on the road and leaves space behind the car ahead. At home, a family waits at the dinner table. The driver turns into the driveway and arrives safely.</p>
            <p>On-screen message: “A message can wait. Leave room to stop. Someone is waiting for you. Make it home safely.”</p>
          </details>
          <Link to="/awareness">Watch more road safety videos <ArrowRight size={16} /></Link>
        </section>
      </main>
    </>
  );
}
