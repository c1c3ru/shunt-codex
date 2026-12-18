# Shunt-Codex v0.2.0-rc.1

Implementação independente inspirada no [Shunt do Spotify](https://github.com/spotify/portal-ai-plugins/tree/main/plugins/shunt), sem copiar seu código. Não é um plugin oficial do Spotify nem da OpenAI.

## Objetivo

Reduzir a quantidade de código bruto que entra no contexto principal do Codex por meio de resumos e rascunhos locais, preservando a revisão humana e a validação pelo Codex. Não há promessa de economia percentual até medir em tarefas reais.

## Instalação (Ubuntu/Linux)

Pré-requisitos: Python 3.10+, Bash, Codex local, Ollama instalado e um modelo de código local. Consulte https://docs.ollama.com/ para instalar e iniciar o Ollama. Desabilite recursos cloud na configuração do seu servidor Ollama (por exemplo, `OLLAMA_NO_CLOUD=1` no ambiente do serviço, reiniciando-o). Confirme que o processo é confiável e está escutando exclusivamente onde desejado. O cliente usa somente `127.0.0.1:11434`, sem proxy nem redirecionamentos; isso não garante que o próprio servidor nunca encaminhe dados externamente.

```bash
ollama pull qwen2.5-coder:7b
bash install.sh
python3 ~/.agents/skills/shunt-codex/scripts/shunt.py doctor
```

O instalador não precisa de sudo, não altera config.toml, não baixa dependências e não sobrescreve uma instalação anterior. Abra nova sessão do Codex e peça: `Use $shunt-codex para resumir os arquivos explicitamente indicados, com Ollama local.` Use apenas com autorização para processar o conteúdo escolhido.

A skill fica em `~/.agents/skills/shunt-codex/`. Para removê-la, exclua apenas essa pasta após conferir seu conteúdo. A instalação global foi escolhida como caminho de menor impacto. O manifesto portátil `plugin.json` também foi incluído para distribuição via marketplace local; o registro e a instalação por marketplace ainda precisam de validação em Codex real. Não instale a skill e o plugin simultaneamente se isso duplicar sua descoberta.

## Uso direto

No diretório raiz do seu projeto:

```bash
SHUNT="$HOME/.agents/skills/shunt-codex/scripts/shunt.py"
python3 "$SHUNT" doctor
python3 "$SHUNT" read --root "$PWD" --question 'Resuma as interfaces públicas' --paths src/service.py tests/test_service.py
python3 "$SHUNT" draft --root "$PWD" --spec 'Proponha testes unitários para o caso de sucesso' --paths tests/test_service.py
```

Substitua os caminhos de exemplo por arquivos reais. Use `--model NOME:TAG` ou a variável `SHUNT_MODEL` para selecionar outro modelo listado localmente. O padrão é `qwen2.5-coder:7b`. O servidor deve estar acessível por loopback na sessão local; não tente contornar restrições de sandbox. A saída JSON tem `content` e `metrics` (bytes de arquivos, tokens de entrada e saída retornados pelo worker, tempo de inferência em segundos). Não executa o resultado e não grava código no projeto. Use --timeout (segundos, padrão 300), --num-predict e --think default|true|false para controlar a chamada, sem mudar o servidor. Falha de rede ou resposta inválida retorna código de saída diferente de zero; a skill instrui o agente a recorrer à leitura normal.

## Arquitetura

```text
Codex -> skill (delegação autorizada) -> CLI Python -> Ollama local
                                         <- JSON com resumo/rascunho e métricas
Codex -> verifica fontes e resultados -> revisão e testes -> alteração aprovada
```

## Limites e segurança

- Somente arquivos selecionados explicitamente: até 12, total de 96.000 bytes, texto UTF-8, extensões permitidas.
- Bloqueio de caminhos ocultos e sensíveis, travessia de diretórios, links simbólicos e hardlinks; leitura por descritores no Linux.
- Detecção heurística de alguns padrões de credenciais. Não é DLP nem garante anonimização; nunca envie dados sensíveis ou código sem autorização. Modelos locais também podem produzir informações incorretas e sofrer injeção de instruções.
- Sem hooks obrigatórios, sem execução de código gerado, sem escrita automática, sem retentativas autônomas, sem coleta recursiva e sem telemetria automática. Cache de resumos opcional, desativado por padrão.
- O identificador de modelos cloud conhecidos é bloqueado, mas a configuração do próprio Ollama continua sendo uma fronteira de confiança.
- Não substitui análise de segurança, depuração, decisões arquiteturais nem leitura exata para edição. A escolha de usar a skill é opcional e depende do agente/usuário.

## Testes

```bash
python3 -m unittest discover -s tests -v
bash -n install.sh
```

Os testes unitários simulam a API do Ollama. A CI configurada no GitHub Actions executa Python 3.10, 3.12 e 3.13; a execução anterior do PR #5 passou nas três versões. Consulte o status do PR para a revisão atual. A evidência real e os gates ainda pendentes estão em [docs/RESULTADOS-2026-12-15.md](docs/RESULTADOS-2026-12-15.md).

## Roadmap (SDD / revisão iterativa)

| Entrega | Aceite | Estado |
|---|---|---|
| CLI local | leitura e rascunho retornam JSON; erros têm saída não zero | implementado; testes simulados |
| Skill global | instalador não altera outras skills nem sobrescreve versão existente | implementado |
| Proteção de dados | limites, bloqueios de caminho e credenciais conhecidas | implementado; heurístico |
| Integração real | doctor/read interativos autorizados e piloto read/draft | evidência local registrada; aprovação não interativa limitada |
| Benchmark | executar tarefas equivalentes com e sem skill; medir tokens Codex, worker, latência, correção e testes | pendente |
| Distribuição | validar instalação via marketplace e empacotamento em release | pendente |

Ciclo: especificar critérios, executar tarefa delimitada, comparar evidências com fontes, registrar erros, corrigir e repetir sob supervisão. Não utilizar métricas estimadas como prova de economia.

## Referências

- Shunt original: https://github.com/spotify/portal-ai-plugins/tree/main/plugins/shunt (Apache-2.0 no projeto original).
- Empacotamento de plugins: https://developers.openai.com/plugins/build/plugins
- Skills: https://developers.openai.com/plugins/concepts/skills
- Ollama API: https://docs.ollama.com/api

Licenciamento desta implementação: MIT.


## Candidato de validação operacional (v0.2.0-rc.1)

Leia [o protocolo de validação](docs/VALIDACAO.md) antes de executar. O benchmark usa exclusivamente código sintético; não envie projetos internos para o Codex sem autorização. O smoke verifica a integração separadamente do benchmark controlado. Doctor/read interativos autorizados e um piloto local de leitura/rascunho passaram; veja [o relatório sanitizado](docs/RESULTADOS-2026-12-15.md). O benchmark completo não foi autorizado pelo usuário nesta sessão. Não há porcentagem de economia medida.

```bash
python3 benchmarks/validate.py preflight
python3 benchmarks/validate.py smoke --run --codex-model SEU_MODELO_CODEX --ollama-model qwen2.5-coder:7b
python3 benchmarks/validate.py benchmark --run --codex-model SEU_MODELO_CODEX --ollama-model qwen2.5-coder:7b --repeats 3 > benchmark.json
```

Substitua `SEU_MODELO_CODEX` por um identificador de modelo disponível na sua instalação. As duas últimas chamadas consomem cota do Codex. A execução padrão do benchmark tem 18 chamadas Codex e 9 delegações Ollama; sem paralelismo, retentativas automáticas ou código gerado executado. A leitura dos tokens segue os eventos JSON de `codex exec`; o formato deve ser confirmado na versão instalada.

### Otimização experimental (pré-v0.3)

`models` lista candidatos locais; `--model` continua explicitamente selecionado pelo usuário. Não há roteamento automático nem download automático de modelos. Para leitura, `--cache-dir` permite armazenar resumos no disco local; não use com conteúdo privado. A chave inclui a versão do plugin, digest do modelo e payload exato. Sem digest, o cache é ignorado. A idade máxima para reaproveitamento é 24h e cada escrita limita as entradas publicadas a 128, sob lock entre processos e publicação atômica (regressão com quatro processos e 140 escritas). Isso não deduplica inferências concorrentes. A expiração impede uso, mas não elimina automaticamente todos os arquivos antigos. O cache não é criptografado; use pasta privada de sua propriedade e exclua-a quando necessário. Tokens do worker são zero em cache hit, não tokens do Codex. Sem `--cache-dir`, nada é armazenado pelo cliente.

### Distribuição experimental (pré-v0.4)

`python3 scripts/package.py --out dist` gera um ZIP de fontes, um ZIP de marketplace local e checksums SHA-256. Para testar o marketplace, extraia o segundo ZIP em um diretório próprio, execute `codex plugin marketplace add ./DIRETORIO_EXTRAIDO` e siga a instalação pelo cliente compatível. Não habilite ao mesmo tempo a skill global e o plugin empacotado. A configuração segue https://developers.openai.com/plugins/build/plugins; não foi testada no cliente real. A CI empacota artefatos em tags e acionamento manual, sem publicação automática. A instalação global atual continua não destrutiva; para atualizar, mova a pasta anterior para fora de `~/.agents/skills` e execute `bash install.sh` novamente.

Veja [roadmap e gates](docs/ROADMAP.md) para as condições de promoção. Não há certificação v1.0 nem publicação em marketplace ou GitHub.

## Validação e recursos locais

O harness separa o prazo HTTP do Ollama (--timeout) do prazo do processo Codex (--codex-timeout) e da margem de inicialização (--startup-margin). Falhas preservam métricas parciais e diagnósticos sanitizados; término do turno não comprova êxito do comando. Para o fluxo interativo autorizado, sensores opt-in, ensaios locais com três repetições e instalação em diretório temporário, consulte [o protocolo](docs/VALIDACAO.md). Os gates de benchmark, marketplace e release permanecem explícitos.
