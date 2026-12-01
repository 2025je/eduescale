package pe.eduescale.mobile

import android.app.AlertDialog
import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.text.InputType
import android.view.MotionEvent
import android.view.ViewGroup
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.ui.platform.ComposeView
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import dagger.hilt.android.AndroidEntryPoint
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import org.maplibre.android.maps.MapView
import pe.eduescale.mobile.activity.ActivityBackupViewModel
import pe.eduescale.mobile.activity.SchoolActivityViewModel
import pe.eduescale.mobile.activity.SchoolVisitViewModel
import pe.eduescale.mobile.data.SchoolRecord
import pe.eduescale.mobile.location.LocationController
import pe.eduescale.mobile.location.MapLibreLocationDisplay
import pe.eduescale.mobile.map.MapCameraStore
import pe.eduescale.mobile.map.SchoolMapController
import pe.eduescale.mobile.navigation.SchoolNavigator
import pe.eduescale.mobile.reminders.ReminderController
import pe.eduescale.mobile.reminders.ReminderViewModel
import pe.eduescale.mobile.routing.RoadRoutingViewModel
import pe.eduescale.mobile.ui.AppEventCoordinator
import pe.eduescale.mobile.ui.EduEscaleApp
import pe.eduescale.mobile.ui.EduEscaleViewModel
import pe.eduescale.mobile.ui.LocalBottomSystemInsetPx
import pe.eduescale.mobile.ui.files.SchoolFileImportViewModel
import pe.eduescale.mobile.ui.files.StorageSpaceViewModel
import pe.eduescale.mobile.ui.map.OfflineMapsViewModel
import pe.eduescale.mobile.ui.map.SchoolMapCoordinator
import pe.eduescale.mobile.ui.map.TouchRoutingFrameLayout
import pe.eduescale.mobile.ui.schools.SavedSearchViewModel
import pe.eduescale.mobile.ui.theme.ThemeViewModel

@AndroidEntryPoint
class MainActivity : ComponentActivity() {
    private val viewModel: EduEscaleViewModel by viewModels()
    private val activityViewModel: SchoolActivityViewModel by viewModels()
    private val reminderViewModel: ReminderViewModel by viewModels()
    private val roadRoutingViewModel: RoadRoutingViewModel by viewModels()
    private val activityBackupViewModel: ActivityBackupViewModel by viewModels()
    private val savedSearchViewModel: SavedSearchViewModel by viewModels()
    private val offlineMapsViewModel: OfflineMapsViewModel by viewModels()
    private val schoolFileImportViewModel: SchoolFileImportViewModel by viewModels()
    private val storageSpaceViewModel: StorageSpaceViewModel by viewModels()
    private val themeViewModel: ThemeViewModel by viewModels()
    private val visitViewModel: SchoolVisitViewModel by viewModels()
    private lateinit var mapView: MapView
    private val schoolNavigator by lazy { SchoolNavigator(this) }
    private lateinit var mapController: SchoolMapController
    private lateinit var mapCoordinator: SchoolMapCoordinator
    private lateinit var appEventCoordinator: AppEventCoordinator
    private var passwordDialog: AlertDialog? = null
    private val bottomSystemInsetPx = mutableIntStateOf(0)

    private val mapCameraStore by lazy { MapCameraStore(this) }
    private val reminderController by lazy {
        ReminderController(
            activity = this,
            viewModel = reminderViewModel,
            showMessage = ::showReminderMessage,
            refresh = { schoolKey -> mapCoordinator.refreshActivity(schoolKey) },
        )
    }
    private val locationController by lazy {
        LocationController(
            activity = this,
            display = MapLibreLocationDisplay(this, { mapController.map }, { mapController.style }),
            onLocationServicesChanged = viewModel::setLocationServicesEnabled,
            onLocationChanged = viewModel::setUserLocation,
        )
    }
    private lateinit var externalFileBackCallback: OnBackPressedCallback

    private val openDocument =
        registerForActivityResult(
            ActivityResultContracts.OpenDocument(),
        ) { uri ->
            if (uri != null) {
                schoolFileImportViewModel.importFile(uri.toString())
            }
        }

    private val createActivityBackup =
        registerForActivityResult(
            ActivityResultContracts.CreateDocument("application/json"),
        ) { uri ->
            uri?.let { activityBackupViewModel.export(it.toString()) }
        }

    private val openActivityBackup =
        registerForActivityResult(
            ActivityResultContracts.OpenDocument(),
        ) { uri ->
            uri?.let { activityBackupViewModel.import(it.toString()) }
        }

    private val openSavedSearches =
        registerForActivityResult(
            ActivityResultContracts.OpenDocument(),
        ) { uri ->
            uri?.let { savedSearchViewModel.importFile(it.toString()) }
        }

    private val createSavedSearches =
        registerForActivityResult(
            ActivityResultContracts.CreateDocument("application/json"),
        ) { uri ->
            uri?.let { savedSearchViewModel.exportFile(it.toString()) }
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Activity result launchers must be registered before STARTED, and need the ViewModel store.
        reminderController
        locationController
        externalFileBackCallback =
            object : OnBackPressedCallback(false) {
                override fun handleOnBackPressed() {
                    if (!moveTaskToBack(true)) {
                        isEnabled = false
                        onBackPressedDispatcher.onBackPressed()
                    }
                }
            }
        onBackPressedDispatcher.addCallback(this, externalFileBackCallback)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.auto(Color.TRANSPARENT, Color.TRANSPARENT),
        )

        mapView = MapView(this)
        mapController =
            SchoolMapController(
                context = this,
                mapView = mapView,
                mapCameraStore = mapCameraStore,
                onStyleReady = {
                    offlineMapsViewModel.setStyleReady(true)
                    offlineMapsViewModel.refreshOfflineMapAreas()
                    locationController.refreshLocationServices()
                },
                selectedSchool = { viewModel.state.value.selectedSchool },
                onVisibleMapBoundsChanged = offlineMapsViewModel::setVisibleMapBounds,
                onSchoolTapped = ::showSchoolDetails,
            )
        mapCoordinator = SchoolMapCoordinator(viewModel, activityViewModel, mapController)
        appEventCoordinator =
            AppEventCoordinator(
                restoreReminders = { showMessage ->
                    reminderViewModel.restorePendingReminders(showMessage)
                },
                refreshActivity = { mapCoordinator.refreshActivity() },
                fileLoaded = mapCoordinator::fileLoaded,
                showMessage = ::showReminderMessage,
            )
        mapView.onCreate(savedInstanceState)

        val root = TouchRoutingFrameLayout(this, mapView) { mapController.bottomSystemInsetPx }
        root.addView(
            mapView,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT,
            ),
        )
        root.addView(
            ComposeView(this).apply {
                setContent {
                    CompositionLocalProvider(
                        LocalBottomSystemInsetPx provides bottomSystemInsetPx.intValue,
                    ) {
                        EduEscaleApp(
                            viewModel = viewModel,
                            activityViewModel = activityViewModel,
                            savedSearchViewModel = savedSearchViewModel,
                            offlineMapsViewModel = offlineMapsViewModel,
                            schoolFileImportViewModel = schoolFileImportViewModel,
                            storageSpaceViewModel = storageSpaceViewModel,
                            themeViewModel = themeViewModel,
                            reminderViewModel = reminderViewModel,
                            roadRoutingViewModel = roadRoutingViewModel,
                            onReminderMessage = ::showReminderMessage,
                            onMapTouchEnabled = { enabled -> root.mapTouchEnabled = enabled },
                            onThemeChanged = { darkTheme ->
                                WindowCompat.getInsetsController(window, window.decorView).apply {
                                    isAppearanceLightStatusBars = !darkTheme
                                    isAppearanceLightNavigationBars = !darkTheme
                                }
                            },
                            onMapTopOverlayBottomChanged = {
                                root.mapTopOverlayBottomPx = it
                            },
                            onSchoolDetailsSheetShown = { school, sheetTopOnScreen ->
                                mapController.alignSelectedSchoolWithSheet(
                                    school,
                                    sheetTopOnScreen,
                                    root.mapTopOverlayBottomPx,
                                )
                            },
                            onMapDownloadControlBoundsChanged = { left, top, right, bottom ->
                                root.mapDownloadControlBounds.set(left, top, right, bottom)
                            },
                            onPickFile = { openDocument.launch(arrayOf("*/*")) },
                            onImportSavedSearches = {
                                openSavedSearches.launch(arrayOf("application/json", "text/json"))
                            },
                            onExportSavedSearches = {
                                createSavedSearches.launch("EduEscale-busquedas.json")
                            },
                            onLocate = locationController::showMyLocation,
                            onApplyFilters = viewModel::setFilters,
                            onSchoolSelected = { school -> mapCoordinator.selectSchool(school, focusMap = true) },
                            onDirections = schoolNavigator::showNavigationOptions,
                            onShare = schoolNavigator::shareSchoolLocation,
                            onAddComment = activityViewModel::addComment,
                            onDeleteComment = activityViewModel::deleteComment,
                            onEditComment = activityViewModel::editComment,
                            onSearchComments = activityViewModel::searchComments,
                            onAddReminder = reminderViewModel::createSchoolReminder,
                            onDeleteReminder = reminderViewModel::deleteSchoolReminder,
                            onMarkAsVisited = { schoolId, schoolName -> visitViewModel.markAsVisited(schoolId, schoolName, "") },
                            onScheduleVisit = {
                                schoolId,
                                schoolName,
                                dateMillis,
                                ->
                                visitViewModel.scheduleVisit(schoolId, schoolName, dateMillis)
                            },
                            onReportPermissionDenied = {
                                schoolId,
                                schoolName,
                                reason,
                                ->
                                visitViewModel.reportPermissionDenied(schoolId, schoolName, reason)
                            },
                            onExportActivityBackup = {
                                createActivityBackup.launch("EduEscale-copia.json")
                            },
                            onImportActivityBackup = {
                                openActivityBackup.launch(arrayOf("application/json"))
                            },
                            onDownloadVisibleArea = offlineMapsViewModel::downloadVisibleMapArea,
                            onToggleOfflineMapArea = offlineMapsViewModel::setOfflineMapAreaDownloadState,
                            onDeleteOfflineMapArea = offlineMapsViewModel::deleteOfflineMapArea,
                            onRefreshActivityHistory = activityViewModel::refreshActivityHistory,
                            onEditHistoryComment = activityViewModel::editHistoryComment,
                            onEditHistoryReminder = reminderViewModel::editHistoryReminder,
                            onClearSelection = mapCoordinator::clearSelection,
                        )
                    }
                }
            },
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT,
            ),
        )

        ViewCompat.setOnApplyWindowInsetsListener(root) { _, insets ->
            bottomSystemInsetPx.intValue =
                insets.getInsets(WindowInsetsCompat.Type.systemBars()).bottom
            mapController.bottomSystemInsetPx = bottomSystemInsetPx.intValue
            mapController.updateCompassPosition()
            insets
        }
        setContentView(root)
        mapView.getMapAsync(mapController::configureMap)

        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                viewModel.state.collect(mapCoordinator::synchronize)
            }
        }
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                combine(viewModel.state, roadRoutingViewModel.state) { schools, roads ->
                    roads.route.takeIf {
                        roads.routeSchoolId == schools.routeSchool?.id &&
                            roads.routeDestination == schools.routeSchool?.coordinates
                    }
                }.distinctUntilChanged().collect(mapController::setRoute)
            }
        }
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                roadRoutingViewModel.state
                    .map { it.reachabilityArea }
                    .distinctUntilChanged()
                    .collect(mapController::setReachabilityArea)
            }
        }
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                activityViewModel.messages.collect(::showReminderMessage)
            }
        }
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                reminderViewModel.events.collect(reminderController::handle)
            }
        }
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                reminderViewModel.prompt.collect(reminderController::showPrompt)
            }
        }
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                offlineMapsViewModel.errors.collect(::showReminderMessage)
            }
        }
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                activityBackupViewModel.events.collect(appEventCoordinator::onBackupEvent)
            }
        }
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                schoolFileImportViewModel.events.collect(appEventCoordinator::onFileImportEvent)
            }
        }
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                schoolFileImportViewModel.state
                    .map { it.passwordRequiredUri }
                    .distinctUntilChanged()
                    .collect { uri -> if (uri != null) requestEduEscalePassword(uri) }
            }
        }
        schoolFileImportViewModel.restore()
        if (savedInstanceState == null) {
            handleIncomingIntent(intent)
        } else {
            externalFileBackCallback.isEnabled = intent.action == Intent.ACTION_VIEW && intent.data != null
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleIncomingIntent(intent)
    }

    private fun handleIncomingIntent(incomingIntent: Intent): Boolean {
        val uri =
            incomingIntent.data.takeIf {
                incomingIntent.action == Intent.ACTION_VIEW
            }
        externalFileBackCallback.isEnabled = uri != null
        uri?.let { schoolFileImportViewModel.importFile(it.toString()) }
        return uri != null
    }

    private fun showSchoolDetails(school: SchoolRecord) {
        mapCoordinator.selectSchool(school)
    }

    private fun requestEduEscalePassword(uri: String) {
        if (passwordDialog?.isShowing == true) return
        val passwordInput =
            EditText(this).apply {
                inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
                setSingleLine(true)
                hint = "Contraseña"
            }
        val dialog =
            AlertDialog
                .Builder(this)
                .setTitle("Archivo protegido")
                .setMessage("Escribe la contraseña para importar este archivo.")
                .setView(passwordInput)
                .setNegativeButton("Cancelar") { _, _ -> schoolFileImportViewModel.clearPasswordRequest() }
                .setPositiveButton("Importar") { _, _ ->
                    schoolFileImportViewModel.clearPasswordRequest()
                    val password = passwordInput.text.toString()
                    if (password.isEmpty()) {
                        Toast.makeText(this, "Ingresa la contraseña.", Toast.LENGTH_LONG).show()
                    } else {
                        schoolFileImportViewModel.importFile(uri, password)
                    }
                }.setOnCancelListener { schoolFileImportViewModel.clearPasswordRequest() }
                .create()
        passwordDialog = dialog
        dialog.setOnDismissListener { passwordDialog = null }
        dialog.show()
    }

    private fun showReminderMessage(message: String) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show()
    }

    override fun onStart() {
        super.onStart()
        mapView.onStart()
        locationController.onStart()
    }

    override fun onResume() {
        super.onResume()
        mapView.onResume()
        locationController.refreshLocationServices()
        appEventCoordinator.onResume()
    }

    override fun onPause() {
        mapController.map?.let { mapCameraStore.save(it.cameraPosition) }
        locationController.onPause()
        mapView.onPause()
        super.onPause()
    }

    override fun onStop() {
        locationController.onStop()
        mapView.onStop()
        super.onStop()
    }

    override fun onLowMemory() {
        super.onLowMemory()
        mapView.onLowMemory()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        mapView.onSaveInstanceState(outState)
        super.onSaveInstanceState(outState)
    }

    override fun onDestroy() {
        offlineMapsViewModel.setStyleReady(false)
        mapView.onDestroy()
        super.onDestroy()
    }
}
