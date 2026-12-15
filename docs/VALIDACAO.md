# Protocolo operacional (SDD)

## Preparação

Ubuntu/Linux, Python >=3.10, Codex CLI autenticado, Ollama local com recursos cloud desativados, modelo instalado. Não contorne sandbox ou políticas de aprovação; se o Codex não puder acessar o Ollama via loopback, registre o bloqueio. Use arquivos sintéticos do harness. Instale a skill com `bash install.sh` e inicie sessão nova. Execute `python3 benchmarks/validate.py preflight`.

## Smoke

`python3 benchmarks/validate.py smoke --run --codex-model MODELO --ollama-model qwen2.5-coder:7b`

Verifica resposta direta de leitura, estrutura AST de um rascunho Python (não executado), execução observada do script pelo Codex e resposta correta. A verificação de eventos depende do formato do Codex; uma evidência ausente é reprovação, não confirmação de integração. A avaliação estrutural de draft é estreita e não certifica qualidade geral.

## Benchmark controlado

`python3 benchmarks/validate.py benchmark --run --codex-model MODELO --ollama-model qwen2.5-coder:7b --repeats 3 > benchmark.json`

Três casos sintéticos de mais de 350 linhas, três repetições, ordem alternada. Baseline recebe o código inteiro; tratamento recebe o resumo do Ollama. Ambos usam a mesma pergunta e modelo Codex, sessões `exec` independentes, diretório vazio para a inferência comparada, sandbox read-only e pedido de resposta JSON sem ferramentas. O teste mede a compressão de contexto por delegação; não mede economia em todo o fluxo de um projeto real. Cache do Shunt desativado para ambos os braços. Cache do provedor é reportado separadamente; não há garantia de cold start. A latência inclui a chamada do worker no braço Shunt. Não somar tokenizadores diferentes nem confundir economia de tokens com economia monetária.

Aceite inicial proposto: 9 pares válidos, 100% dos casos sintéticos corretos em ambos os braços, redução agregada de pelo menos 20% de tokens de entrada Codex, contadores do worker presentes. Uma falha ou falta de métrica impede aprovação. Registre versões, modelos, hardware e resultado do smoke. A saída não persiste o código bruto nem respostas; os relatórios contêm métricas e notas de erro. O Codex/Ollama podem manter seus próprios registros.

Antes de v1.0, ampliar a diversidade de casos e incluir revisão humana de respostas, comparação com leitura direcionada nativa do Codex (baseline mais realista), testes de geração aplicados apenas após revisão, latência p95, estabilidade em execução longa, múltiplos modelos e avaliação de privacidade. O cenário atual é deliberadamente favorável à compressão e não estima economia geral.

## Evidência neste ambiente

Preflight: Codex CLI ausente; Ollama CLI ausente; API local indisponível; modelo não confirmado. Smoke e benchmark real não executados. Testes unitários simulados não substituem esses critérios.

## Diagnóstico de campo — issue #1

Dois smoke tests reais em Ubuntu com gpt-6.1-sol e qwen2.5-coder:7b: leitura direta e evidência de execução falharam; estrutura do rascunho e resposta final passaram. A causa exata ainda não foi comprovada. O modo JSON explícito e contexto de 16384 tokens foram introduzidos para a leitura sintética; a janela maior pode aumentar o uso de memória. O relatório inclui campos divergentes e indícios de falha de permissão sem reproduzir saídas brutas. Se o sandbox bloquear o loopback, manter o bloqueio e validar a skill em uma sessão interativa com aprovação restrita. Reinstalar a skill atualizada antes do smoke. Não promover a release nem iniciar o benchmark completo até a aprovação.
