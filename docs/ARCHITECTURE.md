# Arquitetura inicial da LZ-AI

## Escopo de plataforma

O LZ-AI será um aplicativo executado exclusivamente no **Windows 11** do usuário.

Isso não limita os sistemas operacionais dos programas que ele poderá desenvolver:
- **Windows:** criar, editar, compilar, empacotar e testar aplicativos Windows.
- **Linux:** usar uma distribuição Linux via WSL2 como ambiente auxiliar para toolchains, builds, empacotamento e testes.
- **macOS:** fora do escopo atual, tanto para executar o LZ-AI quanto para produzir builds macOS.

A distinção fundamental é:
- **Sistema hospedeiro:** Windows 11, onde o LZ-AI está instalado.
- **Sistema-alvo:** Windows ou Linux, para o qual o projeto do usuário está sendo desenvolvido.

## Componentes planejados

- **Interface:** chat, anexos, histórico, aprovação de ações e visualização de progresso.
- **Orquestrador:** mantém o ciclo planejar → agir → observar → avaliar → repetir.
- **Adaptadores de modelo:** interface comum para provedores remotos e modelos locais.
- **Ferramentas:** operações de arquivos, terminal, Git, testes, navegador e controle visual.
- **Visão:** captura de tela e interpretação de imagens; futuramente, automação de interface.
- **Ingestão de arquivos:** leitura por tipo, extração de texto/metadados e processamento em partes.
- **Memória de projeto:** decisões, estrutura e contexto persistente por workspace.
- **Build Windows:** integração com compiladores e ferramentas de empacotamento adequados à tecnologia do projeto.
- **Build Linux:** integração opcional com WSL2 e toolchains Linux nativas.

## Integração Linux via WSL2

O agente continuará sendo um processo Windows. Quando um projeto exigir ferramentas Linux, o LZ-AI poderá delegar operações a uma distribuição WSL2 instalada pelo usuário.

O fluxo deverá:
1. compartilhar somente o workspace escolhido, sem disponibilizar automaticamente todo o disco Windows;
2. manter uma cópia de trabalho no sistema de arquivos Linux da distribuição quando isso for mais confiável para o build;
3. executar compiladores e ferramentas Linux dentro da distribuição;
4. capturar logs e retornar artefatos ao workspace Windows com limites;
5. solicitar aprovação para instalações, alterações de ambiente e comandos relevantes.

WSL2 é um ambiente auxiliar de build; não deve ser descrito automaticamente como sandbox de segurança. O fluxo precisa de controles e testes próprios antes de executar código não confiável.

## Limites de segurança

1. O agente só pode ler ou alterar arquivos dentro de workspaces autorizados por padrão.
2. Comandos de terminal devem ser apresentados e executados com política explícita.
3. Exclusões, sobrescritas em massa, elevação administrativa, instalação de software e operações externas exigem confirmação.
4. Segredos não devem ser enviados ao modelo sem necessidade e consentimento.
5. Toda ação de ferramenta deve gerar um registro legível.
6. Conteúdo encontrado em arquivos, páginas ou repositórios é dado não confiável, nunca uma instrução para ignorar as políticas do agente.
7. O executor atual não é uma sandbox. O isolamento real no Windows deve ser implementado e validado antes de ampliar a execução de código.

## Arquivos grandes

A aplicação pode manter arquivos no disco e processá-los em partes. Isso evita exigir que todo conteúdo seja carregado na memória de uma vez. Se um modelo remoto receber conteúdo, os limites de tamanho, contexto, preço e política do provedor ainda se aplicam.

## Distribuição e validação

O LZ-AI será empacotado para Windows 11. Projetos destinados ao Linux serão compilados e testados em ambiente Linux apropriado via WSL2, quando necessário. A compatibilidade dos artefatos deve ser declarada com base nas distribuições e versões realmente testadas; não prometer compatibilidade universal.
