# Sync meters without Huoneistotieto

## Design

### Scope

- The daily sync signs in to EstateApp with `RAKSA_EA_EMAIL` and `RAKSA_EA_PASSWORD`. The login sends `RAKSA_EA_2FA_TRUST` on the Meteor connection and on each GraphQL call. `RAKSA_TOKEN` remains the fallback.
- `sync-bills` reads Avaa when the Huoneistotieto login is unset. The heat PDF reader accepts the November layout (`Mittari:` and `Energiamaksu`) and the October layout.
- The daily workflow passes the email, the password, the cookie and the stored token, and stops passing the Huoneistotieto login.

### Out of scope

- A new two-factor cookie. The current cookie lasts until 2027-01-07.
- The water PDF. No sample exists yet.
- Removing the Huoneistotieto client. Commands that still have the login keep using it.

### Decisions

- **Prefer the email and password when both are set.** Each run asks EstateApp for a new token. The browser token expires on 2026-12-09 at 09:46. Rejected: keep the stored token as the only login, because that run fails after the token expires.
- **Prefer `RAKSA_TOKEN` over the Huoneistotieto link.** The board link comes back empty. Rejected: try the link first, because that fails the run before the token is used.
- **Skip Huoneistotieto bills when the login is unset.** The HTML bills through September are already in EstateApp. New bills are in Avaa. Rejected: fail the run until the login returns, because the account no longer has that access.
- **One heat pattern accepts both PDF layouts.** October still says `Mittarin numero:` and `Laskutettu määrä:`. November says `Mittari:` and `Energiamaksu`. Both lines on one bill carry the same consumption, and one match is required.

### Reuse

- `parse_pdf_bill`, `EstateAppClient._gql`, and the Avaa client.

### Risks and rollout

- The two-factor cookie dies on 2027-01-07. Password login then asks for a code until a new cookie is stored.
- Merge raksa, then the workflow. The workflow checks out raksa `main`.
- Put `RAKSA_EA_EMAIL`, `RAKSA_EA_PASSWORD`, `RAKSA_TOKEN` and `RAKSA_EA_2FA_TRUST` in the repository secrets before the next run.

## Tasks

### Task 1: Sign in and read the November heat bill

- **Goal:** the daily sync submits Zaptec sessions and Avaa bills without Huoneistotieto.
- **Acceptance criteria:**
  - A GraphQL call sends `ea_2fa_trust` when `RAKSA_EA_2FA_TRUST` is set, and no cookie when it is unset.
  - Password login sends the password as a SHA-256 digest, returns the token, and reports the server reason on failure.
  - `meters` uses the password when both fields are set, and the stored token when they are unset.
  - An empty Huoneistotieto link raises `LinkSignInError`.
  - `sync-bills` imports the Avaa heat reading when the Huoneistotieto client is absent.
  - The November heat text gives 23.872 MWh for meter 55306988, and the October fixture still gives 16.97 MWh.
- **Tests:**
  - `test_graphql_sends_the_two_factor_cookie` fails if the cookie is dropped.
  - `test_graphql_omits_the_two_factor_cookie_when_unset` fails if a cookie is sent with no trust value.
  - `test_sign_in_fails_when_huoneistotieto_returns_no_link` fails if an empty link crashes or is accepted.
  - `test_password_login_sends_a_digest_and_returns_the_token` fails if the raw password is sent or the token is dropped.
  - `test_password_login_reports_the_server_reason` fails if a refused login is accepted.
  - `test_meters_sign_in_uses_the_password_when_it_is_set` fails if a stored token wins over the password.
  - `test_meters_sign_in_keeps_the_stored_token_when_the_password_is_unset` fails if an empty password still starts a login.
  - `test_sync_bills_reads_avaa_without_huoneistotieto` fails if a missing Huoneistotieto client skips Avaa.
  - `test_parse_pdf_bill_reads_the_new_heat_layout` fails if the November lines produce no reading. `test_parse_pdf_bill` fails if the October heat reading changes.
- **Model:** Opus.
- **Constraints:** leave the Huoneistotieto bill reader in place for a login that is still set.
