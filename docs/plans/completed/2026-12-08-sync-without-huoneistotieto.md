# Sync meters without Huoneistotieto

## Design

### Scope

- The daily sync signs in to EstateApp with `RAKSA_TOKEN`. A password login also sets `RAKSA_EA_2FA_TRUST`, the `ea_2fa_trust` cookie, and the client sends it on each GraphQL call.
- `sync-bills` reads Avaa when the Huoneistotieto login is unset. The heat PDF reader accepts the November layout (`Mittari:` and `Energiamaksu`) and the October layout.
- The daily workflow passes the token and the cookie, and stops passing the Huoneistotieto login.

### Out of scope

- A login that refreshes the token. The browser token expires on 2026-12-09 at 09:46 Finnish time. The two-factor cookie lasts until 2027-01-07.
- The water PDF. No sample exists yet.
- Removing the Huoneistotieto client. Commands that still have the login keep using it.

### Decisions

- **Prefer `RAKSA_TOKEN` when it is set.** The Huoneistotieto board link now comes back empty. Rejected: keep trying the link first, because that fails the run before the token is used.
- **Skip Huoneistotieto bills when the login is unset.** The HTML bills through September are already in EstateApp. New bills are in Avaa. Rejected: fail the run until the login returns, because the account no longer has that access.
- **One heat pattern accepts both PDF layouts.** October still says `Mittarin numero:` and `Laskutettu määrä:`. November says `Mittari:` and `Energiamaksu`. Both lines on one bill carry the same consumption, and one match is required.

### Reuse

- `parse_pdf_bill`, `EstateAppClient._gql`, and the Avaa client.

### Risks and rollout

- The stored token dies on 2026-12-09 at 09:46. The next scheduled run after that fails until a new token is stored.
- Merge raksa, then the workflow. The workflow checks out raksa `main`.
- Put `RAKSA_TOKEN` and `RAKSA_EA_2FA_TRUST` in the repository secrets before the next run.

## Tasks

### Task 1: Sign in and read the November heat bill

- **Goal:** the daily sync submits Zaptec sessions and Avaa bills without Huoneistotieto.
- **Acceptance criteria:**
  - A GraphQL call sends `ea_2fa_trust` when `RAKSA_EA_2FA_TRUST` is set, and no cookie when it is unset.
  - An empty Huoneistotieto link raises `LinkSignInError`.
  - `sync-bills` imports the Avaa heat reading when the Huoneistotieto client is absent.
  - The November heat text gives 23.872 MWh for meter 55306988, and the October fixture still gives 16.97 MWh.
- **Tests:**
  - `test_graphql_sends_the_two_factor_cookie` fails if the cookie is dropped.
  - `test_graphql_omits_the_two_factor_cookie_when_unset` fails if a cookie is sent with no trust value.
  - `test_sign_in_fails_when_huoneistotieto_returns_no_link` fails if an empty link crashes or is accepted.
  - `test_sync_bills_reads_avaa_without_huoneistotieto` fails if a missing Huoneistotieto client skips Avaa.
  - `test_parse_pdf_bill_reads_the_new_heat_layout` fails if the November lines produce no reading. `test_parse_pdf_bill` fails if the October heat reading changes.
- **Model:** Opus.
- **Constraints:** leave the Huoneistotieto bill reader in place for a login that is still set.
