interface Props {
  question: string;
  options: string[];
  busy: boolean;
  onAnswer: (answer: string) => void;
}

export function Clarify({ question, options, busy, onAnswer }: Props) {
  return (
    <section className="clarify" aria-live="polite">
      <h2>{question}</h2>
      <div className="options">
        {options.map((option) => (
          <button key={option} type="button" disabled={busy} onClick={() => onAnswer(option)}>
            {option}
          </button>
        ))}
        <button type="button" className="ghost" disabled={busy} onClick={() => onAnswer("skip")}>
          Skip
        </button>
      </div>
    </section>
  );
}
