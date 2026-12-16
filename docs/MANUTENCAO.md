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
