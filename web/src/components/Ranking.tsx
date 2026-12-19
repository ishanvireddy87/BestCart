import type { CompareResponse } from "../api/types";
import { formatPaise } from "../money";
import { extraVersusCheapest, isPriced, savingVersusWorst } from "../view";
import { RankingCard } from "./RankingCard";

export function Ranking({ response }: { response: CompareResponse }) {
  const extra = extraVersusCheapest(response.ranking);
  const saving = savingVersusWorst(response.ranking);
  const synthetic = response.data?.synthetic ?? [];
  const live = response.data?.live ?? [];
  let rank = 0;

  return (
    <section className="ranking">
      {synthetic.length > 0 && (
        <p className="banner banner-synthetic">
          Synthetic fixture prices for {synthetic.join(", ")}. These are not real prices, and the
          totals are not real savings.
        </p>
      )}
      {live.length > 0 && <p className="banner banner-live">Live prices for {live.join(", ")}.</p>}

      <ol className="cards">
        {response.ranking.map((platform) => (
          <RankingCard
            key={platform.platform}
            platform={platform}
            rank={isPriced(platform) ? ++rank : null}
            extraPaise={extra.get(platform.platform)}
          />
        ))}
      </ol>

      {saving !== null && saving > 0 && (
        <p className="summary">
          The cheapest priced platform is {formatPaise(saving)} less than the most expensive one.
        </p>
      )}

      {response.explanation && (
        <section className="explanation">
          <h3>Why</h3>
          <p>{response.explanation}</p>
          {response.explanation_source && <small>Explanation: {response.explanation_source}</small>}
        </section>
      )}

      {response.warnings.length > 0 && (
        <ul className="warnings">
          {response.warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
