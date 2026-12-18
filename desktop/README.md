# YooFree — desktop (Linux, macOS e Windows)

Cliente **aberto e sem anúncios** para câmeras **Yoosee / GW (Gwell)**,
**O‑KAM / VeePai (QC12)** e **XMEye / iCSee** no Linux, macOS e Windows 10/11.
Fala direto com a câmera na rede local: **sem nuvem, sem conta, sem IA**.

Feito em **Python + PySide6**. O vídeo é decodificado por:

- **Linux:** GStreamer (`avdec_h265`) — se não tiver, cai pro PyAV
- **AppImage:** PyAV (FFmpeg vai dentro do pacote)
- **macOS:** PyAV (FFmpeg empacotado no wheel)
- **Windows:** PyAV (FFmpeg empacotado no wheel)

---

## Linux — AppImage (recomendado)

Um arquivo, sem root, roda em Ubuntu 22.04+, Debian 12+, Fedora 36+, Arch,
openSUSE e derivadas:

```bash
curl -fLO https://github.com/Wennington123/YooFree/releases/download/desktop-latest/YooFree-x86_64.AppImage
chmod +x YooFree-x86_64.AppImage
./YooFree-x86_64.AppImage                 # abre a janela
./YooFree-x86_64.AppImage --host 192.168.1.2
```

O AppImage já traz Python, PySide6 e FFmpeg — **não depende de GStreamer** da
distro. Se o sistema não tiver FUSE (Ubuntu 22.04+ sem `libfuse2`) ou der erro
de montagem, use `--appimage-extract-and-run`. Para integrar ao menu, instale
o [AppImageLauncher](https://github.com/TheAssassin/AppImageLauncher).

## Linux — install.sh (alternativa)

```bash
curl -fsSL https://raw.githubusercontent.com/Wennington123/YooFree/main/desktop/packaging/install.sh | bash
```

Ou baixando o pacote:

```bash
tar xzf yoofree-desktop.tar.gz
cd desktop
./packaging/install.sh --deps      # --deps instala o que faltar
```

O instalador detecta o gerenciador de pacotes (pacman, apt, dnf, zypper, apk,
xbps, emerge), instala em `~/.local` (sem root para o app), e cria o comando
**`yoofree`** + atalho no menu.

```bash
yoofree                       # abre a janela
yoofree --host 192.168.1.2    # já conecta
yoofree --host 192.168.1.2 --password segredo   # firmware que pede auth
```

Versão atual do Linux: **0.3.2**. O campo **senha** (opcional) também está na
janela; por linha de comando dá pra usar `--password` ou a variável
`YOOFREE_RTSP_PASSWORD`. O keepalive RTSP vai a cada 10s e a conexão reconecta
sozinha (com espera crescente até 30s) se cair, se a câmera estiver fora do ar
ou se o vídeo parar por 10s.

Nessa versão o cliente RTSP segue a paridade com o Android 1.1.0:

- **CSD no fluxo**: VPS/SPS/PPS que chegam em AUs próprios antes do IDR
  são guardados e reanexados no keyframe, como no decoder do Android —
  corrige a tela preta com o RTSP conectado no Linux;
- **H.264 e H.265**: o codec vem do SDP (`rtpmap` + `sprop-parameter-sets`) ou
  dos primeiros pacotes RTP (`CodecProbe`), com reversão automática se o
  palpite não produzir quadro — resolve a tela preta em câmeras que mandam
  AVC no fluxo Yoosee;
- **O‑KAM / VeePai / QC12**: portas 10554/10555 e caminhos `tcp/udp av0_0` e
  `av0_1`; a busca na rede também testa essas portas;
- **SETUP direto + DESCRIBE + varredura de caminhos**: firmwares que fecham a
  conexão em `/onvif1/track1` ou só aceitam `/live/ch0`, `/videoMain` etc.;
- **Digest e Basic**, respeitando a regra de ouro de uma única tentativa de
  senha por conexão;
- **gravação H.264 e H.265** começando no primeiro IDR e retomando no próximo
  keyframe depois de reconectar;
- **PTZ ONVIF** (SOAP em `http://IP:5000/onvif/ptz_service`) com fallback
  automático para o `SET_PARAMETER` RTSP da Yoosee.

**Câmeras XMEye / iCSee** (Xiongmai, porta 34567): escolha **XMEye / iCSee** no
cadastro (câmera nova vem como Yoosee, porta 554; a busca na rede já preenche o
tipo) ou use `--profile dvrip`. O vídeo ao vivo vem pelo mesmo protocolo do app iCSee/VMS
(DVRIP), H.264 ou H.265, com qualidade reduzida (Extra1) na grade e cheia ao
ampliar; PTZ e gravações do cartão SD usam a porta da câmera. Câmera de fábrica sem
senha: marque **Câmera sem senha** no cadastro (o app nunca tenta senha vazia
sozinho). Senha recusada não é reenviada, nem ao reabrir o app.

**RTSP padrão** (`Server: H264DVR`, Digest, porta 554): escolha **RTSP** na
janela ou use `--profile rtsp`. O caminho padrão é
`user=admin&password=&channel=1&stream=0.sdp` (`stream=1` = substream, usado
automaticamente na grade; edite no cadastro da câmera ou com `--path`). Se o
firmware quiser a senha no caminho, use `password={senha}`: o marcador é trocado
pela senha só na hora de conectar. Vídeo H.264 ou H.265 conforme o SDP
(gravação também nos dois codecs) e sem PTZ nesse perfil. Senha errada para na
primeira recusa, sem reconectar (nem ao reabrir o app), para não bloquear a
conta da câmera.

Desinstalar: `bash packaging/uninstall.sh`

## macOS 12+ (Apple Silicon e Intel)

Baixe o `.dmg` da sua arquitetura e arraste o **YooFree** para *Aplicativos*:

| Arquitetura | Arquivo |
|---|---|
| Apple Silicon (M1/M2/M3/M4) | `YooFree-arm64.dmg` |
| Intel | `YooFree-x86_64.dmg` |

Também tem `.zip` (`YooFree-<arch>.zip`) para quem preferir.

O app **não é notarizado** (a notarização exige conta paga da Apple), então o
Gatekeeper avisa na primeira abertura:

1. Tente abrir e feche o aviso.
2. **Ajustes do Sistema → Privacidade e Segurança** → *"YooFree foi bloqueado"*
   → **Abrir Mesmo Assim**.

Ou pelo Terminal:

```bash
xattr -dr com.apple.quarantine /Applications/YooFree.app
open /Applications/YooFree.app
```

Na primeira conexão o macOS pede permissão de **rede local** — sem ela o app não
alcança a câmera. Para já abrir conectando:

```bash
open -a YooFree --args --host 192.168.1.2
```

Os vídeos vão para `~/Movies/YooFree/`.

Para buildar do código (precisa de macOS):

```bash
bash packaging/build-macos.sh        # .app + .dmg + .zip da arquitetura atual
```


## Windows 10 / 11

Escolha pela arquitetura (**Configurações → Sistema → Sobre → Tipo de sistema**):

| Arquitetura | Instalador | Portátil |
|---|---|---|
| x64 (Intel/AMD) | [`YooFree-Setup-x64.exe`](https://github.com/Wennington123/YooFree/releases/download/desktop-latest/YooFree-Setup-x64.exe) | [`YooFree-windows-x64.zip`](https://github.com/Wennington123/YooFree/releases/download/desktop-latest/YooFree-windows-x64.zip) |
| ARM64 (Snapdragon, Galaxy Book Go, Surface ARM) | [`YooFree-Setup-arm64.exe`](https://github.com/Wennington123/YooFree/releases/download/desktop-latest/YooFree-Setup-arm64.exe) | [`YooFree-windows-arm64.zip`](https://github.com/Wennington123/YooFree/releases/download/desktop-latest/YooFree-windows-arm64.zip) |

**Instalador**: cria atalho no Menu Iniciar (e opcionalmente na Área de Trabalho),
com ícone próprio, e desinstala pelo Painel de Controle. Não exige admin.

**Portátil**: descompacte e rode `YooFree.exe` — não instala nada nem mexe no registro.

> O SmartScreen pode avisar na primeira execução (o exe não tem assinatura paga):
> **Mais informações → Executar assim mesmo**.

Os vídeos vão para `%USERPROFILE%\Videos\YooFree\`.

Versão publicada do Windows: **0.3.2**. O build é feito só no GitHub Actions
(`.github/workflows/desktop-windows.yml`): PyInstaller no runner nativo de cada
arquitetura (`windows-latest` para x64 e `windows-11-arm` para ARM64) e Inno
Setup para o instalador. O PyInstaller não faz cross-compile — não dá para
gerar ARM64 a partir de um PC x64.

---

## Dependências (rodando do código)

| Pacote | Para quê |
|---|---|
| Python 3.9+ | runtime |
| **PySide6** | interface |
| **av** (PyAV) | decodificar HEVC no Windows |
| **numpy** | conversão dos frames (usada pelo PyAV) |
| **keyring** | opcional: guardar a senha no cofre do sistema |
| **GStreamer** + `gst-plugins-bad`/`gst-libav` | opcional, no Linux (mais leve) |

```bash
pip install -r requirements.txt
python3 main.py --host 192.168.1.2
```

Se quiser forçar um backend de vídeo:

```bash
YOOFREE_PLAYER=av  python3 main.py    # PyAV / FFmpeg
YOOFREE_PLAYER=gst python3 main.py    # GStreamer
```

---

## Uso

1. Aparelho na **mesma rede Wi‑Fi** da câmera.
2. **Adicionar câmera**: nome, IP, porta, perfil e senha. A lista fica em
   `cameras.json` na pasta de configuração do usuário; a **senha vai só para o
   cofre do sistema** (Keychain, Credential Manager, Secret Service) via
   `keyring`. Sem cofre, a senha vale só até fechar o app.
3. As câmeras salvas conectam sozinhas na **grade**; clique seleciona, duplo
   clique amplia/volta (Esc volta). Os botões abaixo agem na selecionada.
4. **PTZ**: `^ v < >`. **Zoom**: `−` / `+` (1x–5x). **Girar**: rotaciona 90°.
5. **Gravar** salva MP4 em `~/Videos/YooFree/` (Linux),
   `~/Movies/YooFree/` (macOS) ou `%USERPROFILE%\Videos\YooFree\` (Windows).

---

## Por que cliente RTSP próprio?

As câmeras Yoosee **não falam RTSP padrão**: o `DESCRIBE` responde `400` quando
o cliente manda autenticação, então VLC/ffmpeg/GStreamer não conseguem ler o
SDP. O YooFree faz o mínimo que a câmera aceita (`SETUP` + `PLAY`, e
`SET_PARAMETER` para PTZ) e entrega o H.264/H.265 cru pro decodificador.

O muxer MP4 também é próprio (`yoofree/muxer.py`) — mesma lógica usada no Android
(HEVC `hvc1` e H.264 `avc1`), porque o `MediaMuxer` de lá quebra com HEVC.

---

## Estrutura

```
yoofree/
  rtsp.py        cliente RTSP mínimo (SETUP/PLAY + PTZ; SDP/codec, Digest/Basic)
  onvif_ptz.py   PTZ ONVIF (ContinuousMove/Stop) com fallback RTSP
  dvrip.py       sessão DVRIP (XMEye/iCSee, porta 34567): login, keepalive
  dvrip_live.py  vídeo ao vivo pelo DVRIP
  dvrip_ptz.py   PTZ pelo DVRIP
  dvrip_records.py  gravações do cartão SD (listar, reproduzir, baixar)
  discovery.py   busca de câmeras na rede local
  h264.py        depacketizer RTP -> H.264
  cameras.py     câmeras salvas (cameras.json, sem senha)
  vault.py       senhas no cofre do sistema (keyring, opcional)
  hevc.py        depacketizer RTP -> HEVC
  muxer.py       muxer MP4 próprio
  player.py      escolhe o backend + fila de decodificação por câmera
  player_gst.py  backend GStreamer (Linux)
  player_av.py   backend PyAV/FFmpeg (macOS e Windows)
  ui.py          janela PySide6 (grade de câmeras)
  ui_dvrip.py    painéis de PTZ e gravações do SD (DVRIP)
  ui_scan.py     janela da busca na rede
  icons.py       ícones em SVG embutido
tests/           servidores falsos em 127.0.0.1 (python3 -m unittest discover -s tests)
packaging/       install/uninstall, build do tar.gz, AppImage, macOS (.app/.dmg) e Windows
```

## Licença

GPL-3.0-or-later. Partes do DVRIP foram portadas do
[OpenIPC/python-dvr](https://github.com/OpenIPC/python-dvr) (MIT); o aviso de
copyright e a licença estão no topo de `yoofree/dvrip.py`.
