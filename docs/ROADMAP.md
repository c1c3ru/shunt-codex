# Roadmap e critérios de promoção

| Ciclo | Estado | Gate de aceite |
|---|---|---|
| v0.2.0 — validação operacional | RC: harness implementado, execução real pendente | smoke real aprovado; benchmark com 9 pares, critérios do protocolo atendidos; revisão das evidências |
| v0.3.0 — otimização | cache opt-in, lista de modelos e agregação experimental | validar invalidacão/expiração e concorrência, medir warm/cold cache, seleção comparativa de modelos, custos e latência |
| v0.4.0 — distribuição | empacotador e CI de artefatos implementados | instalar/atualizar/remover em ambiente limpo; validar marketplace Codex real, CI remota, checksums, publicar release autorizada |
| v1.0.0 — estabilidade | não certificado | todos os gates anteriores, regressão completa, testes reais diversificados, documentação operacional, revisão de privacidade e segurança, sem defeitos críticos conhecidos |

Critérios quantitativos são propostas iniciais, não resultados. Não promover automaticamente por passar testes simulados.

## Loop de revisão supervisionada

1. Fixar especificação e evidência de aceite antes de implementar.
2. Executar apenas tarefa delimitada; registrar entradas, versão e métricas.
3. Revisar divergências, classificar causas e manter uma nota de Reflexion.
4. Corrigir e repetir testes unitários e reais; não reduzir critérios para obter aprovação.
5. Promover versão somente após evidência e revisão humana. Sem loops autônomos.
