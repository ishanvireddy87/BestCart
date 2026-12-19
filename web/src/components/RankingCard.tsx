import type { ReactNode } from "react";

import type { PlatformOut } from "../api/types";
import { formatPaise } from "../money";
import { humanize, isPriced, unpricedReason } from "../view";
import { Badge } from "./Badge";

function Row({ label, value, note }: { label: string; value: ReactNode; note?: string }) {
  return (
    <li className="row">
      <span>
        {label}
        {note && <small>{note}</small>}
      </span>
      <span>{value}</span>
    </li>
  );
}

function Breakdown({ platform }: { platform: PlatformOut & { total_paise: number } }) {
  return (
    <details className="breakdown">
      <summary>How this total is made up</summary>
      <ul className="rows">
        {platform.items_subtotal_paise != null && (
          <Row label="Items" value={formatPaise(platform.items_subtotal_paise)} />
        )}
        {platform.fees.map((fee, index) => (
          <Row
            key={`${fee.kind}-${index}`}
            label={humanize(fee.kind)}
            note={fee.waived_reason ?? undefined}
            value={
              <>
                {fee.charged_paise !== fee.listed_paise && <s>{formatPaise(fee.listed_paise)}</s>}{" "}
                {formatPaise(fee.charged_paise)}
              </>
            }
          />
        ))}
        {platform.discounts.map((discount, index) => (
          <Row
            key={`${discount.code}-${index}`}
            label={`${humanize(discount.kind)} (${discount.code})`}
            value={`\u2212${formatPaise(discount.amount_paise)}`}
          />
        ))}
        <Row label="Total" value={<strong>{formatPaise(platform.total_paise)}</strong>} />
      </ul>
      {platform.skipped_offers.length > 0 && (
        <ul className="skipped">
          {platform.skipped_offers.map((offer) => (
            <li key={offer.code}>
              Not applied: {offer.code}, {offer.reason}
            </li>
          ))}
        </ul>
      )}
    </details>
  );
}

interface Props {
  platform: PlatformOut;
  rank: number | null;
  extraPaise: number | undefined;
}

export function RankingCard({ platform, rank, extraPaise }: Props) {
  const priced = isPriced(platform);
  return (
    <li className={priced ? "card" : "card card-unpriced"}>
      <div className="card-head">
        <span className="rank">{rank ?? "\u2013"}</span>
        <span className="name">{platform.platform}</span>
        <Badge synthetic={platform.synthetic} />
        {priced ? (
          <span className="total">{formatPaise(platform.total_paise)}</span>
        ) : (
          <span className="unpriced">Not priced</span>
        )}
      </div>
      {priced && extraPaise !== undefined && (
        <p className="note">
          {extraPaise === 0 ? "Cheapest" : `${formatPaise(extraPaise)} more than the cheapest`}
        </p>
      )}
      {!priced && <p className="note">{unpricedReason(platform)}</p>}
      {priced && <Breakdown platform={platform} />}
    </li>
  );
}
