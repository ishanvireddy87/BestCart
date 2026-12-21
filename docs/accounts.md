# Accounts and sign-in

BestCart has its own email-and-password accounts. No third party is involved, nothing costs
money, and it works offline inside the single container.

## How it works

- **Passwords** are hashed with `scrypt` (standard library) using a fresh random salt per
  account. The stored value records its own settings, so the cost can be raised later. Checks
  use a constant-time comparison. The database layer never receives a plain password.
- **Sessions** are random 256-bit tokens. Only the SHA-256 hash is stored, so a copy of the
  database cannot be used to sign in. They expire after 14 days and are deleted at sign-out.
- **The cookie** is `HttpOnly` (scripts cannot read it), `SameSite=Lax`, and `Secure` when
  `BESTCART_COOKIE_SECURE=true`. Every state-changing route takes a JSON body, which a
  cross-site form cannot send.
- **Lock-out:** five wrong passwords lock that account for 15 minutes. An unknown email costs
  the same time as a wrong password, and both give the same message.
- **Per-person data:** history belongs to the signed-in person, and a comparison that is
  waiting on a clarifying question can only be answered by whoever started it.
- **Guests** can compare. With accounts on, nothing is saved for a guest.
- **Accounts off:** if the database has not been migrated, `/auth/*` answers 503 and the rest
  of the API behaves exactly as it did before accounts existed.

## Known limits

- There is no password reset, because that needs email. Deleting the account is in Settings.
- Lock-out can be used to annoy a known email address (a 15-minute lock). That is the usual
  trade against guessing, and a per-address-and-network limit would need a shared cache.
- Sign-up reveals whether an email is already registered (it says so). That is a common
  usability choice, and it would need email verification to hide.
- The MCP server is a local tool with full access to the local database.
- Do not reuse a real password on a demo copy.
