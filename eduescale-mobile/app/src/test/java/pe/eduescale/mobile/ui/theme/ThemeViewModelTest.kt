package pe.eduescale.mobile.ui.theme

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Test
import java.io.IOException

@OptIn(ExperimentalCoroutinesApi::class)
class ThemeViewModelTest {
    private val dispatcher = StandardTestDispatcher()

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun readsAndPersistsThemeChangesThroughStore() =
        runTest(dispatcher) {
            val store = FakeStore(ThemeMode.DARK)
            val viewModel = ThemeViewModel(store)
            advanceUntilIdle()
            assertEquals(ThemeMode.DARK, viewModel.mode.value)
            viewModel.setMode(ThemeMode.LIGHT)
            advanceUntilIdle()
            assertEquals(ThemeMode.LIGHT, viewModel.mode.value)
            assertEquals(ThemeMode.LIGHT, store.mode)
            val restored = ThemeViewModel(store)
            advanceUntilIdle()
            assertEquals(ThemeMode.LIGHT, restored.mode.value)
        }

    @Test
    fun reportsSaveFailureWithoutChangingMode() =
        runTest(dispatcher) {
            val store = FakeStore(ThemeMode.DARK)
            val viewModel = ThemeViewModel(store)
            advanceUntilIdle()
            store.failSave = true
            viewModel.setMode(ThemeMode.LIGHT)
            advanceUntilIdle()
            assertEquals(ThemeMode.DARK, viewModel.mode.value)
            assertEquals("No se pudo guardar el tema.", viewModel.error.value)
        }

    @Test
    fun themeChangeWaitsForInitialRead() =
        runTest(dispatcher) {
            val readGate = CompletableDeferred<Unit>()
            val store = FakeStore(ThemeMode.DARK, readGate)
            val viewModel = ThemeViewModel(store)
            advanceUntilIdle()
            viewModel.setMode(ThemeMode.LIGHT)
            advanceUntilIdle()
            readGate.complete(Unit)
            advanceUntilIdle()
            assertEquals(ThemeMode.LIGHT, viewModel.mode.value)
            assertEquals(ThemeMode.LIGHT, store.mode)
        }

    private class FakeStore(
        var mode: ThemeMode,
        private val readGate: CompletableDeferred<Unit>? = null,
    ) : ThemeSettingsStore {
        var failSave = false

        override suspend fun read(): ThemeMode {
            readGate?.await()
            return mode
        }

        override suspend fun save(mode: ThemeMode) {
            if (failSave) throw IOException("write failed")
            this.mode = mode
        }
    }
}
