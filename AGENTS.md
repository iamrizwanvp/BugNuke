# BugNuke engineering workflow

Work in independently verifiable phases described in docs/implementation.md.

For each change, define an observable acceptance condition, implement the smallest complete workflow, test it through its entry point, correct failures, and verify before committing. Push each completed commit to the existing feature branch and verify the remote revision. Report any blocker and unverified acceptance condition accurately.

Keep historical case revisions and manual observations immutable. Preserve the browser-only demo when changing the server workspace. Source expected test outcomes from reviewed business rules and retain unanswered questions in draft cases.

Keep credentials, ERP records and execution artifacts outside Git. Store artifacts on the Linux server. Use visible browser sessions for ERP automation. Android Studio is excluded. Native iOS and direct ERP database testing are future scope.
