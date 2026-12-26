package br.yoofree.app.ui

import android.view.Surface
import android.view.TextureView
import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.GridView
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material.icons.rounded.Videocam
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.focus.onFocusEvent
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.RectangleShape
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.ui.window.Dialog
import br.yoofree.app.CameraViewModel
import br.yoofree.app.GridViewModel
import br.yoofree.app.R
import kotlinx.coroutines.delay

/**
 * Grade 2x2 de monitoramento (fork TV): ate 4 [CameraSession] simultaneas,
 * sem audio e sem PTZ. Toque/OK numa celula a abre em tela cheia (a surface
 * da celula e trocada pela da tela cheia, o stream nao morre no meio).
 */
@Composable
fun GridScreen(
    vm: GridViewModel,
    cameraVm: CameraViewModel,
    onOpenSettings: () -> Unit,
    onExitToSingle: () -> Unit,
) {
    var hudVisible by remember { mutableStateOf(true) }
    var hudActivity by remember { mutableIntStateOf(0) }
    var showEdit by remember { mutableStateOf(false) }
    val bump: () -> Unit = { hudActivity++ }
    val focused = vm.focused

    // Back = volta para a grade; fora da tela cheia, volta para a camera unica.
    BackHandler(enabled = focused >= 0) { vm.focused = -1 }

    // Mesmo auto-hide do HUD da tela unica: some sozinho quando ha video.
    LaunchedEffect(hudVisible, hudActivity, vm.anyConnected) {
        if (!hudVisible || !vm.anyConnected) return@LaunchedEffect
        delay(5_000)
        hudVisible = false
    }

    Box(modifier = Modifier.fillMaxSize().background(Color.Black)) {
        if (focused in 0..3) {
            // Celula em tela cheia: nova TextureView assume a surface da celula.
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .clickable(
                        interactionSource = remember { MutableInteractionSource() },
                        indication = null,
                    ) { hudVisible = !hudVisible; bump() },
            ) {
                GridCellSurface(
                    vm = vm,
                    index = focused,
                    modifier = Modifier.fillMaxSize(),
                    rounded = false,
                    label = false,
                )
            }
        } else {
            Column(
                modifier = Modifier.fillMaxSize(),
                verticalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                Row(Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                    GridCell(vm, 0, Modifier.weight(1f), bump, showEdit = { showEdit = true })
                    GridCell(vm, 1, Modifier.weight(1f), bump, showEdit = { showEdit = true })
                }
                Row(Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                    GridCell(vm, 2, Modifier.weight(1f), bump, showEdit = { showEdit = true })
                    GridCell(vm, 3, Modifier.weight(1f), bump, showEdit = { showEdit = true })
                }
            }
        }

        AnimatedVisibility(
            visible = hudVisible,
            enter = fadeIn(tween(180)) + slideInVertically(tween(220)) { it / 12 },
            exit = fadeOut(tween(160)) + slideOutVertically(tween(180)) { it / 12 },
        ) {
            Box(Modifier.fillMaxSize().padding(horizontal = 14.dp, vertical = 10.dp)) {
                Row(
                    modifier = Modifier.align(Alignment.TopEnd),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    if (focused in 0..3) {
                        GlassIconButton(
                            icon = Icons.Rounded.GridView,
                            description = stringResource(R.string.grid_back),
                            onClick = { bump(); vm.focused = -1 },
                        )
                    }
                    GlassIconButton(
                        icon = Icons.Rounded.Edit,
                        description = stringResource(R.string.grid_edit_title),
                        onClick = { bump(); showEdit = true },
                    )
                    GlassIconButton(
                        icon = Icons.Rounded.Videocam,
                        description = stringResource(R.string.grid_single_view),
                        onClick = { bump(); onExitToSingle() },
                    )
                    GlassIconButton(
                        icon = Icons.Rounded.Settings,
                        description = stringResource(R.string.desc_settings),
                        onClick = { bump(); onOpenSettings() },
                    )
                }
                // Selo do canto superior esquerdo: quantas estao ao vivo.
                if (focused < 0) {
                    GridLiveCount(vm, Modifier.align(Alignment.TopStart))
                }
            }
        }
    }

    if (showEdit) {
        EditGridDialog(vm = vm, cameraVm = cameraVm, onDismiss = { showEdit = false })
    }
}

/** Uma celula da grade: clique/OK expande; slot livre abre o cadastro. */
@Composable
private fun GridCell(
    vm: GridViewModel,
    index: Int,
    modifier: Modifier,
    bump: () -> Unit,
    showEdit: () -> Unit,
) {
    val cell = vm.cells[index]
    var visualFocus by remember { mutableStateOf(false) }
    Box(
        modifier = modifier
            .onFocusEvent { visualFocus = it.isFocused }
            .let {
                if (visualFocus) it.border(3.dp, Accent, RectangleShape) else it
            }
            .clipToBounds()
            .background(Color.Black)
            // focusable: navega pelo D-pad do controle; o clique (ou OK) expande.
            .focusable()
            .clickable {
                bump()
                if (cell.host.isBlank()) showEdit() else vm.focused = index
            },
    ) {
        GridCellSurface(vm = vm, index = index, modifier = Modifier.fillMaxSize(), rounded = false, label = true)
    }
}

/** Surface da celula: TextureView -> setCellSurface (que tambem auto-conecta). */
@Composable
private fun GridCellSurface(
    vm: GridViewModel,
    index: Int,
    modifier: Modifier,
    rounded: Boolean,
    label: Boolean,
) {
    val cell = vm.cells[index]
    val shape = if (rounded) RoundedCornerShape(28.dp) else RectangleShape
    Box(modifier = modifier.clip(shape).background(Color.Black)) {
        AndroidView(
            modifier = Modifier.fillMaxSize(),
            factory = { ctx ->
                TextureView(ctx).apply {
                    surfaceTextureListener = object : TextureView.SurfaceTextureListener {
                        override fun onSurfaceTextureAvailable(
                            st: android.graphics.SurfaceTexture, w: Int, h: Int,
                        ) {
                            // Conecta a celula (ou reanexa a surface apos a tela
                            // cheia devolver o video para a grade).
                            vm.setCellSurface(index, Surface(st))
                        }

                        override fun onSurfaceTextureSizeChanged(
                            st: android.graphics.SurfaceTexture, w: Int, h: Int,
                        ) {}

                        override fun onSurfaceTextureDestroyed(
                            st: android.graphics.SurfaceTexture,
                        ): Boolean {
                            // NAO tira a surface do decoder aqui: a tela cheia
                            // assume logo depois (mesma regra do VideoSurface).
                            return true
                        }

                        override fun onSurfaceTextureUpdated(
                            st: android.graphics.SurfaceTexture,
                        ) {}
                    }
                }
            },
        )

        if (label) {
            val text = when {
                cell.host.isBlank() -> cell.status // "Slot livre"
                cell.streaming -> cell.host
                cell.connected -> "${cell.host} — ${cell.status}"
                cell.status.isNotBlank() -> "${cell.host} — ${cell.status}"
                else -> cell.host
            }
            Text(
                text = text,
                color = Color.White.copy(alpha = 0.85f),
                style = MaterialTheme.typography.labelSmall,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier
                    .align(Alignment.BottomStart)
                    .padding(6.dp)
                    .clip(RoundedCornerShape(6.dp))
                    .background(Color.Black.copy(alpha = 0.45f))
                    .padding(horizontal = 6.dp, vertical = 2.dp),
            )
            if (cell.streaming) {
                Box(
                    modifier = Modifier
                        .align(Alignment.TopStart)
                        .padding(6.dp)
                        .size(10.dp)
                        .clip(RoundedCornerShape(5.dp))
                        .background(Good),
                )
            }
        }

        if (!cell.connected && cell.host.isNotBlank() && cell.status.isBlank()) {
            Text(
                text = stringResource(R.string.status_connecting, cell.host),
                color = Color.White.copy(alpha = 0.55f),
                style = MaterialTheme.typography.labelMedium,
                modifier = Modifier.align(Alignment.Center),
            )
        }
    }
}

/** "2/4 ao vivo" no canto da grade. */
@Composable
private fun GridLiveCount(vm: GridViewModel, modifier: Modifier = Modifier) {
    Text(
        text = stringResource(R.string.grid_live_count, vm.liveCount, vm.cells.size),
        color = TextHigh,
        style = MaterialTheme.typography.labelLarge,
        modifier = modifier
            .clip(RoundedCornerShape(999.dp))
            .background(Color.Black.copy(alpha = 0.45f))
            .padding(horizontal = 12.dp, vertical = 6.dp),
    )
}

/** Cadastro/edicao das 4 cameras da grade (host + senha opcional). */
@Composable
private fun EditGridDialog(
    vm: GridViewModel,
    cameraVm: CameraViewModel,
    onDismiss: () -> Unit,
) {
    val hosts = remember {
        mutableStateListOf<String>().apply {
            vm.cameras.forEach { add(it.host) }
            while (size < 4) add("")
        }
    }
    val passes = remember {
        mutableStateListOf<String>().apply {
            vm.cameras.forEach { add(it.password) }
            while (size < 4) add("")
        }
    }

    Dialog(onDismissRequest = onDismiss) {
        Surface(
            shape = RoundedCornerShape(28.dp),
            color = MaterialTheme.colorScheme.surface,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Column(
                modifier = Modifier
                    .padding(20.dp)
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Text(
                    text = stringResource(R.string.grid_edit_title),
                    style = MaterialTheme.typography.titleLarge,
                    color = TextHigh,
                )
                Text(
                    text = stringResource(R.string.grid_edit_body),
                    style = MaterialTheme.typography.bodySmall,
                    color = TextLow,
                )

                for (i in 0 until 4) {
                    Text(
                        text = stringResource(R.string.grid_slot_n, i + 1),
                        style = MaterialTheme.typography.labelMedium,
                        color = Accent,
                        fontWeight = FontWeight.SemiBold,
                    )
                    OutlinedTextField(
                        value = hosts[i],
                        onValueChange = { hosts[i] = it },
                        label = { Text(stringResource(R.string.label_camera_ip)) },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedTextField(
                        value = passes[i],
                        onValueChange = { passes[i] = it },
                        label = { Text(stringResource(R.string.label_rtsp_password)) },
                        singleLine = true,
                        visualTransformation = PasswordVisualTransformation(),
                        keyboardOptions = KeyboardOptions(
                            keyboardType = KeyboardType.Password,
                        ),
                        modifier = Modifier.fillMaxWidth(),
                    )
                }

                TextButton(onClick = {
                    // "Usar a camera da tela unica" no primeiro slot vazio.
                    if (cameraVm.host.isNotBlank()) {
                        val idx = hosts.indexOfFirst { it.isBlank() }
                        val at = if (idx >= 0) idx else 0
                        hosts[at] = cameraVm.host
                        passes[at] = cameraVm.password
                    }
                }) { Text(stringResource(R.string.grid_use_current)) }

                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    OutlinedButton(onClick = onDismiss) {
                        Text(stringResource(R.string.grid_cancel))
                    }
                    Spacer(Modifier.weight(1f))
                    Button(onClick = {
                        val list = (0 until 4)
                            .map { br.yoofree.app.GridCamera(hosts[it].trim(), passes[it]) }
                            .filter { it.host.isNotBlank() }
                        vm.saveCameras(list)
                        onDismiss()
                    }) { Text(stringResource(R.string.grid_save)) }
                }
            }
        }
    }
}
