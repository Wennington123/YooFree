package br.yoofree.app.ui

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.SurfaceTexture
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.view.Surface
import android.view.TextureView
import android.view.WindowManager
import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.gestures.waitForUpOrCancellation
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.BrightnessAuto
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.DarkMode
import androidx.compose.material.icons.rounded.FiberManualRecord
import androidx.compose.material.icons.rounded.GridView
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material.icons.rounded.KeyboardArrowLeft
import androidx.compose.material.icons.rounded.KeyboardArrowRight
import androidx.compose.material.icons.rounded.KeyboardArrowUp
import androidx.compose.material.icons.rounded.LightMode
import androidx.compose.material.icons.rounded.PowerSettingsNew
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Remove
import androidx.compose.material.icons.rounded.ScreenRotation
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material.icons.rounded.Stop
import androidx.compose.material.icons.rounded.Videocam
import androidx.compose.material.icons.rounded.VolumeOff
import androidx.compose.material.icons.rounded.VolumeUp
import androidx.compose.material.icons.rounded.VpnKey
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.graphics.RectangleShape
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.lifecycle.viewmodel.compose.viewModel
import br.yoofree.app.CameraViewModel
import br.yoofree.app.GridViewModel
import br.yoofree.app.R
import br.yoofree.app.SavedCameraState
import br.yoofree.app.net.NetAddress
import br.yoofree.app.net.UpdateScheduler
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull

@Composable
fun YooFreeApp(onThemeMode: (ThemeMode) -> Unit = {}) {
    val vm: CameraViewModel = viewModel()
    val gridVm: GridViewModel = viewModel()
    val context = LocalContext.current
    val prefs = remember {
        context.applicationContext.getSharedPreferences("yoofree", Context.MODE_PRIVATE)
    }
    if (vm.host.isEmpty()) vm.host = prefs.getString("host", "") ?: ""
    if (vm.password.isEmpty()) vm.password = prefs.getString("pass", "") ?: ""
    vm.ptzInvert = prefs.getBoolean("ptzInvert", false)
    vm.ptzMode = prefs.getString("ptzMode", "auto") ?: "auto"
    var showSettings by remember { mutableStateOf(false) }
    // Modo de exibicao: "single" (1 camera) ou "grid" (2x2 de monitoramento).
    // Persistido: no boot volta para o modo escolhido (grade = padrao do monitor).
    var viewMode by remember {
        mutableStateOf(prefs.getString("viewMode", "single") ?: "single")
    }

    // Aviso de release opt-in: se ligado, reagenda a checagem diaria ao abrir.
    LaunchedEffect(Unit) {
        UpdateScheduler.onChange(context.applicationContext)
    }

    // Mantem a tela acordada enquanto ha stream rodando. Sem isso o display apaga
    // no timeout do sistema e o video congela/pauza (nada mais mantinha vivo: nem
    // WakeLock, nem keepScreenOn). Flag nativo da janela — independe da versao do
    // Compose BOM; volta a seguir o timeout normal quando desconecta.
    LaunchedEffect(vm.connected || gridVm.anyConnected) {
        val window = (context as? Activity)?.window ?: return@LaunchedEffect
        if (vm.connected || gridVm.anyConnected) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }

    val landscape = LocalConfiguration.current.orientation ==
        android.content.res.Configuration.ORIENTATION_LANDSCAPE

    // Tela cheia de verdade na horizontal: some com status/navigation bar para
    // nada cobrir o video. Volta a mostra-las ao girar para retrato/sair.
    DisposableEffect(landscape) {
        val window = (context as? Activity)?.window
        val controller = window?.let { WindowCompat.getInsetsController(it, it.decorView) }
        controller?.systemBarsBehavior =
            WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        if (landscape) controller?.hide(WindowInsetsCompat.Type.systemBars())
        else controller?.show(WindowInsetsCompat.Type.systemBars())
        onDispose { controller?.show(WindowInsetsCompat.Type.systemBars()) }
    }

    if (landscape && viewMode == "grid") {
        GridScreen(
            vm = gridVm,
            cameraVm = vm,
            onOpenSettings = { showSettings = true },
            onExitToSingle = {
                viewMode = "single"
                prefs.edit().putString("viewMode", "single").apply()
                gridVm.disconnectAll()
            },
        )
    } else if (landscape) {
        LandscapeScreen(
            vm, prefs,
            onOpenSettings = { showSettings = true },
            onEnterGrid = {
                // A grade assume: solta a camera da tela unica (4 sessoes de
                // grade + a tela unica = 5 decoders no box de 1 GB, nao).
                if (vm.connected) vm.toggleConnection()
                viewMode = "grid"
                prefs.edit().putString("viewMode", "grid").apply()
            },
        )
    } else {
        PortraitScreen(vm, prefs, onOpenSettings = { showSettings = true })
    }

    if (showSettings) {
        SettingsSheet(
            prefs = prefs,
            onThemeMode = onThemeMode,
            vm = vm,
            onDismiss = { showSettings = false },
        )
    }
}

@Composable
private fun BatteryHintCard(vm: CameraViewModel, compact: Boolean = false) {
    val context = LocalContext.current
    Surface(
        shape = MaterialTheme.shapes.large,
        color = MaterialTheme.colorScheme.surfaceContainerHigh,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Column(Modifier.weight(1f)) {
                Text(
                    stringResource(R.string.battery_hint_title),
                    color = TextHigh,
                    style = MaterialTheme.typography.labelMedium,
                )
                if (!compact) {
                    Text(
                        stringResource(R.string.battery_hint_body),
                        color = TextLow,
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
            }
            OutlinedButton(
                onClick = {
                    runCatching {
                        context.startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
                    }.onFailure {
                        Toast.makeText(context, context.getString(R.string.battery_hint_failed), Toast.LENGTH_SHORT).show()
                    }
                    vm.batteryHint = false
                },
                shape = CircleShape,
            ) { Text(stringResource(R.string.battery_hint_action), style = MaterialTheme.typography.labelMedium) }
        }
    }
}

@Composable
private fun PortraitScreen(
    vm: CameraViewModel,
    prefs: android.content.SharedPreferences,
    onOpenSettings: () -> Unit,
) {
    var surfaceReady by remember { mutableStateOf(false) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.surface)
            .safeDrawingPadding()
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Header(vm, onOpenSettings)
        VideoSurface(vm, Modifier.fillMaxWidth().weight(1f)) { surfaceReady = it }
        if (vm.batteryHint) BatteryHintCard(vm)
        ConnectArea(vm, prefs, surfaceReady)
        ControlDock(vm)
    }
}

/**
 * Horizontal: video em tela cheia, sem recortes, e o HUD flutua por cima.
 * O HUD some sozinho (5s) e volta com um toque no video — assim ele nao fica
 * cobrindo a camera o tempo todo. Botoes do HUD reiniciam o temporizador.
 */
@Composable
private fun LandscapeScreen(
    vm: CameraViewModel,
    prefs: android.content.SharedPreferences,
    onOpenSettings: () -> Unit,
    onEnterGrid: () -> Unit = {},
) {
    var hudVisible by remember { mutableStateOf(true) }
    // Incrementa a cada toque no HUD; reinicia o auto-hide.
    var hudActivity by remember { mutableIntStateOf(0) }
    val bump: () -> Unit = { hudActivity++ }

    // So esconde sozinho quando ha camera conectada. Sem conexao o HUD fica
    // visivel (o botao de energia precisa estar a mao).
    LaunchedEffect(hudVisible, hudActivity, vm.connected) {
        if (!hudVisible || !vm.connected) return@LaunchedEffect
        delay(5_000)
        hudVisible = false
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(Color.Black),
    ) {
        VideoSurface(
            vm = vm,
            modifier = Modifier.fillMaxSize(),
            rounded = false,
            onSingleTap = {
                hudVisible = !hudVisible
                bump()
            },
        ) {}

        AnimatedVisibility(
            visible = hudVisible,
            enter = fadeIn(tween(180)) + slideInVertically(tween(220)) { it / 12 },
            exit = fadeOut(tween(160)) + slideOutVertically(tween(180)) { it / 12 },
        ) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .safeDrawingPadding()
                    .padding(horizontal = 16.dp, vertical = 12.dp),
            ) {
                Row(
                    modifier = Modifier
                        .align(Alignment.TopStart)
                        .fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    StatusPill(vm, maxWidth = 320.dp)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        GlassIconButton(
                            icon = Icons.Rounded.GridView,
                            description = stringResource(R.string.grid_view),
                            onClick = { bump(); onEnterGrid() },
                        )
                        GlassIconButton(
                            icon = Icons.Rounded.ScreenRotation,
                            description = stringResource(R.string.desc_rotate),
                            onClick = { bump(); vm.cycleRotation() },
                        )
                        GlassIconButton(
                            icon = Icons.Rounded.Settings,
                            description = stringResource(R.string.desc_settings),
                            onClick = { bump(); onOpenSettings() },
                        )
                    }
                }

                LandscapeDock(
                    vm = vm,
                    prefs = prefs,
                    bump = bump,
                    modifier = Modifier
                        .align(Alignment.BottomCenter)
                        .widthIn(max = 720.dp),
                )
            }
        }
    }
}

@Composable
private fun LandscapeDock(
    vm: CameraViewModel,
    prefs: android.content.SharedPreferences,
    bump: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Surface(
        modifier = modifier,
        shape = MaterialTheme.shapes.extraLarge,
        color = MaterialTheme.colorScheme.surface.copy(alpha = 0.84f),
        border = BorderStroke(1.dp, Color.White.copy(alpha = 0.10f)),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            YooIconButton(
                icon = Icons.Rounded.PowerSettingsNew,
                description = stringResource(if (vm.connected) R.string.action_disconnect else R.string.action_connect),
                enabled = vm.connected || vm.host.isNotBlank(),
                container = if (vm.connected)
                    MaterialTheme.colorScheme.surfaceContainerHighest
                else Accent,
                content = if (vm.connected) TextHigh else OnAccent,
                onClick = {
                    bump()
                    prefs.edit().putString("host", vm.host).putString("pass", vm.password).apply()
                    vm.toggleConnection()
                },
            )
            YooIconButton(
                icon = if (vm.recording) Icons.Rounded.Stop else Icons.Rounded.FiberManualRecord,
                description = stringResource(if (vm.recording) R.string.desc_record_stop else R.string.desc_record_start),
                enabled = vm.connected,
                container = if (vm.recording) Bad else MaterialTheme.colorScheme.surfaceContainerHighest,
                content = if (vm.recording) Bg else Good,
                onClick = { bump(); vm.toggleRecording() },
            )
            YooIconButton(
                icon = if (vm.audioOn) Icons.Rounded.VolumeUp else Icons.Rounded.VolumeOff,
                description = stringResource(if (vm.audioOn) R.string.desc_audio_off else R.string.desc_audio_on),
                container = MaterialTheme.colorScheme.surfaceContainerHighest,
                content = if (vm.audioOn) Accent else TextLow,
                onClick = { bump(); vm.toggleAudio() },
            )

            HudDivider()

            InlineZoom(vm, bump)
            HudDivider()
            InlinePtz(vm, bump)
        }
    }
}

@Composable
private fun HudDivider() {
    Box(
        modifier = Modifier
            .padding(horizontal = 4.dp)
            .size(width = 1.dp, height = 26.dp)
            .background(Color.White.copy(alpha = 0.12f)),
    )
}

@Composable
private fun InlineZoom(vm: CameraViewModel, bump: () -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        // Toque = passo de zoom digital (como antes); segurar = zoom da CAMERA
        // (ZOOM_OUT repetido; ZOOM_STOP ao soltar) — issue #29.
        HoldIconButton(
            icon = Icons.Rounded.Remove,
            description = stringResource(R.string.desc_zoom_out),
            onTap = { bump(); vm.zoomBy(-0.5f) },
            onHoldStart = { vm.cameraZoomStart(false) },
            onHoldEnd = { vm.cameraZoomStop(false) },
            enabled = vm.connected,
            size = 36.dp,
            container = Color.Transparent,
        )
        Text(
            text = "%.1fx".format(vm.zoom),
            color = TextHigh,
            style = MaterialTheme.typography.labelMedium,
            textAlign = TextAlign.Center,
            modifier = Modifier.width(44.dp),
        )
        HoldIconButton(
            icon = Icons.Rounded.Add,
            description = stringResource(R.string.desc_zoom_in),
            onTap = { bump(); vm.zoomBy(0.5f) },
            onHoldStart = { vm.cameraZoomStart(true) },
            onHoldEnd = { vm.cameraZoomStop(true) },
            enabled = vm.connected,
            size = 36.dp,
            container = Color.Transparent,
        )
    }
}

@Composable
private fun InlinePtz(vm: CameraViewModel, bump: () -> Unit) {
    Row(horizontalArrangement = Arrangement.spacedBy(2.dp)) {
        PtzArrow(Icons.Rounded.KeyboardArrowLeft, R.string.desc_ptz_left, vm, "LEFT", bump)
        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            PtzArrow(Icons.Rounded.KeyboardArrowUp, R.string.desc_ptz_up, vm, "UP", bump)
            PtzArrow(Icons.Rounded.KeyboardArrowDown, R.string.desc_ptz_down, vm, "DOWN", bump)
        }
        PtzArrow(Icons.Rounded.KeyboardArrowRight, R.string.desc_ptz_right, vm, "RIGHT", bump)
    }
}

@Composable
private fun PtzArrow(
    icon: ImageVector,
    descriptionRes: Int,
    vm: CameraViewModel,
    command: String,
    bump: () -> Unit,
) {
    // Toque rapido = um degrau (como antes); segurar = mover enquanto
    // pressionado, com STOP ao soltar (issue #29).
    HoldIconButton(
        icon = icon,
        description = stringResource(descriptionRes),
        onTap = { bump(); vm.ptz(command) },
        onHoldStart = { vm.ptzStart(command) },
        onHoldEnd = { vm.ptzStop(command) },
        enabled = vm.connected,
        size = 32.dp,
        container = MaterialTheme.colorScheme.surfaceContainerHighest,
    )
}

@Composable
private fun Header(vm: CameraViewModel, onOpenSettings: () -> Unit) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column {
            Text(
                text = "YooFree",
                color = TextHigh,
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.Bold,
            )
            Text(
                text = stringResource(R.string.app_tagline),
                color = TextLow,
                style = MaterialTheme.typography.labelSmall,
            )
        }
        Spacer(Modifier.weight(1f))
        StatusPill(vm)
        Spacer(Modifier.width(8.dp))
        YooIconButton(
            icon = Icons.Rounded.Settings,
            description = stringResource(R.string.desc_settings),
            size = 40.dp,
            container = MaterialTheme.colorScheme.surfaceContainerHigh,
            onClick = onOpenSettings,
        )
    }
}

@Composable
private fun StatusPill(vm: CameraViewModel, maxWidth: Dp = 190.dp) {
    val dotColor = when {
        vm.connected -> Good
        vm.scanning -> Accent
        else -> TextLow.copy(alpha = 0.6f)
    }
    val pulse by animateFloatAsState(if (vm.scanning) 0.55f else 1f, label = "dot")
    Row(
        modifier = Modifier
            .clip(CircleShape)
            .background(MaterialTheme.colorScheme.surfaceContainerHigh.copy(alpha = 0.9f))
            .padding(horizontal = 10.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Box(
            modifier = Modifier
                .size(7.dp)
                .alpha(pulse)
                .background(dotColor, CircleShape)
        )
        Text(
            text = vm.status,
            color = TextLow,
            style = MaterialTheme.typography.labelSmall,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.widthIn(max = maxWidth),
        )
    }
}

@Composable
private fun VideoSurface(
    vm: CameraViewModel,
    modifier: Modifier,
    rounded: Boolean = true,
    onSingleTap: (() -> Unit)? = null,
    onSurfaceReady: (Boolean) -> Unit,
) {
    val shape = if (rounded) RoundedCornerShape(28.dp) else RectangleShape
    BoxWithConstraints(
        modifier = modifier
            .clip(shape)
            .background(Color.Black)
            .border(1.dp, Color.White.copy(alpha = 0.06f), shape)
            .clipToBounds()
            .onSizeChanged { vm.viewW = it.width.toFloat(); vm.viewH = it.height.toFloat() }
            .pointerInput(vm) {
                detectTransformGestures { centroid, pan, zoomChange, _ ->
                    vm.applyGesture(zoomChange, pan.x, pan.y, centroid.x, centroid.y)
                }
            }
            .pointerInput(vm) {
                detectTapGestures(
                    onTap = { onSingleTap?.invoke() },
                    onDoubleTap = { offset -> vm.onDoubleTap(offset.x, offset.y) },
                )
            },
        contentAlignment = Alignment.Center,
    ) {
        // Letterbox com as dimensoes reais do decoder: em retrato a cena 16:9
        // inteira aparece (barras pretas), sem cortar as laterais; 1,0x = cena
        // toda e o zoom digital so passa a cortar a partir dai.
        val rawAspect = if (vm.videoW > 0 && vm.videoH > 0) {
            vm.videoW.toFloat() / vm.videoH.toFloat()
        } else {
            16f / 9f
        }
        val aspect = rawAspect.coerceIn(0.25f, 4f)
        val maxAspect = if (maxHeight.value > 0f) maxWidth.value / maxHeight.value else aspect
        val boxW = if (maxAspect > aspect) maxHeight * aspect else maxWidth
        val boxH = if (maxAspect > aspect) maxHeight else maxWidth / aspect
        val rotated = vm.rotation == 90 || vm.rotation == 270
        val rotationFit = if (rotated) minOf(aspect, 1f / aspect) else 1f

        Box(
            modifier = Modifier
                .size(boxW, boxH)
                .onSizeChanged { vm.videoBoxW = it.width.toFloat(); vm.videoBoxH = it.height.toFloat() }
                .graphicsLayer {
                    scaleX = vm.zoom
                    scaleY = vm.zoom
                    translationX = vm.offsetX
                    translationY = vm.offsetY
                }
        ) {
            AndroidView(
                modifier = Modifier
                    .fillMaxSize()
                    .graphicsLayer {
                        rotationZ = vm.rotation.toFloat()
                        // A caixa continua 16:9; ao girar, o quadro encolhe para
                        // caber inteiro dentro dela.
                        scaleX = rotationFit
                        scaleY = rotationFit
                    },
                factory = { ctx ->
                TextureView(ctx).apply {
                    surfaceTextureListener = object : TextureView.SurfaceTextureListener {
                        override fun onSurfaceTextureAvailable(st: SurfaceTexture, w: Int, h: Int) {
                            onSurfaceReady(true)
                            vm.setSurface(Surface(st))
                            // Auto-conexao (fork TV): com endereco salvo nos
                            // prefs, conecta assim que a superficie existir.
                            vm.tryAutoConnect()
                        }

                        override fun onSurfaceTextureSizeChanged(st: SurfaceTexture, w: Int, h: Int) {}

                        override fun onSurfaceTextureDestroyed(st: SurfaceTexture): Boolean {
                            // NAO libera o codec aqui: na rotacao/recomposicao o
                            // TextureView destroi o antigo ANTES de publicar o novo;
                            // se matarmos o decoder nesse instante, a tela fica preta
                            // mesmo com stream rodando. O novo onSurfaceTextureAvailable
                            // ja sobrescreve a surface por dentro do decoder sem parar.
                            return true
                        }

                            override fun onSurfaceTextureUpdated(st: SurfaceTexture) {}
                        }
                    }
                }
            )
        }

        if (!vm.connected) {
            EmptyVideoHint(compact = !rounded)
        } else if (vm.streaming) {
            LiveBadge(
                Modifier
                    .align(Alignment.BottomStart)
                    .padding(12.dp)
            )
        }
        if (vm.zoom > 1.01f) {
            GlassBadge(
                text = "%.1fx".format(vm.zoom),
                modifier = Modifier
                    .align(Alignment.BottomEnd)
                    .padding(12.dp),
            )
        }
    }
}

@Composable
private fun EmptyVideoHint(compact: Boolean) {
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Icon(
            imageVector = Icons.Rounded.Videocam,
            contentDescription = null,
            tint = Color.White.copy(alpha = 0.35f),
            modifier = Modifier.size(44.dp),
        )
        Text(
            text = stringResource(R.string.video_empty_title),
            color = Color.White.copy(alpha = 0.7f),
            style = MaterialTheme.typography.titleMedium,
        )
        Text(
            text = stringResource(if (compact) R.string.video_empty_hud_body else R.string.video_empty_body),
            color = Color.White.copy(alpha = 0.4f),
            style = MaterialTheme.typography.bodySmall,
            textAlign = TextAlign.Center,
        )
    }
}

@Composable
private fun LiveBadge(modifier: Modifier = Modifier) {
    Row(
        modifier = modifier
            .clip(CircleShape)
            .background(Color.Black.copy(alpha = 0.45f))
            .padding(horizontal = 10.dp, vertical = 5.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Box(Modifier.size(6.dp).background(Bad, CircleShape))
        Text(
            text = stringResource(R.string.live_badge),
            color = Color.White,
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.SemiBold,
        )
    }
}

@Composable
private fun GlassBadge(text: String, modifier: Modifier = Modifier) {
    Surface(
        modifier = modifier,
        shape = CircleShape,
        color = Color.Black.copy(alpha = 0.45f),
    ) {
        Text(
            text = text,
            color = Color.White,
            style = MaterialTheme.typography.labelMedium,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
        )
    }
}

@Composable
private fun ConnectArea(
    vm: CameraViewModel,
    prefs: android.content.SharedPreferences,
    surfaceReady: Boolean,
) {
    var vpnOpen by remember { mutableStateOf(false) }
    // Ao abrir a tela (ou voltar a ficar desconectado), checa as cameras salvas:
    // o probe usa a rota normal do aparelho, entao vale na LAN e por VPN.
    LaunchedEffect(vm.savedCameras, vm.connected) {
        if (!vm.connected && vm.savedCameras.isNotEmpty()) vm.checkSavedCameras()
    }
    LaunchedEffect(vm.connected) {
        vpnOpen = !vm.connected && vm.savedCameras.isNotEmpty()
    }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        AnimatedVisibility(
            visible = !vm.connected,
            enter = fadeIn() + expandVertically(),
            exit = fadeOut() + shrinkVertically(),
        ) {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    val hostError = vm.host.isNotBlank() && NetAddress.parse(vm.host) == null
                    OutlinedTextField(
                        value = vm.host,
                        onValueChange = { vm.host = it },
                        label = { Text(stringResource(R.string.label_camera_ip)) },
                        placeholder = { Text(stringResource(R.string.hint_camera_ip), style = MaterialTheme.typography.bodySmall) },
                        supportingText = if (hostError) {
                            { Text(stringResource(R.string.error_invalid_address), color = MaterialTheme.colorScheme.error) }
                        } else null,
                        isError = hostError,
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(
                            keyboardType = KeyboardType.Uri,
                            imeAction = ImeAction.Next,
                        ),
                        textStyle = MaterialTheme.typography.bodyMedium,
                        shape = MaterialTheme.shapes.large,
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = Accent,
                            unfocusedBorderColor = Hairline,
                            focusedLabelColor = Accent,
                            unfocusedLabelColor = TextLow,
                            cursorColor = Accent,
                            focusedTextColor = TextHigh,
                            unfocusedTextColor = TextHigh,
                        ),
                        modifier = Modifier.weight(1f),
                    )
                    Button(
                        onClick = { vm.scanNetwork() },
                        shape = CircleShape,
                        colors = ButtonDefaults.buttonColors(
                            containerColor = MaterialTheme.colorScheme.surfaceContainerHigh,
                            contentColor = TextHigh,
                        ),
                        contentPadding = androidx.compose.foundation.layout.PaddingValues(
                            horizontal = 16.dp,
                            vertical = 8.dp,
                        ),
                        modifier = Modifier.height(56.dp),
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.Search,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp),
                        )
                        Spacer(Modifier.width(6.dp))
                        Text(
                            text = stringResource(if (vm.scanning) R.string.action_stop_search else R.string.action_search),
                            style = MaterialTheme.typography.labelMedium,
                        )
                    }
                }

                OutlinedTextField(
                    value = vm.password,
                    onValueChange = { vm.password = it },
                    label = { Text(stringResource(R.string.label_rtsp_password)) },
                    supportingText = { Text(stringResource(R.string.help_rtsp_password)) },
                    singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = KeyboardOptions(
                        keyboardType = KeyboardType.Password,
                        imeAction = ImeAction.Done,
                    ),
                    textStyle = MaterialTheme.typography.bodyMedium,
                    shape = MaterialTheme.shapes.large,
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = Accent,
                        unfocusedBorderColor = Hairline,
                        focusedLabelColor = Accent,
                        unfocusedLabelColor = TextLow,
                        cursorColor = Accent,
                        focusedTextColor = TextHigh,
                        unfocusedTextColor = TextHigh,
                    ),
                    modifier = Modifier.fillMaxWidth(),
                )

                AnimatedVisibility(
                    visible = vm.foundHosts.isNotEmpty(),
                    enter = fadeIn() + expandVertically(),
                    exit = fadeOut() + shrinkVertically(),
                ) {
                    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        vm.foundHosts.forEach { ip ->
                            OutlinedButton(
                                onClick = { vm.host = ip },
                                shape = CircleShape,
                                modifier = Modifier.fillMaxWidth(),
                            ) {
                                Text(
                                    text = stringResource(R.string.action_camera_at, ip),
                                    style = MaterialTheme.typography.bodySmall,
                                    color = TextHigh,
                                )
                            }
                        }
                    }
                }
            }
        }
        ConnectButton(vm, prefs, surfaceReady)
        // Opcao sempre visivel (inclusive com a camera conectada): lista as
        // cameras VPN salvas e permite checar o alcance por VPN.
        OutlinedButton(
            onClick = {
                vpnOpen = !vpnOpen
                if (vpnOpen) vm.checkSavedCameras()
            },
            shape = CircleShape,
            border = BorderStroke(1.dp, Hairline),
            colors = ButtonDefaults.outlinedButtonColors(contentColor = TextHigh),
            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 0.dp),
            modifier = Modifier.fillMaxWidth().height(44.dp),
        ) {
            Icon(
                imageVector = Icons.Rounded.VpnKey,
                contentDescription = null,
                modifier = Modifier.size(18.dp),
            )
            Spacer(Modifier.width(8.dp))
            Text(
                text = stringResource(R.string.vpn_cameras_button, vm.savedCameras.size),
                style = MaterialTheme.typography.labelLarge,
                modifier = Modifier.weight(1f),
            )
            Icon(
                imageVector = if (vpnOpen) Icons.Rounded.KeyboardArrowUp else Icons.Rounded.KeyboardArrowDown,
                contentDescription = null,
                modifier = Modifier.size(18.dp),
            )
        }
        AnimatedVisibility(
            visible = vpnOpen,
            enter = fadeIn() + expandVertically(),
            exit = fadeOut() + shrinkVertically(),
        ) {
            VpnCamerasSection(vm)
        }
    }
}

/**
 * Lista de cameras VPN salvas na tela unica, com estado de alcance ("Verificar").
 * O probe usa a rota normal do aparelho: funciona na LAN e tambem por VPN.
 */
@Composable
private fun VpnCamerasSection(vm: CameraViewModel) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.End,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            TextButton(
                onClick = { vm.checkSavedCameras() },
                contentPadding = PaddingValues(horizontal = 8.dp, vertical = 0.dp),
                modifier = Modifier.height(32.dp),
            ) {
                Icon(
                    imageVector = Icons.Rounded.Refresh,
                    contentDescription = null,
                    modifier = Modifier.size(16.dp),
                )
                Spacer(Modifier.width(4.dp))
                Text(
                    text = stringResource(R.string.action_check_saved),
                    style = MaterialTheme.typography.labelMedium,
                )
            }
        }
        if (vm.savedCameras.isEmpty()) {
            Text(
                text = stringResource(R.string.vpn_cameras_empty),
                style = MaterialTheme.typography.bodySmall,
                color = TextLow,
            )
        } else {
            Column(
                verticalArrangement = Arrangement.spacedBy(6.dp),
                modifier = Modifier.heightIn(max = 132.dp).verticalScroll(rememberScrollState()),
            ) {
            vm.savedCameras.forEach { cam ->
                val state = vm.savedStatus[cam.host]
                val selected = vm.host.trim() == cam.host.trim()
                val dotColor = when (state) {
                    SavedCameraState.ONLINE -> Color(0xFF2ECC71)
                    SavedCameraState.OFFLINE -> MaterialTheme.colorScheme.error
                    SavedCameraState.CHECKING -> TextLow
                    null -> Hairline
                }
                val statusColor = when (state) {
                    SavedCameraState.ONLINE -> Color(0xFF2ECC71)
                    SavedCameraState.OFFLINE -> MaterialTheme.colorScheme.error
                    else -> TextLow
                }
                val statusText = when (state) {
                    SavedCameraState.CHECKING -> stringResource(R.string.saved_camera_checking)
                    SavedCameraState.ONLINE -> stringResource(R.string.saved_camera_online)
                    SavedCameraState.OFFLINE -> stringResource(R.string.saved_camera_offline)
                    null -> stringResource(R.string.saved_camera_unchecked)
                }
                Surface(
                    shape = RoundedCornerShape(14.dp),
                    color = if (selected) Accent.copy(alpha = 0.14f) else MaterialTheme.colorScheme.surfaceContainerHigh,
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable {
                                vm.host = cam.host
                                vm.password = cam.password
                            }
                            .padding(start = 12.dp),
                    ) {
                        Box(
                            modifier = Modifier
                                .size(8.dp)
                                .clip(CircleShape)
                                .background(dotColor)
                        )
                        Spacer(Modifier.width(10.dp))
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = cam.host,
                                style = MaterialTheme.typography.bodySmall,
                                color = TextHigh,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                            Text(
                                text = statusText,
                                style = MaterialTheme.typography.labelSmall,
                                color = statusColor,
                            )
                        }
                        IconButton(onClick = { vm.removeSavedCamera(cam.host) }) {
                            Icon(
                                imageVector = Icons.Rounded.Close,
                                contentDescription = stringResource(R.string.saved_camera_remove),
                                tint = TextLow,
                                modifier = Modifier.size(18.dp),
                            )
                        }
                    }
                }
            }
            }
        }
    }
}

@Composable
private fun ConnectButton(
    vm: CameraViewModel,
    prefs: android.content.SharedPreferences,
    surfaceReady: Boolean,
) {
    Button(
        onClick = {
            prefs.edit().putString("host", vm.host).putString("pass", vm.password).apply()
            vm.toggleConnection()
        },
        enabled = vm.connected || (NetAddress.parse(vm.host) != null && surfaceReady),
        shape = CircleShape,
        colors = ButtonDefaults.buttonColors(
            containerColor = Accent,
            contentColor = OnAccent,
            disabledContainerColor = MaterialTheme.colorScheme.surfaceContainerHigh,
            disabledContentColor = TextLow,
        ),
        modifier = Modifier.fillMaxWidth().height(52.dp),
    ) {
        Icon(
            imageVector = Icons.Rounded.PowerSettingsNew,
            contentDescription = null,
            modifier = Modifier.size(18.dp),
        )
        Spacer(Modifier.width(8.dp))
        Text(
            text = stringResource(if (vm.connected) R.string.action_disconnect else R.string.action_connect),
            style = MaterialTheme.typography.titleMedium,
        )
    }
}

@Composable
private fun ControlDock(vm: CameraViewModel) {
    Surface(
        shape = MaterialTheme.shapes.extraLarge,
        color = MaterialTheme.colorScheme.surfaceContainer,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            ZoomStepper(vm, compact = false)
            PtzPad(vm, compact = false)
            Column(
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                YooIconButton(
                    icon = if (vm.recording) Icons.Rounded.Stop else Icons.Rounded.FiberManualRecord,
                    description = stringResource(if (vm.recording) R.string.desc_record_stop else R.string.desc_record_start),
                    enabled = vm.connected,
                    size = 52.dp,
                    container = if (vm.recording) Bad else MaterialTheme.colorScheme.surfaceContainerHighest,
                    content = if (vm.recording) Bg else Good,
                    onClick = { vm.toggleRecording() },
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    YooIconButton(
                        icon = if (vm.audioOn) Icons.Rounded.VolumeUp else Icons.Rounded.VolumeOff,
                        description = stringResource(if (vm.audioOn) R.string.desc_audio_off else R.string.desc_audio_on),
                        size = 44.dp,
                        container = MaterialTheme.colorScheme.surfaceContainerHighest,
                        content = if (vm.audioOn) Accent else TextLow,
                        onClick = { vm.toggleAudio() },
                    )
                    YooIconButton(
                        icon = Icons.Rounded.ScreenRotation,
                        description = stringResource(R.string.desc_rotate),
                        size = 44.dp,
                        container = MaterialTheme.colorScheme.surfaceContainerHighest,
                        onClick = { vm.cycleRotation() },
                    )
                }
            }
        }
    }
}

@Composable
private fun ZoomStepper(vm: CameraViewModel, compact: Boolean) {
    val size = if (compact) 38.dp else 44.dp
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        // Toque = zoom digital da tela; segurar = zoom da camera (issue #29).
        HoldIconButton(
            icon = Icons.Rounded.Add,
            description = stringResource(R.string.desc_zoom_in),
            onTap = { vm.zoomBy(0.5f) },
            onHoldStart = { vm.cameraZoomStart(true) },
            onHoldEnd = { vm.cameraZoomStop(true) },
            enabled = vm.connected,
            size = size,
            container = MaterialTheme.colorScheme.surfaceContainerHighest,
        )
        Text(
            text = "%.1fx".format(vm.zoom),
            color = TextLow,
            style = MaterialTheme.typography.labelSmall,
            modifier = Modifier.width(44.dp),
            textAlign = TextAlign.Center,
        )
        HoldIconButton(
            icon = Icons.Rounded.Remove,
            description = stringResource(R.string.desc_zoom_out),
            onTap = { vm.zoomBy(-0.5f) },
            onHoldStart = { vm.cameraZoomStart(false) },
            onHoldEnd = { vm.cameraZoomStop(false) },
            enabled = vm.connected,
            size = size,
            container = MaterialTheme.colorScheme.surfaceContainerHighest,
        )
    }
}

@Composable
private fun PtzPad(vm: CameraViewModel, compact: Boolean) {
    val size = if (compact) 40.dp else 44.dp

    @Composable
    fun arrow(icon: ImageVector, desc: Int, command: String) {
        HoldIconButton(
            icon = icon,
            description = stringResource(desc),
            onTap = { vm.ptz(command) },
            onHoldStart = { vm.ptzStart(command) },
            onHoldEnd = { vm.ptzStop(command) },
            enabled = vm.connected,
            size = size,
            container = MaterialTheme.colorScheme.surfaceContainerHighest,
        )
    }

    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        arrow(Icons.Rounded.KeyboardArrowUp, R.string.desc_ptz_up, "UP")
        Spacer(Modifier.height(if (compact) 2.dp else 4.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(if (compact) 2.dp else 4.dp)) {
            arrow(Icons.Rounded.KeyboardArrowLeft, R.string.desc_ptz_left, "LEFT")
            arrow(Icons.Rounded.KeyboardArrowDown, R.string.desc_ptz_down, "DOWN")
            arrow(Icons.Rounded.KeyboardArrowRight, R.string.desc_ptz_right, "RIGHT")
        }
    }
}

/** Botao circular de icone; usa cores tonais do tema, sem sombra. */
@Composable
private fun YooIconButton(
    icon: ImageVector,
    description: String,
    onClick: () -> Unit,
    enabled: Boolean = true,
    size: Dp = 44.dp,
    container: Color = MaterialTheme.colorScheme.surfaceContainerHighest,
    content: Color = TextHigh,
) {
    Box(
        modifier = Modifier
            .size(size)
            .clip(CircleShape)
            .background(container)
            .alpha(if (enabled) 1f else 0.35f),
        contentAlignment = Alignment.Center,
    ) {
        IconButton(
            onClick = onClick,
            enabled = enabled,
            modifier = Modifier.size(size),
        ) {
            Icon(
                imageVector = icon,
                contentDescription = description,
                tint = content,
                modifier = Modifier.size((size.value * 0.46f).dp),
            )
        }
    }
}

/**
 * Botao com o ciclo de pressionar/soltar que o PTZ precisa (issue #29):
 *  - toque rapido: [onTap] — mesmo comportamento de antes (um degrau PTZ ou um
 *    passo de zoom digital);
 *  - segurar: [onHoldStart] no tempo de long-press; o ViewModel repete o
 *    comando enquanto o dedo ficar no botao;
 *  - soltar (ou o dedo deslizar para fora): [onHoldEnd] manda a parada.
 *
 * Antes o comando saia no ACTION_UP do IconButton: segurar o botao nao
 * movia a camera mais do que um toque, e nunca havia comando de parada.
 */
@Composable
private fun HoldIconButton(
    icon: ImageVector,
    description: String,
    onTap: (() -> Unit)?,
    onHoldStart: () -> Unit,
    onHoldEnd: () -> Unit,
    enabled: Boolean = true,
    size: Dp = 44.dp,
    container: Color = MaterialTheme.colorScheme.surfaceContainerHighest,
    content: Color = TextHigh,
) {
    var holding by remember { mutableStateOf(false) }
    Box(
        modifier = Modifier
            .size(size)
            .clip(CircleShape)
            .background(if (holding) MaterialTheme.colorScheme.surfaceContainerHigh else container)
            .alpha(if (enabled) 1f else 0.35f)
            .pointerInput(enabled) {
                awaitPointerEventScope {
                    while (true) {
                        val down = awaitFirstDown(requireUnconsumed = false)
                        if (!enabled) continue
                        // Soltou antes do tempo de long-press: toque rapido.
                        val quick = withTimeoutOrNull(viewConfiguration.longPressTimeoutMillis) {
                            waitForUpOrCancellation()
                        }
                        if (quick != null) {
                            onTap?.invoke()
                            continue
                        }
                        // Tempo de hold estourou: o comando segue saindo pelo
                        // ViewModel enquanto o dedo continuar no botao. Soltar
                        // ou cancelar (dedo fora da area) para a camera.
                        holding = true
                        onHoldStart()
                        while (true) {
                            val event = awaitPointerEvent()
                            val change = event.changes.firstOrNull { it.id == down.id }
                            if (change == null || !change.pressed) break
                        }
                        holding = false
                        onHoldEnd()
                    }
                }
            },
        contentAlignment = Alignment.Center,
    ) {
        Icon(
            imageVector = icon,
            contentDescription = description,
            tint = content,
            modifier = Modifier.size((size.value * 0.46f).dp),
        )
    }
}

/** Botao de vidro para o HUD sobre o video. */
@Composable
internal fun GlassIconButton(
    icon: ImageVector,
    description: String,
    onClick: () -> Unit,
) {
    Surface(
        shape = CircleShape,
        color = Color.Black.copy(alpha = 0.40f),
        border = BorderStroke(1.dp, Color.White.copy(alpha = 0.10f)),
    ) {
        IconButton(onClick = onClick, modifier = Modifier.size(44.dp)) {
            Icon(
                imageVector = icon,
                contentDescription = description,
                tint = Color.White,
                modifier = Modifier.size(22.dp),
            )
        }
    }
}

/** Limite seguro de tamanho para URL aberta no navegador (issue #42):
 *  acima disso o relatório vai pela área de transferência. */
private const val REPORT_URL_MAX = 4000

/** Termos que o app permeia, pro glossario das configuracoes. */
private val Glossary = listOf(
    "RTSP" to R.string.glossary_rtsp,
    "RTP" to R.string.glossary_rtp,
    "HEVC / H.265" to R.string.glossary_hevc,
    "G.711" to R.string.glossary_g711,
    "PTZ" to R.string.glossary_ptz,
    "ONVIF" to R.string.glossary_onvif,
    "SDP" to R.string.glossary_sdp,
    "Digest (HTTP)" to R.string.glossary_digest,
    "IDR / keyframe" to R.string.glossary_idr,
    "VPN (WireGuard/Tailscale)" to R.string.glossary_vpn,
)

@OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)
@Composable
private fun SettingsSheet(
    vm: CameraViewModel,
    prefs: android.content.SharedPreferences,
    onThemeMode: (ThemeMode) -> Unit,
    onDismiss: () -> Unit,
) {
    val context = LocalContext.current
    val clipboard = LocalClipboardManager.current
    val version = remember {
        runCatching {
            context.packageManager.getPackageInfo(context.packageName, 0).versionName
        }.getOrNull() ?: "?"
    }
    val pixKey = "8eb4ec02-4a67-42b1-b3dc-6243efcd426a"
    var selectedMode by remember { mutableStateOf(ThemeMode.fromId(prefs.getString("theme", null))) }
    val scope = rememberCoroutineScope()
    var checkingUpdate by remember { mutableStateOf(false) }
    var updateStatus by remember { mutableStateOf<String?>(null) }
    var updateVersion by remember { mutableStateOf<String?>(null) }
    var updateNotify by remember { mutableStateOf(UpdateScheduler.isEnabled(context)) }
    var pendingReport by remember { mutableStateOf("") }

    val notifPermission = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            updateNotify = true
            UpdateScheduler.setEnabled(context, true)
        } else {
            updateNotify = false
            UpdateScheduler.setEnabled(context, false)
            Toast.makeText(context, context.getString(R.string.update_notify_denied), Toast.LENGTH_SHORT).show()
        }
    }
    val saveReport = rememberLauncherForActivityResult(
        ActivityResultContracts.CreateDocument("text/plain")
    ) { uri ->
        if (uri != null) {
            runCatching {
                context.contentResolver.openOutputStream(uri)?.use { it.write(pendingReport.toByteArray()) }
            }.onSuccess {
                Toast.makeText(context, context.getString(R.string.report_saved_toast), Toast.LENGTH_SHORT).show()
            }.onFailure {
                Toast.makeText(context, context.getString(R.string.report_save_failed), Toast.LENGTH_SHORT).show()
            }
        }
    }
    fun setUpdateNotify(on: Boolean) {
        if (on && Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(context, android.Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            notifPermission.launch(android.Manifest.permission.POST_NOTIFICATIONS)
        } else {
            updateNotify = on
            UpdateScheduler.setEnabled(context, on)
        }
    }

    BackHandler(onBack = onDismiss)

    Surface(
        modifier = Modifier.fillMaxSize(),
        color = MaterialTheme.colorScheme.surfaceContainerLow,
        contentColor = TextHigh,
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .safeDrawingPadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp)
                .padding(bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                IconButton(onClick = onDismiss) {
                    Icon(
                        imageVector = Icons.Rounded.KeyboardArrowLeft,
                        contentDescription = stringResource(R.string.action_back),
                        tint = TextHigh,
                    )
                }
                Text(
                    text = stringResource(R.string.settings_title),
                    color = TextHigh,
                    style = MaterialTheme.typography.titleLarge,
                )
            }

            Text(stringResource(R.string.theme_title), color = TextLow, style = MaterialTheme.typography.labelMedium)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                ThemeMode.entries.forEach { mode ->
                    FilterChip(
                        selected = selectedMode == mode,
                        onClick = {
                            selectedMode = mode
                            onThemeMode(mode)
                        },
                        label = { Text(stringResource(mode.labelRes)) },
                        leadingIcon = {
                            Icon(
                                imageVector = when (mode) {
                                    ThemeMode.System -> Icons.Rounded.BrightnessAuto
                                    ThemeMode.Light -> Icons.Rounded.LightMode
                                    ThemeMode.Dark -> Icons.Rounded.DarkMode
                                },
                                contentDescription = null,
                                modifier = Modifier.size(18.dp),
                            )
                        },
                        colors = FilterChipDefaults.filterChipColors(
                            selectedContainerColor = Accent,
                            selectedLabelColor = OnAccent,
                            selectedLeadingIconColor = OnAccent,
                            labelColor = TextHigh,
                        ),
                    )
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text(stringResource(R.string.ptz_invert_title), color = TextHigh, style = MaterialTheme.typography.bodyMedium)
                    Text(
                        stringResource(R.string.ptz_invert_desc),
                        color = TextLow,
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
                Switch(
                    checked = vm.ptzInvert,
                    onCheckedChange = { on ->
                        vm.ptzInvert = on
                        prefs.edit().putBoolean("ptzInvert", on).apply()
                    },
                )
            }

            Text(stringResource(R.string.ptz_mode_title), color = TextLow, style = MaterialTheme.typography.labelMedium)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf(
                    "auto" to R.string.ptz_mode_auto,
                    "rtsp" to R.string.ptz_mode_rtsp,
                    "onvif" to R.string.ptz_mode_onvif,
                ).forEach { (id, label) ->
                    FilterChip(
                        selected = vm.ptzMode == id,
                        onClick = {
                            vm.ptzMode = id
                            prefs.edit().putString("ptzMode", id).apply()
                        },
                        label = { Text(stringResource(label)) },
                        colors = FilterChipDefaults.filterChipColors(
                            selectedContainerColor = Accent,
                            selectedLabelColor = OnAccent,
                            labelColor = TextHigh,
                        ),
                    )
                }
            }
            Text(
                stringResource(R.string.ptz_mode_desc),
                color = TextLow,
                style = MaterialTheme.typography.bodySmall,
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Column(Modifier.weight(1f)) {
                    Text(stringResource(R.string.battery_opt_title), color = TextHigh, style = MaterialTheme.typography.bodyMedium)
                    Text(
                        stringResource(R.string.battery_opt_desc),
                        color = TextLow,
                        style = MaterialTheme.typography.bodySmall,
                    )
                }
                OutlinedButton(
                    onClick = {
                        runCatching {
                            context.startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
                        }.onFailure {
                            Toast.makeText(context, context.getString(R.string.battery_hint_failed), Toast.LENGTH_SHORT).show()
                        }
                    },
                    shape = CircleShape,
                ) { Text(stringResource(R.string.battery_opt_open), style = MaterialTheme.typography.labelMedium) }
            }

            HorizontalDivider(color = Hairline)

            Text(stringResource(R.string.support_title), color = TextHigh, style = MaterialTheme.typography.titleMedium)
            Text(
                stringResource(R.string.support_body),
                color = TextLow,
                style = MaterialTheme.typography.bodySmall,
            )
            Surface(
                shape = MaterialTheme.shapes.medium,
                color = Color.White,
                modifier = Modifier.align(Alignment.CenterHorizontally),
            ) {
                Image(
                    painter = painterResource(R.drawable.pix_qrcode),
                    contentDescription = stringResource(R.string.pix_qr_desc),
                    modifier = Modifier
                        .padding(12.dp)
                        .size(160.dp),
                )
            }
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = stringResource(R.string.pix_label, pixKey),
                    color = TextHigh,
                    style = MaterialTheme.typography.bodySmall,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
                OutlinedButton(
                    onClick = {
                        clipboard.setText(AnnotatedString(pixKey))
                        android.widget.Toast.makeText(
                            context, context.getString(R.string.pix_copied), Toast.LENGTH_SHORT
                        ).show()
                    },
                    shape = CircleShape,
                ) { Text(stringResource(R.string.action_copy), style = MaterialTheme.typography.labelMedium) }
            }
            OutlinedButton(
                onClick = {
                    runCatching {
                        context.startActivity(
                            Intent(Intent.ACTION_VIEW, Uri.parse("https://ko-fi.com/wenningtondaquino"))
                        )
                    }
                },
                shape = CircleShape,
                modifier = Modifier.fillMaxWidth(),
            ) { Text(stringResource(R.string.support_kofi)) }

            HorizontalDivider(color = Hairline)

            Text(stringResource(R.string.glossary_title), color = TextHigh, style = MaterialTheme.typography.titleMedium)
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Glossary.forEach { (term, desc) ->
                    Column {
                        Text(term, color = Accent, style = MaterialTheme.typography.labelMedium)
                        Text(stringResource(desc), color = TextLow, style = MaterialTheme.typography.bodySmall)
                    }
                }
            }

            HorizontalDivider(color = Hairline)

            Text(stringResource(R.string.diagnostics_title), color = TextHigh, style = MaterialTheme.typography.titleMedium)
            Text(
                stringResource(R.string.diagnostics_body),
                color = TextLow,
                style = MaterialTheme.typography.bodySmall,
            )
            OutlinedButton(
                onClick = {
                    val hasEvents = br.yoofree.app.diag.YooLog.dump()
                        .lineSequence().any { it.isNotBlank() && !it.startsWith("---") }
                    if (!hasEvents) {
                        Toast.makeText(
                            context, context.getString(R.string.report_no_events), Toast.LENGTH_LONG
                        ).show()
                        return@OutlinedButton
                    }
                    val extras = LinkedHashMap<String, String>()
                    extras[context.getString(R.string.report_connected)] = vm.connected.toString()
                    extras[context.getString(R.string.report_recording)] = vm.recording.toString()
                    extras.putAll(vm.diagExtra())
                    val report = br.yoofree.app.diag.YooLog.buildReport(context, extras)
                    pendingReport = report
                    val title = context.getString(
                        R.string.report_app_issue_title,
                        context.packageManager.getPackageInfo(context.packageName, 0).versionName,
                    )
                    val url = android.net.Uri.parse(
                        "https://github.com/Wennington123/YooFree/issues/new"
                    ).buildUpon()
                        .appendQueryParameter("title", title)
                        .appendQueryParameter("body", report)
                        .build()
                    if (url.toString().length <= REPORT_URL_MAX) {
                        runCatching {
                            context.startActivity(Intent(Intent.ACTION_VIEW, url))
                        }.onFailure {
                            Toast.makeText(context, context.getString(R.string.toast_no_browser), Toast.LENGTH_SHORT).show()
                        }
                    } else {
                        // Log grande demais para a URL (issue #42): o navegador
                        // recusa URLs longas. O relatório vai pela área de
                        // transferência e a página abre sem preenchimento.
                        runCatching {
                            context.getSystemService(ClipboardManager::class.java)?.setPrimaryClip(
                                ClipData.newPlainText(title, "$title\n\n$report")
                            )
                        }
                        runCatching {
                            context.startActivity(
                                Intent(
                                    Intent.ACTION_VIEW,
                                    android.net.Uri.parse("https://github.com/Wennington123/YooFree/issues/new"),
                                )
                            )
                        }.onFailure {
                            Toast.makeText(context, context.getString(R.string.toast_no_browser), Toast.LENGTH_SHORT).show()
                        }
                        Toast.makeText(context, context.getString(R.string.report_copied_toast), Toast.LENGTH_LONG).show()
                    }
                },
                shape = CircleShape,
                modifier = Modifier.fillMaxWidth(),
            ) { Text(stringResource(R.string.action_send_report)) }
            OutlinedButton(
                onClick = {
                    val extras = LinkedHashMap<String, String>()
                    extras[context.getString(R.string.report_connected)] = vm.connected.toString()
                    extras[context.getString(R.string.report_recording)] = vm.recording.toString()
                    extras.putAll(vm.diagExtra())
                    pendingReport = br.yoofree.app.diag.YooLog.buildReport(context, extras)
                    saveReport.launch("last_report.txt")
                },
                shape = CircleShape,
                modifier = Modifier.fillMaxWidth(),
            ) { Text(stringResource(R.string.action_save_report)) }

            HorizontalDivider(color = Hairline)

            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(stringResource(R.string.version_line, version), color = TextHigh, style = MaterialTheme.typography.labelMedium)
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(Modifier.weight(1f)) {
                        Text(stringResource(R.string.update_notify_title), color = TextHigh, style = MaterialTheme.typography.bodyMedium)
                        Text(
                            stringResource(R.string.update_notify_desc),
                            color = TextLow,
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                    Switch(
                        checked = updateNotify,
                        onCheckedChange = { setUpdateNotify(it) },
                    )
                }
                OutlinedButton(
                    enabled = !checkingUpdate,
                    onClick = {
                        checkingUpdate = true
                        updateStatus = null
                        scope.launch {
                            br.yoofree.app.net.UpdateChecker.check()
                                .onSuccess { update ->
                                    checkingUpdate = false
                                    updateVersion = update?.version
                                    updateStatus = if (update == null) {
                                        context.getString(R.string.update_uptodate)
                                    } else {
                                        context.getString(R.string.update_available, update.version)
                                    }
                                }
                                .onFailure {
                                    checkingUpdate = false
                                    updateVersion = null
                                    updateStatus = context.getString(R.string.update_failed)
                                }
                        }
                    },
                    shape = CircleShape,
                ) {
                    Text(stringResource(if (checkingUpdate) R.string.update_checking else R.string.update_check))
                }
                updateStatus?.let {
                    Text(it, color = TextLow, style = MaterialTheme.typography.bodySmall)
                }
                updateVersion?.let {
                    Button(
                        onClick = {
                            runCatching {
                                context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(br.yoofree.app.net.UpdateChecker.APK_URL)))
                            }.onFailure {
                                Toast.makeText(context, context.getString(R.string.toast_no_browser), Toast.LENGTH_SHORT).show()
                            }
                        },
                        shape = CircleShape,
                    ) { Text(stringResource(R.string.update_download)) }
                }
                Text(
                    stringResource(R.string.license_line),
                    color = TextLow,
                    style = MaterialTheme.typography.bodySmall,
                )
                LinkRow(
                    iconRes = R.drawable.ic_globe,
                    label = stringResource(R.string.link_site),
                    url = "https://yoofree.qd.je/",
                )
                LinkRow(
                    iconRes = R.drawable.ic_github,
                    label = stringResource(R.string.link_source),
                    url = "https://github.com/Wennington123/YooFree",
                )
            }
        }
    }
}

@Composable
private fun LinkRow(iconRes: Int, label: String, url: String) {
    val context = LocalContext.current
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable {
                runCatching {
                    context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                }
            }
            .padding(vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Image(
            painter = painterResource(iconRes),
            contentDescription = null,
            colorFilter = ColorFilter.tint(TextHigh),
            modifier = Modifier.size(18.dp),
        )
        Text(
            text = label,
            color = Accent,
            style = MaterialTheme.typography.bodySmall,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}
