# 4handy local patches (branch `4handy/v1.0.8` = tag `v1.0.8` + these commits)

Checkout: `teamtech@cloudzone.4-handy.com:/home/teamtech/.hermes/hermes-agent`. Updates must preserve these
contracts unless upstream ships equivalent tested behaviour. To move to a new release: create
`4handy/<tag>` from the tag, audit each section against the new tag, port/cherry-pick the retained commits,
run the listed tests, update this file, then switch the server checkout by hand (see "Updater" below).
This file's presence also arms the updater guard.

## 1. Mattermost tool progress is silent (core half)

- `gateway/run.py::_tool_progress_metadata` sets `metadata["silent"] = True` for platform value `mattermost`
  (enum or string, so it also matches the `mattermost-platform` override plugin, which registers
  `name="mattermost"`); `gateway/run_turn.py` applies it to `_progress_metadata` right after
  `_non_conversational_metadata`. Pure per-turn function: multiplex-safe.
- The adapter half (`POST /posts?silent=true`, notify wins over silent) lives in the override plugin
  `/home/teamtech/.hermes/shared-plugins/platforms/mattermost`, NOT in bundled `plugins/platforms/mattermost`.
- Tests: `tests/gateway/test_mattermost_silent_tool_progress.py`.

## 2. Updater never drops local patches

- `hermes_cli/update_cmd.py::_refuse_dropping_local_commits`, called from `_prepare_checkout_for_update`
  before anything is stashed or moved. Armed only when this `LOCAL_PATCHES.md` exists at the checkout root.
- Refuses (exit 1, "No update was applied") when HEAD has commits on no `origin/*` ref and in no `v*` tag
  (`git rev-list HEAD --not --remotes=origin --tags='v*'`) and the update would move the tree off them:
  a stable release (lands detached at the tag), a parked-branch switch back to `main`, a same-name reset.
- Allowed: `updates.parked_branch_strategy: update_in_place` (merge into the branch), `--switch-branch` on the
  branch path, a detached HEAD (upstream parks it under `refs/hermes-update-backups/`), and any target that
  already contains HEAD (`git merge-base --is-ancestor HEAD <target>`, including upstream's `forward_only` pin).
- Tests: `tests/hermes_cli/test_update_keeps_local_patches.py` (adapted for git 2.25 on cloudzone via
  `git init` + `symbolic-ref`).
- Never `git reset --hard origin/main` to resolve a local-patch conflict.

## 3. Cron preflight trusts sandbox-held credential files

- `cron/scheduler_preflight.py::_preflight_check_skills(job, cfg)` + `_job_terminal_backend(cfg)`. When the job's
  own profile uses the docker terminal backend (`terminal.backend` of the config the scheduler loaded for the
  job's home, else `terminal_backends.terminal_scope.terminal_env("TERMINAL_ENV", "local")`), a skill verdict
  whose ONLY gap is `missing_credential_files` does not block the job. Missing env vars or commands still block;
  other backends keep upstream's behaviour.
- v1.0.8 adaptation: updated import from `tools.terminal_scope` to `terminal_backends.terminal_scope`.
- Why: our bots keep google-workspace's `google_token.json` / `google_client_secret.json` in the persistent
  sandbox home (`sandboxes/docker/default/home/.hermes`, mounted at `/root/.hermes`), where the skill reads and
  refreshes them; host-side copies are bind-mounted `:ro` and break token refresh.
- Tests: `tests/cron/test_preflight_sandbox_credentials.py`.

## 4. Sanitized skill copies are stable per source (docker skills mounts)

- `terminal_backends/credential_files.py::_safe_skills_path` + `_sync_sanitized_tree` + `_skills_copy_file_lock`
  (moved from `tools/credential_files.py` in v1.0.8; `tools/credential_files.py` forwards via shim).
- A skills root containing any symlink is replaced by a regular-files-only copy at
  `<HERMES_HOME>/cache/skills-safe/<name>-<sha256(realpath)[:16]>`, refreshed in place (changed files via temp +
  `os.replace`, removed entries pruned) under a thread lock plus a `flock` beside it, and never deleted.
- Why: upstream still keeps ONE per-process `mkdtemp` slot that each call `rmtree`'s first, breaking profiles
  with two symlinked roots (local `skills/` + `external_dirs`) and breaking persistent containers reused across
  environment constructions.
- Tests: `tests/tools/test_skills_safe_copy_stable.py`, plus `tests/terminal_backends/test_credential_files.py`.

## 5. google-workspace setup.py continues without `pm` when the Google libraries import

- `optional-skills/productivity/google-workspace/scripts/setup.py` (moved from `skills/productivity/` in v1.0.8):
  `_google_imports_available()` imports `googleapiclient.discovery`, `google.oauth2.credentials`,
  `google.auth.transport.requests`, `google_auth_oauthlib.flow`. When `pm is None`, `_ensure_deps()` returns and
  `install_deps()` succeeds without installing anything if they import; otherwise upstream's refusal stays.
- Why: docker sandboxes have no `pm`, while cloudzone exposes shared Google libraries via `hermes-pylib.pth`.
- Tests: `tests/skills/test_google_workspace_setup_sandbox_deps.py`, plus
  `tests/skills/test_google_workspace_setup_deps.py`, `tests/skills/test_google_workspace_setup.py`.

## 6. Skill paths shown to the model are sandbox paths

- `terminal_backends/credential_files.py::to_agent_visible_skill_path` / `map_skill_path_to_container`:
  maps a host path under a skills root (`_skill_dir_roots`) to its sandbox mount/sync target (docker/modal
  `/root/.hermes/...`, ssh/daytona/vercel_sandbox `~/.hermes/...`, local/plugin/unknown unchanged). Maps from
  the SOURCE root without touching the sanitized copy.
- Applied only where text goes to the model: `tools/skills_tool.py::_agent_visible_skill_view`,
  `${HERMES_SKILL_DIR}` in `agent/skill_preprocessing.py::preprocess_skill_content` (keeping host path for
  inline `!`cmd`` snippets), and `[Skill directory: ...]` / supporting-files footer in
  `agent/skill_commands.py::_build_skill_message`.
- Tests: `tests/tools/test_skill_dir_agent_visible.py`.

## 7. SKILL.md size cap is configurable and growth-only (`skills.max_content_chars`)

- Config `skills.max_content_chars` (default 100000 in `hermes_cli/config_defaults.py`; `<= 0`, bool, or
  non-integer falls back to 100000), read per write via `tools/skill_manager_tool.py::_skill_md_char_cap`.
- Contract (`_validate_content_size(content, label, before=None)`): a SKILL.md over the cap is refused only
  when new (create) or longer than its current text (`before`), so background review and curator can always trim
  over-cap skills. Supporting files keep the fixed 100k chars / 1 MiB limits.
- Docs: `apps/docs/content/en/user-guide/configuration.mdx` (moved from `website/docs/` in v1.0.8).
- Tests: `tests/tools/test_skill_size_cap_config.py`, `tests/tools/test_skill_size_limits.py`,
  `tests/ci/test_docs_drift.py`.

## 8. Docker exec carries the turn's session context (`HERMES_SESSION_*`, WT121755)

- `gateway/session_context.py::bound_session_env_map()` (renamed from `bound_session_env()` at v1.0.8 because
  upstream added single-var `bound_session_env(name: str) -> str`): returns all `_VAR_MAP` vars bound in the
  calling task (`""` included), never reading `os.environ`.
- `terminal_backends/docker.py::_run_bash` (moved from `tools/environments/docker.py` in v1.0.8) adds
  `bound_session_env_map()` to each `docker exec` as name-only `-e NAME` flags with values in the docker client's
  env (`#96268`).
- `cron/scheduler.py::_CronRunScope` binds `HERMES_SESSION_CRON_JOB_ID` / `HERMES_SESSION_CRON_JOB_NAME` (job
  name only, never prompt) on enter and resets on exit; `HERMES_SESSION_` prefix keeps them out of shell
  snapshots.
- Tests: `tests/tools/test_docker_session_env.py`, plus `tests/tools/test_docker_backend_real.py`.

## 9. Kanban board fence (`kanban.board_fence`, `kanban.chat_command`)

- Config keys in `hermes_cli/config_defaults.py`, parsed in `hermes_cli/kanban_board_fence.py`:
  `kanban.board_fence` (board slug, `"*"`, or unset) and `kanban.chat_command` (`false` by default). Invalid
  values fail closed everywhere.
- Rules 0–3: `tools/kanban_tools.py::_apply_board_fence` and `_fence_handoff` (default profile exempt from
  unset refusal; dispatched workers keep env pin; fenced handoffs require same-board fence, no triage cards).
- Rule 4: `gateway/session_kanban.py::build_kanban_policy` raises `persistence.core.errors.AuthorityRefusal`
  (adapted from `RuntimeStoreError` at v1.0.8) with `board_fenced` / `board_fence_invalid`, `field='board'`,
  `detail=...`; `hermes_cli/kanban_worker_client.py::_refusal_line` prints the structured refusal.
- Rules 5–6: `gateway/slash_commands.py::_handle_kanban_command` gates `/kanban` in chat on
  `kanban.chat_command: true` and unfenced owner profile.
- Docs: `apps/docs/content/en/user-guide/features/kanban.md`.
- Tests: `tests/tools/test_kanban_board_fence.py`, `tests/gateway/test_kanban_board_fence_gateway.py`,
  `tests/hermes_cli/test_kanban_notify.py`, `tests/ci/test_docs_drift.py`.

## 10. `/usage reset` is admin-only (SEC2)

- `gateway/slash_commands_status.py::_handle_usage_command`: checks `slash_access.policy_for_runner_source`
  at the top of the `wants_reset` block; non-admins get `⛔ /usage reset is admin-only here.` without redeeming.
  Plain `/usage` is unchanged.
- Tests: `tests/gateway/test_usage_command.py::TestUsageReset`.

## 11. Cron runs declare their own failures; `cron.declared_failure_delivery`

- `cron/scheduler_prompt.py::_CRON_HINT` FAILURE clause instructs the model to emit `[CRON_FAILURE]` alone on
  line 1 (literal ASCII, never translated) whenever the run could not produce its required result (script/command
  failed or timed out; required file/sheet/report not produced or not saved where the task says; a tool-sent
  message to another channel was not sent; delegated child failed) — clarifying that the final response itself
  is delivered by the system and must never trigger `[CRON_FAILURE]`.
- Config `cron.declared_failure_delivery` (`notice` default | `verbatim`) in `hermes_cli/config_defaults.py`
  and `cron/scheduler.py::_declared_failure_delivery_mode` + `_compose_run_delivery`. Bare marker falls back to
  notice. Upstream v1.0.8 moved `CRON_FAILURE_MARKER` / `_cron_failure_marker_error` to
  `cron/scheduler_turn_verdict.py`; this patch keeps `CRON_FAILURE_DEFAULT_EVIDENCE` aligned with it.
- Docs: `apps/docs/content/en/user-guide/features/cron.md`.
- Tests: `tests/cron/test_cron_declared_failure_delivery.py`, `tests/ci/test_docs_drift.py`.

## 12. Shared skills read-only for bots (`skills.external_writable`)

- Config `skills.external_writable` (default `true` in `hermes_cli/config_defaults.py`), read per call via
  `tools/skill_manager_tool.py::_external_writable`. When `false`, `skill_manage` refuses every write under
  `skills.external_dirs` (`_locate_for_write` and `_create_skill`) with a non-retryable refusal guiding the bot
  to save lessons in a local skill instead. Project skill dirs and reads are unaffected.
- Docs: `apps/docs/content/en/user-guide/configuration.mdx`.
- Tests: `tests/tools/test_skill_external_readonly.py`, `tests/ci/test_docs_drift.py`.

## 13. Cron runs retry a transient error before declaring failure

- `cron/scheduler_prompt.py::_CRON_HINT`: RETRY clause between SILENT and FAILURE instructs the model to wait
  briefly and retry transient errors (timeout, HTTP 429/5xx, `rateLimitExceeded`, connection reset) up to 2 more
  times before treating as failure, and never retry auth/permission/validation errors or refusals.
- Tests: `tests/cron/test_cron_retry_hint.py`.

## 14. Per-job cron toolsets follow a left-core migration's `replaces_toolsets`

- `cron/scheduler.py::_add_migrated_replacements`, called from `_resolve_cron_enabled_toolsets` before the MCP
  merge: appends `feature.toolsets` (e.g. `camofox`) when a job names a replaced toolset (`browser`), the home
  ran that scope conversion (`_left_core_scoped`), and the replacement is enabled.
- v1.0.8 adaptation: updated import to `hermes_cli.left_core_migration.migrate` (`_SCOPED_KEY`, `_marked`) after
  upstream converted `left_core_migration` into a package.
- Tests: `tests/cron/test_cron_migrated_toolsets.py`.

## 14b (Proposal #13). Gateway re-persists `active_agents` when cron releases a run

- `cron/scheduler.py::set_running_release_listener` / `_notify_running_released`, triggered after
  `release_running_job`, `sweep_stale_inflight`, and `_running_fire_owners` pop in `run_one_job`.
- `gateway/run_bootstrap.py::_install_cron_release_persist` schedules `runner._persist_active_agents` on the
  gateway event loop via `loop.call_soon_threadsafe` when cron releases a run, so `gateway_state.json` never
  stays stuck reporting a finished cron run as active.
- Tests: `tests/cron/test_cron_running_release_persist.py`.

## 15. Lifecycle guard: unscannable data files named in a command no longer fail closed (#14 + P14-REMOTE)

- `cron/lifecycle_guard.py`: integrates onto v1.0.8's `(path, by_shell)` candidate walk and
  `_read_walk_candidate`. For a bare-path (`by_shell=False`, kernel-exec) candidate that cannot be read (>1 MiB,
  etc.), checks the execute bit (`is_remote_executable` backend `test -x` probe when provided — sole authority
  even if a host file exists at that path, review P14 F1 — else local `stat` without opening). Non-executable
  regular files are skipped as data; shell-launched programs (`by_shell=True`: `bash`/`sh`/`source`/`.`) still
  always fail closed.
- P14-REMOTE diagnostics (log only, refusal text unchanged): `_refuse_unreadable(..., detail=...)` logs why the
  data skip did not apply (`backend execute bit: executable | unknown | no backend probe | remote-read budget
  spent | probe raised <Error>`, or `not probed: program reference`).
- `tools/terminal_tool_guards.py::_is_executable_for_guard` (logs WARNING on non-0/1 returncode or exception) +
  `_lifecycle_scan_kwargs` (passes backend probe for non-local backends, even if `inspect.signature` fails).
- Upstream v1.0.8 added `_interpreter_is_shell` + `soft_refs` for non-shell scripts; `_is_non_shell_program_text`
  is retained as a thin compatibility wrapper.
- Tests: `tests/cron/test_lifecycle_guard_data_args.py`, plus `tests/cron/test_lifecycle_guard_heredoc_walk.py`
  and `tests/cron/test_lifecycle_guard_interpreter_mentions.py` (bare-path executed oversized files marked 0755;
  0644 non-executable files remain data).

## 16. Agent-declared failures dedup on job + failing step (`cron.declared_repeat_alert_minutes`)

- `cron/incidents.py::declared_failure_signature` (`d-<sha(job_id + _classify_failure_type(text))>`), used by
  `upsert_incident(..., declared=True)` from `cron/scheduler.py::_upsert_incident_for_failure`. Preserves
  v1.0.8's `failure_type="agent"` on agent-declared rows while still keying dedup on job + failing step class.
- `cron/scheduler.py::_declared_repeat_alert_minutes` (default `60` in `hermes_cli/config_defaults.py`, capped
  by `cron.failure_repeat_alert_hours`; `0` = every run) keeps declared incidents quiet for 60 min instead of 6 h
  so distinct failures in Vietnamese prose surface within the hour.
- `cron/incidents.py::close_incidents_for_recovered_job` resolves `closed` declared (`d-*`) incidents on
  recovery while keeping v1.0.8's `failure_type != DELIVERY_FAILURE_TYPE` separation and keeping text-keyed acks
  terminal.
- Docs: `apps/docs/content/en/user-guide/features/cron.md`.
- Tests: `tests/cron/test_cron_declared_failure_dedup.py`, `tests/cron/test_cron_declared_failure_delivery.py`.

## 17. A missing configured cwd warns once per value (CWD-NOISE)

- `agent/runtime_cwd.py::_existing_dir` warns once per `(label, value)` per process (bounded set of 256), then
  logs at debug. Prevents log spam on docker-configured bots whose `terminal.cwd` is `/workspace`.
- Tests: `tests/agent/test_runtime_cwd_warn_once.py`.

## 19. Lifecycle guard: readable data file exhausting scan budget is data too (GUARD-BUDGET)

- `cron/lifecycle_guard.py::_LifecycleScanBudget.fits_text` (via `_measure_text`, charging nothing): before
  recursing into a newly-read `by_shell=False` candidate whose text would exhaust the walk budget (e.g. a
  single-line JSON >64 KiB under the 1 MiB read cap), queries the same execute-bit authority as #15 (`test -x`
  backend probe, else local `stat`). Non-executable → skipped as data without tokenizing. Executable or unknown
  still fails closed.
- Tests: `tests/cron/test_lifecycle_guard_budget_data.py`.

## 20. Lifecycle guard: no data skip once command can change file mode (GUARD-CHMOD)

- `cron/lifecycle_guard.py`: sticky `_LifecycleScanBudget.mode_change_seen` set whenever any walked text (raw,
  heredoc bodies included) matches `_MODE_CHANGE_RE` (`chmod`, `setfacl`, or `install` in command position).
  Disables all three data-skip sites (#15 local/remote, #19 GUARD-BUDGET) for the rest of the walk and logs
  `not probed: the command can change file modes (chmod/install/setfacl)`.
- Not covered (documented upstream/design limits): files created/overwritten in the same command, mode changes
  after exec, mode changes inside interpreter-run files (N1), `sh -c` walk order before outer candidates (N2),
  `install` behind a wrapper like `env`/`timeout` (N3).
- Tests: `tests/cron/test_lifecycle_guard_chmod.py`.

## 21. Configurable cron memory skip (`cron.skip_memory`)

- `cron/scheduler.py::_resolve_cron_skip_memory(job, cfg)` + `hermes_cli/config_defaults.py` (`cron.skip_memory`,
  default `False`). When `cron.skip_memory: true` (or per-job `skip_memory: true`), `_construct_cron_agent` passes
  `skip_memory=True` so scheduled runs do not inject conversational `MEMORY.md` / `USER.md` or external memory
  providers (jobs that explicitly request the `memory` toolset still load `MemoryStore` via `_memory_toolset_requested`).
- Tests: `tests/cron/test_cron_skip_memory.py`.

## 22. Tool search bridge savings gate (`tools.tool_search.skip_if_no_savings`)

- `tools/deferral.py::ToolSearchConfig.skip_if_no_savings` + `assemble_tool_defs()` + `hermes_cli/config_defaults.py`
  (`tools.tool_search.skip_if_no_savings`, default `False`). When `True` and no remote connectors are in scope,
  `assemble_tool_defs()` compares `deferrable_tokens` against `estimate_tokens_from_schemas(bridge)` and keeps tools
  eager (no bridge injection) whenever deferring would not save tokens (common on narrow cron toolsets).
- Tests: `tests/tools/test_tool_search_min_savings.py`.

## Dropped at v1.0.8 (upstream has equivalent tested behaviour)

| v0.23.1 local patch | Upstream replacement in v1.0.8 |
|---|---|
| #18 Idle reaper keeps container key alive while a background process it hosts runs (ECOM-LOST, `7d026d2220f`) | `terminal_backends/lifecycle.py::_cleanup_inactive_envs` calls `process_registry.has_running_in_env(task_id, _active_environments.get(task_id))` (`terminal_backends/process_registry_env_scope.py`, matching `session.env_ref is env` with `session.task_id == key` fallback) plus `_hosts_running_process` for hosted sandboxes and `settle_env_closed` on teardown; tested by `tests/tools/test_terminal_reaper_env_processes.py` and `tests/tools/test_hosted_reaper_keepalive.py`. |

## Dropped at v0.23.1 (historical — upstream replaced in v0.23.1)

| v0.19.1 local patch | Upstream replacement in v0.23.1 |
|---|---|
| 54638f8892 cross-loop plugin adapter delivery | `tools/send_message_tool.py::_dispatch_on_gateway_loop`; `tests/tools/test_send_message_cross_loop.py` |
| 97a7033d6e prompt probe shares default terminal env | `agent/prompt_builder.py::_run_backend_probe` tears down throwaway `prompt-backend-probe` sandbox |
| 88061bde40 updater rebases instead of reset | upstream merges on custom branch / parks rescue refs; replaced by Patch #2 |
| uncommitted `[CRON_FAILURE]` | `cron/scheduler_turn_verdict.py::_cron_failure_marker_error`; extended by Patches #11 and #16 |
| `package-lock.json` churn | pnpm workspace |
| fork `feat/mattermost-known-command-prefix` | carried by Mattermost override plugin |
