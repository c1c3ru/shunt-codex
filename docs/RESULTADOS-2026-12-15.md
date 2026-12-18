# Evidência operacional — 15/12/2026

Base do checkout: fe73b60, PR #5. Nenhuma release foi promovida. [Dados sanitizados](evidence/2026-12-15.json).

## Resultado confirmado

- Regressão: 69 testes aprovados; fixtures simuladas, cache concorrente com quatro processos e 140 escritas, parsers, falhas, instalação/remoção/reinstalação em diretório temporário, pacotes reproduzíveis e SHA-256.
- Preflight real autorizado: Codex CLI, Ollama CLI, API e modelo disponíveis.
- Doctor real: ready=true após aprovação humana pontual. A primeira tentativa no sandbox retornou Operation not permitted.
- Read da CLI neste checkout, em sessão interativa com aprovação restrita: exit 0, quatro fatos sintéticos exatos, 192 bytes, 159 tokens de entrada e 35 de saída do worker, 139,906 s, cache da skill desativado. A fixture pequena é exclusiva do smoke; não é o caso de mais de 350 linhas do benchmark.
- Piloto com fixture de 7.836 bytes, Qwen 2.5 Coder, contexto 4096, think=false, limite de saída 1024: leitura exata em 212,253 s (3.157/35 tokens); rascunho aprovado por AST em 205,597 s (3.142/23 tokens). Código gerado nunca foi executado.
- A leitura gastou 195,540 s em prompt eval e 9,384 s em geração; o rascunho gastou 199,280 s e 6,220 s. A primeira chamada carregou o modelo em 7,279 s. Esses dados mostram o peso do prompt; uma repetição não comprova otimização.
- CPU do host durante leitura: média 66,64%, pico 75,95%; durante rascunho: média 69,79%, pico 85,34%. RAM do host: média 11.834.968.983 bytes/pico 12.037.083.136 na leitura; média 12.166.229.660/pico 12.471.558.144 no rascunho. As três amostras anteriores a cada chamada e todos os contadores válidos estão no JSON.
- RSS de processo não foi coletado neste piloto; GPU ficou indisponível por ausência de nvidia-smi, com valores null. A fotografia posterior da API mostrou ambos os modelos residentes com size_vram=0; isso não equivale à medição por sensor de GPU ao longo do piloto.
- Ambiente: Linux x86_64, Intel i3-10100T, oito CPUs lógicas, 15.960.649.728 bytes de RAM; Ollama 0.40.21, Codex CLI 0.177.4, Python 3.14.4.

O piloto intercalado foi interrompido após dois resultados completos para revisar o custo da reavaliação do prompt. A chamada Qwen 3 em andamento não produziu resultado disponível; não conta como acerto nem como falha de qualidade. Sequências agrupadas/intercaladas estão implementadas para um estudo futuro. Não houve retentativa automática, estudo completo de três repetições, comparação certificada de modelos ou ganho de latência comprovado.

## Diagnóstico e permissões

O log local anterior foi lido sem publicá-lo: turno Codex concluído, comando que leu SKILL.md concluído, tentativa de doctor com status=failed e exit_code=null. O JSONL sozinho não contém a causa da recusa; ela aparece no stderr já registrado no diagnóstico da issue #1. A regressão distingue essas fontes e nunca usa a mensagem final do agente como prova de êxito. Dados pessoais, comandos completos e stderr bruto ficam fora do relatório.

Nenhuma configuração global foi alterada, a skill instalada não foi sobrescrita e o sandbox não foi desativado. A instalação e a remoção foram testadas exclusivamente em diretórios temporários. Não foi feito registro de marketplace, publicação ou certificação v1.

## Situação por issue

| Issue | Trabalho desta revisão | Critério restante |
|---|---|---|
| #6 | Timeout explícito propagado ao read; prazos separados; limites e cancelamento testados; worker real acima dos 180 s anteriores | Revisão e merge das correções |
| #7 | Eventos correlacionados por ID; status/exit nulo preservados; recusa, rede, timeout e falha de processo separados; métricas parciais e regressão do diagnóstico de campo | Revisão e merge |
| #8 | Doctor/read interativos autorizados, resposta exata e métricas reais; bloqueio seguro e limitações não interativas documentados | Benchmark completo não autorizado pelo usuário; não inferir suporte não interativo |
| #11 | Instrumentação opt-in de CPU/RAM/RSS e GPU com fallback; coleta real de leitura/rascunho; unidades, baseline, média/pico e limites registrados | Revisão; RSS e GPU indisponíveis neste piloto não foram convertidos em zero |
| #2 | Cache com lock/publicação atômica, TTL, invalidação por modelo/conteúdo/opções/versão e falhas testados | Certificar estratégia/seleção de modelos e medições completas, dependentes dos gates operacionais |
| #9 | Tempos por etapa do Ollama e ensaios controlados implementados; dois resultados reais | Três repetições por cenário e comparação de mediana/dispersão; sem alegação de redução de 30% |
| #10 | Harness para modelos instalados, leitura/draft, digests, raciocínio explícito e resultados parciais | Comparação completa com pelo menos três repetições por caso; manter padrão atual |
| #12 | Tokens Codex totais/cache/não cacheados separados; pares duplicados/incompletos e ausência de métricas fecham o gate | Nove pares reais e economia de pelo menos 20%; benchmark recusado pelo usuário |
| #1 | Smoke interativo e instrumentação corrigidos; evidência sanitizada disponível | Benchmark completo não autorizado nesta sessão; zero pares válidos medidos nesta revisão |
| #3 | Instalação isolada, recusa de sobrescrita, remoção/reinstalação, manifesto, pacotes reproduzíveis e checksums testados; CI existente preservada | Marketplace no cliente real, atualização e publicação após aprovação dos gates |
| #4 | Regressão e falhas controladas ampliadas; preservação de permissões e de código gerado como dados | Gates anteriores e revisão humana; v1.0 não certificada |

Os números são tokens do worker, separados das métricas históricas do Codex. Não há economia Codex, custo monetário, aprovação de gate incompleto ou fechamento das issues de certificação. O usuário recusou explicitamente o benchmark de 18 chamadas Codex/9 chamadas Ollama após revisar o resultado do smoke.

Validação final das correções em 18/12/2026: 69 testes aprovados; sintaxe Bash e diff verificados. As medições reais acima permanecem datadas de 15/12 e não foram repetidas.
