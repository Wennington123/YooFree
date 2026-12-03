package br.yoofree.app.diag

import android.content.Context
import android.os.Build
import android.text.format.DateFormat
import br.yoofree.app.BuildConfig
import br.yoofree.app.R
import java.io.File
import java.io.FileOutputStream
import java.io.OutputStream
import java.io.RandomAccessFile

/**
 * Buffer dos eventos relevantes do app. Substitui a dependencia de
 * READ_LOGS (que nao funciona em build de usuario) e entrega um relato enxuto
 * de quem usa: ultimo IDR, backpressure, queda de conexao, trocas de surface.
 *
 * O buffer vive em memoria E em disco (`filesDir/diag/last_report.txt`). A
 * copia em disco e o que faz o relatorio sobreviver ao caso mais comum de
 * todos: a pessoa ve a tela preta, sai do app, o Android mata o processo e so
 * entao ela aperta "enviar relatorio" — antes disso o ArrayDeque ia junto com
 * o processo e a issue chegava vazia (issues #6, #8, #10-#14).
 *
 * Rotacao: 3 arquivos de 200 KB (~milhares de linhas). Cada execucao grava um
 * cabecalho de sessao, entao da pra ver onde uma tentativa terminou e a
 * seguinte comecou.
 */
object YooLog {
    private const val MAX_LINES = 800
    private const val MAX_FILE_BYTES = 200L * 1024
    private const val MAX_FILES = 3
    private const val TAIL_BYTES = 48 * 1024
    private const val FILE_NAME = "last_report.txt"

    private val lock = Any()
    private val lines = ArrayDeque<String>(MAX_LINES)
    private var dir: File? = null
    private var out: OutputStream? = null
    private var bytes = 0L

    /** Abre o arquivo e escreve o cabecalho desta sessao. Idempotente. */
    fun init(context: Context) {
        val d = File(context.filesDir, "diag").apply { mkdirs() }
        synchronized(lock) {
            if (dir == d && out != null) return
            dir = d
            closeStream()
            open(append = true)
            writeLine(header())
        }
    }

    fun add(level: String, tag: String, msg: String) {
        val ts = DateFormat.format("HH:mm:ss.SSS", System.currentTimeMillis())
        val line = "$ts $level/$tag: $msg"
        synchronized(lock) {
            lines.addLast(line)
            while (lines.size > MAX_LINES) lines.removeFirst()
            writeLine(line)
        }
    }

    fun dump(): String = synchronized(lock) {
        val d = dir ?: return lines.joinToString("\n")
        val sb = StringBuilder()
        // do mais antigo para o mais novo: o final do texto e sempre o presente
        for (i in MAX_FILES - 1 downTo 1) {
            val f = File(d, "last_report.$i.txt")
            if (f.exists()) sb.append(tail(f, TAIL_BYTES / 3))
        }
        val cur = File(d, FILE_NAME)
        if (cur.exists()) sb.append(tail(cur, TAIL_BYTES))
        if (sb.isEmpty()) lines.joinToString("\n") else sb.toString()
    }

    /**
     * Monta o pacote final com cabecalho de dispositivo/versao. A secao de
     * eventos e aparada pelos finais mais recentes ate caber numa URL de
     * issue do GitHub (~8k chars): corpo de issue util tem que caber inteiro.
     */
    fun buildReport(context: Context, extra: Map<String, String>): String {
        init(context)
        val sb = StringBuilder()
        sb.append(context.getString(R.string.report_title)).append("\n")
        sb.append("\n**Version:** ").append(BuildConfig.VERSION_NAME)
            .append(" (").append(BuildConfig.VERSION_CODE).append(")\n")
        sb.append("**Device:** ").append(Build.MANUFACTURER).append(" ").append(Build.MODEL).append("\n")
        sb.append("**Android:** ").append(Build.VERSION.RELEASE)
            .append(" (API ").append(Build.VERSION.SDK_INT).append(")\n")
        for ((k, v) in extra) sb.append("**").append(k).append(":** ").append(v).append("\n")
        sb.append("\n<details><summary>").append(context.getString(R.string.report_log_summary))
            .append("</summary>\n\n```\n")
        val events = dump()
        val budget = 5500
        val trimmed = if (events.length > budget) {
            // mantem os finais (mais recentes), corta pro primeiro \n pra nao rasgar linha
            var start = events.length - budget
            while (start < events.length && events[start] != '\n') start++
            "…(inicio aparado)…\n" + events.substring(minOf(start + 1, events.length))
        } else events
        sb.append(trimmed)
        sb.append("\n```\n</details>\n")
        return sb.toString()
    }

    private fun header(): String {
        val when_ = DateFormat.format("yyyy-MM-dd HH:mm", System.currentTimeMillis())
        return "--- YooFree v${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE}) · " +
            "${Build.MANUFACTURER} ${Build.MODEL} · $when_ ---"
    }

    /** Chamado com o lock preso: escreve e roda a rotacao quando passar do teto. */
    private fun writeLine(line: String) {
        val stream = out ?: return
        try {
            stream.write((line + "\n").toByteArray())
            stream.flush()
            bytes += line.length + 1
            if (bytes >= MAX_FILE_BYTES) rotate()
        } catch (_: Throwable) {
            // Sem espaco/permissao: segue so em memoria, nunca derruba o app.
            closeStream()
        }
    }

    private fun rotate() {
        val d = dir ?: return
        closeStream()
        val oldest = File(d, "last_report.${MAX_FILES - 1}.txt")
        if (oldest.exists()) oldest.delete()
        for (i in MAX_FILES - 2 downTo 1) {
            val from = File(d, "last_report.$i.txt")
            if (from.exists()) from.renameTo(File(d, "last_report.${i + 1}.txt"))
        }
        File(d, FILE_NAME).renameTo(File(d, "last_report.1.txt"))
        open(append = false)
    }

    private fun open(append: Boolean) {
        val d = dir ?: return
        val f = File(d, FILE_NAME)
        try {
            out = FileOutputStream(f, append)
            bytes = if (append) f.length() else 0L
        } catch (_: Throwable) {
            out = null
            bytes = 0L
        }
    }

    private fun closeStream() {
        try {
            out?.flush()
            out?.close()
        } catch (_: Throwable) {
        }
        out = null
    }

    /** Ultimos [maxBytes] do arquivo, sem comecar no meio de uma linha. */
    private fun tail(f: File, maxBytes: Int): String {
        if (!f.exists() || f.length() == 0L) return ""
        return try {
            RandomAccessFile(f, "r").use { raf ->
                val size = raf.length()
                val from = if (size > maxBytes) size - maxBytes else 0L
                raf.seek(from)
                val buf = ByteArray((size - from).toInt())
                raf.readFully(buf)
                val text = String(buf, Charsets.UTF_8)
                if (from == 0L) text else text.substringAfter('\n', text)
            }
        } catch (_: Throwable) {
            ""
        }
    }
}
