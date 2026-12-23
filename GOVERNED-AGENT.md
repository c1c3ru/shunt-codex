# Infraestrutura Agêntica Governada — Padrão comum c1c3ru

**Versão:** 1.0.1 · **Data:** 2026-12-23 · **Autor:** Mestre (a pedido de Cícero)
**Âmbito:** todos os repositórios ATIVOS de `c1c3ru` no GitHub (ver `INVENTORY.md`).
**Estado:** PACOTE PREPARADO — nada foi instalado em nenhum repo. A aplicação é por
repo, em branch isolada, com PR e aprovação do Cícero antes de qualquer merge.

## 1. O que é

Um padrão comum, stack-agnóstico, que fecha as duas lacunas do nosso método de
trabalho:

1. **Hooks que protegem os testes** — um agente não edita, reescreve nem apaga
   ficheiros de teste sem uma justificação explícita registada.
2. **Testes automáticos ao fim de cada turno** — antes de o agente encerrar um
   turno de trabalho, a suíte de testes do repo corre; se falhar, o turno não
   termina com "concluído".

O padrão assenta no método já em vigor (não o substitui):

- SDD (spec-first), TDD quando aplicável, loop engineering, Reflexion (máx. 3
  tentativas por hipótese);
- Subagents como code-review independente;
- CI/CD com gates; nunca remover funcionalidade para teste passar;
- Nunca merge à `main` sem autorização do Cícero; trabalho em branches isoladas.

## 2. Princípios

1. **O teste é a prova, não o obstáculo.** Se um teste falha, a hipótese é o
   código (ou o teste, se houver evidência) — nunca se apaga ou enfraquece um
   teste para obter verde.
2. **Defesa em duas camadas.** Os hooks locais são a primeira camada (rápidos,
   no turno); o workflow de CI é a segunda (servidor, obrigatório). Nenhuma
   camada confia na outra.
3. **Bloqueio com saída documentada.** Todo bloqueio tem motivo legível e um
   caminho de override justificado e registado em log. Nunca há bloqueio
   silencioso nem override silencioso.
4. **Stack-agnóstico.** O padrão deteta a stack do repo (Flutter/Dart, Python,
   Node/TS, .NET/C#, Go, PHP, genérico) e adapta comandos e padrões de teste.
   A deteção existe em dois lugares — nos scripts locais e no workflow de CI —
   e tem de ser mantida sincronizada (ver §6).
5. **Nunca bloquear por falta de ferramenta.** Se o runner de testes não está
   instalado na máquina, o hook avisa, regista e deixa passar. A validação
   completa fica para a CI.

## 3. Artefactos do padrão (o que entra em cada repo)

| Ficheiro | Papel |
|---|---|
| `GOVERNED-AGENT.md` | Esta especificação (cópia por repo). |
| `.agent/governed-agent.json` | Manifesto: versão do padrão, stack detetada, data de instalação. |
| `.agent/test-patterns.conf` | Padrões de ficheiros de teste (gerado por stack; pode ser ajustado por repo). |
| `.agent/test-edit-allowlist` | (Opcional) Caminhos exatos de ficheiros de teste livres de bloqueio (ex.: fixtures geradas). Um por linha. |
| `.agent/test-only-allowlist` | (Opcional) Caminhos de teste cuja alteração isolada é aceite na CI (ex.: dados de teste gerados). |
| `.agent/hooks/detect-stack.sh` | Biblioteca partilhada: deteta stack e comando de testes. |
| `.agent/hooks/block-test-edit.sh` | Hook pré-edição: bloqueia edição de testes sem justificação. |
| `.agent/hooks/end-of-turn-tests.sh` | Hook de fim de turno: corre a suíte de testes. |
| `.agent/logs/` | Logs de overrides e de corridas de fim de turno (não versionar: ver `.gitignore`). |
| `.claude/settings.json` | Configuração de hooks do Claude Code (instalada pelo instalador). |
| `.github/workflows/governed-agent.yml` | Workflow de CI: testes + lint + integridade dos testes. |

## 4. Hook 1 — `block-test-edit.sh` (pré-edição)

**Quando corre:** antes de cada operação de escrita/edição de ficheiro pelo agente
(Claude Code: `PreToolUse` com matcher `Edit|Write`; uso manual: argumento com o
caminho; git pre-commit opcional: ficheiros staged).

**O que faz:**

1. Resolve o caminho do ficheiro (argumento `$1`, ou JSON no stdin
   `tool_input.file_path`, ou caminho puro no stdin).
2. Compara com os padrões de `.agent/test-patterns.conf` (globs shell, um por
   linha; linhas `#` são comentários).
3. Se **não** for ficheiro de teste → sai `0` (permitir), sem ruído.
4. Se **for** ficheiro de teste:
   - Se o caminho está em `.agent/test-edit-allowlist` → permitir (`0`).
   - Se `GOVERNED_AGENT_OVERRIDE_REASON` está definida com ≥ 10 carateres →
     permitir (`0`) **e** registar em `.agent/logs/test-edit-overrides.log`
     (data, ficheiro, motivo). O motivo tem de dizer *porquê* o teste precisa
     de mudar (ex.: "o comportamento X mudou na especificação Y, teste
     desatualizado; revisão independente pedida").
   - Caso contrário → **bloquear**: em Claude Code sai com código `2` e
     mensagem `TESTE PROTEGIDO: ...`; em uso manual sai com código `2` e a
     mesma mensagem no stderr.

**O que o agente deve fazer quando bloqueado:** não contornar. Ou corrige o
código-fonte para satisfazer o teste, ou pede ao Cícero uma decisão com a
justificação, ou regista o override com motivo real. Apagar um ficheiro de
teste por shell (`rm`) não passa por este hook — é apanhado pela CI (§6).

**Limites conhecidos:**

- Só protege edições feitas através de ferramentas de edição do agente. Edições
  por shell, por outro agente sem hooks, ou diretamente no GitHub web não são
  bloqueadas localmente — a CI é o backstop.
- O hook não julga a qualidade do motivo; julga a existência dele. A revisão
  independente e o Cícero julgam o conteúdo.

## 5. Hook 2 — `end-of-turn-tests.sh` (fim de turno)

**Quando corre:** ao fim de cada turno de trabalho do agente (Claude Code: hook
`Stop`; outros agentes: o agente corre o script manualmente antes de encerrar —
faz parte do método: "antes de encerrar o turno, correr
`.agent/hooks/end-of-turn-tests.sh`").

**O que faz:**

1. Deteta a stack e o comando de testes (`detect-stack.sh`).
2. Se não há testes no repo → avisa, regista e permite (`0`). Um repo sem
   testes deve ganhar testes (SDD); não é motivo de bloqueio.
3. Se o runner não está instalado na máquina → avisa, regista e permite (`0`).
   A validação completa fica para a CI.
4. Corre a suíte com timeout (predefinição 900 s, `GOVERNED_AGENT_TEST_TIMEOUT`).
   - **Passou** → permite (`0`), regista resumo em
     `.agent/logs/end-of-turn-tests.log`.
   - **Falhou** → **bloqueia o fim do turno** (Claude Code: imprime
     `{"decision":"block","reason":"..."}`; manual: sai com código `1`) com o
     resumo da falha. O agente deve corrigir (Reflexion, máx. 3 tentativas) e
     voltar a correr; nunca declarar o turno concluído com testes vermelhos.
   - **Timeout** → avisa, regista e permite (`0`). A suíte completa fica para
     a CI; o agente regista o facto no relatório do turno.

**Comandos por stack** (detetados por `detect-stack.sh`, por ordem de sinais):

| Stack | Sinais | Comando |
|---|---|---|
| Flutter/Dart | `pubspec.yaml` (flutter) ou `*_test.dart` + `lib/` | `flutter test` (ou `dart test`) |
| Python | `pytest.ini`, `pyproject.toml` com pytest, `tests/` + `*.py` | `python -m pytest -q` |
| Node/TS | `package.json` com `scripts.test` | `npm test` (ou `pnpm test` / `yarn test` se lockfile indicar) |
| .NET/C# | `*.sln`, `*.csproj` (recursivo até 3 níveis) | `dotnet test <solução ou projeto de testes>`; sem projeto de testes → sem comando (fail-open) |
| Go | `go.mod` | `go test ./...` |
| PHP | `composer.json` | `vendor/bin/phpunit` (ou `phpunit`) |
| Genérico | nenhum dos anteriores | sem comando — aviso + registo |

## 6. Workflow de CI — `.github/workflows/governed-agent.yml`

Corre em `pull_request` e em `push` (exceto `main` direta, que já é protegida
pela regra de não-merge sem autorização). Três jobs:

1. **`tests`** — deteta a stack (lógica inline, espelho de `detect-stack.sh`;
   manter sincronizada) e corre a suíte + lint/analyze quando disponível
   (`flutter analyze`, `ruff`/`flake8` se configurado, `npm run lint` se
   existir, `dotnet build`, etc. — lint é best-effort, não bloqueante, salvo
   se o repo já o tiver como gate).
2. **`test-integrity`** — heurística de integridade dos testes no diff
   `base...head`:
   - ficheiros de teste alterados **sem** alteração correspondente em
     ficheiros de código-fonte → **falha**, exceto se (a) o commit/PR trouxer
     o trailer `Test-Only: <motivo>` na mensagem, ou (b) os ficheiros
     estiverem em `.agent/test-only-allowlist`;
   - número de ficheiros de teste **diminuiu** vs. base → **falha**, salvo o
     mesmo trailer `Test-Only:`;
   - ficheiro de teste **apagado** → **falha**, salvo o mesmo trailer.
   - A heurística é documentada no workflow e no relatório do job; não é
     prova de má-fé — é um travão que obriga a justificação explícita.
3. **`summary`** — resume os dois jobs no sumário da run.

**Limite de entrega conhecido:** ficheiros `.github/workflows/*` **não** podem
entrar via API do GitHub (403). O workflow entra por web UI ou por git local
do Cícero (o instalador prepara o ficheiro; o push é manual).

## 7. Instalação (por repo)

`scripts/install-governed-agent.sh [--root <dir>] [--stack auto|dart|python|node|dotnet|go|php|generic] [--agent claude|generic] [--with-git-hooks] [--dry-run]`

1. Deteta (ou recebe) a stack; gera `.agent/test-patterns.conf` e
   `.agent/governed-agent.json`.
2. Copia hooks, spec, configuração do agente e workflow; marca scripts como
   executáveis; valida com `bash -n`.
3. Opcional (`--with-git-hooks`): instala pre-commit git que chama
   `block-test-edit.sh` sobre os ficheiros staged (camada local extra; não
   substitui os hooks do agente).
4. Imprime o resumo e os próximos passos manuais: `git add`, `commit`, `push`,
   abrir PR, pedir revisão. **O instalador nunca faz push, PR ou merge.**

Atualizar o padrão num repo: voltar a correr o instalador (ele preserva
`test-patterns.conf` e allowlists locais, e regista a versão no manifesto).

## 8. Como o agente se comporta com o padrão

- Antes de editar um ficheiro de teste: parar e justificar, ou não editar.
- Antes de encerrar um turno: correr `end-of-turn-tests.sh`; com falha, corrigir
  ou reportar — nunca "concluído" com testes vermelhos.
- Antes de abrir PR: confirmar que a CI `governed-agent` está verde (ou, se a
  CI não for legível, declarar o estado como desconhecido, não como verde).
- Override de teste é exceção, não rotina: motivo real, registado, visível na
  revisão.
- O padrão não altera as regras existentes: SDD, Reflexion, revisão
  independente, sem merge sem autorização.

## 9. Rollout

1. **Piloto** — 1 repo (ver `README.md`: `bluetooth-mesh-app` primeiro, ou
   `honeypot-ia` em alternativa). Validar hooks + CI numa branch, com PR.
2. **Onda 1** — repos com CI ativa e trabalho em curso (mesh, honeypot-ia,
   fft_craft, avtrwolrdcraft, sso-rede, radareditais).
3. **Onda 2** — restantes ativos com testes (pedido, vaidajogo, CertiFeasy,
   apostamegasena, prodmais-v2, wedding-timeline, almoxarifado-ti, etc.).
4. **Onda 3** — ativos sem suíte de testes: entra só a proteção de testes +
   CI de integridade; a suíte nasce com o próximo trabalho (SDD).
5. Repos **inativos** ficam fora (ver `INVENTORY.md`). O repo institucional
   `deppimaracanau/deppi_novo` está **fora** — o GitHub App não tem escrita lá.

## 10. Histórico de versões

- **v1.0.1 (2026-12-23)** — Correção da deteção .NET, encontrada na onda 1
  (`avtrwolrdcraft`, PR #302): a deteção só procurava `*.sln`/`*.csproj` na
  raiz, por isso um repo com projetos em subpastas (ex.: `tools/*/`) caía em
  `generic` e o hook de fim de turno entrava em fail-open sem correr nada.
  A deteção passa a ser recursiva até 3 níveis, e o comando passa a apontar
  para a solução ou o projeto de testes encontrado (`dotnet test <caminho>`);
  um repo .NET só com executáveis/bibliotecas e sem projeto de testes fica
  sem comando (fail-open honesto) em vez de um `dotnet test` condenado a
  falhar. A mesma lógica foi espelhada no workflow de CI, e o passo de testes
  da CI passou a ser ignorado quando não há comando. A PR #302 do
  `avtrwolrdcraft` mantém a adaptação própria já registada no seu corpo (o
  comando real de testes lá é o harness); esta correção vale para as ondas
  seguintes.
