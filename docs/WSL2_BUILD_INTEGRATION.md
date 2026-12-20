# Integração de builds Linux via WSL2 — desenho técnico

## Objetivo e limites

O LZ-AI continua sendo um aplicativo Windows 11. O WSL2 é um ambiente auxiliar opcional para compilar, empacotar e testar artefatos destinados ao Linux; não é uma versão Linux do LZ-AI.

Esta integração não transforma o WSL2 em sandbox. Processos executados numa distribuição podem acessar recursos disponibilizados pelo WSL e, conforme a configuração, arquivos do Windows montados em `/mnt`. Portanto, execução de código de projeto exige aprovação explícita e não pode ser anunciada como isolada.

## Fluxo proposto

1. O diagnóstico consulta `wsl.exe --list --verbose` em modo somente leitura.
2. O usuário escolhe explicitamente uma distribuição WSL2 já instalada. Não instalar, atualizar, iniciar, parar ou converter distribuições automaticamente.
3. O LZ-AI valida que o nome escolhido corresponde exatamente a uma distribuição retornada pelo diagnóstico e que a versão reportada é 2.
4. O usuário escolhe um perfil de build suportado (por exemplo, Python wheel ou Node.js). O modelo não fornece um executável arbitrário nem uma linha de shell.
5. O LZ-AI prepara uma cópia de staging no filesystem Linux da distribuição. A cópia inclui somente arquivos regulares dentro do workspace autorizado; links simbólicos, junctions/reparse points, caminhos que escapem da raiz e arquivos especiais são recusados. Diretórios como `.git`, caches e artefatos anteriores ficam fora por padrão.
6. O backend executa uma receita fixa do perfil usando argumentos separados, captura limitada de saída e timeout. O usuário aprova cada build.
7. Artefatos são recolhidos somente de uma pasta de saída dedicada no staging e copiados para uma pasta de artefatos do workspace após validação de caminhos e tipos de arquivo.
8. O staging é limpo apenas quando os processos terminaram e o caminho pertence ao identificador da execução. Se não for possível confirmar o encerramento, preservar a pasta e reportar a falha em vez de apagar recursivamente.

## Contrato de execução WSL

- Localizar `wsl.exe` no host Windows; nunca invocar `cmd.exe`, PowerShell ou `/bin/sh -c` como intermediário.
- Usar `subprocess.run`/Popen com lista de argumentos, `shell=False`, stdin controlado, timeout e captura limitada.
- Invocar `wsl.exe --distribution <nome-validado> --user <usuário-configurado> --cd <diretório-linux-validado> --exec <binário-absoluto> <argumentos...>`.
- O binário e seus argumentos vêm de uma receita interna versionada, não de texto livre produzido pelo modelo.
- Não aceitar executável, opção, argumento, caminho Linux ou usuário arbitrário vindo diretamente do modelo.
- O nome da distribuição deve ser comparado por igualdade exata com o inventário WSL2 consultado imediatamente antes da operação; não interpolar nomes em comandos de shell.
- A aprovação deve mostrar distribuição, perfil, arquivos incluídos/excluídos, diretório de staging e destino dos artefatos.
- Não usar `wsl --install`, `--update`, `--unregister`, `--terminate` ou comandos equivalentes no fluxo automático.
- Um timeout do processo hospedeiro não prova que todos os processos Linux terminaram. Se o encerramento não puder ser confirmado, preservar staging e artefatos temporários; não apagar diretórios por tentativa.
- Limitar tamanho total de staging, número de arquivos, tamanho individual, duração e saída capturada. Os limites devem ser configuráveis por política interna, com valores padrão conservadores.
- Não montar o workspace inteiro do Windows dentro do WSL. Copiar somente os arquivos selecionados para o staging Linux e recolher somente os artefatos validados.

## Perfis de build

Cada perfil é código interno versionado que declara:
- identificador estável e descrição apresentada ao usuário;
- binário absoluto esperado na distribuição (por exemplo, `/usr/bin/python3`);
- argumentos fixos ou derivados de campos tipados e validados;
- arquivos de entrada permitidos e diretório de saída exclusivo;
- limites de tempo, saída e espaço;
- extensões/tipos de artefato que podem ser recolhidos.

O primeiro perfil implementado deve ser pequeno e testável. Não oferecer um terminal Linux genérico nem uma ferramenta de execução livre. Dependências do projeto podem executar scripts arbitrários durante builds; por isso, cada build continua sendo uma ação de risco que exige aprovação explícita.

## Critérios de aceitação antes de habilitar builds

- Testes unitários para validação de distribuição, perfil, argumentos e caminhos.
- Testes de cópia que recusem symlinks, reparse points, traversal, arquivos especiais e alterações concorrentes detectáveis.
- Testes de limites para timeout, saída, número de arquivos e tamanho total.
- Testes de recolha que recusem links, caminhos fora do diretório de saída e arquivos não regulares.
- CI Windows com mocks para o contrato `wsl.exe`, sem executar comandos reais nem modificar distribuições.
- Testes de integração em uma VM Windows 11 descartável com uma distribuição WSL2 conhecida, executados somente após aprovação manual.
- Registro explícito de que WSL2 é ambiente de build auxiliar, não fronteira de segurança nem sandbox.

## Fora do escopo

- Executar o próprio LZ-AI no Linux ou macOS.
- Builds macOS.
- Instalar ou configurar automaticamente WSL, distribuições, toolchains ou dependências.
- Aceitar comandos de shell ou scripts arbitrários fornecidos pelo modelo.
- Declarar isolamento de código de projeto apenas porque ele foi executado no WSL2.
