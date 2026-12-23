#!/usr/bin/env bash
# end-of-turn-tests.sh — hook de fim de turno: corre a suíte de testes.
# Parte do padrão "Infraestrutura Agêntica Governada" (GOVERNED-AGENT.md).
#
# Uso:
#   end-of-turn-tests.sh [--root <dir>] [--detect-only] [--timeout <seg>]
#   # Claude Code Stop hook: corre sem argumentos; em caso de falha imprime
#   # {"decision":"block","reason":"..."} e sai com código 1.
#   # Outros agentes: correr manualmente antes de encerrar o turno.
#
# Saída:
#   0 — testes passaram, ou não há testes/runner (aviso registado, fail-open).
#   1 — testes FALHARAM: o turno não deve terminar como concluído.
#       O agente corrige (Reflexion, máx. 3 tentativas) e volta a correr.
#
# Timeout (predefinição 900 s, GOVERNED_AGENT_TEST_TIMEOUT): em timeout o
# script avisa, regista e permite (0) — a suíte completa fica para a CI.
set -u

HOOK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "$HOOK_DIR/detect-stack.sh"

ROOT="."
DETECT_ONLY=0
TIMEOUT="${GOVERNED_AGENT_TEST_TIMEOUT:-900}"

while [ $# -gt 0 ]; do
    case "$1" in
        --root) ROOT="$2"; shift 2 ;;
        --detect-only) DETECT_ONLY=1; shift ;;
        --timeout) TIMEOUT="$2"; shift 2 ;;
        *) echo "end-of-turn-tests: argumento desconhecido: $1" >&2; exit 2 ;;
    esac
done

ROOT="$(cd "$ROOT" 2>/dev/null && pwd || echo "$ROOT")"
LOG_DIR="$ROOT/.agent/logs"
LOG_FILE="$LOG_DIR/end-of-turn-tests.log"

log() {
    mkdir -p "$LOG_DIR"
    printf '%s | %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$1" >> "$LOG_FILE"
}

block_json() {
    local reason="$1"
    # Escapar aspas e quebras para JSON de uma linha.
    local safe
    safe="$(printf '%s' "$reason" | sed 's/\\/\\\\/g; s/"/\\"/g' | tr '\n' ' ')"
    printf '{"decision":"block","reason":"%s"}\n' "$safe"
}

detect_stack "$ROOT"

if [ "$DETECT_ONLY" = 1 ]; then
    printf 'stack=%s\ntest_cmd=%s\nreason=%s\n' "$STACK" "$TEST_CMD" "$STACK_REASON"
    exit 0
fi

if [ "$STACK" = "generic" ] || [ -z "$TEST_CMD" ]; then
    msg="end-of-turn-tests: sem suíte de testes detetada em $ROOT ($STACK_REASON). A permitir; o repo deve ganhar testes (SDD)."
    echo "$msg" >&2
    log "NO-SUITE | $STACK_REASON"
    exit 0
fi

# Runner instalado?
RUNNER_BIN="${TEST_CMD%% *}"
if ! command -v "$RUNNER_BIN" >/dev/null 2>&1; then
    msg="end-of-turn-tests: runner '$RUNNER_BIN' não instalado nesta máquina; a permitir. Validação completa fica para a CI."
    echo "$msg" >&2
    log "NO-RUNNER | cmd=$TEST_CMD"
    exit 0
fi

echo "end-of-turn-tests: stack=$STACK ($STACK_REASON); a correr: $TEST_CMD (timeout ${TIMEOUT}s)" >&2
START="$(date +%s)"
OUT_FILE="$(mktemp)"
if timeout "$TIMEOUT" bash -c "cd '$ROOT' && $TEST_CMD" > "$OUT_FILE" 2>&1; then
    STATUS=0
else
    STATUS=$?
fi
END="$(date +%s)"
DUR=$((END - START))

TAIL="$(tail -20 "$OUT_FILE")"
rm -f "$OUT_FILE"

if [ "$STATUS" = 124 ]; then
    msg="end-of-turn-tests: TIMEOUT após ${TIMEOUT}s (stack=$STACK, cmd=$TEST_CMD). A permitir; a suíte completa fica para a CI."
    echo "$msg" >&2
    log "TIMEOUT | ${TIMEOUT}s | cmd=$TEST_CMD"
    exit 0
fi

if [ "$STATUS" = 0 ]; then
    msg="end-of-turn-tests: PASSOU em ${DUR}s (stack=$STACK, cmd=$TEST_CMD)."
    echo "$msg" >&2
    log "PASS | ${DUR}s | cmd=$TEST_CMD"
    exit 0
fi

reason="Testes FALHARAM ao fim do turno (stack=$STACK, cmd=$TEST_CMD, ${DUR}s, exit=$STATUS). Últimas linhas: $TAIL — Corrige (Reflexion, máx. 3 tentativas) e volta a correr; não declares o turno concluído com testes vermelhos."
echo "$reason" >&2
log "FAIL | ${DUR}s | exit=$STATUS | cmd=$TEST_CMD"
block_json "$reason"
exit 1
