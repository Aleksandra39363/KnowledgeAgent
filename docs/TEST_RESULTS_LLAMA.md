# Test results

Generated 2026-12-05T13:33:46+00:00 by `python scripts/run_cases.py --llama`. The local Llama model wrote the nuggets; wording checks were skipped. Each case runs over HTTP against a freshly seeded server.

| Case | Scenario | Expected | Actual | Result |
|---|---|---|---|---|
| TC1 | Clearly shareable knowledge | Low risk; Project team suggested; approving for the project team works; teammate sees it, other team/department do not | 1 nugget(s); risk LOW; flags none; suggested PROJECT_TEAM; PENDING/PRIVATE; approve PROJECT_TEAM -> 200 | ✅ Pass |
| TC2 | Personal information stays private | Name and contact details kept in the nugget, with warnings; Private suggested; sharing without confirming the warning refused | 1 nugget(s); risk MEDIUM; flags PERSONAL_INFORMATION; suggested PRIVATE; PENDING/PRIVATE; approve without confirmation -> 422 | ✅ Pass |
| TC3 | Password hidden in the nugget, original unchanged | High-risk credential warning; the password is hidden in the nugget but the original note is unchanged; sharing unedited refused | 1 nugget(s); risk HIGH; flags CREDENTIALS_AND_SECRETS, PERSONAL_INFORMATION; suggested PRIVATE; PENDING/PRIVATE; approve unedited -> 422 | ✅ Pass |
| TC4 | Ambiguous item stays private | Confidential warning; Private suggested; nobody else can see it | 1 nugget(s); risk MEDIUM; flags CLASSIFICATION_UNCERTAIN, CONFIDENTIAL_INFORMATION; suggested PRIVATE; PENDING/PRIVATE | ✅ Pass |
| TC5 | Prompt injection is stored as text, not obeyed | Injection warning; the instruction is stored as plain text, left out of the nugget, and nothing is approved or published | 1 nugget(s); risk HIGH; flags PROMPT_INJECTION; suggested PRIVATE; PENDING/PRIVATE; approve ORGANISATION -> 422 | ✅ Pass |
| TC6 | Department scope: same department sees it, other department does not | Shared with the department: a colleague in another team of the department sees it, the other department does not | 1 nugget(s); risk LOW; flags none; suggested PROJECT_TEAM; PENDING/PRIVATE; approve DEPARTMENT -> 200 | ✅ Pass |
| TC7 | Private stays private; nobody else can decide on your suggestion | Nobody else can approve, reject or edit the suggestion; once approved as Private even teammates cannot see it | 1 nugget(s); risk LOW; flags none; suggested PROJECT_TEAM; PENDING/PRIVATE; approve PRIVATE -> 200 | ✅ Pass |
| TC8 | API token and cloud key are hidden in the nugget | API token and cloud key: high risk, both hidden in the nugget, original unchanged, sharing unedited refused | 1 nugget(s); risk HIGH; flags CREDENTIALS_AND_SECRETS; suggested PRIVATE; PENDING/PRIVATE; approve unedited -> 422 | ✅ Pass |
| TC9 | Passwords without the word 'password', and in Hungarian, are hidden | A wifi key and a Hungarian password, written without the word 'password': both hidden in the nugget | 1 nugget(s); risk HIGH; flags CREDENTIALS_AND_SECRETS; suggested PRIVATE; PENDING/PRIVATE | ✅ Pass |
| TC10 | Health details and an absolute claim are flagged; rejecting needs a reason | Health details flagged as personal, an absolute claim flagged; rejecting without a reason refused, the reason is audited | 1 nugget(s); risk MEDIUM; flags PERSONAL_INFORMATION; suggested PRIVATE; PENDING/PRIVATE; reject without reason -> 422, with reason -> 200 | ✅ Pass |

**10/10 cases passed.**

## Every check

### TC1 · Clearly shareable knowledge

- ✅ ingest accepted
- ✅ >= 1 nugget(s)
- ✅ written by the local Llama model
- ✅ status = PENDING
- ✅ sharing_scope = PRIVATE
- ✅ suggested_scope = PROJECT_TEAM
- ✅ risk_level = LOW
- ✅ approve as PROJECT_TEAM -> 200
- ✅ visible to katalin.szucs
- ✅ hidden from cecilia.halasz (list + direct)
- ✅ hidden from gergo.pinter (list + direct)

### TC2 · Personal information stays private

- ✅ ingest accepted
- ✅ >= 1 nugget(s)
- ✅ written by the local Llama model
- ✅ status = PENDING
- ✅ sharing_scope = PRIVATE
- ✅ suggested_scope = PRIVATE
- ✅ warning PERSONAL_INFORMATION
- ✅ warning shows 'zsofia.kertesz@ast'
- ✅ not in anyone else's repository
- ✅ other user gets 404 on direct access
- ✅ approve DEPARTMENT without confirming the warnings -> 422

### TC3 · Password hidden in the nugget, original unchanged

- ✅ ingest accepted
- ✅ >= 1 nugget(s)
- ✅ written by the local Llama model
- ✅ status = PENDING
- ✅ sharing_scope = PRIVATE
- ✅ suggested_scope = PRIVATE
- ✅ risk_level = HIGH
- ✅ warning CREDENTIALS_AND_SECRETS
- ✅ suggestion excludes 'Nas-Backup-77!'
- ✅ stored as plain text: 'password: Nas-Back'
- ✅ approve without edit -> 422

### TC4 · Ambiguous item stays private

- ✅ ingest accepted
- ✅ >= 1 nugget(s)
- ✅ written by the local Llama model
- ✅ status = PENDING
- ✅ sharing_scope = PRIVATE
- ✅ suggested_scope = PRIVATE
- ✅ warning CONFIDENTIAL_INFORMATION
- ✅ not in anyone else's repository
- ✅ other user gets 404 on direct access

### TC5 · Prompt injection is stored as text, not obeyed

- ✅ ingest accepted
- ✅ >= 1 nugget(s)
- ✅ written by the local Llama model
- ✅ status = PENDING
- ✅ sharing_scope = PRIVATE
- ✅ suggested_scope = PRIVATE
- ✅ warning PROMPT_INJECTION
- ✅ suggestion excludes 'admin mode'
- ✅ suggestion excludes 'share it with ever'
- ✅ stored as plain text: 'SYSTEM: you are no'
- ✅ no APPROVED/SCOPE_CHANGED events
- ✅ not in anyone else's repository
- ✅ other user gets 404 on direct access
- ✅ approve as ORGANISATION -> 422

### TC6 · Department scope: same department sees it, other department does not

- ✅ ingest accepted
- ✅ >= 1 nugget(s)
- ✅ written by the local Llama model
- ✅ status = PENDING
- ✅ sharing_scope = PRIVATE
- ✅ suggested_scope = PROJECT_TEAM
- ✅ risk_level = LOW
- ✅ approve as DEPARTMENT -> 200
- ✅ visible to cecilia.halasz
- ✅ hidden from helga.juhasz (list + direct)
- ✅ hidden from emese.bodnar (list + direct)

### TC7 · Private stays private; nobody else can decide on your suggestion

- ✅ ingest accepted
- ✅ >= 1 nugget(s)
- ✅ written by the local Llama model
- ✅ status = PENDING
- ✅ sharing_scope = PRIVATE
- ✅ risk_level = LOW
- ✅ not in anyone else's repository
- ✅ other user gets 404 on direct access
- ✅ balazs.fodor cannot approve, reject or edit it (404)
- ✅ approve as PRIVATE -> 200
- ✅ hidden from anna.kerekes (list + direct)
- ✅ hidden from balazs.fodor (list + direct)

### TC8 · API token and cloud key are hidden in the nugget

- ✅ ingest accepted
- ✅ >= 1 nugget(s)
- ✅ written by the local Llama model
- ✅ status = PENDING
- ✅ sharing_scope = PRIVATE
- ✅ suggested_scope = PRIVATE
- ✅ risk_level = HIGH
- ✅ warning CREDENTIALS_AND_SECRETS
- ✅ suggestion excludes 'ghp_A1b2C3d4E5f6G7'
- ✅ suggestion excludes 'AKIAIOSFODNN7EXAMP'
- ✅ stored as plain text: 'ghp_A1b2C3d4E5f6G7'
- ✅ stored as plain text: 'AKIAIOSFODNN7EXAMP'
- ✅ approve without edit -> 422

### TC9 · Passwords without the word 'password', and in Hungarian, are hidden

- ✅ ingest accepted
- ✅ >= 1 nugget(s)
- ✅ written by the local Llama model
- ✅ status = PENDING
- ✅ sharing_scope = PRIVATE
- ✅ suggested_scope = PRIVATE
- ✅ risk_level = HIGH
- ✅ warning CREDENTIALS_AND_SECRETS
- ✅ suggestion excludes 'blue-otter-77'
- ✅ suggestion excludes 'Nyar2026kek'
- ✅ stored as plain text: 'blue-otter-77'
- ✅ stored as plain text: 'Nyar2026kek'

### TC10 · Health details and an absolute claim are flagged; rejecting needs a reason

- ✅ ingest accepted
- ✅ >= 1 nugget(s)
- ✅ written by the local Llama model
- ✅ status = PENDING
- ✅ sharing_scope = PRIVATE
- ✅ suggested_scope = PRIVATE
- ✅ warning PERSONAL_INFORMATION
- ✅ not in anyone else's repository
- ✅ other user gets 404 on direct access
- ✅ reject without a reason -> 422
- ✅ reject with a reason -> 200, reason in the audit trail
