# Flask and XAMPP setup

## Database

1. Start MySQL in XAMPP.
2. In phpMyAdmin, import `database-schema.sql`. It creates the `evaluation_system` database and the new target-based schema.
3. Configure `backend/.env` for local development and set a long random `SECRET_KEY`.
4. Run `python backend\seed_admin.py` twice to create two distinct super-admin accounts. Add campuses and evaluation targets from the admin catalog pages.

For a visual relationship diagram and explanations of every table, view, and stored procedure, see [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

`database-schema.sql` is a fresh-install schema, not an in-place migration. Do not import it over a database containing existing tables or data. Back up the existing database and plan a data migration before switching an existing installation.

For an existing installation, apply `migrations/20261123_remove_cycle_survey_snapshots.sql` and `migrations/20261207_add_evaluator_response_toggle.sql`. The latter adds a response inclusion flag, defaulting existing submissions to enabled. Apply `migrations/20261216_remove_announcement_text_limits.sql` to remove the announcement title and message character limits. Evaluator forms and results read the current active survey sections and questions. For Office targets on an existing installation, apply `migrations/20261208_add_office_targets.sql` followed by `migrations/20261208_add_student_leader_office_role.sql`. If Office targets are already installed, apply any pending Office migrations. Apply `migrations/20261208_include_offices_in_current_cycles.sql` to add existing active Office targets to draft and current open cycles. Apply `migrations/20261225_move_ipmo_to_rde_directors.sql` to move IPMO from `directors` to `rde_directors`, preserve its target ID and existing evaluator access rules, and include it in applicable draft/open RDE cycles.

When applying the IPMO migration in phpMyAdmin, first select the intended database. The production database in the supplied dump is `capsueval_evaluation_system`.

## Install and run

From the repository root in PowerShell:

```powershell
py -m venv backend\.venv
.\backend\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
python backend\seed_admin.py
python backend\seed_admin.py
python backend\app.py
```

Each admin seed run prompts for an email and a password of at least 12 characters. Create two distinct super-admin accounts. The API listens on `127.0.0.1:5000`.

You can also start it from the `backend` directory with `python app.py`.

In another terminal, configure the root `.env.development` and run `npm run dev`. It points the frontend to Flask at `http://localhost:5000`.

For production, build the frontend with the root `.env.production` and run Flask with `APP_ENV=production` so it loads `backend/.env.production`. The host at `https://gsu.capsu.edu.ph` must route `/api/*` to the Flask API. `NEXT_PUBLIC_API_BASE_URL` is included in the frontend build, so set it before building; do not put secrets in frontend environment files.

The Google sign-in button uses redirect UX in Messenger and popup UX in other browsers. For the `https://evaluation.capsu.edu.ph` deployment, add `https://evaluation.capsu.edu.ph/api/auth/google/redirect` as an authorized redirect URI for the Google OAuth web client. This callback is exempt from the API origin allowlist because Google/Messenger may send different origins; it validates Google Identity Services' `g_csrf_token` cookie/body pair before verifying the ID token. Other write endpoints remain origin-restricted.

Apache deployments redirect HTTP requests for `evaluation.capsu.edu.ph` and `gsu.capsu.edu.ph` to HTTPS and send `Strict-Transport-Security: max-age=31536000; includeSubDomains` on HTTPS responses. The deploy script adds these rules to the preserved document-root `.htaccess`; for manual uploads, add the same rules there. `includeSubDomains` requires all subdomains of those hosts to support HTTPS. HSTS is not preloaded, so the first visit should use an HTTPS link.

## Bluehost cPanel static frontend

Run `npm run build` from the repository root. Next.js writes the static site to `out/`. In cPanel File Manager, upload the **contents** of `out/` (including `_next/`) into the domain's document root, usually `public_html/`. The build uses trailing slashes so Apache can serve each route's `index.html`.
When deploying with `deploy.sh`, the script adds guarded Apache compression and caching rules to the existing `.htaccess`. For manual uploads, configure equivalent `mod_deflate`, `mod_expires`, and `mod_headers` rules on the web host.

The static frontend does not host the Flask API. Configure Bluehost or your API host to serve `/api/*` at `https://gsu.capsu.edu.ph`, or set `NEXT_PUBLIC_API_BASE_URL` in `.env.production` to the actual API origin before building. The API's `FRONTEND_ORIGINS` must include `https://gsu.capsu.edu.ph`.

Visit `/register` or select **Create evaluator account** on the sign-in page. Registration is limited to `@capsu.edu.ph` addresses and activates the account immediately. Enter your first and last name, then choose the role, office/unit memberships, campus/location, and service range. If an email has no active `users_counter` roster record yet, the user selects their campus/location manually; when a roster record exists, its campus and name must match. Names are saved to the `users` table. Role and service-range choices are provided by the backend; active campuses and offices come from the database. Selected memberships are stored in `user_office_assignments` and determine which offices/units the evaluator can evaluate.

The evaluation page lists only the offices/units assigned to the evaluator in `user_office_assignments`; unassigned targets cannot be opened or submitted directly. Evaluators can search and scroll their assigned offices/units. Super administrators can review the account email associated with each submission and retract a submission; retraction updates its aggregate counts and results.

Administrators can view office-level mean scores only. Super administrators can also view section means and each evaluator's mean score. Live open-cycle results refresh every 30 seconds while the page is visible.

## Backend layout

- `app.py` creates the Flask app and installs middleware.
- `routes/auth.py`, `routes/admin.py`, and `routes/evaluator.py` handle their respective HTTP endpoints.
- `database.py` owns MySQL connections and query helpers.
- `eligibility.py` contains cycle-rule matching for administrative participation reporting. Evaluator access is not filtered by profile, campus, or assignment.
- `core.py` provides shared validation and API helpers to route modules.

## API groups

- `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout`
- `GET /api/auth/registration-options`, `POST /api/auth/register`
- `GET/POST/PATCH /api/admin/campuses`, `/offices`, `/administrators`
- `GET/POST/PATCH /api/admin/users`, `DELETE /api/admin/users/{id}` (evaluator accounts only; retains unlinked responses)
- Admin accounts manage campuses, offices, users, surveys, cycles, participation, comments, and audit records.
- `GET /api/admin/standing` (aggregate mean for admins; section and evaluator means for super admins)
- Super-admin accounts are results-only: `/super_admin/standing` and `/super_admin/results`.
- `GET /api/admin/results/options` and `/api/admin/results` provide the cycle and target selections and detailed results for super admins.
- `GET /api/admin/super-admin/comment-analysis` provides local sentiment and topic analysis of visible comments during open or closed cycles.
- `GET/POST/PUT /api/admin/surveys` plus publish; survey edits update the same survey row
- `GET/POST /api/admin/cycles` plus rule, open, and close actions
- `GET /api/evaluator/targets`, `GET /api/evaluator/targets/{id}/form`
- `POST /api/evaluator/submit` (final; response body and user are not logged)
- `GET /api/admin/participation`, `/results`, `/comments`, `/audit-log`
- `POST /api/admin/submissions/review` (super admin only, takes an independent response ID)
- `POST /api/admin/comments/{id}/moderate`

Management endpoints require the `admin` role. The `super_admin` role can access only office standing and detailed results; it cannot manage system configuration or submissions.

## Production privacy and database permissions

Issue reports use SQLite at `backend/instance/issue-reports.sqlite3` by default. The backend creates the file and its schema on first use. Set `ISSUE_REPORT_DB` to a persistent, writable file path outside the web document root to override this location. For an existing installation that used the repository-level `instance` directory, stop the backend before moving its database to the new location, or point `ISSUE_REPORT_DB` to the existing file. Back up this file separately. Report endpoints use the existing portal session for authentication and role checks. Report writes, personal report history, and the admin inbox all use SQLite.

The backend encrypts answers, scores, and comments with AES-256-GCM before saving them. Participation records only account, cycle, and target for duplicate prevention and submission status. Response tables use a random 256-bit grouping identifier generated independently of the account. Reporting groups answers and comments by that identifier. The application cannot look up an answer by evaluator account.

### Deployment

1. Generate a random key with `python -c "from secrets import token_urlsafe; print(token_urlsafe(32))"`. Set the result as `SUBMISSION_DATA_KEY` in the backend environment. Use the same key on all API instances serving the same database, and store a secure copy separately from database backups. Flask's `SECRET_KEY` remains dedicated to sessions.
2. For a new database, import the updated `database-schema.sql`. For an existing database, stop the API and any other response writers, take a restricted backup, and apply the earlier pending migrations. If responses have not yet been encrypted, run `python -m backend.migrate_response_encryption` from the repo root with the API's database and key settings. For production, set `APP_ENV=production` for this command as well.
3. On an existing database with encrypted responses, run `APP_ENV=production python -m backend.migrate_unlink_evaluator_responses` from the repository root using the backend virtual environment. The script generates random identifiers in Python, rotates the identifiers shared by encrypted responses, and removes the participation token and timestamp. It preserves the encrypted content and submitted status. Run it before starting the updated API.
4. Verify submission status, duplicate prevention, super-admin results, and comment moderation. Keep the encryption key stable. Restrict pre-migration backups, logs, replicas, and snapshots because historical copies may still contain identity links. Small groups and identifying details in comments can still allow someone to infer identity.

The admin database account needs the permissions required by admin endpoints, including participation reports and answer/comment review. The submit account needs setup-table reads and write access for `cycle_targets`, participation, answers, scores, tallies, counts, and comments. Evaluator targets are loaded from each user's `member` rows in `user_office_assignments`, with display details from `target_catalog`; when an evaluation is submitted, its target is linked to that cycle so administrative reporting includes it. Configure these separately with `ADMIN_DB_*` and `SUBMIT_DB_*`.

Survey scoring is configurable: scale/rating and Yes answers use the selected value multiplied by the question weight; choice questions use configured option points; text answers are unscored. Section scores are summed for the total, and the mean is the total divided by the number of sections.

The survey builder creates question sets only. Evaluation cycles can include every active target, but evaluators can open and submit only targets assigned to them as `member` in `user_office_assignments`. No additional profile, campus, or cycle-target eligibility rules are applied.

### Local comment analysis

Super admins can analyze the comments shown in the comments view during an open cycle or after it closes. No approval or pending state is used to filter analysis. Sentiment inference uses the locally run `tabularisai/multilingual-sentiment-analysis` model; recurring themes are extracted with an unsupervised TF-IDF/NMF topic model fitted in memory to those comments. The API returns aggregate labels, keywords, and counts only; comment text and per-comment predictions are not persisted. The sentiment model is multilingual and includes Tagalog, but predictions are estimates and should not be used as decisions about individuals.

The pretrained model is downloaded from Hugging Face when first requested and cached on the backend host; comment text is never sent to Hugging Face or another external inference API. The sentiment model is licensed CC BY-NC 4.0: retain the attribution shown in the comments view and confirm this license is appropriate before any commercial deployment. This feature performs local inference, not custom training on CAPSU data. Custom fine-tuning would require an approved, labeled comment dataset.

To download and initialize the pinned model before the first analysis request, run `python -m backend.comment_analysis` from the repository root after installing backend requirements.

The code pins inference to revision `eea032081f8d247b4303ef3565e7cec1b6f201c9`. Cite the model as follows:

```bibtex
@misc{tabularisai2025multilingualsentiment,
  author    = {Vadim Borisov and Samuel Gyamfi and Richard H. Schreiber},
  title     = {Multilingual Sentiment Analysis},
  year      = {2025},
  doi       = {10.57967/hf/5968},
  url       = {https://huggingface.co/tabularisai/multilingual-sentiment-analysis},
  publisher = {Hugging Face},
  note      = {Revision 69afb83}
}
```

Disable access/request logging for `/api/evaluator/submit` at every production proxy and server layer, and do not log its body, IP, user agent, or authenticated user. Restrict MySQL logs and backups. These controls reduce linkage but do not prevent timing correlation by a fully privileged server or database operator. Individual results are released after the first response as configured; free-text answers may identify their author by content, so email addresses are redacted before results are returned.

Run backend tests from the repository root:

```powershell
python -m unittest discover -s backend\tests -t . -v
```
