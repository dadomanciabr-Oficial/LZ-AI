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
- O binário e seus argumentos vêm de uma receita interna versionada, não de texto livre produzido pelo modelo. Não aceitar 