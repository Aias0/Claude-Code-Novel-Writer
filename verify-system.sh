#!/usr/bin/env bash
# Full verification of the serial workspace configuration, tooling, and lore store.
set -uo pipefail
cd "$(dirname "$0")"
errors=0
warnings=0
pass() { printf 'PASS  %s\n' "$1"; }
warn() { printf 'WARN  %s\n' "$1"; warnings=$((warnings + 1)); }
fail() { printf 'FAIL  %s\n' "$1"; errors=$((errors + 1)); }

echo "Serial Fiction Writer v5 verification"
echo "====================================="

if command -v python3 >/dev/null 2>&1; then pass "python3 available"; else fail "python3 is required"; exit 1; fi
command -v claude >/dev/null 2>&1 && pass "claude CLI available" || warn "claude CLI not found on PATH (fine inside the VS Code extension)"

if grep -q '^@AGENTS\.md' CLAUDE.md; then pass "CLAUDE.md imports AGENTS.md"; else fail "CLAUDE.md does not import AGENTS.md"; fi

manifest="$(python3 automation/manifest_lists.py)"
while IFS= read -r line; do
  case "$line" in
    FILE\ *) f="${line#FILE }"; [[ -f "$f" ]] && pass "exists: $f" || fail "missing: $f" ;;
    DIR\ *) d="${line#DIR }"; [[ -d "$d" ]] && pass "dir: $d" || fail "missing dir: $d" ;;
    ROLE\ *) r="${line#ROLE }"
      for p in ".agents/roles/$r.md" ".claude/agents/$r.md"; do [[ -f "$p" ]] && pass "role: $p" || fail "missing role: $p"; done
      if [[ -f ".claude/agents/$r.md" ]] && ! grep -q "^name: $r$" ".claude/agents/$r.md"; then fail "agent name mismatch: .claude/agents/$r.md"; fi ;;
    SKILL\ *) s="${line#SKILL }"
      for p in ".agents/skills/$s/SKILL.md" ".claude/skills/$s/SKILL.md"; do [[ -f "$p" ]] && pass "skill: $p" || fail "missing skill: $p"; done
      if [[ -f ".agents/skills/$s/SKILL.md" ]] && grep -q "^name: $s$" ".agents/skills/$s/SKILL.md" && grep -q '^description:' ".agents/skills/$s/SKILL.md"; then
        pass "skill metadata: $s"; else fail "invalid skill metadata: $s"; fi ;;
  esac
done <<< "$manifest"

for script in launch-novel.sh sync-state.sh verify-system.sh automation/*.sh; do
  if bash -n "$script" 2>/dev/null; then pass "shell syntax: $script"; else fail "shell syntax: $script"; fi
done
for py in automation/*.py; do
  if python3 -m py_compile "$py" 2>/dev/null; then pass "python syntax: $py"; else fail "python syntax: $py"; fi
done
for json_file in .claude/settings.json ledgers/canon-lock.json inbox/.manifest.json; do
  if python3 -m json.tool "$json_file" >/dev/null 2>&1; then pass "valid JSON: $json_file"; else fail "invalid JSON: $json_file"; fi
done

if grep -q 'canon_guard.py' .claude/settings.json && grep -q '"PreToolUse"' .claude/settings.json; then
  pass "canon guard wired as PreToolUse hook"; else fail "canon guard hook is not configured"; fi
if grep -q 'installment-writer' .claude/settings.json && grep -q 'lore-keeper' .claude/settings.json; then
  pass "SubagentStop hooks for installment-writer and lore-keeper"; else fail "SubagentStop hooks not configured"; fi

if grep -R -n -E 'chapter-writer|write-chapter|revise-chapter|finalize-manuscript|plan-novel|manuscript/chapters|\.codex|\.pi/|codex-chapter|chapter-status\.json|novel-outline\.json' \
   AGENTS.md CLAUDE.md README.md .agents .claude Documentation automation sync-state.sh launch-novel.sh 2>/dev/null \
   | grep -v -E 'verify-system|CHANGELOG'; then
  fail "stale single-novel / Codex / Pi references remain"
else
  pass "no stale single-novel, Codex, or Pi references"
fi

if python3 -m unittest discover -s automation/tests -q >/dev/null 2>&1; then pass "unit tests"; else fail "unit tests (run: python3 -m unittest discover automation/tests)"; fi

./sync-state.sh --quiet && pass "sync-state" || fail "sync-state"
if python3 automation/lore_tool.py check --quiet; then pass "lore store check"; else fail "lore store check"; fi
if python3 automation/external_docs.py check --quiet; then pass "linked documents check"; else fail "linked documents check (run: python3 automation/external_docs.py check)"; fi
if python3 automation/status_calc.py render --check --quiet; then pass "character status sections current"; else fail "character status sections stale (run: ./sync-state.sh)"; fi
if python3 automation/status_calc.py formulas --check --quiet >/dev/null; then pass "status_calc.py verified against the sheet formulas"; else warn "the character sheet's formulas changed; rebuild status_calc.py (python3 automation/status_calc.py formulas; .agents/reference/character-status.md)"; fi
if [[ -f reference/dotf-wiki/INDEX.md && -f reference/dotf-wiki/aliases.json ]]; then
  pass "DotF wiki reference built ($(ls reference/dotf-wiki/pages 2>/dev/null | wc -l | tr -d ' ') pages)"
else
  warn "DotF wiki reference missing (build: python3 automation/dotf_wiki.py build <dump-current.xml>)"
fi
if automation/system-health-check.sh --quiet; then pass "system health"; else fail "system health (run automation/system-health-check.sh)"; fi

echo
echo "Verification summary: ${errors} error(s), ${warnings} warning(s)."
(( errors > 0 )) && exit 1
echo "Workspace is ready."
