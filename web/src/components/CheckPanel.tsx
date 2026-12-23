import type { CheckoutOut, CompareResponse, EstimateOut, PlatformOut } from "../api/types";
import { formatPaise } from "../money";
import type { Route } from "../route";
import { Ranking } from "./Ranking";

interface Props {
  result: CheckoutOut;
  go: (route: Route) => void;
}

function total(estimate: EstimateOut): number | null {
  return estimate.complete && typeof estimate.total_paise === "number" ? estimate.total_paise : null;
}

/** Priced apps first, cheapest first; apps that could not be priced after them. */
function byTotal(a: EstimateOut, b: EstimateOut): number {
  const left = total(a);
  const right = total(b);
  if (left === null && right === null) return 0;
  if (left === null) return 1;
  if (right === null) return -1;
  return left - right;
}

function capitalise(word: string): string {
  return word.charAt(0).toUpperCase() + word.slice(1);
}

function settingsLine(result: CheckoutOut): string {
  const { bank, memberships, first_order } = result.settings;
  const card = bank ? `your ${bank} card` : "no card";
  const member = (memberships ?? []).map(capitalise);
  const plans = member.length > 0 ? `${member.join(", ")} membership` : "no memberships";
  const first = first_order ? "first-order offers on" : "first-order offers off";
  return `Estimated with ${card}, ${plans}, ${first}.`;
}

/** What the list would cost on every app, with the warning when the items are on different apps. */
export function CheckPanel({ result, go }: Props) {
  const ranking = [...(result.estimates ?? [])].sort(byTotal).map(
    (estimate) => ({ ...estimate, synthetic: result.synthetic }) as unknown as PlatformOut,
  );
  const response: CompareResponse = {
    status: "done",
    options: [],
    ranking,
    warnings: [...(result.warnings ?? [])],
    data: { live: [], synthetic: result.synthetic ? ranking.map((item) => item.platform) : [] },
  };

  return (
    <section className="check" aria-labelledby="check-title">
      <h2 id="check-title">Your list, priced on every app</h2>

      {result.alert ? (
        <div className="callout callout-warn" role="alert">
          <strong>{result.alert}</strong>
          <p>{result.message}</p>
        </div>
      ) : (
        <p className="callout callout-ok" role="status">
          {result.message}
        </p>
      )}

      {!result.same_platform && result.best_platform != null && result.best_total_paise != null && (
        <p className="best">
          <span>Best single app</span>
          <strong>{`${result.best_platform}, ${formatPaise(result.best_total_paise)}`}</strong>
        </p>
      )}

      <p className="note">
        {settingsLine(result)}{" "}
        <button type="button" className="link" onClick={() => go("settings")}>
          Change in settings
        </button>
      </p>

      <Ranking response={response} />
    </section>
  );
}
