export function Badge({ synthetic }: { synthetic: boolean }) {
  return (
    <span className={synthetic ? "badge badge-synthetic" : "badge badge-live"}>
      {synthetic ? "synthetic" : "live"}
    </span>
  );
}
