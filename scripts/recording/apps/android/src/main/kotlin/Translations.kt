package com.example.coffeeshop

import android.app.Application
import android.os.LocaleList
import android.util.Log
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import dev.sharpy.localaze.LocalazeConfig
import dev.sharpy.localaze.android.AndroidStorage
import dev.sharpy.localaze.android.AndroidTransport
import dev.sharpy.localaze.matchLocale
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

/** The app's translations. A newly applied release recomposes every screen that reads them. */
class Translations(app: Application) : AndroidViewModel(app) {
    private val localaze = Localaze.forLocale(
        matchLocale(
            LocaleList.getDefault().toLanguageTags().split(","),
            Localaze.supportedLocales,
            Localaze.SOURCE_LOCALE,
        ),
        LocalazeConfig(
            apiKey = "demo-key",
            baseUrl = "http://10.0.2.2:8793", // this machine, as the emulator sees it
            applyImmediately = true,
            onDiagnostic = { message, error -> Log.w("Localaze", "$message ${error ?: ""}") },
            transport = AndroidTransport(),
            storage = AndroidStorage(app),
        ),
    )
    private var revision by mutableIntStateOf(0)

    /** Reading it subscribes a composable to newly applied releases. */
    val t: Localaze get() = localaze.also { revision }

    init {
        // Asks for a newer release every two seconds, for as long as the app runs.
        viewModelScope.launch {
            localaze.runtime.load()
            Log.i("Localaze", "on ${localaze.runtime.version}")
            revision++
            while (isActive) {
                if (localaze.runtime.update().isApplied) {
                    Log.i("Localaze", "now on ${localaze.runtime.version}")
                    revision++
                }
                delay(2_000)
            }
        }
    }
}
