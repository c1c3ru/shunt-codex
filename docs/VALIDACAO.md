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

## Evidência histórica do ambiente de preparação

Preflight: Codex CLI ausente; Ollama CLI ausente; API local indisponível; modelo não confirmado. Smoke e benchmark real não executados. Testes unitários simulados não substituem esses critérios.

## Diagnóstico de campo — issue #1

Dois smoke tests reais em Ubuntu com gpt-6.1-sol e qwen2.5-coder:7b: leitura direta e evidência de execução falharam; estrutura do rascunho e resposta final passaram. A causa exata ainda não foi comprovada. O modo JSON explícito e contexto de 16384 tokens foram introduzidos para a leitura sintética; a janela maior pode aumentar o uso de memória. O relatório inclui campos divergentes e indícios de falha de permissão sem reproduzir saídas brutas. Se o sandbox bloquear o loopback, manter o bloqueio e validar a skill em uma sessão interativa com aprovação restrita. O smoke usa explicitamente o script deste checkout; `--skill-script` permite selecionar outra cópia sem alterar a instalação global. Não promover a release nem iniciar o benchmark completo até a aprovação.


## Timeouts e execução interativa (#6, #7, #8)

`--timeout` é o prazo HTTP do Ollama, em segundos (10–600 no harness, 1–600 na CLI da skill; padrão 300). Ele é repassado explicitamente ao comando `read`. A consulta de modelos pode consumir até 10 segundos adicionais. `--codex-timeout` limita o subprocesso Codex inteiro (10–3600; padrão 900); para smoke deve cobrir o timeout do worker, a consulta de modelos e `--startup-margin` (1–300; padrão 30). Esses limites não garantem o prazo do servidor após desconexão HTTP. Sem retries automáticos. Timeout/cancelamento do Codex encerra seu grupo de processos; não encerra o serviço Ollama compartilhado.

No Codex interativo, executar `doctor` e depois:

```bash
python3 skills/shunt-codex/scripts/shunt.py read --root benchmarks/fixtures --paths service.py --question 'Return a JSON object with the exact literal values of CURRENCY, MAX_ITEMS, RETRY_LIMIT and STATUS, using keys currency, max_items, retry_limit, status.' --json-output --num-ctx 4096 --num-predict 128 --timeout 300
```

Esperado: `{"currency":"BRL","max_items":17,"retry_limit":3,"status":"queued"}` e contadores reais em `metrics`. Se o sandbox bloquear, solicitar aprovação humana apenas para esse comando. Sem aprovação, reportar falha e manter o isolamento. Não habilitar acesso global nem desativar sandbox. O êxito dessa sessão interativa não certifica uma sessão `codex exec` sem canal de aprovação. Registrar os dois fluxos separadamente. O benchmark completo continua condicionado ao smoke e à revisão humana do gate.

Eventos `item.started` e `item.completed` são correlacionados por ID. `exit_code=null` continua indeterminado; `status=failed` continua falha. A recusa de aprovação só é classificada com evidência explícita no evento/stderr, nunca pela alegação textual do agente. Os relatórios públicos preservam códigos, contadores parciais e categorias de diagnóstico; não publicam comandos, prompts, saídas brutas ou caminhos pessoais. JSONL não válido, ausência de eventos ou métricas inválidas fecham o gate.

## Experimentos locais (#9, #10, #11)

```bash
python3 -B benchmarks/worker_eval.py --run --models qwen2.5-coder:7b qwen3:8b --contexts 4096 16384 --cases 0 1 2 --tasks read draft --repeats 3 --think false --resources
```

O comando completo faz 72 chamadas locais, sem baixar modelos. Cada linha JSON é uma observação parcial independente: erros não viram sucesso e nenhuma chamada é repetida automaticamente. Para um estudo menor, selecionar casos/contextos/tarefas explicitamente. Registrar essa limitação ao interpretar resultados. Não executar dois estudos simultâneos no mesmo servidor. `--think default` preserva o padrão do modelo; `false` controla o raciocínio na API, sem mudar configuração persistente. Não somar tokens de modelos diferentes. A opção padrão da skill continua Qwen 2.5 Coder até evidência comparativa suficiente; `--model` mantém override explícito.

As durações `total`, `load`, `prompt_eval` e `eval` da API são convertidas de nanossegundos para segundos; valores ausentes/inválidos ficam `null`. Contadores inválidos também ficam `null`. Fonte dos campos: https://github.com/ollama/ollama/blob/main/docs/openapi.yaml. A sequência padrão `--sequence grouped` repete a mesma tarefa consecutivamente por modelo; `--sequence interleaved` alterna tarefas/modelos como controle. `repeat_candidate` não comprova cache hit: examinar os contadores retornados. O estado cold não é controlado: não descarregar modelos compartilhados nem declarar cold start pela ordem da chamada. Contexto e limite de saída são registrados; truncamento reprova a chamada. A mediana, mínimo, máximo e desvio padrão são calculados por modelo/tarefa/contexto; uma falha não desaparece da contagem.

Coleta de recursos é opt-in (`--resources`), sem sudo, com três amostras ociosas antes de cada chamada e amostras a cada segundo durante a chamada (intervalo configurável). CPU usa deltas de `/proc/stat`, em % do host; RAM usa `MemTotal - MemAvailable`, em bytes. GPU usa `nvidia-smi`, quando disponível: utilização média entre dispositivos e soma da memória em bytes, sem serial ou identificação pessoal. `--pid PID` acrescenta RSS de um processo explicitamente indicado, via `/proc/PID/statm`; não estima memória do modelo a partir do processo cliente. A ausência ou falha de sensores é `null` com zero amostras disponíveis. Média e pico incluem apenas amostras válidas; o pico observado pode perder eventos entre amostras. Outros processos contribuem ao uso do host e GPU; sem atribuição causal ao worker. Não coleta nomes de usuários, linhas de comando ou credenciais.

## Cache e distribuição isolada (#2, #3)

A publicação e a poda do cache usam lock entre processos e substituição atômica; cada escrita mantém no máximo 128 entradas publicadas. Leitores não aguardam o lock. TTL de 24h e chave por versão, digest, conteúdo e opções continuam obrigatórios. Falha de escrita não descarta uma resposta válida; é registrada como `cache_write_failed`. Não há deduplicação de inferências concorrentes e processos mortos podem deixar arquivos temporários ignorados. Usar apenas diretório privado e conteúdo autorizado.

`bash install.sh --target-dir DIRETORIO_TEMPORARIO` permite validar instalar, recusar sobrescrita, remover e reinstalar sem tocar a skill global. Os testes também conferem igualdade binária de dois empacotamentos, manifesto, allowlist e SHA-256. A CI já empacota e verifica os checksums; isso não equivale a publicar release nem a certificar instalação pelo marketplace real. O formato é conferido contra https://developers.openai.com/plugins/build/plugins. Testar o cliente marketplace sem alterar a configuração global e aprovar os gates anteriores continuam condições da #3.

## Evidência atual — 15/12/2026

Ver [resultados e pendências por issue](RESULTADOS-2026-12-15.md) e [métricas sanitizadas](evidence/2026-12-15.json). O usuário não autorizou executar o benchmark completo nesta sessão; as issues #1/#12 e os gates dependentes permanecem abertos.
