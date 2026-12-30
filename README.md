# YooFree

Cliente **aberto e sem anúncios** para câmeras **Yoosee / GW (Gwell)**, **O‑KAM / VeePai (QC12)** e câmeras com **RTSP/ONVIF**, para **Android 7+**, **Windows** (x64 e ARM64), **Linux** (x86_64) e **macOS** (Apple Silicon e Intel).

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
[![OpenAPK](https://img.shields.io/badge/OpenAPK-dispon%C3%ADvel-2ea44f)](https://www.openapk.net/yoofree/br.yoofree.app/)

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
  - [macOS](#macos)
  - [Windows](#windows)
- [Uso](#uso)
  - [Controles](#controles)
  - [Onde ficam as gravações](#onde-ficam-as-gravações)
  - [Descobrir o IP da câmera](#descobrir-o-ip-da-câmera)
  - [Câmeras VPN e verificação](#câmeras-vpn-e-verificação)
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
| **Android** 7+ | `YooFree-1.3.1.apk` (assinado) | [APK direto](../../releases/download/android-latest/YooFree.apk) · [F-Droid](https://f-droid.org/packages/br.yoofree.app/) · [OpenAPK](https://www.openapk.net/yoofree/br.yoofree.app/) · [Zapstore](https://zapstore.dev/apps/br.yoofree.app) · [Komi Store](https://github-store.org/app?repo=Wennington123/YooFree) · [RepoStore](https://repostore.in/) |
| **Linux** x86_64 | `YooFree-x86_64.AppImage` 0.3.3 (sem root) | [AppImage direto](../../releases/download/desktop-latest/YooFree-x86_64.AppImage) · [tar.gz + install.sh](../../releases/download/desktop-latest/yoofree-desktop.tar.gz) |
| **macOS** Apple Silicon | `YooFree-arm64.dmg` 0.3.3 (M1/M2/M3/M4) | [DMG direto](../../releases/download/desktop-latest/YooFree-arm64.dmg) · [.zip](../../releases/download/desktop-latest/YooFree-arm64.zip) |
| **macOS** Intel | `YooFree-x86_64.dmg` 0.3.3 | [DMG direto](../../releases/download/desktop-latest/YooFree-x86_64.dmg) · [.zip](../../releases/download/desktop-latest/YooFree-x86_64.zip) |
| **Windows** x64 | `YooFree-Setup-x64.exe` 0.3.3 (Intel/AMD) | [Instalador](../../releases/download/desktop-latest/YooFree-Setup-x64.exe) · [portátil .zip](../../releases/download/desktop-latest/YooFree-windows-x64.zip) |
| **Windows** ARM64 | `YooFree-Setup-arm64.exe` 0.3.3 (Snapdragon, Galaxy Book Go, Surface ARM) | [Instalador](../../releases/download/desktop-latest/YooFree-Setup-arm64.exe) · [portátil .zip](../../releases/download/desktop-latest/YooFree-windows-arm64.zip) |
| **iOS** 15+ | `YooFree-unsigned.ipa` 0.1.0 (beta, sem assinatura) | [IPA direto](../../releases/download/ios-latest/YooFree-unsigned.ipa) · [fonte SideStore/Feather/AltStore](https://yoofree.qd.je/ios/apps.json) · [como instalar](https://yoofree.qd.je/ios.html) |

As versões são publicadas separadas por plataforma: tags `v1.x` (Android) e
`desktop-v0.x` (Linux, macOS e Windows). No momento Linux, macOS e Windows
estão na 0.3.3; os links acima apontam para os aliases
`android-latest` e `desktop-latest`, que são atualizados a cada release — a
versão exata fica na página da release.

> **Já funcionam sem aprovação:** [F-Droid](https://f-droid.org/packages/br.yoofree.app/)
> (publicado), [OpenAPK](https://www.openapk.net/yoofree/br.yoofree.app/),
> [Obtainium](https://github.com/ImranR98/Obtainium)
> (toque [aqui](obtainium://app/%7B%22id%22%3A%22br.yoofree.app%22%2C%22url%22%3A%22https%3A%2F%2Fgithub.com%2FWennington123%2FYooFree%22%2C%22author%22%3A%22Wennington123%22%2C%22name%22%3A%22YooFree%22%7D)
> no celular com o app instalado), **Komi Store** (o link acima abre o app
> direto na página do YooFree) e **RepoStore** — ambos
> indexam releases do GitHub; no RepoStore basta buscar `YooFree`.
> **IzzyOnDroid** segue em revisão — o link entra aqui assim que aprovar.

Todas as versões têm o mesmo núcleo (vídeo, PTZ, zoom, girar e gravação local):

- 📹 **Vídeo ao vivo** HEVC/H.265 ou H.264/AVC, até 1080p, direto da câmera
- 📡 **RTSP com SDP antes do SETUP (Android)**: lê `DESCRIBE`/`sprop-parameter-sets` para pegar SPS/PPS mesmo em câmeras que só mandam o CSD no SDP; o `SETUP` vai sem reaproveitar o `Authorization` do `DESCRIBE`
- 🔁 **Reconexão automática**: se a conexão cair, o app tenta de novo sozinho
  (2s a 10s de espera, até 5 tentativas) sem você tocar em nada
- 🕹️ **PTZ**: mover a câmera (cima / baixo / esquerda / direita) — toque dá um passo, **segurar move continuamente** e soltar para; no Android, ONVIF `ContinuousMove` com ponto decimal, WS-Security, leitura de SOAP Fault, timeout de 1 s e fallback RTSP
- 🔍 **Zoom**: `−` / `+` segurado manda o **zoom da câmera** (ótico/digital do firmware); pinça de dois dedos é o zoom digital de 1x a 5x da tela (toque duplo volta pro 1x)
- 🖼️ **Enquadramento sem corte (Android)**: o vídeo usa as dimensões reais do decoder; em retrato a cena 16:9 aparece inteira com barras pretas, e `1,0x` é a cena completa
- 🔊 **Som da câmera**: áudio G.711 (A-law/µ-law); no Android a taxa vem do SDP (`PCMA/8000` ou `PCMA/16000`) e a inferência por timestamp fica só de fallback
- 🎥 **Gravação local** em MP4 (sem re-encode, sem nuvem; no Android começa no primeiro IDR)
- 🔄 **Girar** a imagem em 90° (útil se a câmera estiver "de cabeça pra baixo")
- 🧲 **Grade 2×2 (TV box)**: até 4 câmeras ao mesmo tempo, endereço salvo com reconexão automática e mute persistido
- 🗂️ **Câmeras VPN (Android, tela única)**: até 24 endereços guardados; o botão **Câmeras VPN (N)** fica sempre visível na tela de conexão e lista as salvas, com **Verificar** para checar o alcance de cada uma (Online/Offline), inclusive por VPN/Tailscale
- 💡 **Tela sempre ativa** enquanto assiste — não apaga por inatividade durante a transmissão
- 🌐 **Português e inglês**: o inglês é o padrão (fallback) e o português (Brasil) entra automaticamente quando o sistema está em português — escolha também por app em *Configurações do Android → Apps → YooFree → Idioma*
- 🎛️ **Configurações (Android, em tela cheia)**: tema, inverter PTZ, protocolo PTZ (Automático/RTSP/ONVIF), aviso de release opt-in, diagnóstico/exportar relatório, otimização de bateria, glossário e apoio ao projeto
- 🎨 **Interface Material 3**: tema claro/escuro, cores tonais, ícones do sistema e transições suaves; o vídeo ocupa a tela toda no modo paisagem (barras do sistema escondidas)

O Android ainda tem **modo paisagem** com HUD que **some sozinho** e volta com
um toque na tela, **zoom por gesto** de dois dedos, **som** da câmera, **busca
automática** da câmera na rede (portas 554, 10554 e 10555), **URL RTSP completa**
(`rtsp://usuário:senha@host:porta/caminho`), **diagnóstico v2** que sobrevive ao
app ser fechado e **dica de economia de bateria** após quedas repetidas. O
desktop (Linux, macOS e Windows 0.3.3) tem grade multi‑câmera,
XMEye/iCSee (DVRIP), PTZ com fallback ONVIF→RTSP, zoom (1x–5x), girar, gravar
H.264/H.265 a partir do IDR, código decidido pelo SDP/probe, senha
Digest/Basic, keepalive de 10s, busca nas portas 554/10554/10555 e caminhos
O‑KAM/VeePai/QC12; lá o IP é digitado e o áudio ao vivo está disponível para câmeras XMEye/iCSee (DVRIP).

## Pré-requisitos

| | Requisito |
|---|---|
| **Android** | Android 7.0 (API 24) ou superior — o app compila com `compileSdk 34` / `targetSdk 34` |
| **Linux** | x86_64, glibc 2.35 ou superior (Ubuntu 22.04+, Debian 12+, Fedora 36+, Arch, openSUSE e derivadas). O AppImage já traz Python, PySide6 e FFmpeg |
| **macOS** | 12 (Monterey) ou superior, Apple Silicon ou Intel. O `.dmg` já traz Python, PySide6 e FFmpeg |
| **Windows** | Windows 10 ou 11, **x64** (Intel/AMD) ou **ARM64** (Snapdragon, Galaxy Book Go, Surface ARM; ARM64 exige Windows 11 ARM). O instalador e o `.zip` portátil já trazem Python, PySide6 e FFmpeg |
| **Rede** | Celular/computador no **mesmo Wi‑Fi** da câmera |
| **Câmera** | Yoosee / GW (Gwell) em `IP:554`, O‑KAM/VeePai/QC12 em `IP:10554`/`10555` (`tcp/av0_0`, `av0_1`) ou qualquer câmera com URL RTSP (`rtsp://usuário:senha@host:porta/caminho`). Senha só se o firmware exigir (HTTP Digest/Basic, usuário `admin`) |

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
   **IP da câmera**, ex.: `192.168.1.2`) e toque em **Conectar**. A câmera fica
   salva em **Câmeras VPN**; use **Verificar** para checar o alcance (funciona
   também por VPN, fora da rede local).

> **Atualizando de uma versão anterior à 0.7?** Desinstale a antiga antes: a 0.7
> em diante é assinada com chave de release, e o Android não deixa instalar por
> cima de uma build com assinatura diferente.
>
> Da 0.7 em diante (inclusive todas as 1.0.x e 1.1.x) a atualização vai por cima,
> sem perder configurações — a chave de assinatura é a mesma.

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
- **0.3.3**: áudio ao vivo das câmeras XMEye/iCSee (DVRIP, G.711 A-law, botão de som ou tecla `M`), numpy incluído no AppImage e no macOS (corrige `No module named 'numpy'`), NALs H.264 colados separados nos start codes (corrige tela preta com H.264)
- **0.3.2**: grade multi‑câmera, XMEye/iCSee, O‑KAM/VeePai/QC12 (portas
  10554/10555), codec decidido pelo SDP/probe (H.264 ou H.265), gravação
  H.264/H.265 a partir do primeiro IDR, PTZ ONVIF com fallback RTSP, senha
  Digest/Basic e CSD in-band reanexado no keyframe (corrige a tela preta no
  Linux com o RTSP conectado)
- O keepalive RTSP vai a cada 10s e a conexão reconecta sozinha (com espera
  crescente até 30s) se cair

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
— é por aí que ele fala com a câmera (`IP:554` ou a porta/URL da sua câmera).
Sem essa permissão o vídeo não chega.

Pela linha de comando (já conectando):

```bash
open -a YooFree --args --host 192.168.1.2
```

> A assinatura é ad-hoc (sem conta de desenvolvedor): o binário sai do mesmo
> workflow deste repositório, então dá para conferir o SHA-256 na release.

### Windows

Escolha a arquitetura em **Configurações → Sistema → Sobre → Tipo de sistema**:

| Arquitetura | Instalador | Portátil |
|---|---|---|
| **x64** (Intel/AMD) | [`YooFree-Setup-x64.exe`](../../releases/download/desktop-latest/YooFree-Setup-x64.exe) | [`YooFree-windows-x64.zip`](../../releases/download/desktop-latest/YooFree-windows-x64.zip) |
| **ARM64** (Snapdragon, Galaxy Book Go, Surface ARM) | [`YooFree-Setup-arm64.exe`](../../releases/download/desktop-latest/YooFree-Setup-arm64.exe) | [`YooFree-windows-arm64.zip`](../../releases/download/desktop-latest/YooFree-windows-arm64.zip) |

- **Instalador**: cria atalho no Menu Iniciar (e opcionalmente na Área de
  Trabalho), com ícone próprio, e desinstala pelo Painel de Controle. Não exige
  administrador.
- **Portátil**: descompacte e rode `YooFree.exe` — não instala nada nem mexe no
  registro.
- Roda no **Windows 10/11** (ARM64 no Windows 11 ARM). O PyInstaller não faz
  cross-compile: cada arquitetura é gerada no runner nativo correspondente em
  `.github/workflows/desktop-windows.yml` (PyAV/FFmpeg empacotado, sem depender
  de codecs instalados).
- O `.exe` não tem assinatura de código paga: o SmartScreen pode avisar na
  primeira execução — **Mais informações → Executar assim mesmo**.
- Grava em `%USERPROFILE%\Videos\YooFree\`.

## Uso

### Controles

| Ação | Como |
|---|---|
| **PTZ** | Setas na dock: toque = um passo, segurar = mover contínuo, soltar = parar (inverta o sentido em *Configurações → inverter PTZ*; escolha Automático/RTSP/ONVIF em *Protocolo PTZ*) |
| **Zoom** | Segurar `−` / `+` = zoom da câmera; toque = passo do zoom digital — pinça de dois dedos também, toque duplo alterna 1x ↔ 2x |
| **Mover o enquadramento** | Arraste com dois dedos depois do zoom |
| **Girar** | Botão de girar (90° por toque) |
| **Gravar** | Botão de gravar — para salvar, toque de novo |
| **Som** | Botão de volume (Android); no computador, só câmeras XMEye/iCSee: toca a câmera ampliada, e o botão de som (ou `M`) silencia ou ouve a selecionada na grade |
| **Tela cheia** | Deite o celular: o vídeo ocupa a tela toda e o HUD (controles) **some em 5 segundos** — um toque mostra ou esconde |
| **Tema e idioma** | *Configurações* (engrenagem) → tema; idioma por app em *Configurações do Android → Apps → YooFree → Idioma* |

### Onde ficam as gravações

`Android/data/br.yoofree.app/files/YooFree/` no celular. O arquivo é um MP4
H.265 ou H.264 escrito direto do stream — sem re-encode, então a qualidade é a
mesma da câmera e a gravação não gasta CPU.

### Descobrir o IP da câmera

O jeito mais fácil: **toque em `Buscar`** no app — ele varre o seu Wi‑Fi nas
portas 554, 10554 e 10555 e lista as câmeras encontradas.

Se preferir na mão:

1. Configure a câmera normalmente no app oficial da Yoosee.
2. Veja os dispositivos conectados no seu roteador — a câmera aparece com um IP
   tipo `192.168.1.2`.
3. Ou, no app oficial: **Configurações da câmera → Informações da rede**.

> Dica: fixe o IP no roteador (reserva DHCP) pra ele não mudar depois.

### Câmeras VPN e verificação

Na tela única do Android, cada câmera conectada entra na lista **Câmeras VPN**
(até 24 endereços, com a senha opcional). O botão **Câmeras VPN (N)** fica
sempre visível na tela de conexão, inclusive com a câmera conectada:

- **Verificar** testa todas as salvas em paralelo com um `OPTIONS` RTSP
  (timeout de 3 s para conectar + 1,5 s para ler) e marca cada uma como
  **Online**, **Offline**, **Verificando…** ou **Não verificada**; a checagem
  roda de novo ao abrir a tela desconectada.
- **Toque** numa câmera salva para preencher IP e senha; o **X** remove da lista.
- Ao conectar, a câmera atual é salva/atualizada automaticamente (quem já tinha
  um endereço antigo ganha essa câmera na lista ao atualizar).

O teste usa o socket normal do aparelho, então funciona na rede local **e por
VPN** (ex.: Tailscale com rota para a câmera) — é o jeito de conferir se a
câmera está acessível fora de casa. A busca automática (`Buscar`) continua
varrendo só a `/24` local: por VPN, digite o IP (`192.168.1.2`) ou use uma
câmera salva em **Câmeras VPN**.

### Correções 1.3.1 (câmeras com SPS/PPS só no SDP)

- **SDP antes do SETUP**: o app faz `DESCRIBE` em uma conexão própria para
  colher `sprop-parameter-sets` (SPS/PPS/VPS) e usa esse CSD no decoder; o
  `SETUP` vai em conexão nova, sem reaproveitar o `Authorization` do
  `DESCRIBE` (firmwares que recusam `SETUP` autenticado). Se o `DESCRIBE`
  falhar, o caminho direto antigo continua valendo.
- **Decoder estável**: SPS equivalente (mesmos parâmetros, bytes de padding
  diferentes) e PPS in-band isolado não reconfiguram mais o `MediaCodec` a
  cada IDR; o watchdog de 8 s não reinicia a cada CSD e cai para o decoder de
  software quando não sai quadro.
- **PTZ ONVIF**: velocidade sempre com ponto decimal (`Locale.US`, mesmo em
  pt-BR), `Timeout PT1S` no `ContinuousMove`, WS-Security `UsernameToken` com
  fallback sem o header, e leitura/log de `SOAP Fault` (tratado como falha,
  sem vazar senha).
- **Letterbox com dimensões reais**: o quadro 16:9 usa a largura/altura que o
  decoder informa; em retrato a cena inteira aparece com barras pretas, sem
  corte lateral, e `1,0x` é a cena completa. Ao girar, a caixa continua 16:9
  e o quadro encolhe para caber dentro dela.
- **Áudio**: a taxa do `rtpmap` do SDP (ex.: `PCMA/16000`) tem prioridade
  sobre a inferência por timestamp RTP.

## Perguntas frequentes

**Preciso da senha da câmera?**
Normalmente não. O YooFree lê o SDP (`DESCRIBE`) antes do SETUP para pegar
SPS/PPS quando a câmera só os envia por lá; se o `DESCRIBE` não estiver
disponível, tenta o SETUP direto. Algumas firmwares exigem autenticação no
SETUP ou no DESCRIBE — nessas, informe a senha no app (HTTP Digest ou Basic,
usuário padrão `admin`). Também dá para digitar a URL
completa: `rtsp://usuário:senha@IP:porta/caminho`. Se aparecer "a câmera fechou
a conexão", tente preencher o campo de senha (Android e desktop).

**Minha câmera O‑KAM / VeePai / QC12 conecta mas não mostra imagem. O que fazer?**
Essa linha usa portas e caminhos próprios. No app oficial da câmera, ative a
opção de **senha em texto puro** (*Plaintext password*) e defina uma senha. No
YooFree, digite `IP:10554` com a senha (o app testa `tcp/av0_0` e os demais
presets) ou a URL completa — por exemplo,
`rtsp://admin:senha@192.168.1.50:10554/tcp/av0_0` (principal),
`.../tcp/av0_1` (substream) ou `IP:10555/tcp/av0_0` (segunda lente). Se o
stream principal for pesado, tente o substream. Câmeras a bateria podem dormir
e não entregar RTSP até acordar; vale testar a URL antes no VLC.

**O app pede permissão de notificação? Para quê?**
Só se você **ligar** o aviso de release em *Configurações*. Ele fica desligado
por padrão; ao ligar no Android 13+ o sistema pede `POST_NOTIFICATIONS`. A
verificação é diária via `JobScheduler` e só abre o APK no navegador — o app
não instala nada sozinho. Sem o aviso ligado, nenhuma verificação em segundo
plano acontece. O app não pede localização, microfone nem armazenamento.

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
Não. A conexão é direta com a câmera (RTSP/ONVIF), na sua rede local. A única
consulta externa é a verificação de atualização descrita em *Segurança*.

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
Com VPN (ou um túnel/port-forward), digite o IP como `ip:porta` no app (ex.:
`192.168.1.2`) e, se o RTSP exigir senha, informe no campo de senha. A câmera
fica salva em **Câmeras VPN**; o botão **Verificar** testa o alcance das
salvas também por VPN (a busca automática `Buscar` só enxerga a rede local).

**Por que um cliente RTSP próprio?**
Porque essas câmeras **não falam RTSP padrão**: o `DESCRIBE` responde
`400 Bad Request` quando o cliente manda autenticação, então players prontos
(VLC, ffmpeg, ExoPlayer, GStreamer) não conseguem ler o SDP. O YooFree faz o
mínimo que a câmera aceita (`SETUP` + `PLAY`; PTZ por `SET_PARAMETER` e, quando
o firmware ignora o 200 OK, ONVIF `ContinuousMove`) e depacketiza HEVC e H.264
na mão. Para outras câmeras, aceita URL RTSP completa e caminhos O‑KAM/VeePai.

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
GitHub já preenchida — você só confere e envia. Quando não há nenhuma sessão
registrada, ele avisa antes de abrir a issue; o relatório também pode ser salvo
em arquivo pelo seletor do sistema (`last_report.txt`).

O que ele registra (diagnóstico v2):

- conexão, endereço/porta/caminho usados (senha redigida), modo PTZ, quedas e reconexões
- SDP: trilhas, `rtpmap`, `fmtp`, payload types de vídeo/áudio, codec e se o CSD veio do SDP ou do fluxo
- origem da decisão do codec (SDP, probe ou palpite), reversões e primeiro pacote/access unit/quadro
- decoder: mime, codec escolhido, hardware/software, tentativas, erros e watchdog
- tela ligada/desligada, Doze, otimização de bateria, Wi‑Fi (RSSI/link) e primeiro quadro
- resultado do SETUP/DESCRIBE e respostas de PTZ/ONVIF por toque (duração, CSeq/HTTP, STOP)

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

**Desktop (Linux, macOS e Windows)** — Python 3.9+:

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

No **Windows** o build também roda só no CI (`.github/workflows/desktop-windows.yml`),
em `windows-latest` (x64) e `windows-11-arm` (ARM64): PyInstaller gera
`YooFree.exe`, um smoke test (`--selftest`) confere Qt + FFmpeg empacotados, o
`.zip` portátil é montado e o Inno Setup gera o instalador.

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
- `SdpParserTest` — `rtpmap`, taxa de áudio (`PCMA/16000`), `sprop-parameter-sets`, codec e payload types do SDP
- `CsdTest` — SPS equivalente com padding, mudança real de perfil/nível e PPS normalizado
- `OnvifXmlTest` — XML PTZ com ponto decimal em pt-BR, `Timeout PT1S`, WS-Security e leitura de SOAP Fault
- `NetAddressTest` — validação de `IP`, `IP:porta` e URL RTSP completa

```bash
./gradlew testDebugUnitTest
```

O CI roda isso antes de gerar o APK. Não há testes instrumentados no momento.

### Publicando uma release

Android e desktop versionam separado; cada workflow atualiza seu alias rolling
(`android-latest` / `desktop-latest`), então os links de download do README e do
site nunca mudam.

```bash
# Android: bump app/build.gradle.kts (versionCode/versionName) + fastlane changelog,
# depois:
gh workflow run build.yml -f release_tag=v1.3.1

# Desktop Linux: bump desktop/yoofree/__init__.py antes, tag desktop-v0.3.3
# (hoje o workflow desktop-linux é manual-only, para focar Android/macOS/Windows)
gh workflow run desktop-linux.yml -f release_tag=desktop-v0.3.3

# Desktop macOS: publica arm64 (.dmg/.zip) e x86_64 na mesma tag
gh workflow run desktop-macos.yml -f release_tag=desktop-v0.3.3

# Desktop Windows: publica instalador (.exe) e portatil (.zip) x64 e arm64
gh workflow run desktop-windows.yml -f release_tag=desktop-v0.3.3
```

O F-Droid pega a versão nova sozinho: o metadata em `fdroiddata` usa
`AutoUpdateMode: Version` + `UpdateCheckMode: Tags`, então um dia depois da tag
o bot do F-Droid abre o commit com o `versionCode` novo.

### Estrutura do repositório

```
app/          app Android (Kotlin + Compose)
  .../diag/       log de eventos e montagem do relatório de falhas
  .../media/      decoder HEVC/H.264, áudio G.711, muxer MP4
  .../net/        LanScanner, NetAddress, OnvifPtz, UpdateChecker/Scheduler/JobService
  .../rtsp/       cliente RTSP, SdpParser, depacketizers HEVC/H.264, CodecProbe
  .../ui/         tema e telas (Compose)
  src/test/       testes unitários de JVM
desktop/      app desktop (Python + PySide6)
  yoofree/        cliente RTSP, depacketizer HEVC, muxer MP4, UI
  packaging/      install.sh, uninstall.sh, build do AppImage/tar.gz, .dmg/.app e instalador Windows (.iss)
assets/       ícone (SVG) + QR do Pix
site/         página oficial (GitHub Pages)
docs/         pesquisa de protocolo (engenharia reversa dos apps oficiais)
fastlane/     metadata de loja (changelogs por versão, em en-US e pt-BR)
scripts/      toolchain Android local
.github/      workflows (APK assinado, desktop Linux/macOS/Windows e Pages)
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

1. ✅ **Windows 0.3.2** — instalador (`.exe`/Inno Setup) + portátil (`.zip`), x64
   e ARM64 (Snapdragon, Galaxy Book Go, Surface ARM), publicados no GitHub
   Actions (`desktop-windows.yml`) com smoke test de Qt + FFmpeg.
2. 🧪 **Versão iOS (beta de testes)** — app nativo em Swift/SwiftUI (cliente RTSP
   próprio, decoder por `VideoToolbox`/`AVSampleBufferDisplayLayer`, áudio G.711,
   PTZ RTSP/ONVIF, zoom, rotação, gravação MP4 e diagnóstico). O CI
   (`ios.yml`) publica o IPA **unsigned**; falta validar em iPhone real e
   aparelhos variados. Instale com SideStore, Feather ou Impactor, ou rode no
   LiveContainer — veja [ios/README.md](ios/README.md).
3. 🔜 **Multi‑câmera e gravação em segundo plano** — engine de sessões no escopo
   da Application, grade 1/2/4 câmeras e foreground service para gravar com a
   tela desligada (1.2.0).
4. ✅ **Feito na 1.1.0** — validação de IP/URL RTSP (incluindo
   `rtsp://usuário:senha@host:porta/caminho`), gravação a partir do primeiro IDR,
   codec pelo SDP/rtpmap + reversão de palpite, diagnóstico v2 (tela/Doze/Wi‑Fi,
   primeiro access unit/quadro, exportar relatório), instrumentação de PTZ/zoom,
   PTZ ONVIF com fallback RTSP, presets e scanner O‑KAM/VeePai/QC12
   (554/10554/10555, `av0_0`/`av0_1`), dica de otimização de bateria, Configurações
   em tela cheia e aviso de release opt-in via JobScheduler.
5. 🔜 **Fora do Wi‑Fi e cartão SD** — acesso remoto via VPN/túnel (a tela única
   já salva câmeras e verifica o alcance delas pela VPN), playback do cartão SD
   por DVRIP/XMEye e eventos ONVIF.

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
- 🌐 **Acessar fora do Wi‑Fi local**: **estudo concluído** — a rota confiável é
  VPN (veja [docs/research/RESEARCH-REMOTE-ACCESS.md](docs/research/RESEARCH-REMOTE-ACCESS.md);
  P2P do fabricante é token-gated e não dá pra reimplementar). A tela única já
  salva câmeras e verifica o alcance delas pela VPN; busca automática através do
  túnel e túnel embutido no app ficam para depois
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
- **Android:** o app só acessa `api.github.com` no botão *Configurações → Verificar atualização* ou, se você **ligar** o aviso de release (desligado por padrão), numa verificação diária via JobScheduler. Nenhum dado é enviado além do endereço IP da conexão; o aviso só abre o APK no navegador (mesma assinatura; o F-Droid pode demorar). O relatório de diagnóstico é local e só sai quando você toca em enviar/salvar.
- **Desktop:** o aviso de atualização consulta `api.github.com` no máximo 1×/24 h (pode ser desligado no menu do rodapé) e avisa quando há versão nova. No **macOS** (app instalado, pasta gravável), clicar no aviso e confirmar baixa o `.zip` da release, confere tamanho e SHA-256 (o `digest` que o GitHub publica para o arquivo) e a assinatura do app, e troca o `.app` quando você confirmar o reinício. O hash vem do mesmo GitHub que serve o arquivo: pega corrupção no caminho, não uma release comprometida. Nas demais plataformas o clique só abre a página da release.
- Recomendado: bloqueie o acesso da câmera à internet no roteador — ela tenta
  falar com servidores na nuvem que não são necessários pra nada aqui.
- Use apenas em câmeras **suas**.

**Verificação do APK:** a última versão checada publicamente no VirusTotal foi a
1.0.16 — **0 de 67** mecanismos, SHA-256:
`dc0d863e2f88fdf7470e6d956356f8de00d6a6839c5d248689a212a05391a54b`. As versões
seguintes saem do mesmo workflow, a partir deste repositório:
1.1.0 — `807d4eeeb253d40a47ab8f9e1d3c5c9641fea487c81e714877207824069a22ed`;
1.3.1 — `922a944dfff11f9b9550982437d4e9944130535c842e28287229befdc90bc4a0`.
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
