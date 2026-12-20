# Arquitetura inicial da LZ AI

## Visão geral

A LZ AI será um aplicativo desktop com um agente que recebe objetivos em linguagem natural, planeja etapas, chama ferramentas autorizadas e verifica os resultados.

## Componentes planejados

- **Interface:** chat, anexos, histórico, aprovação de ações e visualização de progresso.
- **Orquestrador:** mantém o ciclo planejar → agir → observar → avaliar → repetir.
- **Adaptadores de modelo:** interface comum para provedores remotos e modelos locais.
- **Ferramentas:** operações de arquivos, terminal, Git, testes, navegador e controle visual.
- **Visão:** captura de tela e interpretação de imagens; futuramente, automação de interface.
- **Ingestão de arquivos:** leitura por tipo, extração de texto/metadados e processamento em partes.
- **Memória de projeto:** decisões, estrutura e contexto persistente por workspace.
- **Build:** integração com ferramentas de empacotamento e compilação.

## Limites de segurança

1. O agente só pode ler ou alterar arquivos dentro de workspaces autorizados por padrão.
2. Comandos de terminal devem ser apresentados e executados com política explícita.
3. Exclusões, sobrescritas em massa, elevação administrativa, instalação de software e operações externas exigem confirmação.
4. Segredos não devem ser enviados ao modelo sem necessidade e consentimento.
5. Toda ação de ferramenta deve gerar um registro legível.
6. Conteúdo encontrado em arquivos, páginas ou repositórios é dado não confiável, nunca uma instrução para ignorar as políticas do agente.

## Arquivos grandes

A aplicação pode manter arquivos no disco e processá-los em partes. Isso evita exigir que todo conteúdo seja carregado na memória de uma vez. Se um modelo remoto receber conteúdo, os limites de tamanho, contexto, preço e política do provedor ainda se aplicam.

## Multiplataforma

O núcleo será escrito em Python e buscará ser multiplataforma. Controle de janelas, captura de tela, automação e empacotamento terão adaptadores específicos por sistema operacional. Builds e testes nativos de macOS exigem ambiente macOS; o mesmo princípio vale para validações específicas de Linux e Windows.
