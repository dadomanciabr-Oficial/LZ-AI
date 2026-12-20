# Protótipo nativo AppContainer (Windows)

Este diretório contém uma **prova técnica de segurança em CI**, ainda não integrada ao agente Python e ainda não aprovada como sandbox de produção.

## O que o programa verifica

- Cria um perfil AppContainer temporário sem capacidades adicionais.
- Cria um workspace temporário e concede ao SID do AppContainer acesso explícito por ACL.
- Confirma que o processo restrito consegue criar, escrever, ler e excluir um arquivo dentro do workspace autorizado.
- Define o diretório de trabalho do processo filho como o workspace autorizado e verifica dentro do filho que o caminho atual corresponde a ele.
- Confirma que leitura, escrita e exclusão de três arquivos-canário externos falham com o código exato `ERROR_ACCESS_DENIED`.
- Confirma que uma tentativa de leitura em outro diretório temporário não autorizado também falha com `ERROR_ACCESS_DENIED`.
- Cria um listener TCP IPv4 em loopback e valida que ele aceita uma conexão de pré-teste do processo pai; depois confirma que não recebe conexão do processo AppContainer sem capabilities de rede.
- Cria uma variável-canário `LZAI_TEST_SECRET` no processo pai e constrói um bloco de ambiente Unicode filtrado para o filho. O processo filho confirma que essa variável não foi transmitida.
- Mantém `LOCALAPPDATA` na allowlist do ambiente mínimo usado para iniciar o AppContainer.
- Confirma `TokenIsAppContainer = 1`, associa o processo suspenso a um Job Object e aplica limites configurados de processos ativos e memória por processo, além de timeout para a prova.
- Executa um teste separado de Job Object: um processo auxiliar cria um descendente; `TerminateJobObject` deve encerrar ambos, e o teste aguarda os dois handles sinalizarem término.
- Executa outro teste isolado com `ActiveProcessLimit = 1`: o processo auxiliar tenta iniciar um descendente e exige `ERROR_NOT_ENOUGH_QUOTA`, confirmando que o Job Object bloqueou a criação acima do limite.

## Limites importantes

Este protótipo **não é uma sandbox pronta e não deve ser usado para executar projetos ou código arbitrário**.

Os testes demonstram somente os casos específicos listados acima em um runner Windows descartável do GitHub Actions. Eles não comprovam:
- bloqueio de todos os destinos, protocolos de rede, DNS ou IPC;
- proteção contra credenciais obtidas por outros meios ou acesso indireto ao perfil do usuário;
- isolamento completo do runtime Python e de todas as bibliotecas necessárias;
- controle completo de processos descendentes em todos os cenários; o teste adicional comprova somente uma árvore simples, criada pelo próprio helper, em um runner de CI;
- aplicação de limites de processos em todos os cenários; a prova adicional confirma somente o bloqueio de uma tentativa de criação quando o limite ativo está em 1;
- limites completos de CPU, disco e saída;
- segurança do compartilhamento de qualquer pasta arbitrária escolhida pelo usuário;
- integração com o agente Python ou com o executor de comandos.

A prova de ambiente cobre somente a variável-canário que o launcher explicitamente verificou. Não deve ser interpretada como remoção universal de segredos.

A compilação e os testes em CI **não substituem testes adversariais em uma VM descartável com Windows 11**. Não contorne falhas ampliando permissões sem justificativa ou usando subprocesso comum como fallback.

## Compilar no Windows

Requisitos: Visual Studio Build Tools com workload de C++, Windows SDK e CMake.

```powershell
cmake -S native/windows_sandbox -B build/windows-sandbox -A x64
cmake --build build/windows-sandbox --config Release
```

Executar a prova:

```powershell
.\build\windows-sandbox\Release\lz-ai-appcontainer-probe.exe
```

## Próxima validação

Antes de qualquer integração: ampliar os testes em VM Windows 11 descartável para credenciais, rede externa, árvores de processos mais complexas, timeout e recursos; validar o acesso mínimo ao runtime; e integrar o backend somente quando todas as restrições exigidas puderem ser aplicadas. O backend Python deve continuar falhando fechado até lá.
\n\n- Teste nativo adicional: configura limite de memória de processo de 64 MiB no Job Object, consulta a configuração aplicada e verifica se o processo filho recebe `ERROR_NOT_ENOUGH_MEMORY` ao tentar reservar/confirmar 128 MiB. Isso cobre somente essa alocação controlada, não limites completos de memória ou CPU.\n