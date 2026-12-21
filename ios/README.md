# iOS (YooFree)

App nativo em Swift/SwiftUI (em desenvolvimento). O build roda no GitHub
Actions (`macos-26` + Xcode 26.6) e gera um **IPA unsigned** — sem certificado
Apple nem secrets. Quem assina na instalação é o usuário (SideStore, Feather,
Impactor) ou o app roda dentro do LiveContainer.

## Estrutura

```
ios/
  project.yml          # XcodeGen: gera o YooFree.xcodeproj (nao versionado)
  YooFree/             # fontes do app
  YooFreeTests/        # testes unitarios (simulador)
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

- **SideStore** / **AltStore Classic** / **Feather**: adicione a fonte
  `https://yoofree.qd.je/ios/apps.json`.
- **Impactor** / **LiveContainer**: baixe o
  [`YooFree-unsigned.ipa`](https://github.com/Wennington123/YooFree/releases/download/ios-latest/YooFree-unsigned.ipa)
  direto da release `ios-latest`.
