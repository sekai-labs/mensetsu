package org.mensetsu.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import org.mensetsu.app.core.navigation.AppRoutes
import org.mensetsu.app.core.network.NetworkManager
import org.mensetsu.app.core.theme.AppShapes
import org.mensetsu.app.core.theme.AppTypography
import org.mensetsu.app.core.theme.DarkColorScheme
import org.mensetsu.app.core.theme.LightColorScheme
import org.mensetsu.app.features.auth.AuthScreen
import org.mensetsu.app.features.settings.LlmSettingsScreen
import org.mensetsu.app.features.settings.ServerSetupScreen
import org.mensetsu.app.features.workspaces.WorkspaceDetailScreen
import org.mensetsu.app.features.workspaces.WorkspaceListScreen

class MainActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val app = application as MensetsuApplication
        val networkManager = app.networkManager
        setContent {
            val isDark = isSystemInDarkTheme()
            MaterialTheme(
                colorScheme = if (isDark) DarkColorScheme else LightColorScheme,
                typography = AppTypography,
                shapes = AppShapes
            ) {
                Surface(
                    modifier = Modifier.fillMaxSize(),
                    color = MaterialTheme.colorScheme.background
                ) {
                    AppNavigation(networkManager = networkManager)
                }
            }
        }
    }
}

private fun initialRoute(networkManager: NetworkManager): String {
    return when {
        !networkManager.isEndpointConfigured() -> AppRoutes.SERVER_SETUP
        networkManager.getAccessToken() == null && networkManager.getRefreshToken() == null -> AppRoutes.AUTH
        else -> AppRoutes.WORKSPACE_LIST
    }
}

@Composable
fun AppNavigation(networkManager: NetworkManager) {
    var route by rememberSaveable { mutableStateOf(initialRoute(networkManager)) }
    var authNotice by rememberSaveable { mutableStateOf<String?>(null) }

    // Re-derive the destination from persisted state so a restored detail or
    // settings route can never sit in front of a signed-out or unconfigured
    // session (for example after the server URL was removed).
    val resolvedRoute = when {
        !networkManager.isEndpointConfigured() -> AppRoutes.SERVER_SETUP
        networkManager.getAccessToken() == null && networkManager.getRefreshToken() == null -> AppRoutes.AUTH
        else -> route
    }
    val detailWorkspaceId = AppRoutes.workspaceId(resolvedRoute)
    val destination =
        if (AppRoutes.isWorkspaceDetail(resolvedRoute) && detailWorkspaceId == null) {
            AppRoutes.WORKSPACE_LIST
        } else {
            resolvedRoute
        }

    BackHandler(
        enabled = destination == AppRoutes.SETTINGS || AppRoutes.isWorkspaceDetail(destination)
    ) {
        route = AppRoutes.WORKSPACE_LIST
    }

    // Reached from the sign-in screen's server control, not first launch.
    BackHandler(
        enabled = destination == AppRoutes.SERVER_SETUP &&
            networkManager.isEndpointConfigured()
    ) {
        route = AppRoutes.AUTH
    }

    fun sessionExpired() {
        networkManager.clearSession()
        authNotice = "Your session expired. Sign in again."
        route = AppRoutes.AUTH
    }

    when {
        destination == AppRoutes.SERVER_SETUP -> {
            ServerSetupScreen(
                networkManager = networkManager,
                onEndpointSaved = {
                    authNotice = null
                    route = AppRoutes.AUTH
                }
            )
        }
        destination == AppRoutes.AUTH -> {
            AuthScreen(
                networkManager = networkManager,
                initialError = authNotice,
                onAuthSuccess = {
                    authNotice = null
                    route = AppRoutes.WORKSPACE_LIST
                },
                onChangeServer = {
                    route = AppRoutes.SERVER_SETUP
                }
            )
        }
        destination == AppRoutes.WORKSPACE_LIST -> {
            WorkspaceListScreen(
                networkManager = networkManager,
                onNavigateToDetail = { id ->
                    route = AppRoutes.workspaceDetail(id)
                },
                onNavigateToSettings = {
                    route = AppRoutes.SETTINGS
                },
                onLogout = {
                    authNotice = null
                    route = AppRoutes.AUTH
                },
                onSessionExpired = ::sessionExpired
            )
        }
        destination == AppRoutes.SETTINGS -> {
            LlmSettingsScreen(
                networkManager = networkManager,
                onBack = {
                    route = AppRoutes.WORKSPACE_LIST
                },
                onEndpointChanged = {
                    authNotice = null
                    route = AppRoutes.AUTH
                },
                onSessionExpired = ::sessionExpired
            )
        }
        AppRoutes.isWorkspaceDetail(destination) -> {
            if (detailWorkspaceId != null) {
                WorkspaceDetailScreen(
                    workspaceId = detailWorkspaceId,
                    networkManager = networkManager,
                    onBack = {
                        route = AppRoutes.WORKSPACE_LIST
                    },
                    onSessionExpired = ::sessionExpired
                )
            }
        }
        else -> {
            WorkspaceListScreen(
                networkManager = networkManager,
                onNavigateToDetail = { id ->
                    route = AppRoutes.workspaceDetail(id)
                },
                onNavigateToSettings = {
                    route = AppRoutes.SETTINGS
                },
                onLogout = {
                    authNotice = null
                    route = AppRoutes.AUTH
                },
                onSessionExpired = ::sessionExpired
            )
        }
    }
}
