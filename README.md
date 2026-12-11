# YooFree

Cliente **aberto e sem anúncios** para câmeras **Yoosee / GW (Gwell)**, para
**Android 7+**, **Linux** (x86_64) e **macOS** (Apple Silicon e Intel).

Fala direto com a câmera na sua rede local: **sem nuvem, sem conta, sem IA,
sem telemetria**. Só você e a sua câmera.

[![Licença: GPL-3.0](https://img.shields.io/badge/licen%C3%A7a-GPL--3.0-7C6CF0.svg)](LICENSE)
[![Releases](https://img.shields.io/badge/releases-todas%20as%20plataformas-7C6CF0.svg)](../../releases)
[![Downloads](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/Wennington123/YooFree/main/.github/downloads.json)](../../releases)
[![Build](https://github.com/Wennington123/YooFree/actions/workflows/build.yml/badge.svg)](../../actions)
[![Site](https://img.shields.io/badge/site-yoofree.qd.je-8b7cf6)](https://yoofree.qd.je/)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-apoie%20o%20projeto-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/wenningtondaquino)
[![Zapstore](https://img.shields.io/badge/Zapstore-instalar-00D09C?logo=data:image/svg%2Bxml;base64,PHN2ZyB3aWR0aD0iMTkiIGhlaWdodD0iMzIiIHZpZXdCb3g9IjAgMCAxOSAzMiIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj4KPHBhdGggZD0iTTE4LjgzNzkgMTMuOTcxMUw4Ljg0OTU2IDAuMzU2MDg2QzguMzA0NjQgLTAuMzg2Njg0IDcuMTA0MzggMC4xMjg0NzkgNy4zMDEwMyAxLjAyMDczTDkuMDQ2ODYgOC45NDIzMkM5LjE2MjY4IDkuNDY3ODMgOC43NDg4NyA5Ljk2MjY2IDguMTk2NDEgOS45NTkzTDAuODcxMDMyIDkuOTE0NzdDMC4xOTQ5MzQgOS45MTA2NiAtMC4yMjM5NzUgMTAuNjI5MyAwLjEyNjc0OCAxMS4xOTE2TDcuNjk3NDMgMjMuMzI5N0M3Ljk5OTU3IDIzLjgxNDEgNy43MzI2NCAyNC40NDQ3IDcuMTY3NDQgMjQuNTgxNkw1LjQwOTU4IDI1LjAwNzZDNC43MDE5OSAyNS4xNzkgNC41MTcyNyAyNi4wNzM0IDUuMTAxODYgMjYuNDk3NEwxMi40NTcyIDMxLjgzMjZDMTIuOTU1NCAzMi4xOTQgMTMuNjcxMSAzMS45NDExIDEzLjgxNDcgMzEuMzUyOUwxNS44NTA1IDIzLjAxNTJDMTYuMDEzNyAyMi4zNDY1IDE1LjMyODEgMjEuNzgwMSAxNC42NzYyIDIyLjA0NTJMMTMuMDY2MSAyMi43MDAxQzEyLjU2MTkgMjIuOTA1MiAxMS45OTEgMjIuNjA5MiAxMS44ODQ5IDIyLjA4NzdMMTAuNzUyMSAxNi41MjI0QzEwLjY0ODYgMTYuMDE0IDExLjAzOCAxNS41MzY1IDExLjU3MDQgMTUuNTE4OEwxOC4xNjM5IDE1LjI5OThDMTguODUyOSAxNS4yNzY5IDE5LjIzODMgMTQuNTE3IDE4LjgzNzkgMTMuOTcxMVoiIGZpbGw9IndoaXRlIi8+Cjwvc3ZnPgo%3D&logoColor=white)](https://zapstore.dev/apps/br.yoofree.app)
[![F-Droid](https://img.shields.io/f-droid/v/br.yoofree.app?logo=fdroid&logoColor=75A143)](https://f-droid.org/packages/br.yoofree.app)
[![OpenAPK](https://img.shields.io/badge/OpenAPK-em%20aprova%C3%A7%C3%A3o-lightgrey)](https://www.openapk.net)

🌐 **Site oficial:** https://yoofree.qd.je/

<p align="center">
  <img src="assets/icon.svg" width="128" alt="YooFree">
</p>

## Sumário

- [Demonstração](#demonstração)
- [Versões](#versões)
- [Pré-requisitos](#pré-requisitos)
- [Instalação](#instalação)
  - [Android](#android)
  - [Linux](#linux)
- [Uso](#uso)
  - [Controles](#controles)
  - [Onde ficam as gravações](#onde-ficam-as-gravações)
  - [Descobrir o IP da câmera](#descobrir-o-ip-da-câmera)
- [Perguntas frequentes](#perguntas-frequentes)
- [Diagnóstico e relatório de falhas](#diagnóstico-e-relatório-de-falhas)
- [Contribuição](#contribuição)
  - [Compilar do código](#compilar-do-código)
  - [Testes](#testes)
  - [Publicando uma release](#publicando-uma-release)
  - [Estrutura do repositório](#estrutura-do-repositório)
  - [Testes locais (Waydroid)](#testes-locais-waydroid)
- [TODO](#todo)
- [No futuro (implementações e sugestões)](#no-futuro-implementações-e-sugestões)
- [Apoiar o projeto](#apoiar-o-projeto)
- [Segurança](#segurança)
- [Licença](#licença)
- [Contato](#contato)

## Demonstração

<p align="center">
  <img src="site/assets/shots/promo-1.jpg" width="23%" alt="Vídeo 1080p direto da câmera">
  <img src="site/assets/shots/promo-2.jpg" width="23%" alt="Tela cheia no modo paisagem com HUD auto-oculto">
  <img src="site/assets/shots/promo-3.jpg" width="23%" alt="Gravação local ilimitada">
  <img src="site/assets/shots/promo-4.jpg" width="23%" alt="Sem nuvem, sem conta, sem anúncio">
</p>

## Versões

| Plataforma | Pacote | Onde pegar |
|---|---|---|
| **Android** 7+ | `YooFree-1.0.19.apk` (assinado) | [APK direto](../../releases/download/android-latest/YooFree.apk) · [F-Droid](https://f-droid.org/packages/br.yoofree.app/) · [Zapstore](https://zapstore.dev/apps/br.yoofree.app) · [Komi Store](https://github-store.org/app?repo=Wennington123/YooFree) · [RepoStore](https://repostore.in/) |
| **Linux** x86_64 | `YooFree-x86_64.AppImage` 0.2.1 (sem root, 116 MB) | [AppImage direto](../../releases/download/desktop-latest/YooFree-x86_64.AppImage) · [tar.gz + install.sh](../../releases/download/desktop-latest/yoofree-desktop.tar.gz) |
| **macOS** Apple Silicon | `YooFree-arm64.dmg` 0.2.1 (M1/M2/M3/M4) | [DMG direto](../../releases/download/desktop-latest/YooFree-arm64.dmg) · [.zip](../../releases/download/desktop-latest/YooFree-arm64.zip) |
| **macOS** Intel | `YooFree-x86_64.dmg` 0.2.1 | [DMG direto](../../releases/download/desktop-latest/YooFree-x86_64.dmg) · [.zip](../../releases/download/desktop-latest/YooFree-x86_64.zip) |
| **Windows** | 🚧 em desenvolvimento | [acompanhe](#todo) |
| **iOS** | 🚧 em desenvolvimento | [acompanhe](#todo) |

As versões são publicadas separadas por plataforma: tags `v1.0.x` (Android) e
`desktop-v0.x` (Linux e macOS). Os links acima apontam para os aliases
`android-latest` e `desktop-latest`, que são atualizados a cada release — a
versão exata fica na página da release.

> **Já funcionam sem aprovação:** [F-Droid](https://f-droid.org/packages/br.yoofree.app/)
> (publicado), [Obtainium](https://github.com/ImranR98/Obtainium)
> (toque [aqui](obtainium://app/%7B%22id%22%3A%22br.yoofree.app%22%2C%22url%22%3A%22https%3A%2F%2Fgithub.com%2FWennington123%2FYooFree%22%2C%22author%22%3A%22Wennington123%22%2C%22name%22%3A%22YooFree%22%7D)
> no celular com o app instalado), **Komi Store** (o link acima abre o app
> direto na página do YooFree) e **RepoStore** — ambos
> indexam releases do GitHub; no RepoStore basta buscar `YooFree`.
> **OpenAPK** e **IzzyOnDroid** seguem em revisão — os links entram aqui assim
> que aprovarem.

Todas as versões fazem a mesma coisa:

- 📹 **Vídeo ao vivo** HEVC/H.265 ou H.264/AVC, até 1080p, direto da câmera
- 🔁 **Reconexão automática**: se a conexão cair, o app tenta de novo sozinho
  (2s a 10s de espera, até 5 tentativas) sem você tocar em nada
- 🕹️ **PTZ**: mover a câmera (cima / baixo / esquerda / direita) — toque dá um passo, **segurar move continuamente** e soltar para
- 🔍 **Zoom**: `−` / `+` segurado manda o **zoom da câmera** (ótico/digital do firmware); pinça de dois dedos é o zoom digital de 1x a 5x da tela (toque duplo volta pro 1x)
- 🎥 **Gravação local** em MP4 (sem re-encode, sem nuvem)
- 🔄 **Girar** a imagem em 90° (útil se a câmera estiver "de cabeça pra baixo")
- 💡 **Tela sempre ativa** enquanto assiste — não apaga por inatividade durante a transmissão
- 🌐 **Português e inglês**: o inglês é o padrão (fallback) e o português (Brasil) entra automaticamente quando o sistema está em português — escolha também por app em *Configurações do Android → Apps → YooFree → Idioma*
- 🎛️ **Configurações**: tema (sistema/claro/escuro), inverter comandos PTZ, glossário dos termos e apoio ao projeto
- 🎨 **Interface Material 3**: tema claro/escuro, cores tonais, ícones do sistema e transições suaves; o vídeo ocupa a tela toda no modo paisagem (barras do sistema escondidas)

O Android ainda tem **modo paisagem** com HUD que **some sozinho** e volta com
um toque na tela, **zoom por gesto** de dois dedos, **som** da câmera, **busca
automática** da câmera na rede e **relatório de falhas** que sobrevive ao app
ser fechado. O desktop Linux tem PTZ, zoom (1x–5x), girar, gravar, senha RTSP
(Digest) e keepalive de 10s; lá o IP da câmera é digitado e o som ainda não está
implementado.

## Pré-requisitos

| | Requisito |
|---|---|
| **Android** | Android 7.0 (API 24) ou superior — o app compila com `compileSdk 34` / `targetSdk 34` |
| **Linux** | x86_64, glibc 2.35 ou superior (Ubuntu 22.04+, Debian 12+, Fedora 36+, Arch, openSUSE e derivadas). O AppImage já traz Python, PySide6 e FFmpeg |
| **macOS** | 12 (Monterey) ou superior, Apple Silicon ou Intel. O `.dmg` já traz Python, PySide6 e FFmpeg |
| **Rede** | Celular/computador no **mesmo Wi‑Fi** da câmera |
| **Câmera** | Yoosee / GW (Gwell) com RTSP em `IP:554`. Senha só se o firmware exigir (HTTP Digest, usuário `admin`) |

## Instalação

### Android

1. Baixe o APK direto da
   [última release](../../releases/download/android-latest/YooFree.apk), ou instale e
   receba as atualizações pelo [F-Droid](https://f-droid.org/packages/br.yoofree.app/),
   [Zapstore](https://zapstore.dev/apps/br.yoofree.app),
   [Komi Store](https://github-store.org/app?repo=Wennington123/YooFree) ou
   busque `YooFree` no [RepoStore](https://repostore.in/).
2. Autorize "instalar de fontes desconhecidas" quando o Android pedir.
3. Abra o app, toque em **Buscar** para achar a câmera na sua rede (ou digite o
   **IP da câmera**, ex.: `192.168.1.2`) e toque em **Conectar**.

> **Atualizando de uma versão anterior à 0.7?** Desinstale a antiga antes: a 0.7
> em diante é assinada com chave de release, e o Android não deixa instalar por
> cima de uma build com assinatura diferente.
>
> Da 0.7 em diante (inclusive todas as 1.0.x) a atualização vai por cima, sem
> perder configurações — a chave de assinatura é a mesma.

### Linux

AppImage: um arquivo, sem root.

```bash
curl -fLO https://github.com/Wennington123/YooFree/releases/download/desktop-latest/YooFree-x86_64.AppImage
chmod +x YooFree-x86_64.AppImage
./YooFree-x86_64.AppImage                  # abre a janela
./YooFree-x86_64.AppImage --host 192.168.1.2
```

- Sem FUSE (ou erro de montagem)? `./YooFree-x86_64.AppImage --appimage-extract-and-run`
- Integração com o menu: [AppImageLauncher](https://github.com/TheAssassin/AppImageLauncher)
- Câmera que pede senha: campo **senha** na janela, ou `--password` /
  `YOOFREE_RTSP_PASSWORD`
- O keepalive RTSP vai a cada 10s e a conexão reconecta sozinha (5 tentativas com
  backoff) se cair

Alternativa via `install.sh` (detecta pacman/apt/dnf/zypper/apk/xbps/emerge,
instala em `~/.local`, cria o comando `yoofree` + atalho no menu com ícone):

```bash
curl -fsSL https://raw.githubusercontent.com/Wennington123/YooFree/main/desktop/packaging/install.sh | bash
```

Detalhes de build e estrutura: [desktop/README.md](desktop/README.md).

### macOS

Baixe o `.dmg` da sua arquitetura — **arm64** (Apple Silicon: M1/M2/M3/M4) ou
**x86_64** (Intel) — abra e arraste o **YooFree** para a pasta *Aplicativos*.

O app não passa pela App Store nem é notarizado (notarização exige conta paga
da Apple), então na primeira abertura o Gatekeeper avisa. Libere uma vez:

1. Tente abrir o app e feche o aviso.
2. **Ajustes do Sistema → Privacidade e Segurança** → role até *"YooFree foi
   bloqueado"* → **Abrir Mesmo Assim**.

Ou, pelo Terminal:

```bash
xattr -dr com.apple.quarantine /Applications/YooFree.app
open /Applications/YooFree.app
```

Na primeira conexão o macOS pergunta se o YooFree pode acessar a **rede local**
— é por aí que ele fala com a câmera (`IP:554`). Sem essa permissão o vídeo não
chega.

Pela linha de comando (já conectando):

```bash
open -a YooFree --args --host 192.168.1.2
```

> A assinatura é ad-hoc (sem conta de desenvolvedor): o binário sai do mesmo
> workflow deste repositório, então dá para conferir o SHA-256 na release.

## Uso

### Controles

| Ação | Como |
|---|---|
| **PTZ** | Setas na dock: toque = um passo, segurar = mover contínuo, soltar = parar (inverta o sentido em *Configurações → inverter PTZ*) |
| **Zoom** | Segurar `−` / `+` = zoom da câmera; toque = passo do zoom digital — pinça de dois dedos também, toque duplo alterna 1x ↔ 2x |
| **Mover o enquadramento** | Arraste com dois dedos depois do zoom |
| **Girar** | Botão de girar (90° por toque) |
| **Gravar** | Botão de gravar — para salvar, toque de novo |
| **Som** | Botão de volume (Android) |
| **Tela cheia** | Deite o celular: o vídeo ocupa a tela toda e o HUD (controles) **some em 5 segundos** — um toque mostra ou esconde |
| **Tema e idioma** | *Configurações* (engrenagem) → tema; idioma por app em *Configurações do Android → Apps → YooFree → Idioma* |

### Onde ficam as gravações

`Android/data/br.yoofree.app/files/YooFree/` no celular. O arquivo é um MP4
H.265 escrito direto do stream — sem re-encode, então a qualidade é a mesma da
câmera e a gravação não gasta CPU.

### Descobrir o IP da câmera

O jeito mais fácil: **toque em `Buscar`** no app — ele varre o seu Wi‑Fi e lista
as câmeras encontradas.

Se preferir na mão:

1. Configure a câmera normalmente no app oficial da Yoosee.
2. Veja os dispositivos conectados no seu roteador — a câmera aparece com um IP
   tipo `192.168.1.2`.
3. Ou, no app oficial: **Configurações da câmera → Informações da rede**.

> Dica: fixe o IP no roteador (reserva DHCP) pra ele não mudar depois.

## Perguntas frequentes

**Preciso da senha da câmera?**
Normalmente não. O YooFree conecta sem senha na maioria das firmwares (o SETUP
vai direto, sem DESCRIBE). Algumas firmwares desafiam o `DESCRIBE` e fecham a
conexão se o SETUP chegar sem autenticação — nessas, informe a senha no app
(HTTP Digest, usuário padrão `admin`). Se aparecer "a câmera fechou a conexão",
tente preencher o campo de senha (Android e desktop).

**Aparece "app não instalado". O que fazer?**
Quase sempre é permissão de instalação ou download incompleto. O caminho mais
simples é instalar pelo [F-Droid](https://f-droid.org/packages/br.yoofree.app/):
ele já tem a permissão necessária e ainda avisa das atualizações. Pelo APK
direto, confira o tamanho do arquivo (o `YooFree.apk` tem cerca de **1,6 MB**;
se estiver menor, o download falhou) e libere a fonte que abre o APK:

*Configurações → Apps → Todos os apps → (navegador, ex.: Chrome) → Instalar apps
desconhecidos → Permitir desta fonte*

Se já existir um YooFree instalado de uma versão anterior à 0.7, desinstale
antes (a assinatura mudou). E não instale uma versão mais antiga por cima de uma
mais nova: o Android recusa o downgrade com a mesma mensagem.

**Fala com a nuvem da Yoosee?**
Não. A conexão é direta (`IP:554`), na sua rede local.

**E as gravações na nuvem (eventos de movimento)?**
Aí entra o "premium" do app oficial: são clipes que a câmera manda pra nuvem da
Yoosee, e a versão grátis do app deles só deixa ver alguns segundos. O YooFree
**não acessa essa nuvem** — é serviço fechado, amarrado à conta deles, e o
projeto é "sem nuvem" por princípio (não reimplementa nem contorna). Mods
"desbloqueados" do app oficial são APK pirata, geralmente desatualizado e sem
garantia nenhuma de segurança. O que o YooFree oferece no lugar: **gravação
local ilimitada de graça** (o botão de gravar salva MP4 no próprio celular) e,
no futuro, leitura das gravações do **cartão SD** da câmera pela rede local
(veja o roteiro abaixo).

**Funciona fora de casa?**
Não direto pela internet — a rota confiável é uma VPN (WireGuard/Tailscale) até
a rede de casa; o estudo completo está em
[docs/research/RESEARCH-REMOTE-ACCESS.md](docs/research/RESEARCH-REMOTE-ACCESS.md).
Com VPN (ou um túnel/port-forward), digite o IP como `ip:porta` no app e, se o
RTSP exigir senha, informe no campo de senha.

**Por que um cliente RTSP próprio?**
Porque essas câmeras **não falam RTSP padrão**: o `DESCRIBE` responde
`400 Bad Request` quando o cliente manda autenticação, então players prontos
(VLC, ffmpeg, ExoPlayer, GStreamer) não conseguem ler o SDP. O YooFree faz o
mínimo que a câmera aceita (`SETUP` + `PLAY`, e `SET_PARAMETER` para PTZ) e
depacketiza HEVC e H.264 na mão.

**Por que o Android não usa o MediaMuxer?**
Porque em vários aparelhos (ex.: Samsung) o `MediaMuxer` **crasha nativamente**
com HEVC. O YooFree tem um **muxer MP4 próprio**, que escreve os boxes na mão.

**Posso usar em mais de uma câmera?**
Hoje conecta em uma por vez (essas câmeras costumam aceitar poucas sessões RTSP
simultâneas). Suporte a múltiplas câmeras está nos planos.

## Diagnóstico e relatório de falhas

Se a câmera travar ou a imagem ficar preta, abra *Configurações → Diagnóstico →
Enviar relatório de falhas*. O app monta um relato com versão, modelo do
aparelho, versão do Android e os últimos eventos da sessão, e abre uma issue no
GitHub já preenchida — você só confere e envia.

O que ele registra:

- conexão, quedas e tentativas de reconexão (com o intervalo de cada uma)
- `payloadType` do primeiro pacote de vídeo e se o stream é **HEVC/H.265** ou **H.264/AVC**
- se o vídeo parou de chegar com o socket ainda aberto
- erros do decodificador e reconfigurações de superfície
- o resultado do SETUP/DESCRIBE quando a câmera recusa a conexão

O que ele **não** registra: senha (nunca entra no log), imagem da câmera ou
qualquer dado de identidade. O histórico fica em
`files/diag/last_report.txt`, no armazenamento privado do app, e sobrevive ao
app ser fechado — é o que garante que o relatório chegue com conteúdo mesmo
depois de a câmera cair.

## Contribuição

O projeto é GPL-3.0 e aceita contribuição. Antes de abrir PR:

1. Abra uma [issue](../../issues) descrevendo o problema/proposta (bugs de
   câmera ajudam muito quando vêm com o relatório de diagnóstico).
2. Rode os testes: `./gradlew testDebugUnitTest` (Android) — o CI roda os mesmos
   no `build.yml`.
3. Mantenha o estilo do código em volta e escreva a mensagem de commit em
   português, no formato `área: descrição` (`rtsp:`, `ui:`, `fix:`, `docs:`).

Não são aceitas contribuições que adicionem nuvem, telemetria, anúncios ou SDK
de rastreamento — vai contra o propósito do projeto.

### Compilar do código

**Android** (toolchain isolado, não mexe no sistema):

```bash
bash scripts/setup-toolchain.sh   # JDK 17 + Android SDK
bash scripts/install-gradle.sh    # Gradle 8.9
source scripts/env.sh
./gradlew testDebugUnitTest       # testes unitários (JVM)
./gradlew assembleDebug           # ou assembleRelease
```

O APK oficial (assinado) é gerado pelo GitHub Actions
(`.github/workflows/build.yml`); o site, por `pages.yml`.

Para assinar localmente, coloque no `local.properties` (fora do git):

```
YOOFREE_STORE_FILE=/caminho/keystore.jks
YOOFREE_STORE_PASSWORD=...
YOOFREE_KEY_ALIAS=yoofree
YOOFREE_KEY_PASSWORD=...
```

No CI, os mesmos valores vêm de secrets (`YOOFREE_KEYSTORE_BASE64`,
`YOOFREE_STORE_PASSWORD`, `YOOFREE_KEY_ALIAS`, `YOOFREE_KEY_PASSWORD`) e o build
cai para debug se eles não existirem.

**Desktop (Linux e macOS)** — Python 3.9+:

```bash
cd desktop
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python3 main.py --host 192.168.1.2      # rodar do código

bash packaging/build-appimage.sh        # YooFree-<versão>-x86_64.AppImage (Linux)
bash packaging/build-release.sh         # yoofree-desktop.tar.gz (para o install.sh)
```

No **macOS** (precisa rodar em macOS — PyInstaller não faz cross-compile; o CI
usa o runner `macos-14`/`macos-15-intel`):

```bash
bash packaging/build-macos.sh           # YooFree-<versão>-<arch>.dmg + .zip
```

O AppImage é montado no CI com PyInstaller (onedir) + `appimagetool` em
`ubuntu-22.04` (glibc 2.35) e força o backend PyAV, sem depender do GStreamer do
sistema. O `.app` do macOS segue o mesmo caminho (PyInstaller onedir +
`--windowed`), com assinatura **ad-hoc** e DMG montado pelo `hdiutil`.

### Testes

Há testes unitários de JVM em `app/src/test/`:

- `HevcDepacketizerTest` — remontagem dos NALs HEVC (FU/AP), o que garante que o
  decoder não receba lixo
- `CodecProbeTest` — detecção de H.264 vs H.265 pelos primeiros pacotes RTP
- `AvcDepacketizerTest` — remontagem dos NALs H.264 (FU-A e STAP-A)

```bash
./gradlew testDebugUnitTest
```

O CI roda isso antes de gerar o APK. Não há testes instrumentados no momento.

### Publicando uma release

As duas plataformas versionam separado; cada workflow atualiza seu alias rolling
(`android-latest` / `desktop-latest`), então os links de download do README e do
site nunca mudam.

```bash
# Android: bump app/build.gradle.kts (versionCode/versionName) + fastlane changelog,
# depois:
gh workflow run build.yml -f release_tag=v1.0.19

# Desktop Linux: bump desktop/yoofree/__init__.py antes, tag desktop-v0.2.2
gh workflow run desktop-linux.yml -f release_tag=desktop-v0.2.2

# Desktop macOS: publica arm64 (.dmg/.zip) e x86_64 na mesma tag
gh workflow run desktop-macos.yml -f release_tag=desktop-v0.2.2
```

O F-Droid pega a versão nova sozinho: o metadata em `fdroiddata` usa
`AutoUpdateMode: Version` + `UpdateCheckMode: Tags`, então um dia depois da tag
o bot do F-Droid abre o commit com o `versionCode` novo.

### Estrutura do repositório

```
app/          app Android (Kotlin + Compose)
  .../diag/       log de eventos e montagem do relatório de falhas
  .../media/      decoder HEVC/H.264, áudio G.711, muxer MP4
  .../net/        busca de câmeras na rede local (LanScanner)
  .../rtsp/       cliente RTSP, depacketizers HEVC/H.264, detecção de codec
  .../ui/         tema e telas (Compose)
  src/test/       testes unitários de JVM
desktop/      app desktop (Python + PySide6)
  yoofree/        cliente RTSP, depacketizer HEVC, muxer MP4, UI
  packaging/      install.sh, uninstall.sh, build do AppImage/tar.gz e do .dmg/.app
assets/       ícone (SVG) + QR do Pix
site/         página oficial (GitHub Pages)
docs/         pesquisa de protocolo (engenharia reversa dos apps oficiais)
fastlane/     metadata de loja (changelogs por versão, em en-US e pt-BR)
scripts/      toolchain Android local
.github/      workflows (APK assinado, desktop Linux e Pages)
```

### Testes locais (Waydroid)

Ambiente de teste no desktop (sem celular físico), montado em 2026-11:

- **Waydroid** (container LXC, Android 13 vanilla, `waydroid init -s VANILLA`),
  UI via `cage waydroid show-full-ui`. Janela em modo retrato:
  `waydroid prop set persist.waydroid.width 540` + `height 1200`.
- **Rede**: o DHCP do Waydroid é bugado ([#2272](https://github.com/waydroid/waydroid/issues/2272),
  [#2395](https://github.com/waydroid/waydroid/issues/2395)) — o container perde
  IP/rota a cada boot. O script `/usr/local/bin/waydroid-netfix.sh` aplica
  IP/rota/DNS estáticos (`waydroid-netfix.sh -t` aplica na hora; sem argumentos
  roda como daemon re-aplicando a cada boot). Também vale
  `suspend_action = none` no `/var/lib/waydroid/waydroid.cfg` (o freeze do
  container derruba a rede e apaga a tela).
- **Câmera simulada**: `mediamtx` + `ffmpeg` servem um stream sintético que o
  app enxerga como câmera (usar sempre conteúdo simulado, nunca vídeo real):

  ```bash
  printf 'paths:\n  onvif1:\n' > mm.yml   # config mínima do mediamtx
  mediamtx mm.yml            # porta 8554
  ffmpeg -re -stream_loop -1 -f lavfi -i "testsrc2=size=640x360:rate=25" \
    -c:v libx264 -profile:v baseline -tune zerolatency -g 25 \
    -vf "drawtext=text='DEMO':fontsize=60:fontcolor=white:x=(w-tw)/2:y=h/2-th/2" \
    -an -f rtsp rtsp://127.0.0.1:8554/onvif1
  ```

  No app: digitar `192.168.240.1:8554` no campo IP (o app monta
  `rtsp://<ip>:<porta>/onvif1`; sem DNS no container, sempre por IP).
- **Limitações**: DNS dentro do Android 13 não funciona (resolver via binder não
  aceita config manual; ndc não existe mais) — tudo por IP. `screencap` sai do
  container via `base64` (`waydroid shell -- base64 /sdcard/... | base64 -d`).
- **Screenshots de loja**: skill `app-store-screenshots` (ParthJadhav, 8k★) já
  clonada em `~/.commandcode/skills/` — scaffalda editor Next.js, gera decks
  Android (1080×1920) e feature graphic (1024×500). Pendente: rodar o scaffold,
  capturar telas do app no Waydroid, exportar e atualizar
  `site/assets/shots/promo-*.png` + `fastlane/.../phoneScreenshots/`.

## TODO

1. 🪟 **Versão Windows** — instalador (`.exe`/NSIS) + portátil (`.zip`), x64 e
   ARM64. O código do desktop já roda em Windows com PyAV
   (`desktop/yoofree/player_av.py`); falta empacotar e publicar — o workflow
   `desktop-windows.yml` existe mas está desativado (só roda manualmente), e as
   releases devem entrar como `desktop-v<versão>` junto do Linux.
2. 🍎 **Versão iOS** — app nativo (Swift + AVFoundation). O que falta é portar o
   cliente RTSP mínimo e o muxer MP4 para Swift; a App Store também exige conta
   paga de desenvolvedor para distribuir. Alternativa de curto prazo: exibir a
   câmera em apps de terceiros que aceitem RTSP, o que hoje não funciona por causa
   do `DESCRIBE 400` (veja a explicação do cliente RTSP próprio abaixo).
3. 🔍 **Validar o campo de IP** — checar `host[:porta]` na entrada (regex) antes de
   tentar conectar. Hoje um texto malformado cai direto no ciclo de reconexão com
   erro genérico: no teste da 1.0.20 no emulador Docker, um campo com dois
   endereços concatenados gerou 5 tentativas falhas em vez de um aviso imediato.
4. 🎬 **Gravação começando no primeiro IDR** — segurar o início do MP4 até o próximo
   keyframe e descartar os frames pré-IDR. Ao gravar no meio de um GOP, os
   primeiros segundos saem com artifacts de concealment até o próximo IDR (um a
   cada ~5s no firmware testado) — na gravação de 18s do teste da 1.0.20, o trecho
   antes do primeiro IDR decodificou com referências faltando (55 frames perdidos
   de 182).
5. 📋 **Release 1.0.21 do app** — sair com o botão do relatório corrigido (commit
   `e609df3`): URL até 4 KB mantém o preenchimento automático da issue; maior que
   isso o relatório vai pela área de transferência com a página limpa aberta e um
   toast avisando para colar (issue #42 — sessões longas quebravam o botão com
   "URL mais extensa do que o permitido", e eram justamente os casos que mais
   precisavam de diagnóstico).
6. 🔀 **Codec sem veredito no probe** — quando o `CodecProbe` não fecha o veredito
   em 48 pacotes, o app assume HEVC às cegas (`RtspClient.kt:1000`); se a câmera
   manda H.264 nessa condição, a tela fica preta com áudio tocando. O aviso
   `codec indeterminado; assumindo HEVC` já apareceu em log real da 1.0.20 (issue
   #30), e a issue #43 (Yoosee fw 33.0.25, modo NVR/RTSP — áudio sem vídeo) tem
   esse caminho como hipótese principal. Melhorar: usar o `rtpmap` do SDP quando
   houver e reverter o palpite se o decoder não produzir quadro; antes disso,
   obter o log real pelo botão corrigido da 1.0.21.
7. 🕹️ **Instrumentação de PTZ/zoom por toque** — registrar por ação: controle
   (`LEFT`/`RIGHT`/`UP`/`DOWN`/`ZOOM_IN`/`ZOOM_OUT`), evento de toque
   (`ACTION_DOWN`/`UP`/`CANCEL`), duração, CSeq, timestamp de envio/resposta e
   `STOP` explícito (issue #31). O envio em si funciona na 1.0.20 (o zoom segurado
   manda `ZOOM_IN`/`ZOOM_OUT`/`ZOOM_STOP` pelo mesmo caminho do direcional), mas
   sem esse log não dá pra separar falha de UI, comunicação ou execução física na
   câmera.
8. 🔋 **Sessão que sobrevive ao Doze** — os relatórios da 1.0.20 (#30, #32, #33)
   mostram quedas em cascata típicas do Android cortando o Wi‑Fi em segundo plano
   (`Software caused connection abort`, madrugada adentro). O watchdog reconecta
   como projetado; vale atacar a causa pedindo isenção de economia de bateria
   (`REQUEST_IGNORE_BATTERY_OPTIMIZATIONS`) quando o usuário mantém uma sessão ao
   vivo/gravação de longa duração.

## No futuro (implementações e sugestões)

Ideias que estão no radar, em ordem de prioridade — sugestões novas são bem-vindas
nas [issues](../../issues):

- 🏃 **Eventos de movimento via RTSP/ONVIF**: receber os eventos de movimento que
  a própria câmera reporta (no firmware testado o serviço de Events da ONVIF é
  anunciado mas não responde; precisa de captura em hardware pra confirmar)
- 🕹️ **PTZ à prova de câmera**: mover o controle PTZ do canal RTSP para o
  protocolo nativo das câmeras dessa linha (DVRIP/XMeye, porta 34567 — o mesmo
  caminho que os apps oficiais usam), com fallback pro meio atual. Já temos o
  estudo pronto em [docs/research/RESEARCH-PTZ.md](docs/research/RESEARCH-PTZ.md)
- 🌐 **Acessar fora do Wi‑Fi local**: **estudo concluído** — por enquanto a rota
  confiável é VPN (veja [docs/research/RESEARCH-REMOTE-ACCESS.md](docs/research/RESEARCH-REMOTE-ACCESS.md);
  P2P do fabricante é token-gated e não dá pra reimplementar). Túnel embutido no
  app é a evolução possível a médio prazo
- 🎛️ **Direções PTZ normalizadas**: inverter esquerda/direita e cima/baixo
  automaticamente quando a câmera está montada de cabeça pra baixo (como o app
  oficial faz)
- ⏯️ **Gravações do cartão SD pela rede local**: ler os clipes gravados no
  cartão da câmera pelo protocolo nativo (DVRIP/XMeye, porta 34567 — a mesma
  sessão do estudo de PTZ). A nuvem do fabricante fica de fora por princípio
- 📷 **Suporte a mais câmeras**: iCSee/XMEye (afinal, é o mesmo protocolo nativo),
  Novus/Dahua/Intelbras (SDK dahua) e afins — o RTSP de vídeo já é o mesmo caminho
- 🔢 **Múltiplas câmeras** no mesmo app, com lista/grid
- 🗑️ (provavelmente **não** vai): câmeras Tuya — o PTZ delas só funciona pela
  nuvem da Tuya, que é oposta ao jeito "sem nuvem" do YooFree

## Apoiar o projeto

O YooFree é 100% gratuito, sem anúncio e open source. Se ele te economizou um
app antigo cheio de ad (ou umas semanas de dor de cabeça), tomo um café: ☕

### Pix

<p align="center">
  <img src="assets/pix-qrcode.png" width="220" alt="QR Code Pix">
</p>

- **Chave Pix (aleatória):** `8eb4ec02-4a67-42b1-b3dc-6243efcd426a`
- **Valor:** o que você escolher (QR também aceita valor livre no app do banco)
- Ou copie o código Pix:

```
00020126360014br.gov.bcb.pix01228eb4ec02-4a67-42b1-b3dc-6243efcd426a5204000053039865802BR5922YooFree62070503***6304
```

### Ko-fi

Pelo Ko-fi dá pra apoiar com cartão ou PayPal, com valor livre:
**https://ko-fi.com/wenningtondaquino**

## Segurança

- O app é **somente leitura** sobre a câmera (vídeo + PTZ). Não altera firmware.
- A câmera é acessada apenas na **rede local**.
- A única requisição para fora é o botão *Configurações → Verificar atualização*:
  ele consulta `api.github.com` **só quando você toca** e não envia nenhum dado
  além do endereço IP da sua conexão (como qualquer acesso a site).
- Recomendado: bloqueie o acesso da câmera à internet no roteador — ela tenta
  falar com servidores na nuvem que não são necessários pra nada aqui.
- Use apenas em câmeras **suas**.

**Verificação do APK:** a última versão checada publicamente foi a 1.0.16 —
**0 de 67** mecanismos no VirusTotal, SHA-256:
`dc0d863e2f88fdf7470e6d956356f8de00d6a6839c5d248689a212a05391a54b`. A 1.0.19
sai do mesmo workflow, a partir deste repositório — SHA-256:
`90fc0646a931fa6b1de2e4bfefc09a54e6a4af5b3b01a3e9e76db3d041e0f141`.
Confira o arquivo baixado com `sha256sum YooFree.apk`.

<a href="https://www.virustotal.com/gui/file/dc0d863e2f88fdf7470e6d956356f8de00d6a6839c5d248689a212a05391a54b"><img src="assets/virustotal-1.0.16.jpg" width="320" alt="VirusTotal: 0 de 67 detecções"></a>

[Ver o relatório completo no VirusTotal](https://www.virustotal.com/gui/file/dc0d863e2f88fdf7470e6d956356f8de00d6a6839c5d248689a212a05391a54b)

## Licença

**GPL-3.0-or-later** — veja [LICENSE](LICENSE). Livre pra usar, estudar e
modificar; derivados continuam abertos.

Documentos oficiais no site:

- Licença: https://yoofree.qd.je/licenca.html
- Política de privacidade: https://yoofree.qd.je/privacidade.html

## Contato

- E-mail: **wenningtondiasx25@gmail.com**
- Bugs e sugestões: [issues](../../issues)
