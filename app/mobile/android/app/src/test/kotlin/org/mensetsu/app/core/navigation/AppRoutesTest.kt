package org.mensetsu.app.core.navigation

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class AppRoutesTest {

    @Test
    fun `workspace detail routes survive round trip`() {
        val id = "8f3c1a2e/with space"
        val route = AppRoutes.workspaceDetail(id)
        assertTrue(AppRoutes.isWorkspaceDetail(route))
        assertEquals(id, AppRoutes.workspaceId(route))
    }

    @Test
    fun `non detail routes have no workspace id`() {
        assertFalse(AppRoutes.isWorkspaceDetail(AppRoutes.WORKSPACE_LIST))
        assertNull(AppRoutes.workspaceId(AppRoutes.WORKSPACE_LIST))
        assertNull(AppRoutes.workspaceId(AppRoutes.workspaceDetail(" ")))
    }
}
