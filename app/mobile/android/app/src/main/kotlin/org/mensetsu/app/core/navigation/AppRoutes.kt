package org.mensetsu.app.core.navigation

import java.net.URLDecoder
import java.net.URLEncoder

/**
 * Stable, saveable route keys. Keeping routes as strings lets the navigation
 * state survive Activity recreation and process death.
 */
object AppRoutes {
    const val SERVER_SETUP = "server_setup"
    const val AUTH = "auth"
    const val WORKSPACE_LIST = "workspace_list"
    const val SETTINGS = "settings"

    private const val DETAIL_PREFIX = "workspace_detail/"

    fun workspaceDetail(workspaceId: String): String =
        DETAIL_PREFIX + URLEncoder.encode(workspaceId, Charsets.UTF_8.name())

    fun isWorkspaceDetail(route: String): Boolean = route.startsWith(DETAIL_PREFIX)

    fun workspaceId(route: String): String? {
        if (!isWorkspaceDetail(route)) return null
        return runCatching {
            URLDecoder.decode(route.removePrefix(DETAIL_PREFIX), Charsets.UTF_8.name())
        }.getOrNull()?.takeIf { it.isNotBlank() }
    }
}
