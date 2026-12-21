# Instalar o YooFree no iPhone (iOS)

O YooFree no iOS é distribuído como um **IPA sem assinatura** (*unsigned*): o
app é FOSS e não paga a conta de desenvolvedor da Apple (US$ 99/ano). Por isso
o arquivo não instala sozinho — você assina e instala com uma ferramenta open
source no aparelho (**SideStore** ou **Feather**), pelo computador
(**Impactor**), ou roda dentro de um container (**LiveContainer**). Nenhuma
delas é do YooFree; todas são de terceiros e têm seus próprios tutoriais.

Versão web deste guia: https://yoofree.qd.je/ios.html

## O que baixar

- **IPA direto:** https://github.com/Wennington123/YooFree/releases/download/ios-latest/YooFree-unsigned.ipa
  (alias sempre atualizado; a versão exata fica na release `ios-v0.1.0`).
- **Fonte AltStore/SideStore/Feather:** https://yoofree.qd.je/ios/apps.json —
  um JSON que aponta para o IPA e deixa instalar e atualizar com um toque.

## Qual escolher?

- **SideStore** — instala e renova *no próprio iPhone*, sem PC no dia a dia,
  com Apple ID grátis. O app expira em 7 dias e é renovado pelo SideStore.
  Limite da conta grátis: 3 apps ativos. *Melhor para a maioria.*
- **LiveContainer** — roda o YooFree *dentro* de um app-container. Você instala
  o LiveContainer uma vez e adiciona o YooFree (e outros apps) por dentro, sem
  gastar slots de apps. Também usa Apple ID grátis e renova só o container.
  *Melhor para testar vários apps ou contornar o limite de 3.*
- **Feather** — assina e instala no aparelho usando um certificado `.p12` +
  `.mobileprovision`. O certificado grátis (gerado pelo Impactor com seu Apple
  ID) dura 7 dias; um certificado pago dura 1 ano. *Melhor para quem já tem
  certificado.*
- **Impactor** — assina e instala pelo computador (Linux, Windows ou macOS) via
  cabo USB, com Apple ID grátis. *Melhor para uma instalação única e para gerar
  o `.p12`/perfil usados no Feather ou no SideStore.*
- **AltStore Classic** — mesma fonte `apps.json` do SideStore, mas precisa do
  AltServer rodando num PC/Mac na mesma rede Wi-Fi para renovar a cada 7 dias.

## 1. SideStore (recomendado)

Requisitos: iPhone ou iPad com iOS/iPadOS 15.0+, com senha de bloqueio; Wi-Fi;
um Apple ID; e um computador (Windows, macOS ou Linux) **só na primeira
instalação**.

### No computador

1. Baixe o **iloader** em https://iloader.app (ou
   https://github.com/nab138/iloader/releases) para o seu sistema.
2. Conecte o iPhone ao computador pelo cabo USB. Se o iPhone perguntar, toque
   em *Confiar* e digite a senha.
3. Abra o iloader, entre com o seu Apple ID (não precisa ser o mesmo da conta
   iCloud; o e-mail diferencia maiúsculas de minúsculas) e selecione o iPhone.
4. Escolha *Install SideStore (Stable)* e aguarde terminar.

### No iPhone — preparar uma vez

1. Instale o **LocalDevVPN** na
   [App Store](https://apps.apple.com/app/localdevvpn/id6755608044) e conecte a
   VPN (toque em *Permitir* e digite a senha). Ele precisa ficar ligado sempre
   que você for instalar, atualizar ou renovar apps no SideStore.
2. Abra *Ajustes → Geral → VPN e Gerenciamento de Dispositivos*. Em "App do
   Desenvolvedor", toque no seu Apple ID → *Confiar* → *Permitir e Reiniciar*.
3. Abra *Ajustes → Privacidade e Segurança*, role até o fim e ative o **Modo
   Desenvolvedor**. O iPhone vai reiniciar.
4. Conecte o LocalDevVPN, abra o SideStore e entre com o mesmo Apple ID usado
   no iloader.
5. Em *My Apps* (Meus Apps), toque no contador *7 DAYS* ao lado do SideStore
   para renovar e concluir a configuração. Se aparecer a pergunta para
   revogar/criar certificado, aceite (*Yes* / *Refresh Now*).

### Instalar o YooFree

1. No SideStore, abra a aba **Sources** (Fontes), toque em **+** e cole:
   `https://yoofree.qd.je/ios/apps.json`
2. Volte para a lista de apps, abra **YooFree** e toque em **Install**. O
   SideStore baixa o IPA, assina com o seu certificado e instala.
3. Pronto: abra o YooFree, digite o IP da câmera (ex.: `192.168.1.50`) e toque
   em **Conectar**.

**Renovar (7 dias):** apps assinados com Apple ID grátis expiram em 7 dias. Com
o LocalDevVPN conectado, abra o SideStore de vez em quando e toque em *Refresh*
/ no contador de dias — ou ative o refresh em segundo plano do SideStore. Se o
app expirar, o ícone fica cinza e basta renovar no SideStore (os dados não se
perdem).

> **Limites da conta grátis:** até 3 apps ativos e 10 App IDs a cada 7 dias. O
> "pairing file" do SideStore pode expirar se você atualizar ou restaurar o
> iOS — se o SideStore parar de instalar, refaça a instalação do pairing pelo
> iloader.

## 2. LiveContainer

O LiveContainer é um iniciador de apps: ele usa **um único app e um único App
ID** e roda os outros apps por dentro, cada um com seus dados. Assim o limite
de 3 apps da conta grátis não se aplica ao YooFree.

### Escolha o pacote

- **LiveContainer+SideStore.ipa** (recomendado): o SideStore já vem embutido,
  gasta só um slot e renova tudo pelo próprio aparelho. Baixe em
  https://github.com/LiveContainer/LiveContainer/releases/latest/download/LiveContainer+SideStore.ipa
- **LiveContainer.ipa** (standalone): use se você já tem SideStore 0.6.2+ ou
  AltStore 2.2.1+ e prefere instalar o LiveContainer por ele. Baixe em
  https://github.com/LiveContainer/LiveContainer/releases/latest/download/LiveContainer.ipa

Baixe sempre das [releases oficiais](https://github.com/LiveContainer/LiveContainer/releases):
builds fechados de terceiros podem ler os dados e senhas dos apps dentro do
container.

### Instalar o LiveContainer

1. **Pacote +SideStore:** instale o `LiveContainer+SideStore.ipa` pelo
   computador com o [iloader](https://github.com/nab138/iloader/releases) (ou
   pelo Impactor, abaixo). No iPhone, confie no app do desenvolvedor e ative o
   Modo Desenvolvedor como no tutorial do SideStore.
2. **Standalone:** baixe o `LiveContainer.ipa` no iPhone (Safari → Arquivos) e
   instale-o pelo SideStore.
3. Abra o LiveContainer. Se você usou o pacote +SideStore, entre com o Apple ID
   e conecte o LocalDevVPN (o SideStore embutido funciona como no tutorial
   acima).

### Instalar o YooFree dentro do LiveContainer

1. Baixe o
   [YooFree-unsigned.ipa](https://github.com/Wennington123/YooFree/releases/download/ios-latest/YooFree-unsigned.ipa)
   (pelo Safari no iPhone, ou mande do computador para o app Arquivos).
2. Abra o LiveContainer → aba **Apps** → botão **+** no canto superior direito
   → selecione o `YooFree-unsigned.ipa`.
3. Toque no **YooFree** na lista para abrir. Pressione e segure para gerenciar
   (renomear, dados, atalho na tela de início).
4. Para atualizar, baixe o IPA novo e repita o passo 2; o LiveContainer prepara
   e assina a versão nova. Renove o **LiveContainer** a cada 7 dias no
   SideStore (embutido ou standalone) — o YooFree em si não gasta slot nem
   renovação própria.

**Limitações do container:** extensões de app e notificações push remotas não
funcionam; permissões são compartilhadas entre os apps do container; os
containers não são isolados entre si (instale só apps confiáveis). O YooFree
não precisa de JIT. Se o seletor de arquivos falhar em algum app, ative *Fix
File Picker* nas configurações do app dentro do LiveContainer. As gravações do
YooFree ficam na pasta Documentos do app — dentro do LiveContainer elas ficam
no container do LiveContainer (use o gerenciamento de dados do app para
exportar); fora dele, aparecem no app **Arquivos → YooFree**.

## 3. Feather

O Feather assina e instala apps no próprio aparelho usando um certificado
`.p12` + `.mobileprovision`. Ele é útil se você já tem um certificado (pago ou
gerado pelo Impactor com Apple ID grátis).

1. Instale o Feather: baixe o `Feather.ipa` nas
   [releases oficiais](https://github.com/CLARATION/Feather/releases) e
   instale pelo [iloader](https://github.com/nab138/iloader/releases) ou pelo
   Impactor (ou pelo SideStore, se preferir).
2. Gere/obtenha seu certificado: no Impactor (tutorial abaixo), use o Apple ID
   para criar o `.p12` e o `.mobileprovision`; ou use um certificado pago do
   Apple Developer Program. Evite certificados "compartilhados" de terceiros:
   eles são revogados com frequência.
3. Abra o Feather → **Certificates** → importe o `.p12` e o
   `.mobileprovision`.
4. Abra **Sources** → **+** → cole `https://yoofree.qd.je/ios/apps.json`.
5. Abra o YooFree na fonte e toque em **Get** / **Install**. O Feather baixa o
   IPA, assina e instala.

Alternativa sem fonte: baixe o `YooFree-unsigned.ipa`, importe pelo Feather
(aba de arquivos/biblioteca) e toque em assinar/instalar. Certificado grátis
expira em 7 dias e precisa ser reconfigurado; certificado pago dura 1 ano.

## 4. Impactor (pelo computador)

O Impactor (antigo PlumeImpactor) é um assinador de desktop open source (MIT)
para Linux, Windows e macOS. O projeto está arquivado, mas as releases
continuam disponíveis; para SideStore o caminho recomendado hoje é o iloader.

1. Baixe o Impactor nas
   [releases](https://github.com/CLARATION/Impactor/releases) e abra no
   computador.
2. Conecte o iPhone pelo cabo USB e toque em *Confiar*.
3. Entre com o seu Apple ID (conta grátis) e selecione o iPhone.
4. Escolha o `YooFree-unsigned.ipa` e mande assinar/instalar.
5. No iPhone, confie no app do desenvolvedor (*Ajustes → Geral → VPN e
   Gerenciamento de Dispositivos*) e ative o Modo Desenvolvedor, se pedir.
6. O app expira em 7 dias: repita a instalação ou exporte o
   `.p12`/perfil gerado pelo Impactor para usar no Feather ou no SideStore.

## Atualizar o YooFree

- **SideStore / Feather (pela fonte):** a atualização aparece na lista de apps;
  toque em *Update*. O alias `ios-latest` é atualizado a cada release.
- **LiveContainer / Impactor:** baixe o IPA novo e importe/instale por cima. O
  bundle é sempre `br.yoofree.app`, então os dados e configurações são mantidos.

## Problemas comuns

- **Não instala ou fecha ao abrir:** confirme o Modo Desenvolvedor ativo, o
  certificado confiado em VPN e Gerenciamento de Dispositivos e, no SideStore,
  o LocalDevVPN conectado.
- **"A câmera exige senha RTSP (Digest)":** preencha o campo de senha (usuário
  `admin`) e conecte de novo. A senha não é salva.
- **Tela preta com "Conectado":** abra *Configurações → Copiar relatório* e
  envie na issue de teste com o modelo e o firmware da câmera.
- **O app expirou:** renove no SideStore/Feather ou reinstale pelo
  Impactor/LiveContainer. Os dados continuam no aparelho.
- **Gravação não aparece no app Arquivos:** fora do LiveContainer ela fica em
  *Arquivos → YooFree*; dentro do LiveContainer, no container do app.
- **Dá para usar o TrollStore?** O TrollStore só funciona em versões específicas
  e antigas do iOS (14.0 beta 2–16.6.1, 16.7 RC e 17.0) e tem licença que não é
  FOSS; se você já o usa, até dá para abrir o IPA por ele, mas não é a rota
  recomendada neste guia.

## Testando e ajudando

O iOS 0.1.0 é **beta**: o cliente RTSP, o vídeo HEVC/H.264, o áudio G.711, o
PTZ, o zoom, a gravação e o diagnóstico foram validados no CI (38 testes
unitários) e precisam de validação em iPhones e câmeras reais. Se algo falhar,
abra uma issue com o modelo **"Teste do app iOS (beta)"** no
[GitHub](https://github.com/Wennington123/YooFree/issues/new/choose), contando
modelo/firmware da câmera, versão do iOS, instalador usado e o relatório
copiado do app.
