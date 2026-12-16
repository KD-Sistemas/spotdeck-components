# Manutenção

## Primeira rodada

O workflow manual **Compilar Piper SpotDeck** recebe um alvo por execução: `linux-x64`, `darwin-x64`, `win32-x64` ou `win32-ia32`. Começar por `linux-x64`, verificar o resultado e só então iniciar outra plataforma. Não há compilação automática no push, matriz completa ou publicação automática.

Cada candidato contém um `spotdeck-component.json` no formato usado pelo Player e um pacote separado com fontes da compilação. O script confere commits, patch e NuGet, executa uma verificação básica de inicialização e registra dependências. Não substitui a validação de síntese com as vozes. Windows requer revisão da redistribuição app-local do runtime MSVC e de caminhos Unicode; Linux requer confirmação da glibc mínima, além do kernel; macOS requer avaliação de assinatura, quarentena e notarização. O `min_os_release` é provisório até homologação.

O workflow **Investigar Piper Windows 32 bits** apenas verifica o conteúdo do NuGet 1.22.0. Não compila. O diagnóstico encontrou os arquivos nativos x86. O alvo experimental `win32-ia32` usa o gerador Visual Studio com `-A Win32` e seleciona o RID `win-x86` do mesmo NuGet fixado por SHA-256. A adaptação CMake é aplicada exclusivamente nesse alvo, após o patch homologado, e registrada no diff das fontes de compilação. O empacotamento verifica os cabeçalhos PE do executável e das DLLs e usa `arch: ia32` no manifesto. O teste `--help` roda em Windows x64 (compatibilidade WOW64); não substitui síntese real com Faber/Cadu, avaliação de memória, dependências MSVC ou teste em Windows 32 bits nativo. Não publicar automaticamente.

## Reutilizar os três pacotes homologados

No Mac, a partir da raiz deste repositório, com Python 3.11 ou posterior:

```bash
python3 piper/scripts/export-local.py "$HOME/Developer/spotdeck-homologacao/02.2-packages/repo" dist/homologados
```

Isso cria ZIPs locais para o ARM64, Faber e Cadu a partir dos manifestos existentes, sem alterar os modelos ou enviar arquivos ao Git. Execute apenas quando for preparar a distribuição. Se a pasta dist já contiver os candidatos, use outro diretório de saída. Não confundir esses ZIPs com o transporte individual por arquivo que o Core já oferece.

## Publicação

Criar releases separadas por componente, somente após revisar as fontes e licenças. Manter intacta a release original do FFmpeg até migrar os links e hashes do Player. O catálogo assinado será preparado no Core existente, fora do repositório público; nunca versionar a chave de assinatura.

## Integridade do patch em Windows

O patch de eSpeak NG deve manter quebras de linha LF em todas as plataformas. O arquivo `.gitattributes` fixa esse formato no checkout, inclusive quando `core.autocrlf=true`. O script verifica o SHA-256 original antes de buscar as fontes e desativa `core.autocrlf` apenas no clone temporário do Piper. O hash em `piper/versions.json` e o conteúdo do patch homologado não mudam. Uma divergência continua interrompendo a compilação.

## Verificação do cabeçalho PE x86

O verificador compara a assinatura PE binária e lê o campo COFF Machine como inteiro little-endian. Exige `0x014c` em todos os executáveis e DLLs do alvo `win32-ia32`. Uma comparação anterior utilizava escapes duplicados e rejeitava inclusive cabeçalhos válidos. O log agora apresenta o valor encontrado. A alteração não modifica o CMake, o patch, as dependências ou o empacotamento dos outros alvos. O workflow anterior preservava apenas o log em caso de falha, portanto, na ausência do binário intermediário, execute novamente somente `win32-ia32`.


## Consolidação de candidatos existentes

O workflow manual **Consolidar candidatos Piper** recupera os artefatos das execuções #1 (Linux x64), #2 (macOS Intel), #4 (Windows x64) e #6 (Windows ia32). Os números são configuráveis. A seleção é validada pelo nome do artefato, identidade do manifesto e origem da execução, não apenas pelo número.

Confere os SHA-256 externos, os arquivos declarados no manifesto, os cabeçalhos PE Windows, as versões e o patch fixado, e as receitas arquivadas em cada execução contra seu commit original. Preserva os quatro pacotes de fontes separadamente, inclusive as diferenças específicas de ia32, e registra a procedência. Não executa binários nem recompila.

Cria somente o rascunho `piper-v1.9.0-spotdeck.1`. Se já existir um rascunho, não o substitua automaticamente. Os artefatos originais têm retenção de sete dias. A consolidação não aprova redistribuição, nem valida síntese ou assinaturas do catálogo do Core.

Prepare os três pacotes locais com `export-local.py` conforme indicado acima. Não os publique nem os adicione ao Git. A revisão de fontes correspondentes completas (incluindo ONNX Runtime e fontes do ARM64 local), licenças das vozes, runtimes de plataforma e síntese continua obrigatória antes da distribuição.

## Preparar distribuição em conjunto

No Mac, com os três ZIPs e seus hashes já gerados em `dist/homologados`, execute:

```bash
python3 piper/scripts/prepare-distribution.py "$HOME/Developer/spotdeck-homologacao"
```

A saída `dist/release-local` contém os seis arquivos homologados e o pacote de fontes de compilação ARM64 com seu hash. Anexe os oito arquivos ao rascunho existente `piper-v1.9.0-spotdeck.1`, sem substituir os candidatos anteriores. Salve o rascunho, não publique. Execute **Verificar síntese dos candidatos Piper** uma única vez; as cinco variantes recuperam os ZIPs do rascunho e sintetizam Faber e Cadu, sem compilação. Windows ia32 é executado em WOW64, não em Windows de 32 bits nativo.

A fonte principal do ONNX foi recuperada na homologação anterior, mas ainda requer inclusão e revisão dos submódulos e dependências correspondentes. Não considerar o pacote ARM64 de fontes de compilação como fonte GPL completa. A aprovação da síntese não autoriza publicação nem substitui a revisão de licenças de modelos e redistribuição MSVC. O catálogo assinado fica no Core.

## Coleta final de fontes e revisão

A síntese foi aprovada na execução #2 de **Verificar síntese dos candidatos Piper** nas cinco arquiteturas, incluindo ia32 em WOW64. Não é necessário repetir as compilações ou a síntese para preparar as fontes.

Execute **Preparar fontes e revisão de distribuição Piper** uma vez com o rascunho e seus 25 assets. O workflow confere os pacotes, os hashes e inventaria as importações PE de Windows e os avisos das vozes. Recupera o commit ONNX e submódulos fixados, as dependências CPU/CoreML e um inventário de exclusões. Não recompila nem publica. O pacote de revisão e o relatório são anexados ao rascunho, sem sobrescrever arquivos existentes. A coleta pode transferir centenas de MB ou mais; a duração depende dos servidores upstream. Em caso de falha, consultar o log antes de repetir. O pacote é material para revisão, não uma declaração de fonte correspondente completa ou aprovação jurídica. Confirmar a configuração oficial NuGet, as dependências efetivamente usadas e os direitos de redistribuição MSVC e modelos antes de publicar.

### Recuperação do Eigen

O ZIP automático do GitLab referente ao commit `1d8b82b0740839c0de7f1242a3585e3390ff5f33` pode mudar de hash sem alteração do commit. O ONNX Runtime 1.22 registra esse problema em https://github.com/microsoft/onnxruntime/issues/25098. A coleta usa o espelho https://github.com/eigen-mirror/eigen.git e, caso necessário, o GitLab oficial, recuperando exatamente o commit fixado no `deps.txt`, validando os objetos Git e gerando um ZIP local. O inventário registra a URL, o commit, a árvore, o SHA1 original e os hashes do novo arquivo; não declara identidade byte a byte com o ZIP histórico. Para reconstrução, ajustar o SHA1 do Eigen somente em uma cópia da receita, conforme o inventário. As demais dependências continuam sujeitas ao SHA1 original. Se houver falhas de download ou hash, a coleta continua pelas demais dependências e apresenta o diagnóstico conjunto, sem anexar fontes incompletas ao rascunho. O relatório fica disponível como artefato de diagnóstico em caso de falha. Nenhum runtime é recompilado.
