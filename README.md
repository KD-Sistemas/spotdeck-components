# SpotDeck Components

Distribuição centralizada dos componentes externos utilizados pelo SpotDeck Player, mantida pela KD Sistemas.

O Player é distribuído separadamente. Os componentes conservam suas licenças e versões próprias.

| Componente | Versão | Distribuição |
| --- | --- | --- |
| FFmpeg | 6.1.7-sd.1 | [Release existente](https://github.com/KD-Sistemas/spotdeck-ffmpeg/releases/tag/v6.1.7-sd.1) |
| Piper | 1.9.0-spotdeck.1 | Síntese validada em cinco arquiteturas; distribuição em revisão |
| Faber | 2026.11.12-75e913eb | Modelo homologado; publicação pendente |
| Cadu | 2026.11.09-d5a662e3 | Modelo homologado; publicação pendente |

O FFmpeg continuará disponível no endereço original até a migração coordenada. Não é necessário recompilá-lo.

## Piper

Executável independente para síntese local em português brasileiro. A receita fixa o Piper 1.9.0, o eSpeak NG 724808c5, o ONNX Runtime 1.22.0 e o Open JTalk 4a1ef708. O patch de pronúncia homologado está em `piper/patches/`.

| Plataforma | Situação |
| --- | --- |
| macOS ARM64 | Síntese validada na CI |
| macOS Intel | Síntese validada na CI |
| Linux x64 | Síntese validada na CI |
| Windows x64 | Síntese validada na CI |
| Windows ia32 | Síntese validada na CI via WOW64 |

Os cinco runtimes foram compilados e passaram pela síntese com Faber e Cadu na CI. A publicação está condicionada à revisão das fontes e licenças. O resultado Windows ia32 foi obtido em WOW64, não em Windows 32 bits nativo. Os workflows não publicam automaticamente. As vozes não precisam ser compiladas por arquitetura.

## Documentação

- [Manutenção e compilação](docs/MANUTENCAO.md)
- [Licenciamento e fontes](docs/LICENCIAMENTO.md)
- [Vozes](voices/README.md)
- [Releases deste repositório](https://github.com/KD-Sistemas/spotdeck-components/releases)

Não inclua modelos, binários, fontes compactadas, catálogos assinados privados ou chaves no histórico Git. Os pacotes finais ficarão nas releases; o Core continuará gerenciando o catálogo e o provisionamento.
