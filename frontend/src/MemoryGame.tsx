import { useEffect, useState } from "react";
import { Flame, Phone, ShieldCheck, Waves, CarFront, MapPin } from "lucide-react";

const pairs = [
  { icon: Flame, symbol: "Fire alarm", action: "Use a clear exit", lesson: "Get out through a clear exit and call for help from safety." },
  { icon: Phone, symbol: "Urgent help in India", action: "Call 112", lesson: "Give your location and tell the operator what is happening." },
  { icon: ShieldCheck, symbol: "Passenger safety", action: "Buckle up", lesson: "Use a seat belt in every seat, on every trip." },
  { icon: Waves, symbol: "Flooded road", action: "Turn around", lesson: "Find an open route away from floodwater." },
  { icon: CarFront, symbol: "Moving traffic", action: "Put your phone away", lesson: "Reply when you are safely parked." },
  { icon: MapPin, symbol: "Locked campus gate", action: "Name an open entrance", lesson: "Give both the incident location and an entrance responders can use." },
] as const;

function shuffleCards() {
  const cards = pairs.flatMap((_, pair) => [{ id: pair * 2, pair, action: false }, { id: pair * 2 + 1, pair, action: true }]);
  for (let index = cards.length - 1; index > 0; index--) {
    const swap = Math.floor(Math.random() * (index + 1));
    [cards[index], cards[swap]] = [cards[swap], cards[index]];
  }
  return cards;
}

export function MemoryGame() {
  const [cards, setCards] = useState(shuffleCards);
  const [flipped, setFlipped] = useState<number[]>([]);
  const [matched, setMatched] = useState<number[]>([]);
  const [moves, setMoves] = useState(0);
  const [feedback, setFeedback] = useState("");
  const complete = matched.length === pairs.length;

  useEffect(() => {
    if (flipped.length !== 2) return;
    const timeout = window.setTimeout(() => setFlipped([]), 1400);
    return () => window.clearTimeout(timeout);
  }, [flipped]);

  function flip(card: ReturnType<typeof shuffleCards>[number]) {
    if (flipped.length >= 2 || flipped.includes(card.id) || matched.includes(card.pair)) return;
    if (!flipped.length) {
      setFlipped([card.id]);
      setFeedback("");
      return;
    }
    setMoves((previous) => previous + 1);
    if (Math.floor(flipped[0] / 2) === card.pair) {
      setMatched((previous) => [...previous, card.pair]);
      setFlipped([]);
      setFeedback(pairs[card.pair].lesson);
    } else {
      setFlipped([...flipped, card.id]);
      setFeedback("Those cards don’t match. Try to remember where you saw each one.");
    }
  }

  return (
    <section className="studio-memory" aria-label="Safety memory match">
      <h2>Safety Memory Match</h2>
      <p>Flip two cards to match each situation with the action that helps.</p>
      <p><strong>{matched.length} / {pairs.length} pairs</strong> · {moves} turns</p>
      <div className="studio-memory-grid">
        {cards.map((card, index) => {
          const found = matched.includes(card.pair);
          const shown = found || flipped.includes(card.id);
          const item = pairs[card.pair];
          const Icon = item.icon;
          const text = card.action ? item.action : item.symbol;
          return (
            <button
              key={card.id}
              className={`studio-memory-card${shown ? " is-open" : ""}${found ? " is-matched" : ""}`}
              onClick={() => flip(card)}
              aria-label={shown ? `${text}${found ? ", matched" : ""}` : `Reveal card ${index + 1}`}
              aria-disabled={found || shown || flipped.length === 2}
              type="button"
            >
              {shown ? <><Icon size={22} aria-hidden="true" /><span>{text}</span></> : <span aria-hidden="true">?</span>}
            </button>
          );
        })}
      </div>
      <p className="studio-memory-feedback" role="status">{complete ? `All six pairs matched in ${moves} turns. ${feedback}` : feedback}</p>
      <button className="secondary" onClick={() => {
        setCards(shuffleCards());
        setFlipped([]);
        setMatched([]);
        setMoves(0);
        setFeedback("");
      }}>{complete ? "Play again" : "Shuffle and restart"}</button>
    </section>
  );
}
