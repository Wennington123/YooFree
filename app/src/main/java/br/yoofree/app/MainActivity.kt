package br.yoofree.app

import android.content.Context
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.Surface
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.lifecycle.ViewModelProvider
import br.yoofree.app.diag.YooLog
import br.yoofree.app.ui.Bg
import br.yoofree.app.ui.ThemeMode
import br.yoofree.app.ui.YooFreeApp
import br.yoofree.app.ui.YooFreeTheme

class MainActivity : ComponentActivity() {
    /** Mesma instancia que o Compose pega: o owner e esta Activity. */
    private val cameraVm by lazy { ViewModelProvider(this)[CameraViewModel::class.java] }
    private val gridVm by lazy { ViewModelProvider(this)[GridViewModel::class.java] }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Buffer de diagnostico em disco: sobrevive ao processo ser morto.
        YooLog.init(this)
        // Edge-to-edge (Material 3): o conteudo desenha atras das barras do
        // sistema e usa insets do Compose; o modo horizontal esconde as barras.
        enableEdgeToEdge()
        val prefs = getSharedPreferences("yoofree", Context.MODE_PRIVATE)
        setContent {
            var themeMode by remember {
                mutableStateOf(ThemeMode.fromId(prefs.getString("theme", null)))
            }
            YooFreeTheme(themeMode) {
                Surface(modifier = Modifier.fillMaxSize(), color = Bg) {
                    YooFreeApp(
                        onThemeMode = { mode ->
                            prefs.edit().putString("theme", mode.id).apply()
                            themeMode = mode
                        },
                    )
                }
            }
        }
    }

    override fun onStart() {
        super.onStart()
        cameraVm.setAppForeground(true)
        gridVm.setForeground(true)
    }

    override fun onStop() {
        super.onStop()
        cameraVm.setAppForeground(false)
        gridVm.setForeground(false)
    }
}
