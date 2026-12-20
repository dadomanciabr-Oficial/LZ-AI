# Protótipo nativo AppContainer (Windows)

Este diretório contém uma **prova técnica isolada**, ainda não integrada ao agente Python.

## O que o programa verifica

- Cria um perfil AppContainer temporário sem capacidades adicionais.
- Inicia `whoami.exe` suspenso com `PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES`.
- Consulta o token do processo e exige `TokenIsAppContainer = 1`.
- Associa o processo suspenso a um Job Object antes de retomá-lo.
- Configura encerramento ao fechar o Job Object, limite de 16 processos ativos e limite de memória por processo.
- Aplica timeout ao processo de prova.

## O que isto NÃO comprova

Este protótipo **não é uma sandbox pronta e não deve ser usado para executar projetos**.

Em particular, ainda não:
- concede acesso restrito a um workspace de projeto;
- valida bloqueio de leitura/escrita de arquivos-canário fora do workspace;
- executa testes de rede local/externa;
- comprova que processos descendentes não escapam em todos os cenários;
- aplica limites completos de CPU, disco e saída;
- usa um runtime Python dedicado;
- integra-se ao `CommandRunner` ou ao agente.

A compilação no GitHub Actions valida apenas que o código nativo compila com o SDK do Windows. **Não substitui os testes adversariais em uma VM descartável com Windows 11.**

## Compilar no Windows

Requisitos: Visual Studio 2022 Build Tools ou Visual Studio com workload de C++, e CMake.

```powershell
cmake -S native/windows_sandbox -B build/windows-sandbox -A x64
cmake --build build/windows-sandbox --config Release
```

Executar a prova:

```powershell
.\build\windows-sandbox\Release\lz-ai-appcontainer-probe.exe
```

A execução pode ser recusada por políticas do ambiente ou por limitações do runner. Isso deve ser investigado, nunca contornado com fallback para subprocesso comum.

## Próxima validação

Antes de qualquer integração: executar em VM Windows 11 descartável e adicionar testes verificáveis para ACLs do workspace, arquivos-canário, rede, processos filhos, timeout e recursos. Só depois projetar a concessão mínima de acesso ao runtime e ao workspace.
