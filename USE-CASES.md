# subtidy — use cases and how each one is covered

Scope: `subtidy` is a **CLI**, an **HTTP service** and an importable **library** for subtitle (`.srt`) libraries.
Every row is either covered by a named test or explicitly out of scope.

Verification: `PYTHONPATH=src python -m unittest discover -s tests` → **243 tests**;
`coverage report` → **100 % statements and branches** (gate 95 % in CI, Python 3.10/3.12/3.13).

## Actors

| Actor | Entry point |
|---|---|
| media operator | `subtidy audit / normalize / verify / split / doctor` |
| pipeline / cron | JSON output + documented exit codes (0/1/3/4) |
| another service | `subtidy serve` → `GET/POST` HTTP endpoints |
| developer | `from subtidy import audit, normalize, verify, split, srt, languages` |
| AI agent | `AGENTS.md` + `.agents/` (rules, skills, commands) for working on the repo |

## 1. Audit (read-only)

| # | Use case | Served by | Covered by |
|---|---|---|---|
| U1 | Find every pathology in a library without modifying it | `audit.audit_paths`, `subtidy audit` | `test_issues_classified`, `test_audit_json_and_exit` |
| U2 | Human summary vs machine JSON vs write-to-file | `audit --format text|json|sarif`, `--out` | `test_audit_writes_report`, `test_cli_human_output_lists_issue_counts` |
| U3 | CI gate: fail only above N problem files | `--fail-on` | `test_audit_jobs_and_fail_on_threshold` |
| U4 | Parallel readers for network mounts, identical results | `--jobs` | `test_audit_parallel_matches_serial` |
| U5 | SARIF for GitHub code scanning | `to_sarif`, `--format sarif` | `test_sarif_shape`, `test_sarif_is_json_serialisable`, `test_cli_sarif` |
| U6 | Detect markup, ASS overrides, HTML entities | `audit_text` | `test_markup_and_overrides_removed`, `test_entities` |
| U7 | Detect damaged timings, overlap, zero duration | `audit_text` | `test_bad_timing_and_overlap_detected`, `test_reversed_timing_is_kept_but_flagged` |
| U8 | Flag oversize, stub and duplicate-heavy files | `audit_text` | `test_oversize_mostly_duplicate_bad_timing`, `test_stub_file_is_flagged` |
| U9 | Recognise a WebVTT file renamed to `.srt` | `looks_like_vtt` | `test_webvtt_masquerading_as_srt` |
| U10 | Report unreadable files and broken symlinks, not crash | `audit_file`, `audit_paths` | `test_unreadable_file_is_reported`, `test_broken_symlink_is_skipped` |
| U11 | Language mismatch between filename hint and content | `_hinted_lang`, `languages.detect` | `test_audit_flags_language_mismatch`, `test_hint_cannot_turn_english_into_croatian`, `test_flag_suffixes_are_not_languages` |
| U12 | Foreign-script cues in an otherwise English file | `foreign_script_cues` | `test_english_file_with_japanese_cues`, `test_a_croatian_file_with_one_english_line_is_not_flagged` |
| U13 | Dual-language cues (two scripts) without flagging wrapped text | `dual_language` | `test_dual_language_cue_flagged`, `test_latin_pair_is_deliberately_not_flagged`, `test_short_line_is_no_longer_evidence` |
| U14 | Empty/zero-cue files are reported, never crash | `audit_text` | `test_no_cues_is_zero`, `test_empty_file_is_no_cues` |

## 2. Normalize (safe repair)

| # | Use case | Served by | Covered by |
|---|---|---|---|
| U15 | DRY-RUN: list exactly what would change, write nothing | `normalize --dry-run` | `test_normalize_dry_run_does_not_write`, `test_normalize_defaults_to_dry_run` |
| U16 | Strip markup/overrides/entities, normalise CRLF/LF | `normalize_text` | `test_markup_and_crlf_fixed`, `test_normalize_strips_them_too` |
| U17 | Drop ASS vector drawing cues, keep real captions | `is_drawing`, `normalize_text` | `test_drawing_dropped_caption_kept`, `test_drawing_detected_but_captions_kept` |
| U18 | Merge repeated consecutive lines into one span | `normalize_text` | `test_duplicate_run_merged_into_one_span` |
| U19 | Wrap over-long lines without cutting dialogue | `srt.wrap_text` | `test_long_line_is_wrapped_not_just_reported`, `test_long_line_wrapped_not_cut`, `test_wrap_never_truncates` |
| U20 | Repair zero-duration and overlapping cues | `normalize_text` | `test_zero_duration_and_overlap_fixed` |
| U21 | Rewrite wrong encodings (UTF-16/32, cp1250/1252, BOM-only) as UTF-8 | `decode`, `normalize_file` | `test_utf16_file_is_rewritten_as_utf8`, `test_bom_only_file_is_rewritten`, `test_cp1250_fallback` |
| U22 | A clean UTF-8 file is not rewritten (idempotent) | `normalize_file` | `test_clean_utf8_file_is_not_rewritten`, `test_idempotent_and_atomic` |
| U23 | Atomic writes: crash/full disk leaves no half file | temp + `os.replace` | `test_idempotent_and_atomic` |
| U24 | Keep `.orig` backups, never overwrite an older backup | `--no-backups`, backup logic | `test_backup_is_never_overwritten`, `test_no_backups_flag_in_place` |
| U25 | Write cleaned copies to another directory instead of in place | `--output-dir` | `test_output_dir_leaves_original_untouched` |
| U26 | Purge old `.orig` files, ignoring non-backups | `--purge-backups` | `test_purge_removes_backups`, `test_purge_ignores_a_file_that_is_not_a_backup` |
| U27 | Resume an interrupted run (journal) | `--journal`, `run.Journal` | `test_journal_skips_finished_files`, `test_mark_and_resume`, `test_dry_run_does_not_consume_the_journal` |
| U28 | Refuse two concurrent runs on one tree; reclaim a dead run's lock | `--lock`, `run.Lock` | `test_normalize_refuses_when_locked`, `test_dead_pid_lock_is_reclaimed`, `test_permission_error_means_held` |
| U29 | Parallel workers on network mounts | `--jobs` | `test_normalize_parallel_matches_serial`, `test_normalize_jobs` |
| U30 | Per-file repair report (path, changed list, written) | `normalize_paths` results | `test_normalize_paths_returns_per_file_results`, `test_normalize_paths_counts_fixes` |
| U31 | Keep both language lines of a dual-language cue | `normalize_text` line-wise cleaning | `test_normalize_keeps_both_lines` |

## 3. Verify (translation sanity)

| # | Use case | Served by | Covered by |
|---|---|---|---|
| U32 | Lenient check: untranslated lines, empty cues, same-language target | `verify.verify` | `test_verify_good_pair`, `test_verify_detects_untranslated_target`, `test_untranslated_lines_detected` |
| U33 | Script leftovers invisible to stop-words (e.g. Japanese in Croatian) | `verify` script check | `test_japanese_left_in_a_croatian_target_is_reported` |
| U34 | Strict mode: cue count + timing equality for fresh output | `--strict` | `test_strict_timing_drift`, `test_legacy_regrouped_pair_passes_lenient_fails_strict`, `test_verify_json_strict` |
| U35 | `.incomplete` marker and missing files are structural | `verify` | `test_marker_is_structural`, `test_verify_missing_target`, `test_missing_source_is_structural` |
| U36 | Cue-level diff for the person fixing it | `--diff`, `verify.diff` | `test_diff_lists_changed_cues`, `test_diff_truncates_at_the_limit`, `test_cli_diff_prints_cue_rows` |
| U37 | Language overrides for detection | `--src-lang`, `--tgt-lang` | `test_verify_language_flags` |
| U38 | Documented exit codes for pipelines (0/3/4) | CLI | `test_verify_json_strict`, `test_verify_good_pair` |

## 4. Split

| # | Use case | Served by | Covered by |
|---|---|---|---|
| U39 | Split an oversize file into pipeline-friendly parts | `split.split_file` | `test_split_file_writes_parts`, `test_split_paths_aggregates` |
| U40 | Leave small files alone | `split_file` | `test_split_file_leaves_small_file_alone` |
| U41 | Dry-run never writes | `--dry-run` | `test_split_dry_run_writes_nothing`, `test_retire_is_a_noop_in_dry_run` |
| U42 | Retire the oversize original (`*.split-source`) | `--retire` | `test_retire_renames_the_oversize_original` |
| U43 | Show the written part paths (CLI/HTTP) | `split_paths` results | `test_cli_split_reports_part_paths`, `test_split_response_includes_parts` |
| U44 | Reject an invalid `--max-cues` | `srt.split` | `test_split_rejects_bad_limit` |

## 5. Formats, encodings and parsing

| # | Use case | Served by | Covered by |
|---|---|---|---|
| U45 | Parse real-world SRT: missing index, missing milliseconds, hours > 99, dot separator | `srt.parse`, `TIMING` | `test_missing_index`, `test_missing_milliseconds`, `test_hours_over_99`, `test_dot_separator` |
| U46 | Round-trip timings without drift; never emit `:60` | `srt.stamp` | `test_roundtrip_timings`, `test_rounding_never_emits_sixty_seconds` |
| U47 | Keep reversed timings (lossless) and flag them | `parse_time` | `test_reversed_timing_is_kept_but_flagged` |
| U48 | Reject negative/garbage timings as damage | `parse_time` | `test_negative_timing_is_rejected`, `test_parse_time_rejects_garbage` |
| U49 | Decode UTF-8/16/32 with and without BOM, cp1250/1252, lossy fallback | `text.decode` | `test_utf16_le_with_bom`, `test_utf16_be_without_bom`, `test_utf32`, `test_cp1252_western`, `test_lossy_fallback_for_unknown_encoding` |
| U50 | Strip bidi controls and zero-width marks | `clean_text` | `test_bidi_controls_are_stripped` |
| U51 | Never truncate a single huge word | `wrap_text` | `test_wrap_single_huge_word` |

## 6. Languages

| # | Use case | Served by | Covered by |
|---|---|---|---|
| U52 | Detect language from script + stop-words + diacritics | `languages.detect` | `test_profiles`, `test_languages`, `test_real_french_lines_are_french` |
| U53 | Canonicalise ISO names/codes and region codes | `languages.canonical` | `test_three_letter_codes_canonicalise`, `test_names_accept_three_letter_codes`, `test_region_code_reduces_to_language` |
| U54 | Family-aware comparison (Latin/Cyrillic) | `languages.FAMILIES` | `test_cyrillic_family_branches`, `test_names_and_family` |
| U55 | Inventory a library by detected language | `languages.inventory` | `test_inventory_groups_by_detected_language`, `test_inventory_skips_unreadable` |

## 7. Service and operations

| # | Use case | Served by | Covered by |
|---|---|---|---|
| U56 | Health/version/roots | `GET /health` | `test_health` |
| U57 | Doctor over HTTP | `GET /doctor` | `test_service_doctor` |
| U58 | Audit over HTTP, with configured or query root | `GET /audit[?root=]` | `test_audit_default_roots`, `test_audit_root_query_overrides_configured_roots` |
| U59 | Normalize over HTTP defaults to dry-run | `POST /normalize` | `test_normalize_defaults_to_dry_run` |
| U60 | Verify/split over HTTP | `POST /verify`, `POST /split` | `test_verify_endpoint`, `test_split_endpoint` |
| U61 | Bad JSON / missing fields are 400s | handlers | `test_bad_json`, `test_verify_requires_fields` |
| U62 | Oversized request bodies are refused (413) | `MAX_BODY` | `test_oversized_body_is_413` |
| U63 | Doctor: python/version/root/language profiles/cwd | `doctor.check` | `test_reports_python_and_version`, `test_missing_root_is_reported`, `test_doctor_survives_cwd_failure` |
| U64 | Lock acquire/release/wait semantics | `run.Lock` | `test_acquire_and_release`, `test_second_acquire_fails`, `test_wait_then_fail`, `test_context_manager_raises_when_held` |
| U65 | Library embedding (import modules directly) | `subtidy.*` | every test module drives the real modules |
| U66 | Audit reports CRLF, zero-duration timings, and consecutive duplicate lines | `audit_text` checks raw text and adjacent cues | `test_audit_reports_crlf`, `test_audit_reports_zero_duration_and_duplicate_lines` |
| U67 | Strict verify compares both start and end timestamps; language overrides accept ISO3 codes | `verify.py` drift and canonical hints | `test_strict_end_timing_drift`, `test_verify_language_flags_canonicalise_iso3` |
| U68 | Four-digit timestamp fractions are scaled correctly rather than truncated | `srt._one_time` | `test_four_digit_fraction_is_scaled` |
| U69 | Lock release is ownership-safe; purge-backups releases its lock before returning | `run.Lock.release`, `cli.py` normalize path | `test_release_without_ownership_leaves_foreign_lock`, `test_purge_backups_with_lock_releases_lock`, `test_release_after_lock_file_disappears` |
| U70 | Service rejects malformed request shapes, invalid booleans/max_cues, and negative Content-Length with 400 | `service.Handler.do_POST`, `_paths_from` | `test_json_body_must_be_object_and_types_are_validated`, `test_explicit_paths_and_verify_bools`, `test_negative_content_length_is_400` |
| U71 | All bundled language profiles have display names | `languages.NAMES` | `test_names_cover_all_profiles` |
| U72 | Mixed valid/malformed blocks are flagged (`malformed-block`) and normalize refuses to rewrite the file | `srt.parse_diagnostics`, `audit_text`, `normalize_file` skip outcome | `test_malformed_block_is_audited_and_blocks_normalize` |
| U73 | `--output-dir` preserves relative subdirectories and disambiguates colliding basenames instead of overwriting | `normalize_paths` target map, `normalize_file` target_path | `test_output_dir_preserves_subdirs_and_avoids_name_collisions`, `test_normalize_file_output_dir_directly` |
| U74 | CLI audit/normalize/split reject nonexistent input paths with exit 1 | `cli.main` path existence check | `test_nonexistent_input_paths_are_errors` |
| U75 | Every reader enforces the per-file byte guard: audit reports `oversize-file`, normalize/split skip, verify reports an input problem, diff is empty | `text.read_bytes`, read_text, all reader modules | `test_guard_applies_to_all_readers` |

## 8. Explicitly out of scope (1.x)

| Not supported | Why / alternative |
|---|---|
| Muxing into MKV/MP4 or extracting tracks | a media-container job; use ffmpeg/mkvmerge around subtidy |
| Subtitle editing UI / retiming by hand | subtidy repairs structure, it is not an editor — use Subtitle Edit |
| Translating subtitles | subtidy **verifies** translations; translation is a model/tool job |
| OCR from bitmap subtitles | different pipeline (PGS/VobSub → OCR → SRT first) |
| ASS/SSA/VTT as first-class formats | SRT only; VTT-in-`.srt` is detected as damaged, not parsed |
| Latin-pair dual-language detection | needs sentence-level language ID; only different scripts are flagged |
| Watching a library daemonised | run it from cron/systemd-timer; `--journal` makes runs resumable |
| Multi-user auth on the HTTP service | bind localhost or put auth in front |

## Adding a use case

1. Add the row here (actor, behaviour, failure mode).
2. Write the failing test in `tests/` and name it `test_<behaviour>`.
3. Implement; keep the suite at 100 % and update the "Covered by" column.
