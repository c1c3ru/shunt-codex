#!/usr/bin/env bash
# block-test-edit.sh — hook pré-edição: protege ficheiros de teste.
# Parte do padrão "Infraestrutura Agêntica Governada" (GOVERNED-AGENT.md).
#
# Uso:
#   block-test-edit.sh <caminho-do-ficheiro>     # uso manual / git hook
#   echo '{"tool_name":"Edit","tool_input":{"file_path":"..."}}' | block-test-edit.sh
#   # Claude Code PreToolUse (Edit|Write): o JSON chega no stdin.
#
# Saída:
#   0 — permitir a edição.
#   2 — BLOQUEAR (Claude Code PreToolUse: código 2 = bloqueio com mensagem).
#       A mensagem de bloqueio vai para stderr (e stdout, para o agente a ver).
#
# Override justificado (exceção, não rotina):
#   GOVERNED_AGENT_OVERRIDE_REASON="motivo com >= 10 carateres" block-test-edit.sh <ficheiro>
#   → permite e regista em .agent/logs/test-edit-overrides.log
#
# Ficheiros livres de bloqueio (um caminho exato por linha):
#   .agent/test-edit-allowlist
set -u

HOOK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$HOOK_DIR/../.." && pwd)"
PATTERNS_FILE="$REPO_ROOT/.agent/test-patterns.conf"
ALLOWLIST_FILE="$REPO_ROOT/.agent/test-edit-allowlist"
LOG_DIR="$REPO_ROOT/.agent/logs"
LOG_FILE="$LOG_DIR/test-edit-overrides.log"

block_msg() {
    local file="$1"
    cat <<EOF
TESTE PROTEGIDO: "$file" é um ficheiro de teste (padrão governado).
O agente não edita ficheiros de teste sem justificação explícita.
Opções: (1) corrigir o código-fonte para satisfazer o teste; (2) pedir decisão
ao Cícero com a justificação; (3) override registado:
GOVERNED_AGENT_OVERRIDE_REASON="<motivo com >= 10 carateres>" — o motivo fica
registado em .agent/logs/test-edit-overrides.log e é visível na revisão.
EOF
}

log_override() {
    local file="$1" reason="$2"
    mkdir -p "$LOG_DIR"
    printf '%s | OVERRIDE | file=%s | reason=%s\n' \
        "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$file" "$reason" >> "$LOG_FILE"
}

# --- resolver o caminho do ficheiro ---
FILE=""
if [ $# -ge 1 ] && [ -n "$1" ]; then
    FILE="$1"
else
    # stdin: JSON do Claude Code ou caminho puro
    INPUT="$(cat)"
    if [ -n "$INPUT" ]; then
        # extrair tool_input.file_path do JSON (sem depender de jq/python)
        FILE="$(printf '%s' "$INPUT" | grep -oE '"file_path"[[:space:]]*:[[:space:]]*"[^"]*"' | head -1 | sed -E 's/.*"file_path"[[:space:]]*:[[:space:]]*"([^"]*)".*/\1/')"
        if [ -z "$FILE" ]; then
            # caminho puro (uma linha, sem JSON)
            FILE="$(printf '%s' "$INPUT" | head -1 | tr -d '[:space:]')"
        fi
    fi
fi

# Sem ficheiro identificável: não bloquear (fail-open com aviso).
if [ -z "$FILE" ]; then
    echo "block-test-edit: caminho do ficheiro não identificado; a permitir." >&2
    exit 0
fi

# Normalizar para caminho relativo ao repo, quando possível.
case "$FILE" in
    "$REPO_ROOT"/*) FILE="${FILE#"$REPO_ROOT"/}" ;;
esac

# --- é ficheiro de teste? ---
IS_TEST=0
if [ -f "$PATTERNS_FILE" ]; then
    while IFS= read -r pat || [ -n "$pat" ]; do
        # ignorar comentários e linhas vazias
        case "$pat" in ''|'#'*) continue ;; esac
        # glob shell contra o caminho (sem expandir: case usa glob)
        case "$FILE" in
            $pat) IS_TEST=1 ;;
        esac
        # também testar só o basename, para padrões sem diretório
        case "$(basename "$FILE")" in
            $pat) IS_TEST=1 ;;
        esac
        [ "$IS_TEST" = 1 ] && break
    done < "$PATTERNS_FILE"
else
    # Sem ficheiro de padrões: fallback genérico mínimo.
    case "$FILE" in
        */test/*|*/tests/*|*/__tests__/*|*_test.*|test_*.*|*.test.*|*.spec.*) IS_TEST=1 ;;
    esac
fi

if [ "$IS_TEST" = 0 ]; then
    exit 0
fi

# --- allowlist explícita do repo ---
if [ -f "$ALLOWLIST_FILE" ] && grep -qxF "$FILE" "$ALLOWLIST_FILE" 2>/dev/null; then
    exit 0
fi

# --- override justificado ---
REASON="${GOVERNED_AGENT_OVERRIDE_REASON:-}"
if [ -n "$REASON" ] && [ "${#REASON}" -ge 10 ]; then
    log_override "$FILE" "$REASON"
    echo "block-test-edit: override registado para $FILE (motivo em .agent/logs/test-edit-overrides.log)." >&2
    exit 0
fi

# --- bloquear ---
block_msg "$FILE" >&2
block_msg "$FILE"
exit 2
