# iOS (YooFree)

App nativo em Swift/SwiftUI (beta 0.1.0). O build roda no GitHub Actions
(`macos-26` + Xcode 26.6) e gera um **IPA unsigned** — sem certificado Apple nem
secrets. Quem assina na instalação é o usuário (SideStore, Feather, Impactor)
ou o app roda dentro do LiveContainer.

## O que já tem

- Cliente RTSP próprio: `OPTIONS` → `SETUP` direto → `PLAY` (sem `DESCRIBE`,
  que nessas câmeras responde 400 e envenena a conexão), fallback `DESCRIBE`,
  varredura de caminhos, Digest/Basic, keepalive e reconexão automática
  (2–10 s, até 5 tentativas).
- Vídeo HEVC/H.265 e H.264: depacketização RTP própria (inclui câmeras sem bit
  marker, issue #28) e exibição com `AVSampleBufferDisplayLayer` (decodificação
  por hardware).
- Áudio G.711 A-law/µ-law via `AVAudioEngine`, com taxa inferida (8 ou 16 kHz).
- PTZ por `SET_PARAMETER` com fallback ONVIF `ContinuousMove`; zoom óptico da
  câmera (−/+), zoom digital por pinça (1–5x), arrastar, toque duplo e rotação.
- Gravação MP4 local (`AVAssetWriter` passthrough, começa no primeiro IDR),
  visível no app **Arquivos** (pasta `YooFree`).
- Busca de câmeras na rede local (portas 554, 10554 e 10555).
- Tema claro/escuro/sistema, PTZ invertido, modo PTZ (auto/RTSP/ONVIF),
  glossário, diagnóstico com relatório copiável e issue pré-preenchida.
- Inglês e português (pt-BR).

## Estrutura

```
ios/
  project.yml          # XcodeGen: gera o YooFree.xcodeproj (nao versionado)
  YooFree/
    App/               # entrada SwiftUI + RootView
    Core/              # NetAddress, AppSettings, L10n, YooLog
    RTSP/              # RtspClient, depacketizers, SdpParser, DigestAuth
    Media/             # VideoSampleBuilder, VideoRenderer, AudioPlayer, Mp4Recorder
    Net/               # OnvifPtz, LanScanner
    Session/           # CameraSession, CameraController
    UI/                # ConnectScreen, LiveScreen, SettingsView
    Resources/         # Assets, en.lproj, pt-BR.lproj
  YooFreeTests/        # 38 testes unitarios (simulador)
  scripts/make_apps_json.py
```

O `.xcodeproj` é gerado com:

```bash
brew install xcodegen
(cd ios && xcodegen generate)
```

## Build local (precisa de macOS + Xcode 26.6)

```bash
xcodebuild \
  -project ios/YooFree.xcodeproj \
  -scheme YooFree \
  -configuration Release \
  -sdk iphoneos \
  -destination 'generic/platform=iOS' \
  -derivedDataPath build/ios-dd \
  CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY="" DEVELOPMENT_TEAM="" \
  build
```

Testes:

```bash
xcodebuild test -project ios/YooFree.xcodeproj -scheme YooFree \
  -destination 'platform=iOS Simulator,name=iPhone 17'
```

## Publicando uma release

1. Suba `MARKETING_VERSION` em `ios/project.yml` (ex.: `0.1.0`).
2. Rode o workflow manualmente:

```bash
gh workflow run ios.yml -f release_tag=ios-v0.1.0
```

O workflow:

- builda e valida o `YooFree-unsigned.ipa` (plist, Mach-O, sha256);
- publica na tag `ios-vX.Y.Z` (`YooFree-unsigned.ipa` + `YooFree-X.Y.Z.ipa`);
- atualiza o alias rolling `ios-latest` (nome fixo `YooFree-unsigned.ipa`);
- gera `site/ios/apps.json` e commita — o Pages publica em
  `https://yoofree.qd.je/ios/apps.json`.

## Instalação (lado do usuário)

Tutorial completo (SideStore, LiveContainer, Feather e Impactor):
[docs/IOS-INSTALL.md](../docs/IOS-INSTALL.md) · https://yoofree.qd.je/ios.html

- **SideStore** / **AltStore Classic** / **Feather**: adicione a fonte
  `https://yoofree.qd.je/ios/apps.json`.
- **Impactor** / **LiveContainer**: baixe o
  [`YooFree-unsigned.ipa`](https://github.com/Wennington123/YooFree/releases/download/ios-latest/YooFree-unsigned.ipa)
  direto da release `ios-latest`.

O IPA é unsigned de propósito: o app é FOSS e não paga os US$ 99/ano da Apple.
No SideStore/AltStore/Impactor com Apple ID grátis o app expira em 7 dias e
precisa renovar; o LiveContainer contorna o limite de 3 apps.

## Testando em iPhone real

Use o modelo de issue **“Teste do app iOS (beta)”** e conte modelo/firmware da
câmera, iOS, instalador e o que funcionou. Se algo falhar, em
*Configurações → Copiar relatório* e cole o log na issue.
