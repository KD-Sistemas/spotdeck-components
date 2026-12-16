# Licenciamento e fontes

O Piper é distribuído como executável independente, sem vinculação do código proprietário do Player. O Piper e eSpeak NG estão sob GPL-3.0-or-later; ONNX Runtime sob MIT; Open JTalk/MeCab sob licenças BSD aplicáveis. Os demais avisos acompanham os componentes. O patch original mantém o aviso de alteração.

Referências fixadas em `piper/versions.json`. O relatório anterior identificou a fonte ONNX Runtime 1.22.0 em Software Heritage, diretório `29be5f8ae3843c00e464b135ad6fbf3730a5d01e`, revisão `f217402897f40ebba457e2421bc0a4702771968e`. A árvore principal foi verificada na homologação, mas os submódulos e dependências da construção não foram integralmente recuperados.

Antes de publicar qualquer runtime, concluir a fonte correspondente conforme GPL, incluir os scripts necessários e os avisos completos de dependências, conferir o direito de redistribuição de bibliotecas MSVC se usadas e disponibilizar as fontes junto aos binários. Não basta um link genérico para o projeto. Os candidatos atuais não estão aprovados para distribuição.

As vozes devem preservar o MODEL_CARD e as atribuições originais. Não inferir uma licença de modelo exclusivamente da licença do conjunto de treinamento.

A página /licencas do SpotDeck deve ser atualizada em etapa coordenada com o Core e o Player.

## Estado técnico da distribuição

A síntese com Faber e Cadu foi aprovada em cinco arquiteturas na CI. A execução de ia32 ocorreu em Windows de 64 bits, via WOW64. Essa aprovação não demonstra funcionamento em todas as versões de Windows/macOS/Linux nem resolve dependências de máquinas sem ambiente de desenvolvimento.

O commit exato do ONNX Runtime está disponível em https://github.com/microsoft/onnxruntime/commit/f217402897f40ebba457e2421bc0a4702771968e. O workflow de revisão reúne a árvore principal, submódulos e fontes de dependências no escopo CPU/CoreML com hashes do deps.txt; o inventário lista exclusões de provedores opcionais e ferramentas binárias. A correspondência entre esse escopo e a configuração do pacote oficial ainda precisa de revisão. Não substituir as fontes de compilação por plataforma. O relatório inclui importações PE e as atribuições das vozes. Se o MSVC for necessário e não estiver no pacote, avaliar a instalação automatizada oficial pelo fluxo existente antes de liberar para clientes; não copiar DLLs sem verificar as permissões aplicáveis. Referência: https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files.

O projeto de vozes upstream informa licença MIT no repositório, mas os MODEL_CARD e condições específicas dos modelos e dados devem prevalecer quando aplicáveis. Preservar atribuições e não tratar CC0 do dataset isoladamente como prova de licença de todos os pesos.
