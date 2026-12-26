# YooFree TV: monitoramento 24/7 em TV box

Guia das funções do fork voltadas a **TV boxes Android** (RK322x e similares,
Android 7.1, ~1 GB de RAM real) usados como **monitor dedicado de câmeras**:
ligar na tomada e ver as câmeras, sem tocar em nada.

Duas funcionalidades foram adicionadas:

1. **Persistência + auto-conexão** (PR #59): o endereço da câmera sobrevive ao
   reboot; ao abrir, o app reconecta sozinho na câmera salva.
2. **Grade 2×2** (este PR): até **4 câmeras ao mesmo tempo**, com expansão
   individual para tela cheia — modo padrão no boot para monitoramento.

---

## Grade 2×2 (monitoramento)

### Como funciona

- Cada célula da grade é uma sessão **RTSP + MediaCodec** independente (o motor
  da tela única, intocado). Nada é compartilhado entre câmeras.
- **Sem áudio e sem PTZ na grade**: célula não faz probe ONVIF nem cria
  AudioTrack (4 áudios brigando no mesmo alto-falante não é monitoramento).
  Áudio/PTZ continuam na tela de câmera única.
- **Tela cheia**: clique/toque (ou OK do D-pad) numa célula expande a câmera
  **sem reconectar** — a surface do decoder é trocada a quente (mesma mecânica
  do `setSurface` que a rotação já usa). `BACK` volta para a grade; a célula
  reanexa a surface e reaparece no próximo keyframe (~1–4 s).
- **Modo padrão persistido**: o modo (`single`/`grid`) fica gravado; no boot o
  app abre já no modo escolhido. Em modo grade, as 4 células conectam sozinhas.

### Cadastro das câmeras

HUD da grade → ícone de lápis → 4 slots com **endereço + senha opcional**:

- Endereço simples: `192.168.1.103` (porta 554, caminho padrão `onvif1`)
- Completo: `rtsp://admin:senha@192.168.1.103:554/onvif1`
- O botão "Usar câmera atual" copia o endereço da tela única para o primeiro
  slot vazio.

### Use o SUBSTREAM nas células (importante!)

As câmeras YooSee/GW (Hipcam) publicam mais de um stream RTSP na mesma porta:

| Caminho | Stream | Resolução típica |
|---|---|---|
| `rtsp://IP:554/onvif1` (ou `/0`) | principal | 1280×720 (ou maior) |
| `rtsp://IP:554/2` | **substream** | **640×360** |

**Na grade, cadastre as câmeras no substream** (`rtsp://IP:554/2`):

- Os buffers do decodificador de vídeo escalam com a resolução — o substream
  usa **~60% menos RAM de vídeo** por célula.
- A qualidade numa célula de 640×360 px da TV é nativa (sem perda visível).
- O stream principal (720p) fica reservado para a tela cheia e para a tela
  única, onde a resolução importa.

Descobrir os caminhos disponíveis: `DESCRIBE` de cada caminho — os que
respondem `200 OK` com `a=x-dimensions` no SDP mostram a resolução de cada um.

### Limite de RAM (box de 1 GB)

Abrir 4 `MediaCodec` no mesmo instante fez o **lowmemorykiller matar o app em
primeiro plano** (`cache 73MB < limit 74MB`), mesmo o app estando com
`adj 0`. Duas medidas resolvem:

1. **Conexão escalonada**: as células conectam com 2 s de intervalo
   (`GridViewModel.CONNECT_STAGGER_MS`); o pico de criação de codecs vira
   patamar.
2. **Substream nas células** (acima): menos RAM de vídeo por decoder.

Resultado medido no RK322x (1 GB): 4 células em 640×360 decodificando estáveis
sem nenhum kill; app com ~40 MB PSS.

---

## Persistência + auto-conexão (tela única)

- Ao conectar, o endereço/senha são gravados em
  `SharedPreferences("yoofree")` (`host`, `password`).
- No `init` do `CameraViewModel` o endereço é restaurado; quando a
  superfície de vídeo fica pronta, `tryAutoConnect()` conecta sozinho
  (guardas: sem sessão viva e endereço parseável).
- A grade usa o mesmo padrão com a lista completa de câmeras.

---

## Configuração por ADB (opcional, para provisionamento em lote)

Com o app **parado** (`am force-stop br.yoofree.app`), edite
`/data/data/br.yoofree.app/shared_prefs/yoofree.xml`:

```xml
<map>
    <string name="host">192.168.1.103</string>
    <string name="cameras">[{"host":"rtsp://192.168.1.103:554/2","password":""},
                           {"host":"rtsp://192.168.1.106:554/2","password":""}]</string>
    <string name="viewMode">grid</string>
</map>
```

- `cameras`: JSON com até 4 entradas (a grade sempre mostra 4 slots; sem
  câmera cadastrada o slot aparece como "livre").
- `viewMode`: `grid` faz a grade ser a tela do boot.

## Build do fork

JDK 17 (o Gradle 8.9 rejeita JDK 21+):

```sh
JAVA_HOME=/caminho/jdk-17 ./gradlew assembleDebug
```

APK em `app/build/outputs/apk/debug/app-debug.apk`.
