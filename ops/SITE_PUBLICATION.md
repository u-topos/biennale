# Automatic SITE publication

Publii writes only to the root of `main` (Folder empty). `site-control` is the sole publisher and `gh-pages` the sole Pages source; approved APP delivery is immutable. No new tokens or private APP CI.

The native GitHub event bridge uses a permanent **draft** pull request from `main` to the inert `site-sync-event` branch. Do not merge, mark ready, close, or delete it. The branch does not publish; the listener accepts only this repository's main draft PR and invokes the reusable publisher at `site-control`. A push to main updates that PR and sends `pull_request_target/synchronize`. Only existing trusted control scripts run; Publii files are treated as data. Existing concurrency, activation gate, approved APP validation, leases and Pages build request stay in the publisher. Schedule and manual dispatch remain fallback.

On 30 December 2026, Publii briefly wrote to `site/` instead of root. The corrected Sync `486852dd8a207de372838ad018bb0ab32780266d` restored root layout. The publisher accepts removal of the exact previously deployed duplicate tree `f6316b577a0243c9142db60d0ee324f390e17952` only; the normal 80% shrink guard remains in effect for real root content, and nested input is now rejected.
