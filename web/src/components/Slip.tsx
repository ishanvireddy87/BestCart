import { formatPaise } from "../money";

export interface SlipLine {
  label: string;
  paise: number;
}

interface Props {
  title: string;
  lines: SlipLine[];
  caption?: string;
  print?: boolean;
}

function amount(paise: number): string {
  return paise < 0 ? `\u2212${formatPaise(-paise)}` : formatPaise(paise);
}

/** A printed bill: lines in whole paise, and a total that is always their sum. */
export function Slip({ title, lines, caption, print = false }: Props) {
  const total = lines.reduce((sum, line) => sum + line.paise, 0);
  return (
    <figure className={print ? "slip slip-print" : "slip"}>
      <figcaption className="slip-title">{title}</figcaption>
      <ul className="slip-lines">
        {lines.map((line) => (
          <li key={line.label}>
            <span>{line.label}</span>
            <span>{amount(line.paise)}</span>
          </li>
        ))}
      </ul>
      <p className="slip-total">
        <span>Total</span>
        <span>{amount(total)}</span>
      </p>
      {caption && <p className="slip-note">{caption}</p>}
    </figure>
  );
}
