import type { Route } from "../route";

interface Props {
  title: string;
  body: string;
  go?: (route: Route) => void;
}

/** What a page says when it needs an account the visitor does not have. */
export function Gate({ title, body, go }: Props) {
  return (
    <section className="narrow gate">
      <h1>{title}</h1>
      <p>{body}</p>
      {go && (
        <div className="actions">
          <button type="button" onClick={() => go("signin")}>
            Sign in
          </button>
          <button type="button" className="ghost" onClick={() => go("signup")}>
            Create account
          </button>
        </div>
      )}
    </section>
  );
}
