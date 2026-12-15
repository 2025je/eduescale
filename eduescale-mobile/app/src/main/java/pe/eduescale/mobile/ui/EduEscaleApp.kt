package pe.eduescale.mobile.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.filled.FolderOpen
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Map
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.adaptive.currentWindowAdaptiveInfoV2
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInRoot
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.paging.compose.collectAsLazyPagingItems
import androidx.window.core.layout.WindowSizeClass.Companion.WIDTH_DP_MEDIUM_LOWER_BOUND
import pe.eduescale.mobile.BuildConfig
import pe.eduescale.mobile.activity.SchoolActivityViewModel
import pe.eduescale.mobile.activity.SchoolComment
import pe.eduescale.mobile.activity.SchoolReminder
import pe.eduescale.mobile.data.SchoolCoordinates
import pe.eduescale.mobile.data.SchoolFilters
import pe.eduescale.mobile.data.SchoolRecord
import pe.eduescale.mobile.map.OfflineMapBounds
import pe.eduescale.mobile.reminders.ReminderPrompt
import pe.eduescale.mobile.reminders.ReminderViewModel
import pe.eduescale.mobile.routing.ReachabilityMode
import pe.eduescale.mobile.routing.RoadRoutingViewModel
import pe.eduescale.mobile.ui.files.FilesScreen
import pe.eduescale.mobile.ui.files.SchoolFileImportViewModel
import pe.eduescale.mobile.ui.files.StorageSpaceViewModel
import pe.eduescale.mobile.ui.history.ActivityHistoryScreen
import pe.eduescale.mobile.ui.map.MapScreen
import pe.eduescale.mobile.ui.map.OfflineMapsViewModel
import pe.eduescale.mobile.ui.schools.SavedSearchViewModel
import pe.eduescale.mobile.ui.schools.SchoolListPagingViewModel
import pe.eduescale.mobile.ui.schools.SchoolsScreen
import pe.eduescale.mobile.ui.theme.EduEscaleTheme
import pe.eduescale.mobile.ui.theme.ThemeViewModel

internal val LocalBottomSystemInsetPx = staticCompositionLocalOf { 0 }
internal val LocalNavigationRailBoundsChanged =
    staticCompositionLocalOf<(Float, Float, Float, Float) -> Unit> { { _, _, _, _ -> } }

@Composable
fun EduEscaleApp(
    viewModel: EduEscaleViewModel,
    activityViewModel: SchoolActivityViewModel,
    schoolListPagingViewModel: SchoolListPagingViewModel,
    savedSearchViewModel: SavedSearchViewModel,
    offlineMapsViewModel: OfflineMapsViewModel,
    schoolFileImportViewModel: SchoolFileImportViewModel,
    storageSpaceViewModel: StorageSpaceViewModel,
    themeViewModel: ThemeViewModel,
    reminderViewModel: ReminderViewModel,
    roadRoutingViewModel: RoadRoutingViewModel,
    onReminderMessage: (String) -> Unit,
    onMapTouchEnabled: (Boolean) -> Unit,
    onThemeChanged: (Boolean) -> Unit,
    onMapTopOverlayBottomChanged: (Float) -> Unit,
    onSchoolDetailsSheetShown: (SchoolRecord, Float) -> Unit,
    onMapDownloadControlBoundsChanged: (Float, Float, Float, Float) -> Unit,
    onPickFile: () -> Unit,
    onImportSavedSearches: () -> Unit,
    onExportSavedSearches: () -> Unit,
    onLocate: () -> Unit,
    onApplyFilters: (SchoolFilters) -> Unit,
    onSchoolSelected: (SchoolRecord) -> Unit,
    onDirections: (SchoolRecord) -> Unit,
    onShare: (SchoolRecord) -> Unit,
    onClearSelection: () -> Unit,
    onAddComment: (SchoolRecord, String) -> Unit,
    onDeleteComment: (SchoolRecord, String) -> Unit,
    onEditComment: (SchoolRecord, String, String) -> Unit,
    onSearchComments: (SchoolRecord, String) -> Unit,
    onAddReminder: (SchoolRecord, String) -> Unit,
    onDeleteReminder: (SchoolRecord, String) -> Unit,
    onMarkAsVisited: (String, String) -> Unit,
    onScheduleVisit: (String, String, Long) -> Unit,
    onReportPermissionDenied: (String, String, String) -> Unit,
    onExportActivityBackup: () -> Unit,
    onImportActivityBackup: () -> Unit,
    onDownloadVisibleArea: (OfflineMapBounds, Int, Int) -> Unit,
    onToggleOfflineMapArea: (Long, Boolean) -> Unit,
    onDeleteOfflineMapArea: (Long) -> Unit,
    onRefreshActivityHistory: () -> Unit,
    onEditHistoryComment: (SchoolComment, String) -> Unit,
    onEditHistoryReminder: (SchoolReminder, String, Long) -> Unit,
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val activityState by activityViewModel.state.collectAsStateWithLifecycle()
    val savedSearchState by savedSearchViewModel.state.collectAsStateWithLifecycle()
    val offlineMapsState by offlineMapsViewModel.state.collectAsStateWithLifecycle()
    val schoolFileImportState by schoolFileImportViewModel.state.collectAsStateWithLifecycle()
    val storageState by storageSpaceViewModel.state.collectAsStateWithLifecycle()
    val themeMode by themeViewModel.mode.collectAsStateWithLifecycle()
    val themeError by themeViewModel.error.collectAsStateWithLifecycle()
    val reminderPrompt by reminderViewModel.prompt.collectAsStateWithLifecycle()
    val roadState by roadRoutingViewModel.state.collectAsStateWithLifecycle()
    var useBaseOrigin by remember(state.schoolFile) { mutableStateOf(false) }
    val baseDistrict = state.schoolFile?.baseDistrict
    val routeOrigin =
        if (useBaseOrigin && baseDistrict != null) {
            SchoolCoordinates(baseDistrict.latitude, baseDistrict.longitude)
        } else {
            state.userLocation
        }
    LaunchedEffect(state.visibleSchools, state.userLocation) {
        roadRoutingViewModel.updateInputs(state.visibleSchools, state.userLocation)
    }
    LaunchedEffect(state.routeSchool, state.userLocation) {
        roadRoutingViewModel.updateSelectedRoute(state.routeSchool, routeOrigin)
    }
    val systemDarkTheme = isSystemInDarkTheme()
    val darkTheme = themeMode.isDark(systemDarkTheme)
    val navController = rememberNavController()
    val backStack by navController.currentBackStackEntryAsState()
    val currentRoute = backStack?.destination?.route ?: "map"
    LaunchedEffect(currentRoute, state.selectedSchool) {
        onMapTouchEnabled(currentRoute == "map" && state.selectedSchool == null)
    }
    LaunchedEffect(currentRoute) {
        if (currentRoute == "history") {
            onRefreshActivityHistory()
        }
    }
    val destinations =
        listOf(
            Destination("map", "Mapa", Icons.Default.Map),
            Destination("schools", "Colegios", Icons.AutoMirrored.Filled.List),
            Destination("history", "Historial", Icons.Default.History),
            Destination("files", "Archivos", Icons.Default.FolderOpen),
            Destination("settings", "Ajustes", Icons.Default.Settings),
        )

    LaunchedEffect(darkTheme) {
        onThemeChanged(darkTheme)
    }
    LaunchedEffect(themeError) {
        themeError?.let {
            onReminderMessage(it)
            themeViewModel.clearError()
        }
    }
    EduEscaleTheme(darkTheme = darkTheme) {
        AdaptiveDestinationScaffold(
            destinations,
            currentRoute,
            navController,
            LocalNavigationRailBoundsChanged.current,
        ) { padding ->
            NavHost(
                navController = navController,
                startDestination = "map",
                modifier = Modifier.padding(padding),
            ) {
                composable("map") {
                    MapScreen(
                        state = state,
                        roadState = roadState,
                        routeOrigin = routeOrigin,
                        useBaseOrigin = useBaseOrigin,
                        onUseBaseOrigin = { useBase ->
                            useBaseOrigin = useBase
                            val selectedOrigin =
                                if (useBase && baseDistrict != null) {
                                    SchoolCoordinates(baseDistrict.latitude, baseDistrict.longitude)
                                } else {
                                    state.userLocation
                                }
                            roadRoutingViewModel.updateSelectedRoute(
                                state.routeSchool,
                                selectedOrigin,
                                forceOriginChange = true,
                            )
                        },
                        activityState = activityState,
                        offlineMapsState = offlineMapsState,
                        onMapTopOverlayBottomChanged = onMapTopOverlayBottomChanged,
                        onSchoolDetailsSheetShown = onSchoolDetailsSheetShown,
                        onMapDownloadControlBoundsChanged =
                        onMapDownloadControlBoundsChanged,
                        onGoToFiles = {
                            navController.navigate("files") {
                                launchSingleTop = true
                            }
                        },
                        onLocate = onLocate,
                        onCalculateReachabilityArea = { minutes, mode ->
                            roadRoutingViewModel.calculateReachabilityArea(
                                state.userLocation,
                                minutes,
                                mode,
                            )
                        },
                        onClearReachabilityArea = roadRoutingViewModel::clearReachabilityArea,
                        onDirections = onDirections,
                        onShare = onShare,
                        onClearSelection = onClearSelection,
                        onAddComment = onAddComment,
                        onDeleteComment = onDeleteComment,
                        onEditComment = onEditComment,
                        onSearchComments = onSearchComments,
                        onAddReminder = onAddReminder,
                        reminderDatePrompt = reminderPrompt as? ReminderPrompt.PickDate,
                        onReminderDateSelected = reminderViewModel::dateSelected,
                        onReminderDateCancelled = reminderViewModel::cancelPending,
                        onReminderMessage = onReminderMessage,
                        onDeleteReminder = onDeleteReminder,
                        onDownloadVisibleArea = onDownloadVisibleArea,
                        onToggleOfflineMapArea = onToggleOfflineMapArea,
                        onMarkAsVisited = onMarkAsVisited,
                        onScheduleVisit = onScheduleVisit,
                        onReportPermissionDenied = onReportPermissionDenied,
                    )
                }
                composable("schools") {
                    var indexRevision by remember { mutableIntStateOf(0) }
                    val matchingRoadInputs =
                        roadState.inputSchools == state.visibleSchools && roadState.inputOrigin == state.userLocation
                    val orderedSchools = if (matchingRoadInputs) roadState.orderedSchools else state.visibleSchools
                    LaunchedEffect(orderedSchools, indexRevision) {
                        schoolListPagingViewModel.update(orderedSchools)
                    }
                    SchoolsScreen(
                        state = state,
                        roadState = roadState,
                        pages = schoolListPagingViewModel.pages.collectAsLazyPagingItems(),
                        pagingState = schoolListPagingViewModel.state.collectAsStateWithLifecycle().value,
                        onRetryIndex = { indexRevision++ },
                        onQueryChanged = viewModel::setQuery,
                        onApplyFilters = onApplyFilters,
                        onOpenFilters = viewModel::openFilters,
                        onFilterDraftChanged = viewModel::updateFilterDraft,
                        onDismissFilters = viewModel::dismissFilters,
                        savedSearches = savedSearchState.searches,
                        savedSearchMessage = savedSearchState.message,
                        savedSearchMessageIsError = savedSearchState.messageIsError,
                        onApplySavedSearch = { onApplyFilters(it) },
                        onSaveSearch = { name -> savedSearchViewModel.saveSearch(name, state.filters) },
                        onDeleteSavedSearch = savedSearchViewModel::deleteSearch,
                        onImportSavedSearches = onImportSavedSearches,
                        onExportSavedSearches = onExportSavedSearches,
                        onSchoolSelected = { school ->
                            onSchoolSelected(school)
                            navController.navigate("map") {
                                popUpTo("map") { inclusive = false }
                                launchSingleTop = true
                            }
                        },
                    )
                }
                composable("files") {
                    LaunchedEffect(
                        offlineMapsState.offlineMapAreas.sumOf(OfflineMapAreaUi::completedBytes),
                        roadState.storedBytes,
                    ) {
                        storageSpaceViewModel.refresh()
                    }
                    FilesScreen(
                        roadState = roadState,
                        onDownloadRoadData = roadRoutingViewModel::download,
                        onDeleteRoadData = roadRoutingViewModel::delete,
                        file = state.schoolFile,
                        fileName = state.fileName,
                        importing = schoolFileImportState.isImporting,
                        error = schoolFileImportState.error,
                        onPickFile = onPickFile,
                        onExportActivityBackup = onExportActivityBackup,
                        onImportActivityBackup = onImportActivityBackup,
                        offlineMapAreas = offlineMapsState.offlineMapAreas,
                        deviceAvailableBytes = storageState.availableBytes,
                        storageError = storageState.error,
                        offlineMapMessage = offlineMapsState.offlineMapMessage,
                        offlineMapMessageIsError = offlineMapsState.offlineMapMessageIsError,
                        onToggleOfflineMapArea = onToggleOfflineMapArea,
                        onDeleteOfflineMapArea = onDeleteOfflineMapArea,
                    )
                }
                composable("history") {
                    ActivityHistoryScreen(
                        activityState = activityState,
                        entries = activityViewModel.history.collectAsLazyPagingItems(),
                        onQueryChanged = activityViewModel::setHistoryQuery,
                        onFilterChanged = activityViewModel::setHistoryFilter,
                        onRefresh = onRefreshActivityHistory,
                        onEditComment = onEditHistoryComment,
                        onEditReminder = onEditHistoryReminder,
                        onReminderMessage = onReminderMessage,
                    )
                }
                composable("settings") {
                    SettingsScreen(
                        themeMode = themeMode,
                        onThemeModeChanged = themeViewModel::setMode,
                        onAbout = { navController.navigate("about") },
                    )
                }
                composable("about") {
                    AboutScreen(
                        versionName = BuildConfig.VERSION_NAME,
                    )
                }
            }
        }
    }
}

@Composable
@Suppress("FunctionNaming")
private fun AdaptiveDestinationScaffold(
    destinations: List<Destination>,
    currentRoute: String,
    navController: NavHostController,
    onRailBoundsChanged: (Float, Float, Float, Float) -> Unit,
    content: @Composable (PaddingValues) -> Unit,
) {
    val showRail =
        currentWindowAdaptiveInfoV2()
            .windowSizeClass
            .isWidthAtLeastBreakpoint(WIDTH_DP_MEDIUM_LOWER_BOUND)
    LaunchedEffect(showRail) {
        if (!showRail) onRailBoundsChanged(0f, 0f, 0f, 0f)
    }
    val navigate: (Destination) -> Unit = { destination ->
        navController.navigate(destination.route) {
            popUpTo(navController.graph.findStartDestination().id) {
                saveState = true
            }
            launchSingleTop = true
            restoreState = true
        }
    }
    Row {
        if (showRail) {
            DestinationRail(destinations, currentRoute, onRailBoundsChanged, navigate)
        }
        Scaffold(
            modifier = Modifier.weight(1f),
            containerColor = Color.Transparent,
            contentWindowInsets = WindowInsets(0, 0, 0, 0),
            bottomBar = {
                if (!showRail) {
                    NavigationBar(
                        windowInsets = WindowInsets(0, 0, 0, LocalBottomSystemInsetPx.current),
                        containerColor = MaterialTheme.colorScheme.surface,
                    ) {
                        destinations.forEach { destination ->
                            NavigationBarItem(
                                selected = destination.isSelected(currentRoute),
                                onClick = { navigate(destination) },
                                icon = { Icon(destination.icon, contentDescription = null) },
                                label = { Text(destination.label) },
                            )
                        }
                    }
                }
            },
            content = content,
        )
    }
}

@Composable
@Suppress("FunctionNaming")
private fun DestinationRail(
    destinations: List<Destination>,
    currentRoute: String,
    onBoundsChanged: (Float, Float, Float, Float) -> Unit,
    navigate: (Destination) -> Unit,
) {
    NavigationRail(
        modifier =
            Modifier.onGloballyPositioned { coordinates ->
                val position = coordinates.positionInRoot()
                onBoundsChanged(
                    position.x,
                    position.y,
                    position.x + coordinates.size.width,
                    position.y + coordinates.size.height,
                )
            },
        containerColor = MaterialTheme.colorScheme.surface,
    ) {
        destinations.forEach { destination ->
            NavigationRailItem(
                selected = destination.isSelected(currentRoute),
                onClick = { navigate(destination) },
                icon = { Icon(destination.icon, contentDescription = null) },
                label = { Text(destination.label) },
            )
        }
    }
}

private fun Destination.isSelected(currentRoute: String): Boolean =
    currentRoute == route || (route == "settings" && currentRoute == "about")

internal data class Destination(
    val route: String,
    val label: String,
    val icon: androidx.compose.ui.graphics.vector.ImageVector,
)
